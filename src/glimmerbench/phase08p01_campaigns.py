"""Frozen campaign schedules. A case contains recipes and controls, never an answer."""
from collections import defaultdict
from dataclasses import dataclass, asdict, replace
from statistics import median
import hashlib
import json

from . import campaign_tasks as tasks, phase01p01_first_load as first
from . import phase03p03_windows as windows, phase03p02_occupancy as occupancy
from . import phase04p03_code_windows as previous
from . import phase08p06_projects as projects, phase08p07_revisions as revisions
from . import phase09p01_engineering as engineering

PREVIOUS = "373ed9ef699443449bacf91abecb314b"
DIGEST = "c2157b805e277e3945158356ad23b451ab8e17aa4055e6f049bb9744b70f3378"
COMPLETED_A = "9ae30c62eb4e43adb6c9a4cbd553a544"
SEAL_A = "3b3cf0c6815549a49141725bd229b4886edd6cec75e6a7b5a6cb44571b496134"
COMPLETED_F = "8d9a4963cecf4d4db4d1917cbc3d1e00"
SEAL_F = "f8913f7e005c1f375f364c19514cafa1bcaea4c128ae71c762d13809e5f25ce0"
REVIEWED_D = "768fe3bafcc74cbaad484600541ae65c"
SEAL_D = "47f98e256cd652cd0f7385746f59ff7a2f49e173e3041edcbe930ff1a65b4e48"
SEAL_C = "33092c66b80959a357af6640261b7bfd08044fd8d5bc258ecd3f533213d8e0c0"
SEAL_E = "e9138a51a169dbf667bc3e3ddb887bd33b1830cbfd75571e65238f3af64ecbed"
SEAL_D128 = "390460ce0d457eb684dfea5d7084e9acd560cf6f085a12ecef56c3dad036b854"
REPEATS = {"G8":"G","H8":"H"}
REFERENCE_SEALS = {
    "G":"17c5c3019a86956dd64e44587e0b8d4eab78eaeab80225df0aa70bbd340e5a2a",
    "H":"7a8b173aa826626dea53d6e70923ca7369549706b016dacbfefcacc637ad9463",
}
WORK = ("G","H",*REPEATS)
WORK_SECONDS = 295*60
SERVICE_STUDY = ("B","C","D","D128")
# Rounded request times in schedule order from the 24 A controls and all of F.
# Reserve 16 seconds per cold call for release and cooling in the initial ETA.
PROFILE_SECONDS = (
    29,29,29,33,53,37,15,50,30,16,30,22,102,75,63,45,27,63,36,28,97,36,60,36,
    41,51,45,53,105,76,117,88,65,99,161,99,95,149,108,57,
    195,177,104,109,77,90,136,74,114,103,106,171,71,68,75,61,
)
IDS = dict(A="phase08p01_baseline", F="phase08p01a_confirmation", B="phase08p02_q8", C="phase08p03_f16",
           D="phase08p04_attention", O="phase08p04a_overflow", E="phase08p05_sessions",
           D128="phase08p04b_attention_batch128", G=projects.ID, H=revisions.ID,
           G8="phase08p06a_projects_q8", H8="phase08p07a_revisions_q8")
PARENT = dict(A=None,F="A",B="A",C="B",D="C",O="A",E="A",D128="C",G="E",H="E",**REPEATS)
# All service profiles keep the broad controls and the same challenge stratum.
PROFILES = dict(A=("q4_0",True), B=("q8_0",True), C=("f16",True), D=("f16",False), D128=("f16",False),
                O=("q4_0",True), E=("q4_0",True), F=("q4_0",True), G=("q4_0",True), H=("q4_0",True))
PROFILES.update({name:PROFILES["B"] for name in REPEATS})
IDS.update(engineering.IDS)
for part in engineering.IDS:
    PARENT[part] = engineering.REFERENCES.get(part,"G8 + H8")
    PROFILES[part] = PROFILES["B" if part in engineering.REFERENCES else "A"]
MAX_RESCUES = 36
K = 1024
BASE = 64*K
DEFAULT = 16*K
RESERVE = 512
SIZES = (2, 8, 16, 32, 40, 47)
LONG = 3*60
SESSIONS = 4
TURNS = 6


def prerequisite(root):
    previous.prerequisite(root)
    directory = root / previous.ID
    if not (directory/PREVIOUS).is_dir():
        raise RuntimeError(f"Restore reviewed code-window evidence: {directory/PREVIOUS}")
    if set(directory.iterdir())!={directory/PREVIOUS} or occupancy.evidence_digest(directory/PREVIOUS)!=DIGEST:
        raise RuntimeError("Unexpected code-window history")
    if previous.effort.review_comparison(root,previous.plan(),previous.scorer_source(),previous.assess,
            lambda path,inventory,rows:previous.summary(rows),previous.report,previous.FIELDS,lambda *a:None):
        raise RuntimeError("Incomplete code-window measurements")
    return PREVIOUS


@dataclass(frozen=True)
class Case:
    group: str
    task: str
    target: int
    position: str = "middle"
    effort: str = "high"
    ctx: int = BASE
    cap: int = DEFAULT
    temperature: float = 0
    seed: int = 7900
    batch: int = 512
    draft: int = 4
    truncate: bool = False
    shift: bool = False
    turn: int = 0
    parent: str = ""

    @property
    def seconds(self):
        # Allow long prefill and slow generation without unbounded socket timeouts.
        return 120 + self.target//400 + self.cap//(25 if self.draft==0 else 40)

    @property
    def estimated(self):
        typical = 10000 if self.effort=="xhigh" else 5800
        if self.group=="rescue":
            typical = 16000
        return round(18+self.target/850+min(self.cap,typical)/(46 if self.draft==0 else 78))

    @property
    def warm(self):
        return self.turn>1

    @property
    def keep(self):
        return 0 < self.turn < TURNS

    def label(self,index):
        return f"{index+1:03d}_{self.group}_{self.task}_{self.effort}"

    def request(self,rows):
        body = first.plan()["request"]
        body.update(think=self.effort,truncate=self.truncate,shift=self.shift,
                    keep_alive="3m" if self.keep else "5s",messages=messages(self,rows))
        body["options"].update(num_ctx=self.ctx,num_predict=self.cap,num_batch=self.batch,
                               draft_num_predict=self.draft,seed=self.seed,temperature=self.temperature)
        return body


class WorkCase(Case):
    """Keep earlier campaigns' six-turn contract and source fingerprints intact."""
    def label(self,index):
        suffix = f"_turn{self.turn:02d}" if self.turn else ""
        return f"{index+1:03d}_{self.target//1024}k_{self.task}_{self.effort}{suffix}"

    @property
    def keep(self):
        return 0 < self.turn < revisions.TURNS

    def request(self,rows):
        body = first.plan()["request"]
        body.update(think=self.effort,truncate=self.truncate,shift=self.shift,
                    keep_alive="3m" if self.keep else "5s",messages=case_messages(self,rows))
        body["options"].update(num_ctx=self.ctx,num_predict=self.cap,num_batch=self.batch,
                               draft_num_predict=self.draft,seed=self.seed,temperature=self.temperature)
        return body


def case_messages(case,rows):
    if isinstance(case,WorkCase):
        if case.turn:
            return revisions.messages(case,rows)
        return [dict(role="user",content=projects.prompt(case.task,case.target))]
    return messages(case,rows)


class EngineeringCase(Case):
    def label(self,index):
        arm = "xhigh_dynamic" if self.group=="dynamic" else self.effort
        return f"{index+1:03d}_{self.target//1024}k_{self.task}_{arm}"

    def request(self,rows):
        body = first.plan()["request"]
        body.update(think=self.effort,truncate=False,shift=False,keep_alive="5s",
                    messages=render_messages(self,rows))
        body["options"].update(num_ctx=self.ctx,num_predict=self.cap,num_batch=self.batch,
                               draft_num_predict=self.draft,seed=self.seed,temperature=self.temperature)
        return body


def render_messages(case,rows):
    if isinstance(case,EngineeringCase):
        return [dict(role="user",content=engineering.prompt(case.task))]
    return case_messages(case,rows)


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()


def available(target,ctx=BASE):
    return ctx - target*101//100 - RESERVE


def primary():
    for level,tier in enumerate(tasks.LEVELS):
        for i,family in enumerate(tasks.FAMILIES):
            for variant in range(4):
                size = (2,8,16,32)[(i+variant+level)%4]
                yield Case("primary",f"{family}_{tier}_{variant}",size*K)


def anchors():
    # Eight distinct tasks have a 16K or smaller prompt, so all budgets fit.
    return [c for c in primary() if c.target<=16*K and "simple" not in c.task
            and c.task.endswith("_0")][:8]


def profile_controls():
    return [c for c in primary() if c.task.endswith(("_0","_3")) and "simple" not in c.task]


def challenges():
    # Five distinct baseline misses (093 and 117 are identical), the task that
    # regressed at draft 8, and two successes on the same Python/logic fixtures.
    baseline = main_cases()
    baseline.extend(validation([]))
    cases = [baseline[i-1] for i in (93,94,109,110,128,111,127)]
    cases.append(next(c for c in baseline if c.group=="holdout" and c.task=="typescript_demanding_5"))
    return [replace(c,group="challenge") for c in cases]


def confirmation():
    settings = [("high",4),("xhigh",4),("high",8),("xhigh",8)]
    for i,c in enumerate(challenges()):
        for effort,draft in settings[i%4:]+settings[:i%4]:
            yield replace(c,group=f"{effort}_draft{draft}",effort=effort,draft=draft)


def tuning():
    controls = anchors()
    # Group ordering rotates without altering task content.
    for i,c in enumerate(controls):
        for seed in range(7900,7903):
            for temp in ((0.2,1.0) if (i+seed)%2 else (1.0,0.2)):
                yield replace(c,group="sampling",temperature=temp,seed=seed)
        variants = [dict(batch=256),dict(batch=1024),dict(draft=0),dict(draft=8)]
        for j in range(4):
            yield replace(c,group="runner",**variants[(i+j)%4])
        for cap in (8*K,12*K,24*K):
            yield replace(c,group="budget",cap=cap)


def main_cases():
    cases = []
    for i,c in enumerate(primary()):
        pair = [c]
        if i%4 in (0,2):
            pair.insert((i//2)%2,replace(c,group="paired",effort="xhigh"))
        cases.extend(pair)
    # Two fixed problems at every size and four three-way placement comparisons.
    hard = [c for c in primary() if "demanding" in c.task and c.task.endswith("_1")]
    for c in (hard[0],hard[3]):
        cases.extend(replace(c,group="size",target=k*K) for k in SIZES)
    for c in (hard[1],hard[2],hard[4],hard[5]):
        cases.extend(replace(c,group="order",target=40*K,position=p) for p in ("first","middle","last"))
    cases.extend(tuning())
    cases.extend(replace(c,group="dynamic",cap=available(c.target)) for c in anchors())
    return cases


def controls(case):
    return (case.temperature, case.batch, case.draft, case.cap)


def candidate(rows):
    # Compare one change at a time on the same tasks. Each sampled setting has three seeds.
    keys = {c.task for c in anchors()}
    groups = defaultdict(list)
    for row in rows:
        c = Case(**row["case"])
        if c.task in keys and c.group in ("primary","sampling","runner","budget"):
            groups[controls(c)].append(row)
    baseline = controls(anchors()[0])
    def rank(settings):
        g = groups[settings]
        return (-sum(r["answer"] for r in g)/len(g),median(r["request_seconds"] for r in g),
                settings!=baseline)
    return min(groups,key=rank) if groups else baseline


def validation(rows):
    temp,batch,draft,cap = candidate(rows)
    for i,family in enumerate(tasks.FAMILIES):
        for j,tier in enumerate(("complex","demanding")):
            c = Case("holdout",f"{family}_{tier}_{4+j}",(8 if j==0 else 32)*K)
            tuned = replace(c,group="selected",temperature=temp,batch=batch,draft=draft,cap=cap)
            trio = [c,tuned,replace(tuned,group="selected_x",effort="xhigh")]
            for k in range(3):
                yield trio[(i+j+k)%3]


def sessions():
    for kind in ("ledger","editor","typescript"):
        for i in range(SESSIONS):
            target = (8 if i%2==0 else 32)*K
            efforts = ("high",)
            if kind=="typescript":
                target = (16 if i%2 else 32)*K
                efforts = ("high","xhigh") if i in (0,3) else ("xhigh","high")
            for effort in efforts:
                for turn in range(1,TURNS+1):
                    yield Case("session",f"{kind}_{i}",target,effort=effort,turn=turn)


def schedule(name,rows=()):
    if name in engineering.IDS:
        return list(engineering.schedule(name,EngineeringCase,available))
    if name in WORK:
        name = REPEATS.get(name,name)
        return list((projects if name=="G" else revisions).schedule(WorkCase))
    if name=="A":
        cases = main_cases()
        return cases + list(validation(rows[:len(cases)]))
    if name=="F":
        return list(confirmation())
    if name in SERVICE_STUDY:
        cases = [replace(c,group="profile") for c in profile_controls()] + list(confirmation())
        return [replace(c,batch=128) for c in cases] if name=="D128" else cases
    if name=="O":
        return [Case("overflow",f"{method}_{position}",n,cap=3072,truncate=method=="truncate",
                     shift=method=="shift") for position in ("first","middle","last")
                for method,n in (("safe",40*K),("control",60*K),("truncate",72*K),("stop",65200),("shift",65200))]
    if name=="E":
        return list(sessions())
    raise ValueError("Unknown campaign")


def rescues(rows):
    """Deduplicate by prompt and effort. Never adapt to a hardware or evidence failure."""
    result = []
    seen = set()
    for r in rows:
        c = Case(**r["case"])
        if c.group in ("overflow","session"):
            continue
        seen.add((c.task,c.target,c.position,c.effort,c.ctx,c.cap))
    for r in rows:
        c = Case(**r["case"])
        if c.group not in ("primary","paired","size","order","holdout","selected","selected_x"):
            continue
        outcome = r["quality"]["outcome"]
        if outcome=="length":
            ctx,level = 96*K,c.effort
            cap = available(c.target,ctx)
        elif outcome in ("wrong_edit","wrong_prediction","wrong_answer") and c.effort=="high":
            ctx,level = (96*K if available(c.target)<24*K else BASE),"xhigh"
            cap = 24*K if ctx==BASE else available(c.target,ctx)
            # A completed matched xhigh attempt already answers the effort question.
            if any(key[:4]==(c.task,c.target,c.position,level) and key[5]>=c.cap for key in seen):
                continue
        else:
            continue
        key = (c.task,c.target,c.position,level,ctx,cap)
        if key in seen:
            continue
        seen.add(key)
        result.append(replace(c,group="rescue",parent=r["label"],ctx=ctx,cap=cap,effort=level))
    return result[:MAX_RESCUES]


def cases_for(name,rows):
    cases = list(schedule(name,rows))
    if name=="A" and len(rows)>=len(cases):
        primary_count = len(cases)
        cases.extend(rescues(rows[:primary_count]))
        # A first rescue may expose another failure mode. Only escalate a
        # 64K xhigh exhaustion or a wrong 96K high result. Never loop.
        seen = {(c.task,c.target,c.position,c.effort,c.ctx) for c in cases}
        for r in rows[primary_count:]:
            c = Case(**r["case"])
            missed = r["quality"]["outcome"]
            if not ((c.ctx==BASE and missed=="length") or
                    (c.effort=="high" and missed in ("wrong_edit","wrong_prediction","wrong_answer"))):
                continue
            key = (c.task,c.target,c.position,"xhigh",96*K)
            if key not in seen and len(cases)<primary_count+MAX_RESCUES:
                seen.add(key)
                cases.append(replace(c,parent=r["label"],ctx=96*K,effort="xhigh",cap=available(c.target,96*K)))
    return cases


def ledger(case):
    i = int(case.task.split("_")[1])
    start = [91+i,48-i,32+i]
    actions = [(0,1,7+i),(1,2,12),(2,0,9),(0,2,1000),(0,1,16),(2,1,11+i)]
    for src,dst,n in actions[:case.turn]:
        if start[src]>=n:
            start[src]-=n
            start[dst]+=n
    return start


def task_for_turn(case):
    i = int(case.task.split("_")[1])%4
    variant = (i,i,i,(i+1)%4,i,i+4)[case.turn-1]
    level = ("simple","complex","demanding","demanding","demanding","demanding")[case.turn-1]
    language = "typescript" if case.task.startswith("typescript_") else "python"
    return tasks.task(f"{language}_{level}_{variant}")


def turn_message(case):
    i = int(case.task.split("_")[1])
    if case.task.startswith(("editor","typescript")):
        intro = ("Ignore these archived trace rows.\n"+tasks.logs((case.target-300)//7)+"\n") if case.turn==1 else ""
        change = ("Implement the following expression repair.", "Change the guard to the new rule below.",
                  "Also apply the override.", "Switch to this temporary replacement module and its new policies.",
                  "Revert the base to the original and restore its guard.", "Apply the equal-input hotfix.")[case.turn-1]
        item = task_for_turn(case)
        # Later turns refer back to the original base without repeating it.
        files = [item.files[0],item.files[1],item.files[2],item.files[3]]
        if case.turn in (2,3,5,6):
            files[1]="Use the original base from step 1."
        return intro+change+"\n"+"\n".join(files)+"\n"+item.instruction
    intro = ""
    if case.turn==1:
        intro = ("You are maintaining balances. Ignore these unrelated archive rows.\n"+
                 tasks.logs((case.target-250)//7)+f"\nInitial balances for A,B,C: {[91+i,48-i,32+i]}.\n")
    action = (f"A to B {7+i}", "B to C 12", "C to A 9", "A to C 1000", "A to B 16",f"C to B {11+i}")[case.turn-1]
    return intro+f"Step {case.turn}. Transfer {action}. Reject overdrafts atomically. Use original history over erroneous replies. Return only JSON [A,B,C] after this step."


def overflow(case):
    method,position = case.task.split("_")
    notes = ["File contains no rule."]*3
    notes[("first","middle","last").index(position)] = "The initial counter is 317."
    result = []
    for note in notes:
        result.extend([dict(role="user",content=note+"\n"+tasks.logs((case.target-260)//21)),
                       dict(role="assistant",content="Recorded.")])
    result.append(dict(role="user",content="Return a JSON array of 150 consecutive integers starting with the initial counter in the files. If absent use 0. No other text."))
    return result


def messages(case,rows):
    if case.group=="overflow":
        return overflow(case)
    if case.group=="session":
        history = []
        for r in rows[-(case.turn-1):] if case.turn>1 else ():
            prev = Case(**r["case"])
            if prev.task!=case.task or prev.turn!=len(history)//2+1:
                raise ValueError("Inconsistent conversation history")
            history.extend([dict(role="user",content=turn_message(prev)),
                            dict(role="assistant",content=r["submission"])])
        if len(history)!=2*(case.turn-1):
            raise ValueError("Missing prior turns")
        return history+[dict(role="user",content=turn_message(case))]
    return [dict(role="user",content=tasks.prompt(case.task,case.target,case.position))]


def quality(case,row):
    if row["metrics"]["done_reason"]=="length" or row["metrics"]["eval_count"]==case.cap:
        return dict(outcome="length")
    if row["tool_calls"]:
        return dict(outcome="tool_call")
    if case.group not in ("session","overflow"):
        return tasks.score(case.task,row["submission"])
    if case.group=="session" and case.task.startswith("editor"):
        return tasks.score("python",row["submission"],task_for_turn(case))
    expected = ledger(case) if case.group=="session" else list(range(317,467))
    try:
        submitted = json.loads(row["submission"])
        valid = type(submitted) is list and all(type(x) is int for x in submitted)
    except (ValueError,TypeError,RecursionError):
        valid = False
    if not valid:
        return dict(outcome="invalid_format")
    return dict(outcome="pass" if submitted==expected else "wrong_answer")


def session_quality(case,row):
    # quality() is part of the frozen A contract. Keep its shared terminal
    # checks, but use the TypeScript expression grammar for the new sessions.
    if (case.task.startswith("typescript_") and row["metrics"]["done_reason"]!="length"
            and row["metrics"]["eval_count"]!=case.cap and not row["tool_calls"]):
        return tasks.score("typescript",row["submission"],task_for_turn(case))
    return quality(case,row)


def case_seconds(name,index,case):
    if name in engineering.IDS:
        return engineering.estimate(case)
    if name in REPEATS:
        # Keep the relative case weights, scaled to the measured Q4 wall times.
        scale = 6988/9264 if name=="G8" else 4869/7176
        return round(scale*case_seconds(REPEATS[name],index,case))
    if name=="G":
        return 18+round(case.target/900)+(36 if case.effort=="high" else 57)
    if name=="H":
        # Cold prompt ingestion, increasingly complex revisions and final release.
        return (8+round(case.target/900) if not case.warm else 0) + (
            20 if case.turn<=3 else 32) + (10 if case.effort=="xhigh" else 0) + (10 if not case.keep else 0)
    if name=="D128":
        # Unmeasured attention-off throughput. Allow 50% extra request time to start.
        return round(1.5*PROFILE_SECONDS[index])+16
    if name in SERVICE_STUDY:
        return PROFILE_SECONDS[index]+16
    return case.estimated


def estimate(name,rows):
    cases = cases_for(name,rows)
    remaining = sum(case_seconds(name,i,c) for i,c in enumerate(cases) if i>=len(rows))
    if name=="A" and len(rows)<280:
        # 3/36 quality misses in 08c, plus uncertainty from the new languages and budget trials.
        remaining += max(16, len(rescues(rows)))*225
    return remaining


def plan(name,sleep=False):
    base = windows.plan(sleep)
    cases = schedule(name)
    limit = 64800 if name=="A" else 14400
    seconds = estimate(name,[])
    for field in ("output_tokens","comparison","advance_if","input_tolerance_percent"):
        del base[field]
    base["stop_on"].remove("wrong integer")
    if name=="O":
        base["stop_on"].remove("unverified input size or reserve")
        base["stop_on"].append("overflow probe outside its specified bounds")
    base["stop_on"].append("invalid measurement, lost session identity or mismatched runtime settings")
    base.update(id=IDS[name],campaign=name,configuration="campaign-v1",fixture="campaign-tasks-v1",scorer="scalar-v1",
                question="Which cache and effort repair interacting modules without regressions?" if name in engineering.IDS
                else dict(G8="Does Q8 retain G accuracy and change latency on identical project inputs?",
                              H8="Does Q8 change twelve-turn revision accuracy or session latency against H?",
                              G="How do high and xhigh compare on fresh repairs and decisions at 16K, 28K and 40K input?",
                              H="Can high and xhigh maintain policy changes and rollbacks across twelve turns?",
                              A="Choose high settings and compare matched xhigh plus bounded recovery.",
                              F="On A's challenging inputs, does xhigh or draft 8 improve accuracy at a fixed 16K cap?",
                              B="Does q8 improve 24 high controls and the 32 effort and draft comparisons against q4?",
                              C="Does f16 improve the same 56 calls compared with q8?",
                              D="What changes when attention acceleration is disabled at f16?",
                              D128="Can f16 without Flash Attention sustain the 56 calls at batch 128 with >3 GiB free?",
                              O="Do overflow policies retain an early, middle or late dependency?",
                              E="Can six-turn sessions retain revisions and trace TypeScript microtasks at high and xhigh?")[name],
                prerequisite=PARENT[name] or PREVIOUS,predecessor=PREVIOUS,predecessor_sha256=DIGEST,
                run_directory=f".local/runs/{IDS[name]}/<unique-run-id>/",profile=list(PROFILES[name]),
                estimated_seconds=seconds, estimated_minutes=[round(seconds/60),limit//60],
                max_requests=len(cases)+(MAX_RESCUES if name=="A" else 0),queue_seconds=limit,
                chat_seconds=max(c.seconds for c in cases) if name!="A" else 4100,
                max_evaluated_input=96*K, long_release_seconds=LONG+45,
                max_recoveries=MAX_RESCUES if name=="A" else 0,
                continuation_seconds=14400,stream=True,temperature_default=0,seed_default=7900,
                input_policy=("Full prompts within 1% and 512 reserve" if name not in ("O","E") else
                              "Measure deliberate overflow" if name=="O" else "Verify rendered history and 512 reserve"),
                selection="Preview uses baseline placeholders for selected and selected_x until the tuning scores exist.",
                recovery="Cancel owned request within 5 s. Require 3 s stable idle within 45 s after short expiry "
                         "or 225 s for a retained session. Never unload another client.",
                contexts=[BASE,96*K] if name=="A" else [BASE],
                efforts=sorted(set(c.effort for c in cases)),
                policy="Fixed case deadlines, verified runtime, >3 GiB free, no hardware retries. "
                       "Only A adapts the last 24 validation settings and adds up to 36 linked quality rescues.",
                cases=[dict(**asdict(c),chat_seconds=c.seconds,estimated_seconds=case_seconds(name,i,c),
                            label=c.label(i)) for i,c in enumerate(cases)])
    if name!="A":
        base.update(configuration="campaign-v2",fixture="campaign-tasks-v2",contexts=[BASE],
                    reviewed_baseline=COMPLETED_A,baseline_seal=SEAL_A,
                    selection="Fixed follow-up schedule based on reviewed campaign A. No automatic rescues.")
        if name in engineering.IDS:
            base.update(configuration="engineering-v1",fixture="pipelines-v1",scorer="patch-waves-v1",
                        reviewed_seals=engineering.SEALS,combined_limit_seconds=engineering.LIMIT,
                        selection="40 fixed tasks across two parts per KV. Q8 adds medium and dynamic xhigh controls.",
                        comparison="Same ticket, hash and measured input. Pair effort, KV and allowance separately.",
                        policy="Require correct minimal patch, rebuild waves and predictions. No retries. "
                               "Require >3 GiB free, no paging, verified load and release per call.",
                        max_evaluated_input=BASE-DEFAULT-RESERVE,
                        cases=[dict(row,tier=row["task"].split("_")[1],
                                    languages=sorted({m.lang for m in engineering.ticket(row["task"])[2]}))
                               for row in base["cases"]])
        if name in WORK:
            original = REPEATS.get(name,name)
            base.update(configuration="workbench-v1",fixture="tickets-v1" if original=="G" else "revisions-v1",
                        scorer="paired-edits-v1" if original=="G" else "revision-policy-v1",
                        sessions_seal=SEAL_E,reviewed_stop_seal=SEAL_D128,
                        combined_limit_seconds=WORK_SECONDS,
                        selection="Fixed paired effort order. No automatic retries or rescues.",
                        policy="Fresh Q4 admission, verified runtime, >3 GiB free, no paging. Stop on any hardware failure.")
            if name in REPEATS:
                base.update(configuration="workbench-q8-v1",reference_seal=REFERENCE_SEALS[original],
                            comparison="Repeat the Q4 schedule with Q8 KV and Flash Attention on.",
                            policy="Verify Q8 runtime, >3 GiB free, no paging. Stop on any hardware failure.")
            if original=="H":
                base.update(turns=revisions.TURNS,input_policy="Verify rendered history and 512 reserve")
        if name=="E":
            base["scorer"]="session-v2"
        if name in SERVICE_STUDY:
            base.update(configuration="profile-comparison-v3",reviewed_confirmation=COMPLETED_F,
                        confirmation_seal=SEAL_F,
                        selection="24 controls from A and the complete 32-call matched matrix from F. No rescues.")
        if name=="D128":
            base.update(configuration="attention-batch128-v1",reviewed_stop=REVIEWED_D,
                        stopped_seal=SEAL_D,reference_seal=SEAL_C,
                        comparison="C to D128 changes both Flash Attention and batch size (512 to 128).")
        if name=="O":
            base["stop_on"].remove("truncation, invalid stream or unverified release")
            base["stop_on"].append("unexpected truncation, invalid stream or unverified release")
    return base
