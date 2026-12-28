"""One owner-invoked cold request. Child processes own the socket and sampler."""
from contextlib import contextmanager
import hashlib
import http.client
import json
import multiprocessing as mp
import os
from pathlib import Path
import signal
import socket
import time

from . import phase00p01_inventory as inventory
from . import phase00p02_live_guards as guard
from . import phase01p01_first_load as first
from . import phase01p01a_post_reboot as repeat
from .queue import run_queue
from . import paging, policy, phase02p01_reuse as reuse

PAGING_MONITORED = (*paging.IDS, reuse.ID)


def read_answer(response, started, expected="12"):
    visible = ""
    tools = thinking = False
    first_visible = None
    size = 0
    final = None
    for _ in range(4096):
        line = response.readline(65537)
        if not line:
            break
        size += len(line)
        if final is not None or len(line) > 65536 or size > 2_000_000 or not line.endswith(b"\n"):
            raise ValueError("Malformed or excessive stream")
        row = json.loads(line)
        message = row["message"]
        if (row["model"] != first.profile()["tag"] or type(row["done"]) is not bool
                or row.get("error") or row.get("truncated") or message["role"] != "assistant"):
            raise ValueError("Invalid stream identity or status")
        chunk = message["content"]
        if chunk and first_visible is None:
            first_visible = time.monotonic() - started
        visible += chunk
        thinking |= bool(message.get("thinking"))
        tools |= bool(message.get("tool_calls"))
        if row["done"]:
            final = row
    else:
        raise ValueError("Too many stream records")
    if final is None:
        raise ValueError("Missing terminal stream record")
    metrics = {k:final.get(k) for k in ("done_reason","prompt_eval_count","eval_count","load_duration",
                                          "prompt_eval_duration","eval_duration","total_duration")}
    for label, count, duration in (("prompt","prompt_eval_count","prompt_eval_duration"),
                                   ("generation","eval_count","eval_duration")):
        n, ns = metrics[count], metrics[duration]
        metrics[label+"_reported_tps"] = n*1e9/ns if type(n) is int and type(ns) is int and ns > 0 else None
    return dict(answer=first.answer_passes(visible, final, tool_calls=tools, expected=expected),
                normal_stop=final.get("done_reason") == "stop", metrics=metrics, thinking=thinking,
                first_visible_seconds=first_visible, request_seconds=time.monotonic()-started,
                visible_tokens=None, cached_prompt_tokens=final.get("prompt_cached_count"))


def request(pipe, parent, body, expected="12"):
    guard.child_guard(parent)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        pipe.send(("port", sock.getsockname()[1]))
        if pipe.recv() != "start":
            return
        started = time.monotonic()
        sock.settimeout(180)
        sock.connect(("127.0.0.1", 11434))
        conn = http.client.HTTPConnection("127.0.0.1", 11434)
        conn.sock = sock
        conn.request("POST", "/api/chat", json.dumps(body), {"Content-Type":"application/json"})
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"Ollama returned HTTP {response.status}")
            pipe.send(("result", read_answer(response, started, expected)))


class Supervisor:
    def __init__(self):
        self.ctx = mp.get_context("spawn")
        self.store = guard.Evidence()
        self.plan = first.plan()
        self.deadline = 0
        self.cleanup_error = None
        self.monitor = self.worker = self.peer = self.latest = None
        self.streaks = {}
        self.loaded = self.gpu_activity = False
        self.result = {}
        self.error = None
        self.sample_file = None
        self.resident_worker = None
        self.case_results = []

    def stop_child(self, child):
        if child is None:
            return
        if child.is_alive():
            child.terminate()
        child.join(2)
        if child.is_alive():
            child.kill()
            child.join(2)
        if child.is_alive():
            raise RuntimeError("Owned child termination unverified")

    def snapshot(self, deadline):
        while time.monotonic() < min(deadline, self.deadline, self.last_sample + 4):
            if not self.monitor.is_alive():
                raise RuntimeError("Watchdog exited")
            if self.reader.poll(.05):
                stamp, obs = self.reader.recv()
                if time.monotonic() - stamp >= 4 or stamp <= self.last_sample:
                    raise RuntimeError("Stale watchdog sample")
                self.last_sample, self.latest = stamp, obs
                if self.sample_file:
                    self.sample_file.write(json.dumps({"monotonic":stamp, **obs})+"\n")
                    self.sample_file.flush()
                if self.plan["id"] in PAGING_MONITORED:
                    cgroup = obs["ollama_cgroup"]
                    if not hasattr(self, "initial_cgroup"):
                        self.initial_cgroup = cgroup
                        self.initial_paging = obs["host"]["swap_pages"]
                    if cgroup["inode"] != self.initial_cgroup["inode"]:
                        raise RuntimeError("Ollama memory cgroup changed")
                    self.paging_delta = {
                        "host_pages": {k:v-self.initial_paging[k] for k,v in obs["host"]["swap_pages"].items()},
                        "ollama_pages": {k:cgroup[k]-self.initial_cgroup[k] for k in ("pswpin","pswpout")},
                        "ollama_major_faults": cgroup["pgmajfault"]-self.initial_cgroup["pgmajfault"],
                    }
                    if any(self.paging_delta["ollama_pages"].values()) or cgroup["swap_bytes"] > self.initial_cgroup["swap_bytes"]:
                        raise RuntimeError("Ollama cgroup paging changed")
                return obs
        raise TimeoutError("Watchdog stale or deadline reached")

    @contextmanager
    def locked(self):
        with guard.shared_locks():
            try:
                yield
            finally:
                self.stop_child(self.worker)
                self.stop_child(self.monitor)
                if self.sample_file:
                    self.sample_file.close()

    def admit(self, parts):
        self.deadline = time.monotonic() + self.plan["queue_seconds"]
        if Path.cwd() != Path(__file__).resolve().parents[2]:
            raise RuntimeError("Run from the Glimmer benchmark checkout root")
        self.store.admit()
        if self.plan["id"] == repeat.ID:
            repeat.check_predecessor(self.store.root.parent / first.ID,
                                     Path("/proc/sys/kernel/random/boot_id").read_text().strip())
        if self.plan["id"] in (paging.IGPU_IDLE, paging.IGPU_LOAD, reuse.ID):
            self.plan["enabled_outputs"] = paging.display_outputs()
        if self.plan["id"] == reuse.ID:
            self.plan["reviewed_input"] = reuse.prerequisite(self.store.root.parent)
        elif self.plan["id"] in paging.IDS:
            self.plan["reviewed_input"] = paging.prerequisites(
                self.plan["id"], self.store.root.parent, Path("/proc/sys/kernel/random/boot_id").read_text().strip())
        def admission_timeout(signum, frame):
            raise TimeoutError("Admission deadline")
        previous = signal.signal(signal.SIGALRM, admission_timeout)
        signal.alarm(90)
        try:
            self.inventory = inventory.inventory(wake_gpu=True)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        search_seconds = self.plan.get("idle_window_search_seconds", 0)
        blockers = self.inventory["blockers"]
        wait_for_gpu = False
        if search_seconds and blockers == [guard.desktop.GPU_IDLE_ISSUE]:
            busy = self.inventory["host"]["dedicated"]["busy_pct"]
            wait_for_gpu = guard.desktop.finite(busy) and 0 < busy <= 100
        if blockers and not wait_for_gpu:
            raise RuntimeError(", ".join(self.inventory["blockers"]))
        if self.inventory["previous_kernel"] is None:
            raise RuntimeError("Prior kernel journal unavailable for review")
        self.kernel = self.inventory["current_kernel"]
        self.reader, sender = self.ctx.Pipe(duplex=False)
        args = (sender, os.getpid())
        if self.plan["id"] in PAGING_MONITORED:
            args += (True,)
        self.monitor = self.ctx.Process(target=guard.monitor, args=args)
        self.last_sample = time.monotonic()
        self.monitor.start()
        sender.close()
        baseline_seconds = self.plan.get("quiet_baseline_seconds", 0)
        self.baseline_samples = []
        cooling_checks = iter(policy.COOLING_CHECKS)
        cooling_at = next(cooling_checks) if self.plan["id"] in PAGING_MONITORED else None
        search_started = self.last_sample
        quiet_since = None
        sample_deadline = min(self.deadline, search_started + search_seconds) if search_seconds else self.deadline
        if search_seconds:
            print(f"Waiting up to {search_seconds}s for {baseline_seconds}s of continuous GPU idleness.", flush=True)
        while True:
            try:
                obs = self.snapshot(sample_deadline)
            except TimeoutError:
                if search_seconds and time.monotonic() >= sample_deadline:
                    raise RuntimeError("Idle admission window expired before queue start") from None
                raise
            if not self.baseline_samples:
                self.base = obs["host"]
            issues = guard.evaluate(obs, self.base, self.kernel, None, self.streaks)
            if issues or not guard.recovered(obs, self.base, waiting_for_gpu=bool(search_seconds)):
                host = obs["host"]
                details = {
                    "issues": issues + guard.desktop.concerns(host),
                    "resident_models": len(obs["resident"]), "peers": len(obs["peers"]),
                    "ollama_workers": obs["worker_count"], "gpu_busy_pct": host["dedicated"]["busy_pct"],
                    "vram_used_delta_bytes": host["dedicated"]["used"] - self.base["dedicated"]["used"],
                    "available_ram_delta_bytes": host["memory_bytes"]["MemAvailable"] - self.base["memory_bytes"]["MemAvailable"],
                }
                raise RuntimeError("Admission needs clean idle samples: " + json.dumps(details))
            busy = obs["host"]["dedicated"]["busy_pct"]
            if busy:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = self.last_sample
            self.baseline_samples.append({"monotonic": self.last_sample, "gpu_busy_pct": busy,
                                          "swap_pages": obs["host"]["swap_pages"],
                                          "available_ram": obs["host"]["memory_bytes"]["MemAvailable"]})
            elapsed = self.last_sample - self.baseline_samples[0]["monotonic"]
            if cooling_at is not None and elapsed >= cooling_at:
                host = obs["host"]
                temperatures = [host["cpu_c"], host["dedicated"]["edge"], host["dedicated"]["junction"],
                                host["dedicated"]["mem"], host["integrated"]["edge"]]
                decision = policy.cooling_decision(cooling_at, temperatures)
                if decision == "stop":
                    raise RuntimeError("Cooling gate failed")
                cooling_at = None if decision == "continue" else next(cooling_checks)
            quiet_seconds = self.last_sample - quiet_since if quiet_since is not None else -1
            if cooling_at is None and len(self.baseline_samples) >= 3 and quiet_seconds >= baseline_seconds:
                break

    def start(self, parts):
        import inspect
        def fingerprint(s):
            return hashlib.sha256(s.encode()).hexdigest()
        self.store.start(dict(ollama_cgroup=getattr(self,"initial_cgroup",None), plan=self.plan, inventory=self.inventory, baseline=self.base, admission_samples=self.baseline_samples,
                              boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                              prompt_sha256=fingerprint(first.PROMPT),
                              scorer_sha256=fingerprint(inspect.getsource(first.answer_passes))))
        print(f"Started {self.store.path}", flush=True)

    def execute(self, part):
        try:
            self.sample_file = (self.store.path/"samples.jsonl").open("x")
            if part in paging.IDLE_PARTS:
                start = self.last_sample
                while self.last_sample - start < self.plan["control_seconds"]:
                    obs = self.snapshot(self.deadline - 10)
                    issues = guard.evaluate(obs,self.base,self.kernel,None,self.streaks)
                    if issues or not guard.recovered(obs,self.base):
                        raise RuntimeError("Idle control resource or occupancy change")
                self.result = {"idle_seconds": self.last_sample-start}
                return
            if part == reuse.ID:
                for index, case in enumerate(self.plan["cases"]):
                    if index:
                        self.cool_resident()
                    label = case["label"]
                    result = self.chat(case["request"], label=label, expected=case["expected_visible"], warm=index > 0)
                    self.store.write(f"{label}_result", result)
                    self.case_results.append({"label": label, **result})
                    if not result["answer"]:
                        raise RuntimeError("Incorrect or incomplete answer: " + label)
                self.result = {"answer": True, "normal_stop": True, "cases": self.case_results}
            else:
                self.result = self.chat(self.plan["request"])
        except BaseException as e:
            self.paging_at_stop = getattr(self, "paging_delta", None)
            self.error = type(e).__name__ + ": " + str(e)
            raise

    def chat(self, body, *, label=None, expected="12", warm=False):
        end = min(self.deadline - 50, time.monotonic()+self.plan["chat_seconds"])
        self.channel, child = self.ctx.Pipe()
        worker_args = (child, os.getpid(), body)
        if label:
            worker_args += (expected,)
        self.worker = self.ctx.Process(target=request, args=worker_args)
        self.worker.start()
        child.close()
        if not self.channel.poll(2):
            raise TimeoutError("Request worker startup")
        kind, port = self.channel.recv()
        if kind != "port":
            raise RuntimeError("Missing owned connection identity")
        self.peer = f"127.0.0.1:{port}"
        obs = self.snapshot(end)
        issues = guard.evaluate(obs, self.base, self.kernel, None, self.streaks)
        if warm:
            reuse.require_resident(obs, self.resident_worker)
        if issues or (not warm and not guard.recovered(obs, self.base)):
            raise RuntimeError("Idle baseline changed before dispatch")
        self.store.write(f"{label}_dispatch" if label else "dispatch", {"max_requests":1, "monotonic":time.monotonic()})
        self.channel.send("start")
        while True:
            obs = self.snapshot(end)
            guard.evaluate(obs,self.base,self.kernel,self.peer,self.streaks)
            if label and (self.resident_worker or obs["resident"]):
                if not self.resident_worker:
                    self.resident_worker = obs.get("worker_identity")
                reuse.require_resident(obs, self.resident_worker)
            self.observe_load(obs)
            if self.channel.poll():
                kind, result = self.channel.recv()
                if kind != "result":
                    raise RuntimeError("Unexpected worker response")
                self.stop_child(self.worker)
                self.channel.close()
                self.peer = None
                return result
            elif not self.worker.is_alive():
                raise RuntimeError("Request worker exited")

    def cool_resident(self):
        started = time.monotonic()
        for seconds in policy.COOLING_CHECKS:
            while True:
                obs = self.snapshot(self.deadline - 50)
                issues = guard.evaluate(obs, self.base, self.kernel, None, self.streaks)
                if self.resident_worker is None and obs["resident"]:
                    self.resident_worker = obs.get("worker_identity")
                reuse.require_resident(obs, self.resident_worker)
                self.observe_load(obs)
                if self.last_sample >= started + seconds:
                    break
            host = obs["host"]
            temperatures = [host["cpu_c"], host["dedicated"]["edge"], host["dedicated"]["junction"],
                            host["dedicated"]["mem"], host["integrated"]["edge"]]
            decision = policy.cooling_decision(seconds, temperatures)
            if decision == "continue" and not issues:
                return
            if decision == "stop":
                break
        raise RuntimeError("Resident cooling gate failed")

    def observe_load(self, obs):
        if obs["resident"]:
            self.loaded = True
            self.gpu_activity |= obs["host"]["dedicated"]["busy_pct"] > 0

    def cleanup(self):
        try:
            return self.verify_release()
        except (RuntimeError, OSError, EOFError, ValueError, KeyboardInterrupt) as exc:
            self.cleanup_error = type(exc).__name__ + ": " + str(exc)
            return "unverified"

    def verify_release(self):
        self.stop_child(self.worker)
        end = min(self.deadline, time.monotonic()+self.plan["release_seconds"])
        empty_since = None
        while time.monotonic() < end:
            obs = self.snapshot(end)
            guard.evaluate(obs,self.base,self.kernel,None,self.streaks)
            self.observe_load(obs)
            if (self.loaded or self.plan["id"] in paging.IDLE_PARTS) and guard.recovered(obs,self.base):
                if empty_since is None:
                    empty_since = self.last_sample
                elif self.last_sample-empty_since >= 3:
                    return "verified"
            elif empty_since is not None:
                raise RuntimeError("Release did not remain stable")
        return "unverified"

    def finalize(self, status, release):
        self.stop_child(self.monitor)
        hardware = bool(self.result.get("normal_stop") and self.loaded and self.gpu_activity and not self.error)
        self.passed = hardware and self.result.get("answer", False) and release == "verified" and status == "completed"
        summary = dict(status=status, release=release, hardware=hardware, error=self.error,
                       result=self.result, cleanup_error=self.cleanup_error, passed=self.passed)
        summary.update(observed_backend=None, effective_kv=None, active_projector=None, active_draft=None)
        if self.plan["id"] == reuse.ID:
            summary["cases"] = self.case_results
        if self.plan["id"] in PAGING_MONITORED:
            summary["paging_delta_at_stop"] = getattr(self, "paging_at_stop", None)
            summary["paging_delta_at_last_sample"] = getattr(self, "paging_delta", None)
        if self.plan["id"] in paging.IDLE_PARTS:
            hardware = self.result.get("idle_seconds", 0) >= self.plan["control_seconds"] and not self.error
            self.passed = hardware and release == "verified" and status == "completed"
            summary.update(hardware=hardware, passed=self.passed, answer=None)
        self.store.write("result", summary)
        print(json.dumps(summary), flush=True)


def run(sleep=False, part=first.ID):
    s = Supervisor()
    if part == reuse.ID:
        s.plan = reuse.plan(sleep)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part in paging.IDS:
        s.plan = paging.plan(part, sleep)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part == repeat.ID:
        s.plan = repeat.plan(sleep)
        s.store = guard.Evidence(guard.ROOT.parent / repeat.ID)
    elif part == first.ID:
        s.plan = first.plan(sleep)
    else:
        raise ValueError("Unknown cold test")
    s.plan.update(mode="live", live_enabled=True,
                  shutdown="120-second cancellable power-off after cleanup" if sleep else "No power-off requested.")
    run_queue([part], lock=s.locked(), admit=s.admit, start=s.start, execute=s.execute,
              cleanup=s.cleanup, finalize=s.finalize, sleep=sleep)
    return 0 if s.passed else 2
