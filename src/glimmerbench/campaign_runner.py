"""One lock, sequential campaigns, immutable attempts and a single terminal countdown."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path
import signal
import socket
import struct
import time

from . import campaign_evidence as evidence, phase08p01_campaigns as plans
from . import phase09p01_engineering as engineering
from . import cold_cases, first_run as live, phase00p02_live_guards as guard
from . import phase00p01_inventory as inventory, queue, progress, policy, desktop


# Reviewed offline against the watchdog and service journal. Case 128 released,
# and 129 stopped before dispatch. Preserve the failed terminal record verbatim.
REVIEWED_A = "3c8480b54db6466a8f0e9ea6402c8586"
REVIEWED_SEAL = "e214d9b076a5a7b5149af0108f72d287a83386c85df5f342f161ff2bcaa28cad"


def resumable(name, data, seal):
    if data["status"] in ("paused", "budget"):
        return data["release"] == "verified" and not data["cleanup_error"]
    return (name == "A" and seal == REVIEWED_SEAL and data["status"] == "failed"
            and data["release"] == "unverified" and len(data["verified"]) == 128
            and data["error"] == "RuntimeError: Temperature rebounded before dispatch"
            and data["cleanup_error"] == "TimeoutError: Deadline reached while sampling")


def remaining_seconds(name, data):
    if data is None:
        return plans.plan(name)["queue_seconds"]
    return 14400 if data["status"] == "budget" else data["deadline_seconds"] - data["elapsed"]


def read(path):
    return json.loads(path.read_text())


def score(name,case,row):
    if name in engineering.IDS:
        return evidence.engineering_score(case,row)
    if name in plans.WORK:
        return evidence.work_score(case,row)
    return plans.session_quality(case,row) if name=="E" else plans.quality(case,row)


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


def admission_verified(start,plan):
    """Replay the live idle search if the initial inventory saw GPU activity."""
    inventory = start["inventory"]
    if inventory["blockers"] == []:
        return True
    if inventory["blockers"] != [desktop.GPU_IDLE_ISSUE]:
        return False
    busy = inventory["host"]["dedicated"]["busy_pct"]
    if (not desktop.finite(busy) or not 0 < busy <= 100
            or desktop.concerns(inventory["host"]) != inventory["blockers"]):
        return False
    samples = start["admission_samples"]
    base = start["baseline"]
    window,required = plan["idle_window_search_seconds"],plan["quiet_baseline_seconds"]
    if (not 0 < required <= window or len(samples)<3
            or samples[0]["gpu_busy_pct"]!=base["dedicated"]["busy_pct"]
            or samples[0]["available_ram"]!=base["memory_bytes"]["MemAvailable"]):
        return False
    previous = quiet_since = None
    for sample in samples:
        stamp,busy,ram = sample["monotonic"],sample["gpu_busy_pct"],sample["available_ram"]
        if (not desktop.finite(stamp) or not desktop.finite(busy) or not 0 <= busy <= 100
                or (previous is not None and not 0 < stamp-previous < 4)
                or sample["swap_pages"]!=base["swap_pages"]
                or not desktop.finite(ram) or ram<=6*desktop.GIB
                or ram<base["memory_bytes"]["MemAvailable"]-desktop.GIB):
            return False
        if busy:
            quiet_since = None
        elif quiet_since is None:
            quiet_since = stamp
        previous = stamp
    return (quiet_since is not None and previous-quiet_since >= required
            and previous-samples[0]["monotonic"] < window)


def history(name):
    """Only contiguous, clean and independently reproducible rows can be carried."""
    root = guard.ROOT.parent/plans.IDS[name]
    rows = []
    attempts = sorted((read(p/"start.json")["ordinal"],p) for p in root.glob("*"))
    parent = None
    data = None
    elapsed = 0
    plan = plans.plan(name)
    deadline = plan["queue_seconds"]
    contract = evidence.contract(name)
    for index,(ordinal,path) in enumerate(attempts):
        start = read(path/"start.json")
        data = read(path/"result.json")
        seal = digest(path)
        if read(path/"seal.json")!=seal or start["deadline_seconds"]!=deadline:
            raise ValueError(f"Changed evidence or campaign budget at {path}")
        if ((seal == REVIEWED_SEAL and path.name != REVIEWED_A)
                or (seal == plans.SEAL_D and path.name != plans.REVIEWED_D)):
            raise ValueError("Reviewed campaign attempt moved")
        if (ordinal!=index or start["parent"]!=parent or start["contract"]!=contract
                or start["name"]!=name or start["carried"]!=len(rows)
                or not admission_verified(start,plan) or start["elapsed"]!=elapsed):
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
                    or row["prompt_sha256"]!=plans.fingerprint(plans.render_messages(case,rows))
                    or row["quality"]!=score(name,case,row) or row["answer"]!=(row["quality"]["outcome"]=="pass")
                    or any(row[k]!=v for k,v in response.items())
                    or data["hashes"][label]!=plans.fingerprint(row)):
                raise ValueError(f"Inconsistent campaign evidence at {label}")
            evidence.verify_row(name,case,row,rows)
            rows.append(row)
        if (not desktop.finite(data["elapsed"]) or data["elapsed"]<elapsed
                or data["deadline_seconds"]!=deadline or data["groups"]!=evidence.summarize(name,rows)
                or data["status"] not in ("completed","paused","failed","budget")
                or (data["status"]=="completed" and (data["release"]!="verified"
                    or data["error"] or len(rows)!=len(plans.cases_for(name,rows))))
                or (index+1<len(attempts) and not resumable(name,data,seal))):
            raise ValueError(f"Unverified campaign outcome in {path}")
        elapsed = data["elapsed"]
        if data["status"]=="budget":
            deadline = elapsed+14400
        parent = seal
    return rows,data,parent,len(attempts)


def validate_selection(names,temporary=False):
    if len(set(names))!=len(names) or not names:
        raise ValueError("Select each campaign once")
    if any(n in engineering.IDS for n in names):
        if list(names)!=[n for n in engineering.IDS if n in names]:
            raise ValueError("Use I or select engineering parts alone in I4A I4B I8A I8B order")
        if any(n in engineering.REFERENCES for n in names)!=temporary:
            raise ValueError("Use --temporary-profiles exactly when selecting Q8 engineering parts")
        return
    if any(n in plans.REPEATS for n in names):
        if not temporary or any(n not in plans.REPEATS for n in names):
            raise ValueError("Select G8 and/or H8 with --temporary-profiles in a separate queue")
        return
    if any(n in plans.WORK for n in names):
        if temporary or any(n not in plans.WORK for n in names):
            raise ValueError("G and H use the restored q4_0 service without temporary profiles")
        return
    if "D128" in names:
        if len(names)!=1:
            raise ValueError("Run D128 separately after reviewing the D memory stop")
        return
    if temporary:
        if any(n not in plans.SERVICE_STUDY for n in names) or "".join(names) not in "BCD":
            raise ValueError("Temporary profiles require consecutive campaigns in B C D order")
    elif len({plans.PROFILES[n] for n in names})!=1:
        raise ValueError("Different service profiles require --temporary-profiles and the separate helper")
    if "A" in names and names[0]!="A":
        raise ValueError("A must precede its follow-ups")


def engineering_control(name):
    control = engineering.REFERENCES[name]
    rows,data,_,_ = history(control)
    if not data or data["status"]!="completed":
        raise RuntimeError(f"Complete {control} before {name}")
    return rows


def check_engineering(pending):
    for original,expected in engineering.SEALS.items():
        rows,data,seal,_ = history(original)
        if not data or data["status"]!="completed" or seal!=expected:
            raise RuntimeError(f"Restore the reviewed {original} results before campaign I")
        reference = check_parent(original)
        for ref,row in zip(reference,rows,strict=True):
            evidence.match_reference(ref,row)
    for name in pending:
        if name in engineering.REFERENCES and engineering.REFERENCES[name] not in pending:
            engineering_control(name)


def check_parent(name):
    parent = plans.PARENT[name]
    if not parent:
        return
    rows,data,seal,_ = history(parent)
    if not data or data["status"]!="completed":
        raise RuntimeError(f"Complete and review {parent} before {name}")
    if name in plans.REPEATS:
        if seal!=plans.REFERENCE_SEALS[parent]:
            raise RuntimeError(f"Restore the reviewed {parent} evidence before {name}")
        check_parent(parent)
        return rows
    if name in plans.WORK:
        _,stop,signature,attempts = history("D128")
        if (seal!=plans.SEAL_E or attempts!=1 or signature!=plans.SEAL_D128
                or not stop or stop["status"]!="failed" or stop["release"]!="unverified"):
            raise RuntimeError("Restore the reviewed E and D128 evidence before G or H")
        check_parent("D128")
        check_parent("E")
    if parent=="A" and seal!=plans.SEAL_A:
        raise RuntimeError(f"Restore the reviewed campaign A chain ending at {plans.COMPLETED_A}")
    if name=="B":
        confirmation,terminal,signature,_ = history("F")
        if not terminal or terminal["status"]!="completed" or signature!=plans.SEAL_F:
            raise RuntimeError(f"Restore the reviewed F evidence {plans.COMPLETED_F}")
        return [r for r in rows if r["case"]["group"]=="primary"] + confirmation
    if name=="C":
        # Conservative extra space for widening both full and local KV buffers.
        required = policy.ADVANCE_FREE_VRAM_BYTES + desktop.GIB
        if min(r["min_free_vram_bytes"] for r in rows)<=required:
            raise RuntimeError("Insufficient measured q8 headroom for f16")
    if name=="D128":
        # This is a new configuration. Never turn the failed D into a resumable run.
        _,stop,signature,attempts = history("D")
        if (seal!=plans.SEAL_C or attempts!=1 or signature!=plans.SEAL_D
                or not stop or stop["status"]!="failed" or stop["release"]!="unverified"
                or stop["verified"] or stop["error"]!="RuntimeError: Critical memory limit"):
            raise RuntimeError(f"D128 requires the reviewed C result and original D stop {plans.REVIEWED_D}")
    if name in ("C","D","D128"):
        evidence.profile_pairs(check_parent(parent),rows)
    return rows


def check_parents(names):
    # Validate every distinct prerequisite before any part starts.
    checked = set()
    for name in names:
        if plans.PARENT[name] not in checked:
            check_parent(name)
            checked.add(plans.PARENT[name])


class Attempt(guard.Evidence):
    def __init__(self,name,carry):
        super().__init__(guard.ROOT.parent/plans.IDS[name])
        self.carry = carry

    def admit(self):
        if not self.carry:
            super().admit()


def check_running_cache(expected="q4_0"):
    """A removed drop-in can leave an older process running a different cache."""
    args = ("systemctl","show","ollama.service","-p","MainPID","--value")
    pid = desktop.command(*args)
    if not pid or not pid.isdecimal() or int(pid)<=1:
        raise RuntimeError("Cannot identify the running Ollama process")
    line = desktop.command("journalctl","-b","-u","ollama.service","_PID="+pid,
                           "-g","server config","-n","1","-o","cat","--no-pager")
    if not line or f"OLLAMA_KV_CACHE_TYPE:{expected}" not in line.split() or desktop.command(*args)!=pid:
        raise RuntimeError(f"Running Ollama {expected} startup profile unverified. Review the active service.")


def baseline():
    report = inventory.inventory(wake_gpu=True,expected_kv="q4_0")
    evidence.service(report,"A")
    if report["blockers"]:
        raise RuntimeError(", ".join(report["blockers"]))
    workers,foreign = guard.ollama_workers()
    if workers or foreign:
        raise RuntimeError("Competing worker before profile switch")
    return report


class ProfileClient:
    """Unprivileged end of one owner-started, single-use local connection."""
    def __init__(self):
        baseline()
        self.conn = socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        try:
            self.conn.settimeout(120)
            try:
                self.conn.connect(f"/run/glimmerbench-{os.getuid()}.sock")
            except (FileNotFoundError,ConnectionRefusedError) as exc:
                raise RuntimeError("Start the one-use administrator helper in another terminal first") from exc
            _,uid,_ = struct.unpack("3i",self.conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid!=0:
                raise RuntimeError("Profile helper is not administrator-owned")
        except BaseException:
            self.conn.close()
            raise

    def engineering_session(self):
        self.conn.sendall(b"I")
        if self.conn.recv(32)!=b"ready":
            raise RuntimeError("The helper did not confirm the bounded engineering session")

    def switch(self,name):
        self.conn.sendall(name.encode())
        if self.conn.recv(32)!=b"ok":
            raise RuntimeError(f"Profile switch to {name} failed. Check the helper terminal.")

    def restore(self):
        try:
            self.conn.sendall(b"restore")
            if self.conn.recv(32)!=b"restored":
                raise RuntimeError("Missing profile restoration confirmation")
        finally:
            self.conn.close()
        service,issues = desktop.service(expected_kv="q4_0")
        if issues or service["unit_settings"]["FLASH_ATTENTION"] not in (None,"auto","1","true"):
            raise RuntimeError("Original service profile could not be verified")
        check_running_cache()
        print("Verified restoration of the original Ollama profile.",flush=True)


class Batch:
    def __init__(self,names,resume,sleep,temporary=False):
        self.names = names
        self.resume = resume
        self.sleep = sleep
        self.temporary = temporary
        self.profiles = None
        self.restore_error = None
        self.all_correct = True
        self.active = None
        self.started = False
        self.interrupt = False
        self.scale_work = 0
        self.previous_temperature = 0
        self.start_date = datetime.fromtimestamp(time.time()).date()
        self.work_deadline = time.monotonic()+plans.WORK_SECONDS if names[0] in plans.WORK else None
        if names[0] in engineering.IDS:
            self.work_deadline = time.monotonic()+engineering.LIMIT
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
                self.close_session()
                if self.restore_error:
                    raise RuntimeError(self.restore_error)

    def close_session(self):
        try:
            self.close()
        finally:
            if self.profiles is not None:
                client,self.profiles = self.profiles,None
                try:
                    client.restore()
                except (OSError,ValueError,RuntimeError,KeyboardInterrupt) as exc:
                    self.restore_error = f"Profile restoration unverified. Check the helper terminal. {exc}"
                    print(self.restore_error,flush=True)
            self.restore()

    def restore(self):
        if hasattr(self,"handler"):
            signal.signal(signal.SIGINT,self.handler)
            del self.handler

    def admit(self,names):
        plans.prerequisite(guard.ROOT.parent)
        pending = []
        self.estimates = {}
        self.engineering_rows = {}
        for name in names:
            rows,data,parent,ordinal = history(name)
            if data:
                if not self.resume:
                    raise RuntimeError(f"{name} already started. Review it before explicit --resume.")
                if data["status"]=="completed":
                    if name in engineering.IDS:
                        self.engineering_rows[name] = rows
                    print(f"{name} already completed, skipping.")
                    self.all_correct &= all(r["answer"] for r in rows)
                    continue
                if not resumable(name,data,parent):
                    raise RuntimeError(f"Review {name} stop and recovery. Automatic hardware retries are disabled.")
            pending.append(name)
            self.estimates[name] = (remaining_seconds(name,data),plans.estimate(name,rows))
        if not pending or (self.resume and not any(any((guard.ROOT.parent/plans.IDS[n]).glob("*")) for n in names)):
            raise ValueError("No matching campaign to resume")
        self.references = {}
        if pending[0] in engineering.IDS:
            check_engineering(pending)
            check_running_cache()
        if self.temporary:
            if pending[0] in engineering.IDS:
                self.first_q8 = next((n for n in pending if n in engineering.REFERENCES),None)
                if self.first_q8 is None:
                    raise RuntimeError("Only Q4 parts remain. Select those parts without the profile helper.")
            elif pending[0] in plans.REPEATS:
                self.references = {n:check_parent(n) for n in pending}
                check_running_cache()
            else:
                check_parent(pending[0])
            self.profiles = ProfileClient()
            # Defer SIGINT while a switch is in flight so its acknowledgement
            # cannot be mistaken for the subsequent restoration response.
            self.handler = signal.signal(signal.SIGINT,self.cancel)
            if pending[0] in engineering.IDS:
                self.profiles.engineering_session()
        elif pending[0] not in engineering.IDS:
            check_parents(pending)
        self.pending = pending
        self.prepare(pending[0])

    def switch_profile(self,name):
        if name!=self.pending[0]:
            # Validate the completed predecessor before changing service settings.
            check_parent(name)
        self.check()
        self.profiles.switch("D" if name=="D128" else name)

    def prepare(self,name):
        self.name = name
        self.started = False
        self.control = engineering_control(name) if name in engineering.REFERENCES else None
        if self.temporary:
            if name in engineering.IDS:
                self.check()
                if name==self.first_q8:
                    self.profiles.switch("B")
            elif name in plans.REPEATS:
                # Both repeats share the same Q8 profile throughout this invocation.
                self.check()
                if name==self.pending[0]:
                    self.profiles.switch("B")
            else:
                self.switch_profile(name)
            self.check()
        self.rows,self.last,self.parent,self.ordinal = history(name)
        if name in self.references:
            for ref,row in zip(self.references[name][:len(self.rows)],self.rows,strict=True):
                evidence.match_reference(ref,row)
        if self.control is not None:
            for row in self.rows:
                engineering.verify_pair(row,self.control)
        self.carried = len(self.rows)
        self.elapsed = self.last["elapsed"] if self.last else 0
        self.verified = []
        self.failure = None
        self.s = self.active = live.Supervisor()
        self.s.finish_temperature = self.previous_temperature
        s = self.s
        s.plan = plans.plan(name,self.sleep)
        s.plan.update(live_enabled=True,mode="live")
        if self.temporary:
            s.plan["temporary_profiles"] = list(self.pending)
        # A manual pause retains the original clock. A clean time stop may start
        # a separately invoked four-hour continuation, never an automatic retry.
        if self.last and (not self.resume or not resumable(name,self.last,self.parent)):
            raise RuntimeError(f"Campaign {name} has no reviewed continuation")
        if self.parent == REVIEWED_SEAL:
            s.plan["reviewed_stop"] = REVIEWED_A
        s.plan["queue_seconds"] = remaining_seconds(name,self.last)
        self.limit = self.elapsed + s.plan["queue_seconds"]
        if self.work_deadline is not None:
            check_running_cache(plans.PROFILES[name][0])
            s.plan["queue_seconds"] = min(s.plan["queue_seconds"],self.work_deadline-time.monotonic())
        if s.plan["queue_seconds"]<=0:
            raise TimeoutError("Campaign budget exhausted")
        s.store = Attempt(name,self.ordinal)
        self.contract = evidence.contract(name)
        self.origin = time.monotonic()
        s.cancel_check = self.check
        s.admit((s.plan["id"],))
        evidence.service(s.inventory,name)
        if self.work_deadline is not None:
            s.deadline = min(s.deadline,self.work_deadline)
            check_running_cache(plans.PROFILES[name][0])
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
        if self.name==self.pending[0]:
            self.start_time = time.monotonic()
        if not hasattr(self,"handler"):
            self.handler = signal.signal(signal.SIGINT,self.cancel)
        print(f"Started {s.store.path} | {self.carried} previous measurements",flush=True)

    def announce(self,case):
        i = len(self.rows)
        now = time.monotonic()
        scale = (now-self.start_time+120)/(self.scale_work+120)
        remaining = min(self.s.deadline-now,plans.estimate(self.name,self.rows)*scale)
        for name in self.pending[self.pending.index(self.name)+1:]:
            budget,estimate = self.estimates[name]
            remaining += min(budget,estimate*scale)
        if self.work_deadline is not None:
            remaining = min(remaining,self.work_deadline-now)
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
                self.scale_work += plans.case_seconds(name,len(self.rows)-1,case)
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
            record["quality"] = score(self.name,c,record)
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
            evidence.verify_row(self.name,c,record,self.rows)
            if self.control is not None:
                engineering.verify_pair(record,self.control)
            if self.name in self.references:
                evidence.match_reference(self.references[self.name][len(self.rows)],record)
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
        if self.name in engineering.IDS:
            self.engineering_rows[self.name] = self.rows
        if self.control is not None:
            evidence.compare_engineering(self.name,self.control,self.rows)
        if self.name in self.references:
            evidence.compare_repeat(self.name,self.references[self.name],self.rows)
        if self.engineering_rows and (status!="completed" or self.name==self.pending[-1]):
            evidence.engineering_summary(self.engineering_rows)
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
            self.close_session()


class BudgetStop(TimeoutError):
    pass


def run(names,sleep=False,resume=False,temporary=False):
    validate_selection(names,temporary)
    batch = Batch(names,resume,sleep,temporary)
    queue.run_queue(names,lock=batch.locked(),admit=batch.admit,start=batch.start,execute=batch.execute,
                    cleanup=batch.cleanup,finalize=batch.finalize,sleep=sleep)
    return 0 if batch.all_correct else 2


def resume_preview(names, sleep):
    pending = []
    started = False
    for name in names:
        rows,data,parent,_ = history(name)
        if data:
            started = True
            if data["status"] == "completed":
                continue
            if not resumable(name,data,parent):
                raise RuntimeError(f"Review {name} stop and recovery before resuming")
        plan = plans.plan(name,sleep)
        cases = plans.cases_for(name,rows)
        count = len(rows)
        seconds = remaining_seconds(name,data)
        if seconds <= 0:
            raise TimeoutError("Campaign budget exhausted")
        estimate = plans.estimate(name,rows)
        plan.update(carried=count, correct=sum(r["answer"] for r in rows),
                    next_case=cases[count].label(count) if count<len(cases) else None,
                    previous_status=data["status"] if data else None,
                    reviewed_stop=REVIEWED_A if parent == REVIEWED_SEAL else plan.get("reviewed_stop"),
                    queue_seconds=seconds, max_requests=plan["max_requests"]-count,
                    estimated_seconds=estimate, estimated_minutes=[round(estimate/60),int(seconds//60)],
                    cases=[dict(**asdict(c),chat_seconds=c.seconds,estimated_seconds=plans.case_seconds(name,i,c),
                                label=c.label(i)) for i,c in enumerate(cases) if i>=count])
        pending.append(plan)
    if not started or not pending:
        raise ValueError("No matching campaign to resume")
    return pending


def command(args):
    names = args.names
    if "I" in names:
        if names!=["I"]:
            raise ValueError("I already includes all engineering parts")
        names = list(engineering.IDS)
    if args.operation=="review":
        complete = True
        engineering_rows = {}
        for name in names:
            rows,data,_,_ = history(name)
            if not data:
                print(f"{name} | Not started")
                complete = False
                continue
            evidence.report(name,rows,data,verbose=not args.brief)
            if name in engineering.IDS:
                engineering_rows[name] = rows
            if name in engineering.REFERENCES:
                evidence.compare_engineering(name,engineering_control(name),rows)
            if name in plans.REPEATS:
                evidence.compare_repeat(name,check_parent(name),rows)
            if name in plans.SERVICE_STUDY:
                evidence.compare_profile(check_parent(name),rows,reduced_batch=name=="D128")
            complete &= data["status"]=="completed"
        if engineering_rows:
            evidence.engineering_summary(engineering_rows)
        return 0 if complete else 2
    validate_selection(names,args.temporary_profiles)
    if args.operation=="preview":
        preview = resume_preview(names,args.sleep) if args.resume else [plans.plan(n,args.sleep) for n in names]
        if args.temporary_profiles:
            for plan in preview:
                plan["temporary_profiles"] = [p["campaign"] for p in preview]
                plan["restore"] = "One administrator helper. Restore original q4_0 after the queue."
        if args.brief:
            for plan in preview:
                cases = plan["cases"]
                kv,flash = plan["profile"]
                if plan["campaign"]=="D128":
                    print(plan["comparison"])
                print(f'{plan["campaign"]} | {kv} flash {"on" if flash else "off"} | '
                      f'{plan.get("carried",0)} carried | {len(cases)} scheduled | '
                      f'next {cases[0]["label"] if cases else "none"} | '
                      f'~{plan["estimated_minutes"][0]} min | budget {plan["queue_seconds"]/60:.1f} min')
            if args.temporary_profiles:
                print(preview[0]["restore"])
            if names[0] in engineering.IDS:
                print("Engineering | 4 h per part | 16 h combined | Q4 controls before Q8")
            if names[0] in plans.WORK:
                mode = "One Q8 switch for the queue." if args.temporary_profiles else "No profile switches."
                print(f"Whole invocation limited to {plans.WORK_SECONDS//60} min. {mode}")
            print(f'Queue estimate {round(sum(p["estimated_seconds"] for p in preview)/60)} min. '
                  f'{preview[-1]["shutdown"]}')
            return 0
        print(json.dumps(preview,indent=2))
        return 0
    if args.operation=="preflight":
        selected = resume_preview(names,False) if args.resume else [plans.plan(n) for n in names]
        pending = [p["campaign"] for p in selected]
        target = "A" if args.temporary_profiles else pending[0]
        report = inventory.inventory(wake_gpu=True,expected_kv=plans.PROFILES[target][0])
        try:
            evidence.service(report,target)
            if pending[0] in (*plans.WORK,*engineering.IDS):
                check_running_cache()
            plans.prerequisite(guard.ROOT.parent)
            if pending[0] in engineering.IDS:
                check_engineering(pending)
            if args.temporary_profiles:
                report["deferred_live_checks"] = {n:plans.PROFILES[n] for n in pending}
                report["profile_helper"] = "One separate administrator session required for the live queue"
                if pending[0] in plans.REPEATS:
                    check_parents(pending)
                elif pending[0] not in engineering.IDS:
                    check_parent(pending[0])
            elif pending[0] not in engineering.IDS:
                check_parents(pending)
            if not args.resume and any(history(n)[1] for n in pending):
                raise RuntimeError("Existing evidence found. Review before explicit --resume.")
        except (ValueError,RuntimeError,OSError) as exc:
            report["blockers"].append(str(exc))
        print(inventory.save(report))
        print(json.dumps(report,indent=2))
        return 2 if report["blockers"] else 0
    return run(names,args.sleep,args.resume,args.temporary_profiles)
