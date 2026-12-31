"""One bounded queue. Child processes own the request socket and sampler."""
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
from . import phase03p01_allocation as allocation, phase03p03_windows as windows
from . import cold_cases, phase03p02_occupancy as occupancy, phase03p04_matched_windows as matched
from . import phase06p01_expansion as expansion
from .queue import run_queue
from .progress import Progress
from .reporting import programming_report
from . import paging, policy, phase02p01_reuse as reuse

COLD_SERIES = (allocation.ID, *cold_cases.MEASURED_SERIES)
PAGING_MONITORED = (*paging.IDS, reuse.ID, *COLD_SERIES)


def read_answer(response, started, expected="12", *, max_input=512, max_output=first.MAX_OUTPUT,
                history_probe=False):
    visible = ""
    tools = thinking = truncated = False
    first_visible = None
    size = 0
    final = None
    # Allow streamed reasoning chunks plus the terminal record and EOF.
    # Retain the original bounds for all requests through 2048 tokens.
    max_bytes = max(2_000_000, 900 * max_output)
    tag = first.profile()["tag"]
    for _ in range(max(4096, 2 * max_output)):
        line = response.readline(65537)
        if not line:
            break
        size += len(line)
        if final is not None or len(line) > 65536 or size > max_bytes or not line.endswith(b"\n"):
            raise ValueError("Malformed or excessive stream")
        row = json.loads(line)
        message = row["message"]
        if row.get("truncated"):
            if not history_probe or row["truncated"] is not True:
                raise ValueError("Invalid stream truncation")
            truncated = True
        if (row["model"] != tag or type(row["done"]) is not bool
                or row.get("error") or message["role"] != "assistant"):
            raise ValueError("Invalid stream identity or status")
        chunk = message["content"]
        if chunk and first_visible is None:
            first_visible = time.monotonic() - started
        # For bounded submissions keep only the evidence limit plus an overflow
        # marker. Still consume and check the entire stream and terminal counters.
        if expected is None:
            visible += chunk[:max(0, 2049 - len(visible))]
        else:
            visible += chunk
        thinking |= bool(message.get("thinking"))
        tools |= bool(message.get("tool_calls"))
        if row["done"]:
            final = row
    else:
        raise ValueError("Too many stream records")
    if final is None:
        raise ValueError("Missing terminal stream record")

    def counter(key):
        value = final.get(key)
        return value if type(value) is int and value >= 0 else None

    metrics = {k: counter(k) for k in ("prompt_eval_count", "eval_count", "load_duration",
                                      "prompt_eval_duration", "eval_duration", "total_duration")}
    metrics["done_reason"] = final.get("done_reason")
    for label, count, duration in (("prompt","prompt_eval_count","prompt_eval_duration"),
                                   ("generation","eval_count","eval_duration")):
        n, ns = metrics[count], metrics[duration]
        metrics[label+"_reported_tps"] = n*1e9/ns if n is not None and ns else None
    load = metrics["load_duration"]
    integer = visible.strip() if expected is not None or len(visible) <= 2048 else ""
    result = dict(answer=first.answer_passes(visible, final, tool_calls=tools, expected=expected,
                                           max_input=max_input, max_output=max_output),
                visible_integer=integer if len(integer) <= 16 and integer.isdecimal() else None,
                normal_stop=final.get("done_reason") == "stop", metrics=metrics, thinking=thinking,
                first_visible_seconds=first_visible, request_seconds=time.monotonic()-started,
                load_seconds=load/1e9 if load is not None else None,
                visible_tokens=counter("visible_token_count"),
                cached_prompt_tokens=counter("prompt_eval_cached_count" if "prompt_eval_cached_count" in final
                                             else "prompt_cached_count"))
    if history_probe:
        result["reported_truncation"] = truncated
    if expected is None:
        # Keep a bounded visible repair in private evidence for deterministic offline rescoring.
        result.update(submission=visible if len(visible) <= 2048 else None, tool_calls=tools)
    return result


def request(pipe, parent, body, expected="12", max_input=512, *, socket_timeout=180, history_probe=False):
    guard.child_guard(parent)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        pipe.send(("port", sock.getsockname()[1]))
        if pipe.recv() != "start":
            return
        started = time.monotonic()
        sock.settimeout(socket_timeout)
        sock.connect(("127.0.0.1", 11434))
        conn = http.client.HTTPConnection("127.0.0.1", 11434)
        conn.sock = sock
        conn.request("POST", "/api/chat", json.dumps(body), {"Content-Type":"application/json"})
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"Ollama returned HTTP {response.status}")
            try:
                result = read_answer(response, started, expected, max_input=max_input,
                                     max_output=body["options"]["num_predict"], history_probe=history_probe)
            except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError) as exc:
                pipe.send(("error", "Interrupted or invalid stream: " + type(exc).__name__))
                return
            pipe.send(("result", result))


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
        self.expired = False
        self.case_results = []
        self.million_gate = None
        self.prior_cases = []
        self.finish_temperature = 0
        self.cooling = None
        self.long_expiry = False
        self.channel = None
        self.expected_context = 4096
        self.active_case = None
        self.case_release = None
        self.release_interrupted = False
        self.dispatched = False
        self.cancel_check = None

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

    def snapshot(self, deadline, *, tick=None):
        while time.monotonic() < min(deadline, self.deadline, self.last_sample + 4):
            if self.cancel_check:
                self.cancel_check()
            if not self.monitor.is_alive():
                raise RuntimeError("Watchdog exited")
            # A cooling tick may fall between samples. Never skip a queued observation.
            wait = .05 if tick is None else min(.05, max(0, tick - time.monotonic()))
            if self.reader.poll(wait):
                stamp, obs = self.reader.recv()
                now = time.monotonic()
                if now >= min(deadline, self.deadline):
                    raise TimeoutError("Deadline reached while sampling")
                if not 0 <= now - stamp < 4 or stamp <= self.last_sample or now - self.last_sample >= 4:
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
            if (tick is not None and tick <= time.monotonic()
                    < min(deadline, self.deadline, self.last_sample + 4)):
                return None
        raise TimeoutError("Watchdog stale or deadline reached")

    def evaluate(self, obs, peer=None):
        if self.active_case is not None:
            cold_cases.observe(self.active_case, obs)
        # The allocation protocol alone counts measured overages as warnings.
        # desktop.concerns still enforces the configured cap and telemetry for every phase.
        return guard.evaluate(obs, self.base, self.kernel, peer, self.streaks,
                              context=self.expected_context, monitor_power=self.plan["id"] == allocation.ID)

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
        if self.plan.get("resume_from"):
            if self.plan["id"] == matched.ID:
                self.prior_cases = matched.resume_prefix(self.store.root, self.plan["resume_from"])
            else:
                self.prior_cases = occupancy.resume_prefix(self.store.root)
        else:
            self.store.admit()
        if self.plan["id"] == repeat.ID:
            repeat.check_predecessor(self.store.root.parent / first.ID,
                                     Path("/proc/sys/kernel/random/boot_id").read_text().strip())
        if self.plan["id"] in (paging.IGPU_IDLE, paging.IGPU_LOAD, reuse.ID, *COLD_SERIES):
            self.plan["enabled_outputs"] = paging.display_outputs()
        if self.plan["id"] in cold_cases.COMPARISONS:
            self.plan["reviewed_input"] = cold_cases.COMPARISONS[self.plan["id"]].prerequisite(self.store.root.parent)
        elif self.plan["id"] == matched.ID:
            self.plan["reviewed_input"] = matched.prerequisite(self.store.root.parent)
        elif self.plan["id"] == windows.ID:
            self.plan["reviewed_input"] = windows.prerequisite(self.store.root.parent)
        elif self.plan["id"] == occupancy.ID:
            self.plan["reviewed_input"] = occupancy.prerequisite(self.store.root.parent)
        elif self.plan["id"] == allocation.ID:
            self.plan["reviewed_input"] = allocation.prerequisite(self.store.root.parent)
        elif self.plan["id"] == reuse.ID:
            self.plan["reviewed_input"] = reuse.prerequisite(self.store.root.parent)
        elif self.plan["id"] in paging.IDS:
            self.plan["reviewed_input"] = paging.prerequisites(
                self.plan["id"], self.store.root.parent, Path("/proc/sys/kernel/random/boot_id").read_text().strip())
        def admission_timeout(signum, frame):
            raise TimeoutError("Admission deadline")
        previous = signal.signal(signal.SIGALRM, admission_timeout)
        signal.alarm(90)
        try:
            options = {"expected_kv": self.plan["profile"][0]} if self.plan.get("campaign") else {}
            self.inventory = inventory.inventory(wake_gpu=True, **options)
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
        if self.plan["id"] == expansion.ID:
            expansion.check_service(self.inventory)
        elif self.plan["id"] in (windows.ID, matched.ID, *cold_cases.COMPARISONS) or self.plan.get("campaign"):
            windows.check_service(self.inventory)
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
        cooling_checks = iter(policy.ADMISSION_CHECKS)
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
            issues = self.evaluate(obs)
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
                temperatures = policy.temperatures(obs["host"]).values()
                decision = policy.cooling_decision(cooling_at, temperatures, admission=True)
                if decision == "stop":
                    raise RuntimeError("Cooling gate failed")
                cooling_at = None if decision == "continue" else next(cooling_checks)
            quiet_seconds = self.last_sample - quiet_since if quiet_since is not None else -1
            if cooling_at is None and len(self.baseline_samples) >= 3 and quiet_seconds >= baseline_seconds:
                break

        if self.plan["id"] in cold_cases.MEASURED_SERIES and paging.display_outputs() != self.plan["enabled_outputs"]:
            raise RuntimeError("Display routing changed during idle admission")

    def start(self, parts):
        import inspect
        def fingerprint(s):
            return hashlib.sha256(s.encode()).hexdigest()
        prompt_hash = fingerprint(first.PROMPT)
        scorer = inspect.getsource(first.answer_passes)
        if self.plan["id"] in cold_cases.MEASURED_SERIES:
            prompt_hash = fingerprint(json.dumps(self.plan["cases"], sort_keys=True))
            scorer += inspect.getsource(occupancy.input_verified)
            if self.plan["id"] == matched.ID:
                scorer += inspect.getsource(matched.controlled) + inspect.getsource(matched.parse_journal)
            elif self.plan["id"] in cold_cases.COMPARISONS:
                scorer = cold_cases.COMPARISONS[self.plan["id"]].scorer_source()
        self.store.start(dict(ollama_cgroup=getattr(self,"initial_cgroup",None), plan=self.plan, inventory=self.inventory, baseline=self.base, admission_samples=self.baseline_samples,
                              boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                              prompt_sha256=prompt_hash, scorer_sha256=fingerprint(scorer)))
        print(f"Started {self.store.path}", flush=True)

    def execute(self, part):
        try:
            self.sample_file = (self.store.path/"samples.jsonl").open("x")
            self.progress = Progress(self.plan, len(self.prior_cases))
            if not self.plan.get("cases"):
                self.progress.announce(0, part)
            if part in paging.IDLE_PARTS:
                start = self.last_sample
                while self.last_sample - start < self.plan["control_seconds"]:
                    obs = self.snapshot(self.deadline - 10)
                    issues = self.evaluate(obs)
                    if issues or not guard.recovered(obs,self.base):
                        raise RuntimeError("Idle control resource or occupancy change")
                self.result = {"idle_seconds": self.last_sample-start}
                return
            if part in COLD_SERIES:
                cold_cases.execute(self)
            elif part == reuse.ID:
                self.execute_reuse()
            else:
                self.result = self.chat(self.plan["request"])
        except BaseException as e:
            self.paging_at_stop = getattr(self, "paging_at_stop", getattr(self, "paging_delta", None))
            self.error = type(e).__name__ + ": " + str(e)
            raise

    def execute_reuse(self):
        for index, case in enumerate(self.plan["cases"]):
            if index:
                self.cool_between_cases(resident=True)
            label = case["label"]
            self.progress.announce(index, label)
            record = {"label": label, "hardware": False, "answer": None}
            try:
                response = self.chat(case["request"], label=label, expected=case["expected_visible"],
                                     warm=index > 0)
                record.update(response)
                record["hardware"] = bool(response["normal_stop"] and self.resident_worker)
                if not record["hardware"]:
                    raise RuntimeError("Missing normal stop or observed resident: " + label)
                if not record["answer"]:
                    raise RuntimeError("Incorrect or incomplete answer: " + label)
            except BaseException as exc:
                record["error"] = type(exc).__name__ + ": " + str(exc)
                raise
            finally:
                self.case_results.append(record)
                self.store.write(f"{label}_result", record)

    def track_resident(self, obs, *, releasing=False):
        """Only cold loading and natural expiry may have empty observations."""
        if obs["resident"]:
            if self.expired:
                raise RuntimeError("Residency returned during release")
            if self.resident_worker is None:
                self.resident_worker = obs.get("worker_identity")
            reuse.require_resident(obs, self.resident_worker)
            self.loaded = True
        elif self.resident_worker is not None:
            self.expired = True
            if not releasing:
                raise RuntimeError("Resident worker lost or changed during comparison")
            if obs["worker_count"] and obs.get("worker_identity") != self.resident_worker:
                raise RuntimeError("Worker changed during release")

    def stop_request(self):
        self.stop_child(self.worker)
        self.worker = self.peer = None
        if self.channel is not None:
            self.channel.close()
            self.channel = None

    def call_seconds(self):
        return (self.active_case or {}).get("chat_seconds", self.plan["chat_seconds"])

    def chat(self, body, *, label=None, expected="12", warm=False):
        long_call = body["keep_alive"] == "3m"
        release = self.plan["long_release_seconds" if long_call else "release_seconds"]
        end = min(self.deadline - release - 5, time.monotonic() + self.call_seconds())
        if time.monotonic() >= end:
            raise TimeoutError("Insufficient queue time for dispatch and recovery")
        try:
            return self.monitored_request(body, label, expected, warm, end)
        finally:
            self.stop_request()

    def monitored_request(self, body, label, expected, warm, end):
        self.channel, child = self.ctx.Pipe()
        worker_args = (child, os.getpid(), body)
        if label:
            worker_args += (expected,)
        if self.plan["id"] in cold_cases.MEASURED_SERIES:
            worker_args += (self.plan["max_evaluated_input"],)
        worker_options = {"socket_timeout": self.call_seconds()}
        if self.plan.get("campaign")=="O" and body.get("truncate") is True:
            worker_options["history_probe"] = True
        self.worker = self.ctx.Process(target=request, args=worker_args, kwargs=worker_options)
        self.worker.start()
        child.close()
        if not self.channel.poll(min(2, max(0, end - time.monotonic()))):
            raise TimeoutError("Request worker startup")
        kind, port = self.channel.recv()
        if kind != "port":
            raise RuntimeError("Missing owned connection identity")
        self.peer = f"127.0.0.1:{port}"
        obs = self.snapshot(end)
        issues = self.evaluate(obs)
        if warm:
            reuse.require_resident(obs, self.resident_worker)
        if issues or (not warm and not guard.recovered(obs, self.base)):
            raise RuntimeError("Idle baseline changed before dispatch")
        if (self.case_results or self.cooling is not None) and max(policy.temperatures(obs["host"]).values()) >= 66:
            if self.cooling is None:
                raise RuntimeError("Temperature rebounded before dispatch")
            # The child has only bound a local port. Keep it waiting for "start"
            # while the original cooling schedule advances to another safe tick.
            self.active_case["rebound_monotonic"] = self.last_sample
            next(self.cooling)
            if warm:
                reuse.require_resident(self.latest, self.resident_worker)
            if paging.display_outputs() != self.plan["enabled_outputs"]:
                raise RuntimeError("Display changed during pre-dispatch cooling")
            if time.monotonic() >= end:
                raise TimeoutError("Dispatch deadline during cooling")
        self.cooling = None
        dispatch = {"max_requests": 1, "monotonic": time.monotonic()}
        if self.plan["id"] in cold_cases.MEASURED_SERIES:
            dispatch.update(label=label, prompt_sha256=self.active_case["prompt_sha256"],
                            repeat_of=self.active_case["repeat_of"], requested_context=self.expected_context)
        if self.plan["id"] in (matched.ID, *cold_cases.COMPARISONS) or self.plan.get("campaign"):
            self.active_case["dispatch_monotonic"] = dispatch["monotonic"]
        self.store.write(f"{label}_dispatch" if label else "dispatch", dispatch)
        if time.monotonic() >= end:
            raise TimeoutError("Dispatch deadline")
        if not self.monitor.is_alive() or time.monotonic() - self.last_sample >= 4:
            raise RuntimeError("Watchdog unavailable before dispatch")
        if self.cancel_check:
            self.cancel_check()
        if body["keep_alive"] == "3m":
            self.long_expiry = True
        self.dispatched = True
        self.channel.send("start")
        while True:
            obs = self.snapshot(end)
            self.evaluate(obs, self.peer)
            if label:
                self.track_resident(obs)
            self.observe_load(obs)
            if self.cancel_check:
                self.cancel_check()
            if self.channel.poll():
                kind, result = self.channel.recv()
                if time.monotonic() >= end:
                    raise TimeoutError("Request deadline")
                if kind == "error":
                    raise RuntimeError(result)
                if kind != "result":
                    raise RuntimeError("Unexpected worker response")
                # Until a terminal response, the shorter expiry may never have taken effect.
                if body["keep_alive"] == "5s":
                    self.long_expiry = False
                # Remember the terminal sample even if the device cools during release.
                self.finish_temperature = max(policy.temperatures(obs["host"]).values())
                return result
            elif not self.worker.is_alive():
                raise RuntimeError("Request worker exited")

    def cool_between_cases(self, *, resident):
        checks = self.cooling_checks(resident)
        self.cooling = checks if self.plan.get("campaign") else None
        next(checks)

    def cooling_checks(self, resident):
        """Yield at safe ticks, retaining the original deadline, hold and warning."""
        started = time.monotonic()
        reserve = self.plan["long_release_seconds" if resident else "release_seconds"] + 5
        hottest = max(self.finish_temperature, *policy.temperatures(self.latest["host"]).values())
        self.finish_temperature = 0
        hold = policy.HOT_HOLD_SECONDS if hottest > policy.HOT_FINISH_C else 0
        if hold:
            print(f"Finished at {hottest:g}°C. Holding {hold}s before cooling checks.", flush=True)
        warned = False
        issues = []
        for seconds in policy.COOLING_CHECKS:
            tick = started + hold + seconds
            while time.monotonic() < tick:
                obs = self.snapshot(self.deadline - reserve, tick=tick)
                if obs is None:
                    break
                issues = self.evaluate(obs)
                if resident:
                    self.track_resident(obs)
                elif issues or not guard.recovered(obs, self.base):
                    raise RuntimeError("Idle recovery lost between cold calls")
            elapsed = hold + seconds
            if self.last_sample > started + hold + 120:
                raise RuntimeError("Inter-test cooling gate deadline exceeded")
            readings = policy.temperatures(self.latest["host"])
            decision = policy.cooling_decision(seconds, readings.values())
            if elapsed > 30 and not warned:
                hot = [f"{name} {value:g}°C" for name, value in readings.items() if value > 65]
                if hot:
                    print(f"\033[38;5;208mCooling {elapsed:.0f}s | {', '.join(hot)}\033[0m", flush=True)
                    warned = True
            if decision == "continue" and not issues:
                yield
                if time.monotonic() >= started + hold + 120:
                    raise RuntimeError("Inter-test cooling gate deadline exceeded")
            if decision == "stop":
                break
        raise RuntimeError(f"Inter-test cooling gate failed after {hold + 120}s: {readings}")

    def observe_load(self, obs):
        if obs["resident"]:
            self.loaded = True
            self.gpu_activity |= obs["host"]["dedicated"]["busy_pct"] > 0

    def cleanup(self):
        if self.case_release is not None:
            return self.case_release
        try:
            return self.verify_release()
        except (RuntimeError, OSError, EOFError, ValueError, KeyError, TypeError, KeyboardInterrupt) as exc:
            self.release_interrupted = isinstance(exc, KeyboardInterrupt)
            self.cleanup_error = type(exc).__name__ + ": " + str(exc)
            return "unverified"

    def verify_release(self):
        self.stop_request()
        # A cold campaign worker can be cancelled before it ever connects.
        # Require stable idle from the watchdog without waiting for a phantom load.
        undispatched = self.plan.get("campaign") and not self.dispatched and not self.loaded
        window = self.plan["long_release_seconds" if self.long_expiry else "release_seconds"]
        end = min(self.deadline, time.monotonic() + window)
        empty_since = None
        pending_exit = False
        while time.monotonic() < end:
            obs = self.snapshot(end)
            issues = self.evaluate(obs)
            if undispatched and (obs["resident"] or obs["worker_count"] or obs["peers"]):
                raise RuntimeError("Unexpected activity after cancelled dispatch")
            if pending_exit and not obs["resident"] and obs["worker_count"]:
                raise RuntimeError("New worker persisted or returned during release")
            # Host memory, /api/ps and process identity are sampled sequentially.
            # Check resource limits above, but only require baseline recovery
            # when actually counting worker-free time below.
            if (self.plan["id"] in cold_cases.MEASURED_SERIES and self.active_case
                    and (self.active_case.get("normal_stop") or
                         ((self.plan["id"] in cold_cases.COMPARISONS or self.plan.get("campaign"))
                          and self.active_case.get("hardware")))
                    and self.resident_worker
                    and not self.expired and not obs["resident"] and obs["worker_count"] == 1
                    and obs.get("worker_identity") and obs["worker_identity"] != self.resident_worker
                    and not obs["peers"] and not issues):
                self.expired = pending_exit = True
                self.active_case["release_worker_transition"] = self.last_sample
                self.active_case["transition_busy_pct"] = obs["host"]["dedicated"]["busy_pct"]
                self.active_case["transition_vram_used_bytes"] = obs["host"]["dedicated"]["used"]
                continue
            if self.plan["id"] in (reuse.ID, *COLD_SERIES):
                self.track_resident(obs, releasing=True)
            else:
                self.observe_load(obs)
            if (not issues and (self.loaded or undispatched or self.plan["id"] in paging.IDLE_PARTS
                               or (self.plan.get("campaign") and self.release_interrupted))
                    and guard.recovered(obs, self.base)):
                if empty_since is None:
                    empty_since = self.last_sample
                elif self.last_sample-empty_since >= 3:
                    return "verified"
            elif empty_since is not None:
                raise RuntimeError("Release did not remain stable")
        raise TimeoutError("Release deadline")

    def finalize(self, status, release):
        self.stop_child(self.monitor)
        summary = dict(status=status, release=release, error=self.error, cleanup_error=self.cleanup_error,
                       observed_backend=None, effective_kv=None, active_projector=None, active_draft=None)
        if self.plan["id"] in COLD_SERIES:
            planned = len(self.plan["cases"])
            if self.plan["id"] == expansion.ID:
                self.result = expansion.summary(self.case_results, self.million_gate)
                planned = self.result["planned"]
            complete = len(self.case_results) == planned
            hardware = complete and all(c["hardware"] for c in self.case_results)
            answer = complete and all(c["answer"] for c in self.case_results)
            if self.plan["id"] in cold_cases.MEASURED_SERIES:
                if self.plan["id"] == matched.ID:
                    self.result = matched.summary(self.prior_cases + self.case_results, self.plan["efforts"])
                    summary["comparison_verified"] = complete and all(c["comparison_verified"] for c in self.case_results)
                elif self.plan["id"] == expansion.ID:
                    summary["comparison_verified"] = complete and self.result["verified"] == planned
                elif self.plan["id"] in cold_cases.COMPARISONS:
                    self.result = cold_cases.COMPARISONS[self.plan["id"]].summary(self.case_results)
                    summary["comparison_verified"] = complete and self.result["verified"] == self.plan["max_requests"]
                elif self.plan["id"] == windows.ID:
                    self.result = windows.summary(self.case_results)
                else:
                    combined = self.prior_cases + self.case_results
                    self.result = occupancy.summary(combined, len(self.prior_cases) + self.plan["max_requests"])
                    summary["matched_efforts"] = occupancy.comparisons(combined)
                if self.prior_cases:
                    summary.update(resume_from=self.plan["resume_from"], carried_cases=len(self.prior_cases),
                                   attempted_this_run=len(self.case_results),
                                   resumed_at_case=self.plan["cases"][0]["label"])
                summary.update(input_verified=complete and all(c["input_verified"] for c in self.case_results),
                               headroom=complete and all(c["headroom"] for c in self.case_results))
            else:
                passing = [c["requested_context"] for c in self.case_results if c["passed"]]
                self.result = {"answer": answer, "last_passing_context": max(passing, default=None)}
            summary.update(answer=answer, cases=self.case_results)
        elif self.plan["id"] == reuse.ID:
            complete = len(self.case_results) == len(self.plan["cases"])
            hardware = complete and self.gpu_activity and all(c["hardware"] for c in self.case_results)
            answer = complete and all(c["answer"] for c in self.case_results)
            self.result = {"answer": answer, "normal_stop": complete and all(
                c.get("normal_stop", False) for c in self.case_results)}
            budget = "long_release_seconds" if self.long_expiry else "release_seconds"
            summary.update(answer=answer, cases=self.case_results, gpu_activity=self.gpu_activity,
                           release_budget_seconds=self.plan[budget])
        elif self.plan["id"] in paging.IDLE_PARTS:
            hardware = self.result.get("idle_seconds", 0) >= self.plan["control_seconds"] and not self.error
            answer = True  # No answer required for the idle controls.
            summary["answer"] = None
        else:
            hardware = bool(self.result.get("normal_stop") and self.loaded and self.gpu_activity and not self.error)
            answer = self.result.get("answer", False)
        self.passed = hardware and answer and release == "verified" and status == "completed"
        if self.plan["id"] in cold_cases.MEASURED_SERIES:
            self.passed = self.passed and summary["input_verified"] and summary["headroom"]
        if self.plan["id"] in (matched.ID, *cold_cases.COMPARISONS):
            self.passed = self.passed and summary["comparison_verified"]
        summary.update(hardware=hardware, result=self.result, passed=self.passed)
        if self.plan["id"] in PAGING_MONITORED:
            summary["paging_delta_at_stop"] = getattr(self, "paging_at_stop", None)
            summary["paging_delta_at_last_sample"] = getattr(self, "paging_delta", None)
        self.store.write("result", summary)
        if cold_cases.COMPARISONS.get(self.plan["id"]) in cold_cases.GENERATED_PROMPTS:
            module = cold_cases.COMPARISONS[self.plan["id"]]
            print(module.report(self.plan, summary, self.store.path), flush=True)
            return
        if self.plan["id"] in cold_cases.COMPARISONS:
            print(programming_report(self.plan, summary, self.store.path), flush=True)
            return
        terminal = summary
        if self.plan["id"] in cold_cases.MEASURED_SERIES:
            terminal = {k: v for k, v in summary.items() if k not in ("cases", "matched_efforts")}
        print(json.dumps(terminal), flush=True)


def run(sleep=False, part=first.ID, *, resume=None):
    if resume is not None and part not in (occupancy.ID, matched.ID):
        raise ValueError("Only occupancy and matched windows support resume")
    s = Supervisor()
    if part == occupancy.ID:
        s.plan = occupancy.plan(sleep, resume)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part in cold_cases.COMPARISONS:
        s.plan = cold_cases.COMPARISONS[part].plan(sleep)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part in (windows.ID, matched.ID):
        s.plan = matched.plan(sleep, resume) if part == matched.ID else windows.plan(sleep)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part == allocation.ID:
        s.plan = allocation.plan(sleep)
        s.store = guard.Evidence(guard.ROOT.parent / part)
    elif part == reuse.ID:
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
