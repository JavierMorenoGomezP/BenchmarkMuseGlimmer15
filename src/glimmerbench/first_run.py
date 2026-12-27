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
from .queue import run_queue


def read_answer(response, started):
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
    return dict(answer=first.answer_passes(visible, final, tool_calls=tools),
                normal_stop=final.get("done_reason") == "stop", metrics=metrics, thinking=thinking,
                first_visible_seconds=first_visible, request_seconds=time.monotonic()-started,
                visible_tokens=None, cached_prompt_tokens=final.get("prompt_cached_count"))


def request(pipe, parent, body):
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
            pipe.send(("result", read_answer(response, started)))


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
        def admission_timeout(signum, frame):
            raise TimeoutError("Admission deadline")
        previous = signal.signal(signal.SIGALRM, admission_timeout)
        signal.alarm(90)
        try:
            self.inventory = inventory.inventory(wake_gpu=True)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        if self.inventory["blockers"]:
            raise RuntimeError(", ".join(self.inventory["blockers"]))
        if self.inventory["previous_kernel"] is None:
            raise RuntimeError("Prior kernel journal unavailable for review")
        self.kernel = self.inventory["current_kernel"]
        self.reader, sender = self.ctx.Pipe(duplex=False)
        self.monitor = self.ctx.Process(target=guard.monitor, args=(sender, os.getpid()))
        self.last_sample = time.monotonic()
        self.monitor.start()
        sender.close()
        for index in range(3):
            obs = self.snapshot(self.deadline)
            if index == 0:
                self.base = obs["host"]
            issues = guard.evaluate(obs, self.base, self.kernel, None, self.streaks)
            if issues or not guard.recovered(obs, self.base):
                raise RuntimeError("Admission needs three clean idle samples")

    def start(self, parts):
        import inspect
        def fingerprint(s):
            return hashlib.sha256(s.encode()).hexdigest()
        self.store.start(dict(plan=self.plan, inventory=self.inventory, baseline=self.base,
                              boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                              prompt_sha256=fingerprint(first.PROMPT),
                              scorer_sha256=fingerprint(inspect.getsource(first.answer_passes))))
        print(f"Started {self.store.path}", flush=True)

    def execute(self, part):
        try:
            self.sample_file = (self.store.path/"samples.jsonl").open("x")
            end = min(self.deadline - 50, time.monotonic()+self.plan["chat_seconds"])
            self.channel, child = self.ctx.Pipe()
            self.worker = self.ctx.Process(target=request, args=(child, os.getpid(), self.plan["request"]))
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
            if issues or not guard.recovered(obs, self.base):
                raise RuntimeError("Idle baseline changed before dispatch")
            self.store.write("dispatch", {"max_requests":1, "monotonic":time.monotonic()})
            self.channel.send("start")
            while not self.result:
                obs = self.snapshot(end)
                guard.evaluate(obs,self.base,self.kernel,self.peer,self.streaks)
                self.observe_load(obs)
                if self.channel.poll():
                    kind, self.result = self.channel.recv()
                    if kind != "result":
                        raise RuntimeError("Unexpected worker response")
                elif not self.worker.is_alive():
                    raise RuntimeError("Request worker exited")
        except BaseException as e:
            self.error = type(e).__name__ + ": " + str(e)
            raise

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
            if self.loaded and guard.recovered(obs,self.base):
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
        self.store.write("result", summary)
        print(json.dumps(summary), flush=True)


def run(sleep=False):
    s = Supervisor()
    s.plan = first.plan(sleep)
    s.plan.update(mode="live", live_enabled=True,
                  shutdown="120-second cancellable power-off after cleanup" if sleep else "No power-off requested.")
    run_queue([first.ID], lock=s.locked(), admit=s.admit, start=s.start, execute=s.execute,
              cleanup=s.cleanup, finalize=s.finalize, sleep=sleep)
    return 0 if s.passed else 2
