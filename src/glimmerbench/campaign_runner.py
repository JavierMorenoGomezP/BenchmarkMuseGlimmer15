"""One lock, sequential campaigns, immutable attempts and a single terminal countdown."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path
import signal
import time

from . import campaign_evidence as evidence, phase08p01_campaigns as plans
from . import cold_cases, first_run as live, phase00p02_live_guards as guard
from . import phase00p01_inventory as inventory, queue, progress, policy, desktop


def read(path):
    return json.loads(path.read_text())


def digest(path):
    # Include telemetry in the link without keeping hours of samples in memory.
    import hashlib
    files = {}
    for p in path.iterdir():
        if p.name=="seal.json":
            continue
        with p.open("rb") as f:
            files[p.name] = hashlib.file_digest(f,"sha256").hexdigest()
    return plans.fingerprint(files)


def history(name):
    """Only contiguous, clean and independently reproducible rows can be carried."""
    root = guard.ROOT.parent/plans.IDS[name]
    rows = []
    attempts = sorted((read(p/"start.json")["ordinal"],p) for p in root.glob("*"))
    parent = None
    data = None
    elapsed = 0
    deadline = plans.plan(name)["queue_seconds"]
    contract = evidence.contract(name)
    for index,(ordinal,path) in enumerate(attempts):
        start = read(path/"start.json")
        data = read(path/"result.json")
        seal = digest(path)
        if read(path/"seal.json")!=seal or start["deadline_seconds"]!=deadline:
            raise ValueError(f"Changed evidence or campaign budget at {path}")
        if (ordinal!=index or start["parent"]!=parent or start["contract"]!=contract
                or start["name"]!=name or start["carried"]!=len(rows)
                or start["inventory"]["blockers"] or start["elapsed"]!=elapsed):
            raise ValueError(f"Changed or inconsistent {name} campaign chain at {path}")
        evidence.service(start["inventory"],name)
        if data["verified"] and not (path/"samples.jsonl").stat().st_size:
            raise ValueError("Missing campaign telemetry")
        for label in data["verified"]:
            i = len(rows)
            cases = plans.cases_for(name,rows)
            if i>=len(cases) or cases[i].label(i)!=label:
                raise ValueError("Invalid campaign sequence")
            case = cases[i]
            row = read(path/(label+"_result.json"))
            dispatch = read(path/(label+"_dispatch.json"))
            response = read(path/(label+"_response.json"))
            if (row["case"]!=asdict(case) or row["label"]!=label or row["warm"]!=(case.warm and i>start["carried"])
                    or dispatch["label"]!=label or dispatch["monotonic"]!=row["dispatch_monotonic"]
                    or dispatch["max_requests"]!=1 or dispatch["requested_context"]!=case.ctx
                    or dispatch["prompt_sha256"]!=row["prompt_sha256"]
                    or row["prompt_sha256"]!=plans.fingerprint(plans.messages(case,rows))
                    or row["quality"]!=plans.quality(case,row) or row["answer"]!=(row["quality"]["outcome"]=="pass")
                    or any(row[k]!=v for k,v in response.items())
                    or data["hashes"][label]!=plans.fingerprint(row)):
                raise ValueError(f"Inconsistent campaign evidence at {label}")
            evidence.verify(name,case,row,rows)
            rows.append(row)
        if (not desktop.finite(data["elapsed"]) or data["elapsed"]<elapsed
                or data["deadline_seconds"]!=deadline or data["groups"]!=evidence.summarize(name,rows)
                or data["status"] not in ("completed","paused","failed","budget")
                or (data["status"]=="completed" and (data["release"]!="verified"
                    or data["error"] or len(rows)!=len(plans.cases_for(name,rows))))
                or (index+1<len(attempts) and (data["status"] not in ("paused","budget") or data["release"]!="verified"))):
            raise ValueError(f"Unverified campaign outcome in {path}")
        elapsed = data["elapsed"]
        if data["status"]=="budget":
            deadline = elapsed+14400
        parent = seal
    return rows,data,parent,len(attempts)


def validate_selection(names):
    if len(set(names))!=len(names) or not names:
        raise ValueError("Select each campaign once")
    if len({plans.PROFILES[n] for n in names})!=1:
        raise ValueError("These campaigns require different service profiles. Run separately after service review.")
    if "A" in names and names[0]!="A":
        raise ValueError("A must precede its follow-ups")


def check_parent(name):
    parent = plans.PARENT[name]
    if not parent:
        return
    rows,data,_,_ = history(parent)
    if not data or data["status"]!="completed":
        raise RuntimeError(f"Complete and review {parent} before {name}")
    if name=="C":
        # Conservative extra space for widening both full and local KV buffers.
        required = policy.ADVANCE_FREE_VRAM_BYTES + desktop.GIB
        if min(r["min_free_vram_bytes"] for r in rows)<=required:
            raise RuntimeError("Insufficient measured q8 headroom for f16")


class Attempt(guard.Evidence):
    def __init__(self,name,carry):
        super().__init__(guard.ROOT.parent/plans.IDS[name])
        self.carry = carry

    def admit(self):
        if not self.carry:
            super().admit()


class Batch:
    def __init__(self,names,resume,sleep):
        self.names = names
        self.resume = resume
        self.sleep = sleep
        self.all_correct = True
        self.active = None
        self.started = False
        self.interrupt = False
        self.scale_work = 0
        self.previous_temperature = 0
        self.start_date = datetime.fromtimestamp(time.time()).date()
        self.start_time = time.monotonic()

    def cancel(self,*args):
        self.interrupt = True

    def check(self):
        if self.interrupt:
            raise KeyboardInterrupt

    def close(self):
        if self.active:
            s = self.active
            s.stop_request()
            s.stop_child(s.monitor)
            if s.sample_file:
                s.sample_file.close()
            self.active = None

    @contextmanager
    def locked(self):
        with guard.shared_locks():
            try:
                yield
            finally:
                self.close()
                self.restore()

    def restore(self):
        if hasattr(self,"handler"):
            signal.signal(signal.SIGINT,self.handler)
            del self.handler

    def admit(self,names):
        plans.prerequisite(guard.ROOT.parent)
        pending = []
        for name in names:
            rows,data,parent,ordinal = history(name)
            if data:
                if not self.resume:
                    raise RuntimeError(f"{name} already started. Review it before explicit --resume.")
                if data["status"]=="completed":
                    print(f"{name} already completed, skipping.")
                    self.all_correct &= all(r["answer"] for r in rows)
                    continue
                if data["status"] not in ("paused","budget") or data["release"]!="verified" or data["cleanup_error"]:
                    raise RuntimeError(f"Review {name} stop and recovery. Automatic hardware retries are disabled.")
            if plans.PARENT[name] not in pending:
                check_parent(name)
            pending.append(name)
        if not pending or (self.resume and not any(any((guard.ROOT.parent/plans.IDS[n]).glob("*")) for n in names)):
            raise ValueError("No matching campaign to resume")
        self.pending = pending
        self.prepare(pending[0])

    def prepare(self,name):
        self.name = name
        self.started = False
        self.rows,self.last,self.parent,self.ordinal = history(name)
        self.carried = len(self.rows)
        self.elapsed = self.last["elapsed"] if self.last else 0
        self.verified = []
        self.failure = None
        self.s = self.active = live.Supervisor()
        self.s.finish_temperature = self.previous_temperature
        s = self.s
        s.plan = plans.plan(name,self.sleep)
        s.plan.update(live_enabled=True,mode="live")
        # A manual pause retains the original clock. A clean time stop may start
        # a separately invoked four-hour continuation, never an automatic retry.
        self.limit = s.plan["queue_seconds"]
        if self.last:
            self.limit = self.elapsed+14400 if self.last["status"]=="budget" else self.last["deadline_seconds"]
        s.plan["queue_seconds"] = self.limit-self.elapsed
        if s.plan["queue_seconds"]<=0:
            raise TimeoutError("Campaign budget exhausted")
        s.store = Attempt(name,self.ordinal)
        self.contract = evidence.contract(name)
        self.origin = time.monotonic()
        s.cancel_check = self.check
        s.admit((s.plan["id"],))
        evidence.service(s.inventory,name)
        s.cancel_check = None
        self.check()

    def start(self,parts):
        s = self.s
        s.store.start(dict(name=self.name,contract=self.contract,ordinal=self.ordinal,parent=self.parent,
                           inventory=s.inventory,baseline=s.base,admission_samples=s.baseline_samples,
                           carried=self.carried,elapsed=self.elapsed,deadline_seconds=self.limit,plan=s.plan,
                           boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()))
        self.started = True
        s.case_release = "verified"
        if not hasattr(self,"handler"):
            self.start_time = time.monotonic()
            self.handler = signal.signal(signal.SIGINT,self.cancel)
        print(f"Started {s.store.path} | {self.carried} previous measurements",flush=True)

    def announce(self,case):
        i = len(self.rows)
        now = time.monotonic()
        scale = (now-self.start_time+120)/(self.scale_work+120)
        remaining = min(self.s.deadline-now,plans.estimate(self.name,self.rows)*scale)
        for name in self.pending[self.pending.index(self.name)+1:]:
            remaining += min(14400,plans.estimate(name,[])*scale)
        eta = progress.finish_time(self.start_date,time.time(),max(0,remaining))
        count = len(plans.cases_for(self.name,self.rows))
        print(f"[{i+1}/{count}] {self.name} {case.label(i)} | ETA {eta}",flush=True)

    def execute(self,name):
        if name not in self.pending:
            return
        try:
            self.check()
            if name!=self.name:
                self.prepare(name)
                self.start((name,))
            s = self.s
            s.sample_file = (s.store.path/"samples.jsonl").open("x")
            while True:
                cases = plans.cases_for(name,self.rows)
                if len(self.rows)==len(cases):
                    break
                self.check()
                case = cases[len(self.rows)]
                self.measure(case)
                self.scale_work += case.estimated
            if name!=self.pending[-1]:
                self.finish("completed",self.cleanup())
                self.close()
                self.check()
        except BaseException as exc:
            self.failure = f"{type(exc).__name__}: {exc}"
            raise

    def measure(self,c):
        s = self.s
        label = c.label(len(self.rows))
        warm = c.warm and bool(self.verified)
        release_seconds = s.plan["long_release_seconds"] if warm or c.keep else s.plan["release_seconds"]
        if s.deadline-time.monotonic()<c.seconds+release_seconds+5:
            raise BudgetStop("Insufficient remaining campaign time for another request and verified release")
        if self.verified or self.ordinal or self.name!=self.names[0]:
            s.cancel_check = self.check
            try:
                self.cool(warm,label,c.seconds+release_seconds-45)
            except KeyboardInterrupt:
                if not warm and s.case_release=="unverified":
                    s.case_release = None
                raise
            finally:
                s.cancel_check = None
        if s.deadline-time.monotonic()<c.seconds+release_seconds+5:
            raise BudgetStop("Campaign budget after cooling")
        self.check()
        body = c.request(self.rows)
        if not warm:
            s.loaded = s.expired = False
            s.resident_worker = None
        s.gpu_activity = s.dispatched = False
        s.expected_context = c.ctx
        self.announce(c)
        record = dict(label=label,part=plans.IDS[self.name],case=asdict(c),warm=warm,repeat_of=None,
                      prompt_sha256=plans.fingerprint(body["messages"]),chat_seconds=c.seconds,
                      requested_context=c.ctx,observed_context=None,over_cap_samples=0,
                      hardware=False,answer=False,output_allowance=c.cap)
        s.store.write(label+"_start",record)
        s.active_case = record
        s.case_release = None
        self.dispatch(c,record,body,warm)

    def cool(self,warm,label,seconds):
        s = self.s
        if warm:
            s.cool_between_cases(resident=True)
            if live.paging.display_outputs()!=s.plan["enabled_outputs"]:
                raise RuntimeError("Display changed during conversation")
        else:
            s.cool_between_cases(resident=False)
            cold_cases.check_display(s,label,seconds)

    def dispatch(self,c,record,body,warm):
        s = self.s
        label = record["label"]
        try:
            s.cancel_check = self.check
            try:
                answer = s.chat(body,label=label,expected=None,warm=warm)
            except KeyboardInterrupt:
                s.release_interrupted = True
                raise
            finally:
                s.cancel_check = None
            answer.pop("answer")
            record.update(answer)
            record["hardware"] = bool(s.loaded and s.gpu_activity and record["observed_context"]==c.ctx)
            record["quality"] = plans.quality(c,record)
            record["answer"] = record["quality"]["outcome"]=="pass"
            s.store.write(label+"_response",answer)
            if c.keep:
                live.reuse.require_resident(s.latest,s.resident_worker)
                record["release"] = "resident"
            else:
                s.case_release = s.cleanup()
                record["release"] = s.case_release
                if s.case_release!="verified":
                    raise RuntimeError(f"Unverified release at {label}: {s.cleanup_error}")
            if c.keep:
                # Wait for the terminal journal record while confirming the same worker.
                obs = s.snapshot(s.deadline-225)
                s.evaluate(obs)
                s.track_resident(obs)
                live.reuse.require_resident(obs,s.resident_worker)
            record["paging_delta"] = s.paging_delta
            record["runtime"] = evidence.settings(record["dispatch_monotonic"],s.last_sample,s.deadline,warm)
            evidence.verify(self.name,c,record,self.rows)
            if time.monotonic()>=s.deadline:
                raise TimeoutError("Deadline during verification")
            if c.keep and record["submission"] is None:
                raise RuntimeError("Cannot preserve oversized assistant history")
            s.store.write(label+"_result",record)
            self.rows.append(record)
            self.verified.append(record)
            s.case_results.append(record)
            s.active_case = None
        except BaseException as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            s.store.write(label+"_interrupted",record)
            raise

    def cleanup(self):
        if not self.started:
            return "unverified"
        self.s.cancel_check = None
        return self.s.cleanup()

    def finish(self,status,release):
        if not self.started:
            return
        s = self.s
        if s.sample_file:
            s.sample_file.flush()
            os.fsync(s.sample_file.fileno())
        self.previous_temperature = s.finish_temperature
        self.all_correct &= all(r["answer"] for r in self.rows)
        if release!="verified":
            status = "failed"
        data = dict(status=status,release=release,deadline_seconds=self.limit,elapsed=self.elapsed+time.monotonic()-self.origin,
                    verified=[r["label"] for r in self.verified],
                    hashes={r["label"]:plans.fingerprint(r) for r in self.verified},
                    groups=evidence.summarize(self.name,self.rows),error=self.failure,
                    cleanup_error=s.cleanup_error,carried=self.carried,
                    hardware=status=="completed" and all(r["hardware"] for r in self.rows),
                    answer=status=="completed" and all(r["answer"] for r in self.rows))
        s.store.write("result",data)
        s.store.write("seal",digest(s.store.path))
        self.started = False
        evidence.report(self.name,self.rows,data)
        if status=="budget":
            print("Time stop. Review the saved results. --resume starts a new four-hour continuation.")
        if status=="paused":
            print("Resume with the same campaign selection and --resume after reviewing cleanup.",flush=True)
        if release!="verified":
            print("Recovery needs review.",s.cleanup_error,flush=True)

    def finalize(self,status,release):
        if self.failure and self.failure.startswith("BudgetStop:"):
            status = "budget"
        try:
            self.finish(status,release)
        finally:
            self.close()
            self.restore()


class BudgetStop(TimeoutError):
    pass


def run(names,sleep=False,resume=False):
    validate_selection(names)
    batch = Batch(names,resume,sleep)
    queue.run_queue(names,lock=batch.locked(),admit=batch.admit,start=batch.start,execute=batch.execute,
                    cleanup=batch.cleanup,finalize=batch.finalize,sleep=sleep)
    return 0 if batch.all_correct else 2


def command(args):
    names = args.names
    if args.operation=="review":
        complete = True
        for name in names:
            rows,data,_,_ = history(name)
            if not data:
                raise ValueError(f"No {name} evidence yet")
            evidence.report(name,rows,data,verbose=True)
            if name in ("B","C","D"):
                prior = history(plans.PARENT[name])[0]
                evidence.compare([dict(r,case=dict(r["case"],group="reference")) for r in prior
                                  if r["case"]["group"] in ("primary","profile")]+rows,"reference","profile")
            complete &= data["status"]=="completed"
        return 0 if complete else 2
    validate_selection(names)
    if args.operation=="preview":
        print(json.dumps([plans.plan(n,args.sleep) for n in names],indent=2))
        return 0
    if args.operation=="preflight":
        report = inventory.inventory(wake_gpu=True,expected_kv=plans.PROFILES[names[0]][0])
        try:
            evidence.service(report,names[0])
        except (ValueError,RuntimeError) as exc:
            report["blockers"].append(str(exc))
        print(inventory.save(report))
        print(json.dumps(report,indent=2))
        return 2 if report["blockers"] else 0
    return run(names,args.sleep,args.resume)
