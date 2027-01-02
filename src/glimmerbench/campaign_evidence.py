"""Campaign measurement checks shared by live supervision and offline replay."""
from collections import Counter, defaultdict
from dataclasses import replace
import inspect
import json
import re
from statistics import median
import subprocess
import time

from . import desktop, policy, profile, phase08p01_campaigns as plans
from . import phase03p04_matched_windows as matched

PATTERN = (matched.JOURNAL_PATTERN + r"|^llama_context: +flash_attn|^llama_kv_cache: size ="
           r"|^common_speculative_impl_draft.*n_max=|context shift|warmup: flash attention is|starting llama-server")


def settings(start,end,deadline,warm):
    left = deadline-time.monotonic()
    if left<=0:
        raise TimeoutError("No journal verification time")
    result = subprocess.run(["journalctl","-u","ollama","-b","0","-q","--no-pager","-o","json",
                             "--output-fields=MESSAGE,_PID","-n","96","--grep",PATTERN],
                            capture_output=True,text=True,check=True,timeout=min(1.7,left))
    return parse(result.stdout.splitlines(),start,end,warm)


def parse(lines,start,end,warm):
    events = [json.loads(line) for line in lines]
    events = [e for e in events if start<=int(e["__MONOTONIC_TIMESTAMP"])/1e6<=end]
    events.sort(key=lambda e:int(e["__MONOTONIC_TIMESTAMP"]))
    messages = [e["MESSAGE"] for e in events]
    status = [m for m in messages if '/api/chat' in m]
    if (len({e["_PID"] for e in events})!=1 or len(status)!=1
            or not re.search(r'\|\s*200\s*\|.*POST\s+"/api/chat"',status[0])):
        raise ValueError("Unverified service response in journal")
    text = "\n".join(messages)
    fields = {k:[int(n) for n in re.findall(r"^llama_context: +"+k+r" += +(\d+) *$",text,re.M)]
              for k in ("n_ctx","n_batch","n_ubatch")}
    counts = [int(n) for n in re.findall(r"prompt eval time =.*?/\s*(\d+) tokens",text)]
    if len(counts)!=1:
        raise ValueError("Missing or ambiguous prompt timing")
    fields.update(prompt_tokens=counts[0],shift_seen="context shift" in text.lower())
    if warm:
        if fields["n_ctx"] or "starting llama-server" in text:
            raise ValueError("Unexpected reload during conversation")
        return fields
    depths = re.findall(r"^common_speculative_impl_draft.*n_max=(\d+)",text,re.M)
    launches = [m for m in messages if "starting llama-server" in m]
    if len(launches)!=1 or len(depths)>1 or (not depths and "--spec-draft-model" in launches[0]):
        raise ValueError("Cannot establish draft depth")
    flash = re.findall(r"^llama_context: +flash_attn += +(\w+)",text,re.M)
    buffers = re.findall(r"^llama_kv_cache: size = +([\d.]+) MiB .*?\( *(\d+) cells, *(\d+) layers,.*?K \((\w+)\).*?V \((\w+)\)",text,re.M)
    if not fields["n_ctx"] or not flash or not buffers or flash[0] not in ("enabled","disabled","auto"):
        raise ValueError("Missing runtime cache or attention evidence")
    kv = [b for b in buffers if int(b[2])>0 and int(b[1])==fields["n_ctx"][0]]
    if len(kv)!=1 or kv[0][3]!=kv[0][4]:
        raise ValueError("Cannot establish main KV precision")
    effective = flash[0]
    if effective=="auto":
        observed = set(re.findall(r"warmup: flash attention is (enabled|disabled)",text))
        if len(observed)!=1:
            raise ValueError("Ambiguous attention mode")
        effective = observed.pop()
    return dict(fields,draft=int(depths[0]) if depths else 0,kv=kv[0][3],kv_mib=float(kv[0][0]),
                flash=effective=="enabled")


def service(inventory,name):
    plans.windows.check_service(inventory)
    kv,flash = plans.PROFILES[name]
    unit = inventory["service"]["unit_settings"]
    allowed = (None,"1","true","auto") if flash else ("0","false")
    if unit.get("KV_CACHE_TYPE")!=kv or unit.get("FLASH_ATTENTION") not in allowed:
        raise RuntimeError(f"{name} requires KV {kv} and flash attention {'on/auto' if flash else 'off'}. "
                           "Review service settings before starting.")


def verify(name,case,row,prior):
    m = row["metrics"]
    ctx,cap = case.ctx,case.cap
    count,generated = m["prompt_eval_count"],m["eval_count"]
    if (type(count) is not int or count<=0 or type(generated) is not int or not 0<generated<=cap
            or m["done_reason"] not in ("length","stop")
            or row["normal_stop"] is not (m["done_reason"]=="stop")):
        raise ValueError("Unexpected terminal counters")
    if not (row["hardware"] and row["observed_context"]==ctx and row["requested_context"]==ctx
            and row["min_free_vram_bytes"]>policy.ADVANCE_FREE_VRAM_BYTES
            and row["min_available_ram_bytes"]>4*desktop.GIB):
        raise ValueError("Missing GPU activity, observed context or resource margin")
    for key,n,d in (("prompt",count,"prompt_eval_duration"),("generation",generated,"eval_duration")):
        if type(m[d]) is not int or m[d]<=0 or m[key+"_reported_tps"]!=n*1e9/m[d]:
            raise ValueError("Missing or inconsistent rates")
    info = row["runtime"]
    if row["warm"]:
        if (not case.warm or not prior or prior[-1]["release"]!="resident" or info["n_ctx"]
                or prior[-1]["case"]["turn"]!=case.turn-1):
            raise ValueError("Invalid warm continuation")
        cached = row.get("cached_prompt_tokens")
        if info["prompt_tokens"] not in (count,count-(cached or 0)):
            raise ValueError("Unmatched cached prompt count")
    else:
        n = 2 if case.draft else 1
        if (info["n_ctx"]!=[ctx]*n or info["n_batch"]!=[case.batch]*n
                or info["n_ubatch"]!=[case.batch]*n or info["draft"]!=case.draft
                or (info["kv"],info["flash"])!=plans.PROFILES[name] or info["kv_mib"]<=0
                or info["prompt_tokens"]!=count or row.get("cached_prompt_tokens") not in (None,0)):
            raise ValueError(f"Unmatched runtime settings for {row['label']}: {info}")
    if row.get("reported_truncation") and not (name=="O" and case.truncate):
        raise ValueError("Unexpected history loss")
    if name=="O":
        if case.truncate:
            if not 20000<=count<ctx:
                raise ValueError("Truncation probe did not shorten the input")
        elif abs(count-case.target)>300:
            raise ValueError("Unexpected overflow probe size")
        if not case.shift and info["shift_seen"]:
            raise ValueError("Unexpected context shift")
    else:
        if count+cap+plans.RESERVE>ctx or info["shift_seen"]:
            raise ValueError("Context reserve lost")
        if m["done_reason"]=="length" and generated!=cap:
            raise ValueError("Premature length stop")
        if name=="E":
            if not case.target-500<=count<=case.target+(case.turn-1)*2500+500:
                raise ValueError("Unexpected session history size")
        elif (abs(count-case.target)*100>case.target or any(
                p["prompt_sha256"]==row["prompt_sha256"] and p["case"]["effort"]==case.effort
                and p["metrics"]["prompt_eval_count"]!=count for p in prior)):
            raise ValueError("Unmatched project input")
    if row["release"]!=("resident" if case.keep else "verified") or row.get("cleanup_error"):
        raise ValueError("Unverified residency or release")


def verify_measurement(name,case,row,prior):
    # H has real growing history and the same Q4 session controls as E.
    if name=="H" and plans.PROFILES[name]!=plans.PROFILES["E"]:
        raise ValueError("Unexpected revision session profile")
    verify("E" if name=="H" else name,case,row,prior)
    if name=="G":
        for other in prior:
            c = other["case"]
            if c["task"]==case.task and c["target"]==case.target:
                if (other["prompt_sha256"]!=row["prompt_sha256"]
                        or other["metrics"]["prompt_eval_count"]!=row["metrics"]["prompt_eval_count"]):
                    raise ValueError("Unequal inputs in matched effort pair")


def verify_case(name,case,row,prior):
    if name not in plans.REPEATS:
        return verify_measurement(name,case,row,prior)
    if case.turn:
        # Apply the same growing-history bounds as E/H, including a cold resume.
        # Only the initial packet has a fixed target. Keep the recorded case intact.
        count = row["metrics"]["prompt_eval_count"]
        if type(count) is not int or not case.target-500<=count<=case.target+(case.turn-1)*2500+500:
            raise ValueError("Unexpected session history size")
        case = replace(case,target=count)
    verify(name,case,row,prior)


def match_reference(ref,row):
    # G's sealed input pairs also bind both efforts in G8. H8 feeds back its
    # own saved responses, so only turn one has a fixed rendered prompt.
    if (ref["case"]!=row["case"] or ref["label"]!=row["label"]
            or (row["case"]["turn"]<=1 and (
                ref["prompt_sha256"]!=row["prompt_sha256"]
                or ref["metrics"]["prompt_eval_count"]!=row["metrics"]["prompt_eval_count"]))):
        raise ValueError(f"Unmatched Q4 reference at {row['label']}")


def verify_row(name,case,row,prior):
    if name not in plans.engineering.IDS:
        return verify_case(name,case,row,prior)
    verify(name,case,row,prior)
    for previous in prior:
        if previous["case"]["task"]==case.task and (
                previous["prompt_sha256"]!=row["prompt_sha256"] or
                previous["metrics"]["prompt_eval_count"]!=row["metrics"]["prompt_eval_count"]):
            raise ValueError("Unmatched input within engineering ticket")


def engineering_score(case,row):
    if row["metrics"]["done_reason"]=="length" or row["metrics"]["eval_count"]==case.cap:
        return dict(outcome="length")
    if row["tool_calls"]:
        return dict(outcome="tool_call")
    return plans.engineering.score(case.task,row["submission"])


def contract(name):
    # Freeze all choices which can change a score, resumed prompt or conditional branch.
    # The rendered schedule binds this campaign only. Editing a later schedule
    # must not silently invalidate a completed earlier experiment.
    sources = [plans.Case,plans.quality,plans.messages,verify,parse,service,plans.tasks._unique]
    if name in plans.engineering.IDS:
        sources.extend((plans.engineering,plans.engineering.fixtures,plans.EngineeringCase,
                        plans.render_messages,plans.projects,plans.projects.project_repairs._support,
                        plans.available,verify_row,engineering_score))
    if name in plans.WORK:
        sources.extend((plans.WorkCase,plans.case_messages,plans.projects,plans.projects.project_repairs._support,
                        verify_measurement,work_score))
        if name in plans.REPEATS:
            sources.extend((verify_case,match_reference))
        if name in ("H","H8"):
            sources.append(plans.revisions)
    if name!="O":
        sources.append(plans.tasks)
    if name=="A":
        sources.extend((plans.candidate,plans.validation,plans.rescues,plans.cases_for,plans.available))
    if name=="E":
        sources.extend((plans.ledger,plans.turn_message,plans.task_for_turn,plans.session_quality))
    if name=="O":
        sources.append(plans.overflow)
    return plans.fingerprint([[inspect.getsource(fn) for fn in sources],plans.plan(name),profile()])


def work_score(case,row):
    if row["metrics"]["done_reason"]=="length" or row["metrics"]["eval_count"]==case.cap:
        return dict(outcome="length")
    if row["tool_calls"]:
        return dict(outcome="tool_call")
    if case.turn:
        return plans.revisions.score(case,row["submission"])
    return plans.projects.score(case.task,row["submission"])


def summarize(name,rows):
    groups = defaultdict(list)
    for r in rows:
        c = plans.Case(**r["case"])
        key = c.group
        if key=="sampling":
            key += f" T={c.temperature}"
        elif key=="runner":
            key += f" batch={c.batch} draft={c.draft}"
        elif key=="budget":
            key += f" {c.cap}"
        elif key=="size":
            key += f" {c.target//1024}K"
        elif key=="order":
            key += " "+c.position
        elif key in ("overflow","session"):
            key = c.task.split("_")[0]
            if c.group=="session":
                key += f" {c.effort}" + (" warm" if r["warm"] else " cold")
        elif key=="primary":
            key += " "+c.task.split("_")[0]
        groups[key].append(r)
    result = {}
    for key,group in groups.items():
        result[key] = dict(n=len(group),correct=sum(r["answer"] for r in group),
                           outcomes=dict(Counter(r["quality"]["outcome"] for r in group)),
                           seconds=median(r["request_seconds"] for r in group),
                           prompt_tps=median(r["metrics"]["prompt_reported_tps"] for r in group),
                           gen_tps=median(r["metrics"]["generation_reported_tps"] for r in group),
                           min_gib=min(r["min_free_vram_bytes"] for r in group)/desktop.GIB)
    return result


def compare(rows,a,b):
    def group(group):
        return {r["prompt_sha256"]:r for r in rows if r["case"]["group"]==group}
    first,second = group(a),group(b)
    pairs = [(first[k],second[k]) for k in first.keys() & second.keys()]
    if not pairs:
        return
    gain = sum(y["answer"] and not x["answer"] for x,y in pairs)
    loss = sum(x["answer"] and not y["answer"] for x,y in pairs)
    times = [y["request_seconds"]-x["request_seconds"] for x,y in pairs if x["answer"] and y["answer"]]
    timing = f"{median(times):+.1f}s" if times else "n/a"
    print(f"{a} to {b} | {len(pairs)} pairs | {gain} gains, {loss} losses | median on common passes {timing}")


def profile_pairs(prior,rows,*,reduced_batch=False):
    """Each challenge prompt occurs four times. Match its effort and draft arm."""
    references = {}
    for r in prior:
        group = r["case"]["group"]
        if group=="primary":
            group = "profile"
        key = (group,r["prompt_sha256"])
        if key in references:
            raise ValueError(f"Duplicate profile reference at {r['label']}")
        references[key] = r
    matched = defaultdict(list)
    for r in rows:
        group = r["case"]["group"]
        ref = references.pop((group,r["prompt_sha256"]),None)
        expected = dict(ref["case"],group=group) if ref else {}
        if reduced_batch and expected.get("batch")==512:
            expected["batch"] = 128
        elif reduced_batch:
            raise ValueError("D128 requires the batch 512 reference from C")
        if (ref is None or expected!=r["case"]
                or ref["metrics"]["prompt_eval_count"]!=r["metrics"]["prompt_eval_count"]):
            raise ValueError(f"Unmatched profile comparison at {r['label']}")
        matched[group].extend((dict(ref,case=dict(ref["case"],group="reference")),r))
    return matched


def compare_profile(prior,rows,*,reduced_batch=False):
    if reduced_batch:
        print("C to D128 changes both Flash Attention (on to off) and batch size (512 to 128).")
    for group,pairs in profile_pairs(prior,rows,reduced_batch=reduced_batch).items():
        compare(pairs,"reference",group)


def compare_repeat(name,reference,rows):
    pairs = list(zip(reference[:len(rows)],rows,strict=True))
    for ref,row in pairs:
        match_reference(ref,row)
    if not pairs:
        return
    print(f"Q4 {plans.REPEATS[name]} to Q8 {name}")
    if name=="G8":
        compare_profile(reference,rows)
        return
    # Compare complete sessions only. Conversation content can diverge after turn one.
    turns = plans.revisions.TURNS
    sessions = [pairs[i:i+turns] for i in range(0,len(pairs)-turns+1,turns)]
    perfect = lambda session,arm: all(pair[arm]["answer"] for pair in session)
    gains = sum(perfect(s,1) and not perfect(s,0) for s in sessions)
    losses = sum(perfect(s,0) and not perfect(s,1) for s in sessions)
    continuous = [s for s in sessions if all(a["warm"] and b["warm"] for a,b in s[1:])]
    deltas = [sum(b["request_seconds"]-a["request_seconds"] for a,b in s)
              for s in continuous if perfect(s,0) and perfect(s,1)]
    delta = f"{median(deltas):+.1f}s" if deltas else "n/a"
    print(f"{len(sessions)} complete session pairs | {gains} gains, {losses} losses | "
          f"{len(continuous)} uninterrupted pairs | median total change on {len(deltas)} common perfect pairs {delta}")


def compare_engineering(name,reference,rows):
    for row in rows:
        plans.engineering.verify_pair(row,reference)
    print(f"Q4 {plans.engineering.REFERENCES[name]} to Q8 {name} | fixed 16K allowance")
    compare_profile(reference,[r for r in rows if r["case"]["group"] in ("high","xhigh")])


def report_engineering(rows):
    for a,b in (("high","xhigh"),("medium","high"),("xhigh","dynamic")):
        compare(rows,a,b)
    for level in plans.engineering.LEVELS:
        subset = [r for r in rows if r["case"]["task"].endswith("_"+level)]
        if subset:
            print(level,"|"," | ".join(f"{key} {g['correct']}/{g['n']}" for key,g in summarize(None,subset).items()))
    outcomes = Counter(r["quality"]["outcome"] for r in rows if not r["answer"])
    if outcomes:
        print("Misses | "+" | ".join(f"{key} {n}" for key,n in sorted(outcomes.items())))
    for r in rows:
        c = r["case"]
        if c["group"]=="high" and not r["answer"] and any(
                other["case"]["task"]==c["task"] and other["case"]["group"]=="xhigh"
                and other["answer"] for other in rows):
            print("Solved only at xhigh vs high |",c["task"])


def engineering_summary(parts):
    """Pool only identical arms. Keep shorter and larger-budget subsets separate."""
    print("\nCampaign I | verified measurements by setting")
    print("KV / setting             Correct   Median   Gen/s   Min GiB   Length stops")
    arms = defaultdict(list)
    for name,rows in parts.items():
        for r in rows:
            c = r["case"]
            key = ("Q8" if name in plans.engineering.REFERENCES else "Q4")+" "+c["group"]
            arms[key].append(dict(r,case=dict(c,group=key)))
    all_rows = [r for arm in arms.values() for r in arm]
    for key,g in summarize(None,all_rows).items():
        label = "Q8 xhigh dynamic" if key=="Q8 dynamic" else key
        print(f'{label:<25} {g["correct"]:>2}/{g["n"]:<3}   {g["seconds"]:>6.1f}s  '
              f'{g["gen_tps"]:>6.1f}    {g["min_gib"]:.2f}      {g["outcomes"].get("length",0)}')
    for a,b in (("Q4 high","Q8 high"),("Q4 xhigh","Q8 xhigh"),("Q4 high","Q4 xhigh"),
                ("Q8 high","Q8 xhigh"),("Q8 medium","Q8 high"),("Q8 xhigh","Q8 dynamic")):
        compare(all_rows,a,b)


def report_sessions(rows):
    sessions = defaultdict(list)
    for r in rows:
        c = r["case"]
        sessions[c["task"],c["effort"]].append(r)
    for (task,effort),turns in sessions.items():
        replayed = any(not r["warm"] for r in turns[1:])
        misses = [r["case"]["turn"] for r in turns if not r["answer"]]
        status = "cold restart" if replayed else "continuous"
        print(f"{task} {effort} | {len(turns)}/{plans.TURNS} turns | {status} | missed {misses}")


def report(name,rows,data,verbose=False):
    print(f'\n{name} | {data["status"].upper()} | {len(rows)} verified | {sum(r["answer"] for r in rows)} correct'
          f' | Release {data["release"]} | {data["elapsed"]/60:.1f} min')
    print("Group                       Correct   Median   Prompt/s    Gen/s    Min GiB")
    name = plans.REPEATS.get(name,name)
    if name in ("E","H"):
        print("Warm prompt rates include cached tokens. Inspect cache counts before interpreting speed.")
    for key,g in summarize(name,rows).items():
        print(f'{key:<27} {g["correct"]:>2}/{g["n"]:<3}   {g["seconds"]:>6.1f}s   {g["prompt_tps"]:>7.1f}   '
              f'{g["gen_tps"]:>6.1f}    {g["min_gib"]:.2f}')
    if name in plans.engineering.IDS:
        report_engineering(rows)
    if name=="A":
        compare(rows,"primary","paired")
        compare(rows,"holdout","selected")
        compare(rows,"selected","selected_x")
        if len(rows)>=len(plans.main_cases()):
            print("Selected temperature, batch, draft, cap",plans.candidate(rows))
    if name=="A":
        for tier in plans.tasks.LEVELS:
            by_effort = {g:[r for r in rows if r["case"]["group"]==g and tier in r["case"]["task"]]
                         for g in ("primary","paired")}
            targets = {r["case"]["task"] for r in by_effort["paired"]}
            left = [r for r in by_effort["primary"] if r["case"]["task"] in targets]
            right = [r for r in by_effort["paired"] if any(x["case"]["task"]==r["case"]["task"] for x in left)]
            if right:
                print(f'Matched {tier} | high {sum(x["answer"] for x in left)}/{len(left)} | '
                      f'xhigh {sum(x["answer"] for x in right)}/{len(right)}')
    if name=="F" or name in plans.SERVICE_STUDY:
        for a,b in (("high_draft4","xhigh_draft4"),("high_draft8","xhigh_draft8"),
                    ("high_draft4","high_draft8"),("xhigh_draft4","xhigh_draft8")):
            compare(rows,a,b)
    if name=="G":
        for k in plans.projects.SIZES:
            compare(rows,f"{k//1024}k_high",f"{k//1024}k_xhigh")
    if name=="H":
        ambiguous = [r for r in rows if r["case"]["task"]=="java" and r["case"]["turn"]==12]
        if ambiguous:
            passed = sum(r["answer"] for r in ambiguous)
            print(f"Ambiguous Java turn 12 (included in score) {passed}/{len(ambiguous)} | "
                  f"other turns {sum(r['answer'] for r in rows)-passed}/{len(rows)-len(ambiguous)}")
        sessions = defaultdict(list)
        for row in rows:
            c = row["case"]
            sessions[c["task"],c["group"]].append(row)
        for (lang,group),turns in sessions.items():
            misses = [r["case"]["turn"] for r in turns if not r["answer"]]
            restarts = [r["case"]["turn"] for r in turns[1:] if not r["warm"]]
            print(f"{lang} {group} | {len(turns)}/{plans.revisions.TURNS} turns | missed {misses} | cold restarts {restarts}")
    if name=="E":
        report_sessions(rows)
    if name=="O":
        for r in rows:
            print(r["case"]["task"],r["quality"]["outcome"],"input",r["metrics"]["prompt_eval_count"],
                  "truncation reported",r.get("reported_truncation"),"shift logged",r["runtime"]["shift_seen"])
    if verbose:
        for r in rows:
            m = r["metrics"]
            print(r["label"],r["quality"]["outcome"],"input",m["prompt_eval_count"],"generated",
                  m["eval_count"],"seconds",round(r["request_seconds"],2),r["release"],
                  "warm" if r["warm"] else "cold","cached",r["cached_prompt_tokens"],r["case"]["parent"])
    if data["error"]:
        print(data["error"])
