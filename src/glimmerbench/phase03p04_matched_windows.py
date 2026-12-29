"""Two counterbalanced sweeps of the same low-through-xhigh lookup at five windows."""
import json
import re
from statistics import median
import subprocess
import time

from . import desktop, phase03p02_occupancy as occupancy, phase03p03_windows as windows

ID = "phase03p04_matched_windows"
PASS = "9af59f929086415ca7823486b0da80be"
PASS_DIGEST = "de72c78ced8bf57b4c02582c4a213db32479e94218bf9af18369d59d74988c75"
REVIEWED_STOP = "9a5487b90ce34b2380df6d056acc5b0a"
STOP_DIGEST = "18fcde0a114b09e3d57fb685460eac810efae0955ec4442bab15cd62fbf7d11c"
SECOND_STOP = "4d5a540a75734301b812c7e9366b9894"
SECOND_DIGEST = "5080cbc13bd4bcf12ed5ff031e8d48d9f82074608dbef05700bee584bd37f737"
DISPLAY_STOP = "53b61fe40af446e7b83377256ef2aec7"
DISPLAY_DIGEST = "87962568ff7c64140d9a117cef50ac62dd0e32a3be93d1fa07dcffdd0d68310f"
RESUME_IDS = (REVIEWED_STOP, SECOND_STOP, DISPLAY_STOP)
DISPLAY_PASSES = 8
CARRIED = 3
XHIGH_OUTPUT = 5120
CONTEXTS = (16384, 32768, *windows.CONTEXTS)
EFFORTS = occupancy.EFFORTS
TARGET = 10240
EVALUATED = 10241
BATCH = 512
SWEEPS = ("up", "down")
JOURNAL_PATTERN = r'^llama_context: +n_(ctx|u?batch) +=|draft acceptance =|prompt eval time =|POST +"/api/chat"'


def prerequisite(runs):
    windows.prerequisite(runs)
    root = runs / windows.ID
    path = root / PASS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed evidence directory: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PASS_DIGEST:
        raise RuntimeError(f"Changed or unexpected large-window evidence in {root}")
    result = json.loads((path / "result.json").read_text())
    if (result["status"] != "completed" or result["passed"] is not True
            or result["release"] != "verified" or result["result"]["verified_contexts"] != list(windows.CONTEXTS)):
        raise RuntimeError("Large-window predecessor did not qualify")
    return PASS


def plan(sleep=False, resume=None):
    if resume is not None and resume not in RESUME_IDS:
        raise ValueError("Only the reviewed matched-window output stop can be resumed")
    data = windows.plan(sleep)
    cases = []
    for sweep in SWEEPS:
        for ctx in (CONTEXTS if sweep == "up" else CONTEXTS[::-1]):
            for effort in (EFFORTS if sweep == "up" else EFFORTS[::-1]):
                spec = occupancy.make_case(ctx, TARGET, "middle", effort)
                spec.update(label=sweep + "_" + spec["label"], part=ID, sweep=sweep)
                spec["request"]["options"]["num_batch"] = BATCH
                cases.append(spec)
    data.update(
        id=ID, configuration="matched-windows-v1", scorer="matched-lookup-v1",
        question="At fixed input and batch, how do allocated context and reasoning effort affect speed and accuracy?",
        prerequisite="Reviewed six large-window passes, verified history and fresh locked iGPU admission",
        predecessor=PASS, predecessor_sha256=PASS_DIGEST, run_directory=f".local/runs/{ID}/<unique-run-id>/",
        cases=cases, efforts=list(EFFORTS), max_requests=len(cases), max_evaluated_input=EVALUATED,
        expected_evaluated_input=EVALUATED, required_batch=BATCH, required_microbatch=BATCH,
        estimated_minutes=[30, 75], queue_seconds=7200,
        comparison="Two cold sweeps in reverse order. Compare only within effort at identical input and "
                   "verified batch settings. Report both samples and paired changes against 16K.",
        advance_if="Exact integer, 10241 prompt tokens, verified 512 batch and microbatch, valid rates, "
                   "requested resident context, >3 GiB free VRAM and verified release on every call.",
    )
    del data["input_tolerance_percent"]
    data["stop_on"] += ["missing or conflicting per-request batch evidence", "unexpected input count or missing rates"]
    if resume in (SECOND_STOP, DISPLAY_STOP):
        remaining = [c for c in cases[CARRIED:] if c["effort"] != "xhigh"]
        prerequisite = data["prerequisite"]
        data.update(configuration="matched-windows-v3", scorer="matched-lookup-v3",
                    resume_from=resume, resume_sha256=SECOND_DIGEST, earlier_attempts={REVIEWED_STOP: STOP_DIGEST},
                    carried_cases=CARRIED, cases=remaining, max_requests=len(remaining),
                    efforts=[e for e in EFFORTS if e != "xhigh"], estimated_minutes=[20, 60],
                    prerequisite=prerequisite + ", both reviewed output stops and no later attempt",
                    comparison="Low, medium and high only. Carry the three 16K passes. Compare each window "
                               "with 16K within effort and sweep. Both xhigh stops remain failures.")
        if resume == DISPLAY_STOP:
            remaining = remaining[DISPLAY_PASSES:]
            data["earlier_attempts"][SECOND_STOP] = SECOND_DIGEST
            data.update(configuration="matched-windows-v4", resume_sha256=DISPLAY_DIGEST,
                        carried_cases=CARRIED + DISPLAY_PASSES, cases=remaining, max_requests=len(remaining),
                        estimated_minutes=[15, 45],
                        prerequisite=prerequisite + ", both output stops, the display timeout and no later attempt",
                        comparison="Low, medium and high only. Carry 11 passes. Compare each window with 16K "
                                   "within effort and sweep. Both xhigh stops remain failures.",
                        display_guidance="Run under gnome-session-inhibit --inhibit=idle to prevent automatic "
                                         "blanking. Keep the iGPU monitor awake and the XTX display-free.")
    elif resume == REVIEWED_STOP:
        # Keep the original three passes and match the new ceiling across
        # every window and both sweeps of the previously uncompleted effort.
        budgets = {e: XHIGH_OUTPUT if e == "xhigh" else occupancy.OUTPUT for e in EFFORTS}
        for spec in cases:
            options = spec["request"]["options"]
            options["num_predict"] = budgets[spec["effort"]]
            if EVALUATED + options["num_predict"] + occupancy.RESERVE > options["num_ctx"]:
                raise ValueError("Insufficient context for matched output and reserve")
        del data["output_tokens"]
        data.update(configuration="matched-windows-v2", scorer="matched-lookup-v2",
                    resume_from=resume, resume_sha256=STOP_DIGEST, carried_cases=CARRIED,
                    cases=cases[CARRIED:], max_requests=len(cases) - CARRIED,
                    output_tokens_by_effort=budgets, estimated_minutes=[35, 90],
                    prerequisite=data["prerequisite"] + ", intact reviewed output stop and no later attempt")
    return data


def verify_stop(path, digest, original, prior):
    """Revalidate the pinned attempt and separate the final length stop from its passes."""
    if not path.is_dir() or occupancy.evidence_digest(path) != digest:
        raise RuntimeError(f"Missing or changed matched-window evidence: {path}")
    saved = json.loads((path / "start.json").read_text())["plan"]
    result = json.loads((path / "result.json").read_text())
    records = result["cases"]
    specs = original["cases"][:CARRIED + 1 - len(prior)]
    if prior and (saved["resume_sha256"] != STOP_DIGEST or saved["resume_from"] != REVIEWED_STOP
                  or result["resume_from"] != REVIEWED_STOP or result["carried_cases"] != len(prior)
                  or result["attempted_this_run"] != 1 or result["resumed_at_case"] != specs[0]["label"]):
        raise RuntimeError("Unexpected matched-window resume history")
    if (any(saved[key] != original[key] for key in ("id", "cases", "configuration", "scorer",
            "model_digest", "limits", "predecessor_sha256", "required_batch", "required_microbatch"))
            or result["status"] != "failed" or result["passed"] or result["release"] != "verified"
            or result["cleanup_error"] is not None or result["result"] != summary(prior + records)
            or [c["label"] for c in records] != [s["label"] for s in specs]
            or {p.name for p in path.glob("*_dispatch.json")} != {s["label"] + "_dispatch.json" for s in specs}):
        raise RuntimeError("Unexpected matched-window stop or workload")
    for index, (spec, case) in enumerate(zip(specs, records)):
        if json.loads((path / (case["label"] + "_result.json")).read_text()) != case:
            raise RuntimeError("Inconsistent prior case evidence")
        if index < len(records) - 1:
            if case["passed"] is not True:
                raise RuntimeError("Incomplete prior matched-window pass")
            windows.verify_pass(path, spec, case)
            verify_pass(path, spec, case)
    failed = records[-1]
    allowance = specs[-1]["request"]["options"]["num_predict"]
    if (failed["passed"] or failed["answer"] or failed["release"] != "verified" or failed["cleanup_error"]
            or failed["metrics"]["done_reason"] != "length" or failed["metrics"]["eval_count"] != allowance
            or failed["output_allowance"] != allowance or failed["first_visible_seconds"] is not None
            or not failed["input_verified"] or not failed["headroom"] or failed["observed_context"] != CONTEXTS[0]
            or failed["metrics"]["prompt_eval_count"] != EVALUATED or failed["effort"] != "xhigh"):
        raise RuntimeError("Expected the reviewed xhigh output-limit stop")
    return records


def reviewed_prefix(root):
    return verify_stop(root / REVIEWED_STOP, STOP_DIGEST, plan(), [])[:-1]


def display_prefix(root, prior):
    """Only the pinned between-call timeout with no next dispatch permits this continuation."""
    path = root / DISPLAY_STOP
    if not path.is_dir() or occupancy.evidence_digest(path) != DISPLAY_DIGEST:
        raise RuntimeError(f"Missing or changed display-stop evidence: {path}")
    original = plan(resume=SECOND_STOP)
    data = windows.validate_series(path, original, lambda rows: summary(rows, original["efforts"]),
                                   verify_pass, prior)
    records = data["cases"]
    next_label = original["cases"][DISPLAY_PASSES]["label"]
    wait = json.loads((path / (next_label + "_display_wait.json")).read_text())
    dispatched = {p.name for p in path.glob("*_dispatch.json")}
    if (data["status"] != "failed" or data["passed"] or data["release"] != "verified" or data["cleanup_error"]
            or data["error"] != f"TimeoutError: Display wake deadline before {next_label}: {wait['reason']}"
            or (path / (next_label + "_display_wake.json")).exists()
            or len(records) != DISPLAY_PASSES or not all(c["passed"] is True for c in records)
            or dispatched != {c["label"] + "_dispatch.json" for c in records}):
        raise RuntimeError("Expected the reviewed display timeout before case 12 with eight released passes")
    return prior + records


def resume_prefix(root, resume):
    expected = set(RESUME_IDS[:RESUME_IDS.index(resume) + 1])
    if not root.is_dir() or {p.name for p in root.iterdir()} != expected:
        raise RuntimeError(f"Resume requires exactly the reviewed matched-window attempts: {sorted(expected)}")
    prior = reviewed_prefix(root)
    if SECOND_STOP in expected:
        verify_stop(root / SECOND_STOP, SECOND_DIGEST, plan(resume=REVIEWED_STOP), prior)
    if DISPLAY_STOP in expected:
        prior = display_prefix(root, prior)
    return prior


def parse_journal(lines, dispatch, released):
    """Match one cold chat in this boot's monotonic interval. Retain no log lines or process IDs."""
    fields = {k: [] for k in ("n_ctx", "n_batch", "n_ubatch")}
    pids, prompts, draft, statuses = set(), [], [], []
    for line in lines:
        row = json.loads(line)
        if not dispatch <= int(row["__MONOTONIC_TIMESTAMP"]) / 1e6 <= released:
            continue
        msg = row["MESSAGE"]
        pids.add(row["_PID"])
        setting = re.fullmatch(r"llama_context:\s+(n_ctx|n_batch|n_ubatch)\s+=\s+(\d+)\s*", msg)
        if setting:
            fields[setting[1]].append(int(setting[2]))
        elif "prompt eval time =" in msg:
            prompts.extend(int(v) for v in re.findall(r"/\s*(\d+) tokens", msg))
        elif "draft acceptance =" in msg:
            draft.extend((int(a), int(b)) for a, b in re.findall(r"(\d+) accepted /\s*(\d+) generated", msg))
        elif "/api/chat" in msg:
            statuses.append(bool(re.search(r'\|\s*200\s*\|.*POST\s+"/api/chat"', msg)))
    if len(pids) != 1 or statuses != [True] or len(prompts) != 1 or any(len(v) != 2 for v in fields.values()):
        raise ValueError("Missing or ambiguous target/draft and chat evidence")
    info = {**fields, "prompt_tokens": prompts[0], "draft_accepted": None, "draft_generated": None}
    if len(draft) == 1 and 0 <= draft[0][0] <= draft[0][1] and draft[0][1] > 0:
        info.update(draft_accepted=draft[0][0], draft_generated=draft[0][1])
    return info


def runtime_settings(dispatch, released, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Queue deadline before batch verification")
    result = subprocess.run(
        ["journalctl", "-u", "ollama", "-b", "0", "-q", "--no-pager", "-o", "json",
         "--output-fields=MESSAGE,_PID", "-n", "32", "--grep", JOURNAL_PATTERN],
        capture_output=True, text=True, check=True, timeout=min(1.5, remaining))
    return parse_journal(result.stdout.splitlines(), dispatch, released)


def controlled(case, expected_input=EVALUATED):
    info = case.get("runtime_settings") or {}
    metrics = case.get("metrics", {})
    if (info.get("n_ctx") != [case["requested_context"]] * 2
            or info.get("n_batch") != [BATCH] * 2 or info.get("n_ubatch") != [BATCH] * 2
            or info.get("prompt_tokens") != expected_input or metrics.get("prompt_eval_count") != expected_input):
        return False
    for phase, count in (("prompt", "prompt_eval_count"), ("generation", "eval_count")):
        duration = metrics.get("prompt_eval_duration" if phase == "prompt" else "eval_duration")
        if (type(duration) is not int or duration <= 0 or type(metrics.get(count)) is not int
                or metrics[count] <= 0 or metrics.get(phase + "_reported_tps") != metrics[count] * 1e9 / duration):
            return False
    return True


def qualify(case, released, deadline, expected_input=EVALUATED):
    """Always keep the completed case and release outcome, even if journal verification fails."""
    try:
        info = runtime_settings(case["dispatch_monotonic"], released, deadline)
        case["runtime_settings"] = info
        if time.monotonic() >= deadline:
            raise TimeoutError("Queue deadline during batch verification")
        if not controlled(case, expected_input):
            raise ValueError(f"Unmatched context, batch, input or rate evidence: {info}")
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
        case["comparison_error"] = f"Cannot verify matched settings ({type(exc).__name__})"
        if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            case["comparison_error"] += f": {exc}"
        case["passed"] = False
        case["comparison_verified"] = False
    else:
        case["comparison_verified"] = True


def summary(records, efforts=EFFORTS):
    passed = {(c["effort"], c["requested_context"], c["sweep"]) for c in records if c["passed"]}
    pairs = sum(all((effort, ctx, sweep) in passed for sweep in SWEEPS)
                for effort in efforts for ctx in CONTEXTS)
    result = dict(planned=len(SWEEPS) * len(efforts) * len(CONTEXTS), attempted=len(records),
                  passed=len(passed), exact_answers=sum(c["answer"] is True for c in records), verified_pairs=pairs)
    if "xhigh" not in efforts:
        result.update(efforts=list(efforts), xhigh_failed_attempts=2, original_four_effort_complete=False)
    return result


def verify_pass(path, spec, case):
    dispatch = json.loads((path / (case["label"] + "_dispatch.json")).read_text())
    if (case["sweep"] != spec["sweep"] or dispatch["monotonic"] != case["dispatch_monotonic"]
            or case["comparison_verified"] is not True or not controlled(case)):
        raise ValueError(f"Unmatched runtime evidence: {case['label']}")


def comparisons(records):
    """Pair only identical efforts and sweep directions with their 16K baseline."""
    groups = {(r["effort"], r["requested_context"], r["sweep"]): r for r in records if r["passed"]}
    print("Paired medians and ranges (two sweeps). Deltas are paired with 16K in the same sweep.")
    print("effort ctx prompt_tok/s gen_tok/s generated total_s delta_prompt_% delta_gen_% delta_total_s")

    def span(values):
        return f"{median(values):.2f}[{min(values):.2f},{max(values):.2f}]"

    for effort in EFFORTS:
        for ctx in CONTEXTS:
            pair = [groups.get((effort, ctx, sweep)) for sweep in SWEEPS]
            base = [groups.get((effort, CONTEXTS[0], sweep)) for sweep in SWEEPS]
            if not all(pair + base):
                continue
            pp, tg = "prompt_reported_tps", "generation_reported_tps"
            rates = [span([r["metrics"][k] for r in pair]) for k in (pp, tg, "eval_count")]
            changes = [span([100 * (r["metrics"][k] / b["metrics"][k] - 1) for r, b in zip(pair, base)])
                       for k in (pp, tg)]
            print(effort, ctx, *rates, span([r["request_seconds"] for r in pair]), *changes,
                  span([r["request_seconds"] - b["request_seconds"] for r, b in zip(pair, base)]))


def review(runs):
    root = runs / ID
    if (root / REVIEWED_STOP).is_dir():
        prefix = reviewed_prefix(root)
        print(f"Prior run {REVIEWED_STOP}: case 4 reached 2048 output tokens without a visible answer. "
              "Release verified. Three earlier passes retained.")
        if (root / SECOND_STOP).is_dir():
            verify_stop(root / SECOND_STOP, SECOND_DIGEST, plan(resume=REVIEWED_STOP), prefix)
            print(f"Prior run {SECOND_STOP}: xhigh reached 5120 tokens with no visible answer. "
                  "Release verified. The four-effort comparison remains incomplete.")
            if len(list(root.iterdir())) > 2:
                current = plan(resume=SECOND_STOP)
                if (root / DISPLAY_STOP).is_dir():
                    carried = display_prefix(root, prefix)
                    print(f"Prior run {DISPLAY_STOP}: display wake timed out before case 12. "
                          "Eleven passes retained. Case 12 was never dispatched in that attempt.")
                    if len(list(root.iterdir())) > 3:
                        prefix = carried
                        current = plan(resume=DISPLAY_STOP)
                print("Three-effort comparison only (low, medium, high).")
                return windows.review_series(runs, current, lambda rows: summary(rows, current["efforts"]),
                                             verify_pass, comparisons, prefix=prefix)
        if len(list(root.iterdir())) > 1:
            return windows.review_series(runs, plan(resume=REVIEWED_STOP), summary, verify_pass,
                                         comparisons, prefix=prefix)
    return windows.review_series(runs, plan(), summary, verify_pass, comparisons)
