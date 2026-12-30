"""Paired programming repairs across four requested reasoning efforts."""
from collections import Counter
import hashlib
import inspect
import json
from statistics import median

from . import desktop, policy, programming
from .reporting import programming_report
from . import phase01p01_first_load as first, phase03p02_occupancy as occupancy
from . import phase03p03_windows as windows, phase03p04_matched_windows as matched

ID = "phase04p01_effort"
PASS = "36cb9d16d44c49cf9b8a786a99c7b8a4"
PASS_DIGEST = "eca16d4b452137d662b4349317e9a2fd0dd7c2403bb88fafd5d37f0e02bb92d2"
EFFORTS = ("low", "medium", "high", "xhigh")
CONTEXT, OUTPUT = 16384, 8192
MAX_INPUT = CONTEXT - OUTPUT - occupancy.RESERVE
ROUNDS = (1, 2)
TASKS = tuple(programming.TASKS)


def prerequisite(runs):
    matched.prerequisite(runs)
    root = runs / matched.ID
    path = root / PASS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed matched-window evidence: {path}")
    if {p.name for p in root.iterdir()} != {*matched.RESUME_IDS, PASS} or occupancy.evidence_digest(path) != PASS_DIGEST:
        raise RuntimeError("Unexpected or changed matched-window history")
    prior = matched.reviewed_prefix(root)
    matched.verify_stop(root / matched.SECOND_STOP, matched.SECOND_DIGEST, matched.plan(resume=matched.REVIEWED_STOP), prior)
    prior = matched.display_prefix(root, prior)
    previous = matched.plan(resume=matched.DISPLAY_STOP)
    data = windows.validate_series(path, previous, lambda rows: matched.summary(rows, previous["efforts"]),
                                   matched.verify_pass, prior)
    if data["passed"] is not True or data["result"]["passed"] != 30 or data["result"]["verified_pairs"] != 15:
        raise RuntimeError("Matched-window comparison incomplete")
    return PASS


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (programming, assess, summary, matched.controlled, matched.parse_journal))


def plan(sleep=False):
    data = windows.plan(sleep)
    del data["input_tolerance_percent"]
    data["stop_on"].remove("wrong integer")
    data["stop_on"].append("invalid completion, unmatched input counts or missing runtime controls")
    cases = []
    # Reverse the complete order on the second pass so each pair sees both orders.
    order = [(task, level) for i, task in enumerate(TASKS)
             for level in EFFORTS[i % 4:] + EFFORTS[:i % 4]]
    for repeat, schedule in zip(ROUNDS, (order, order[::-1])):
        for task, level in schedule:
            prompt = programming.prompt(task)
            body = first.plan()["request"]
            body["think"] = level
            body["messages"][0]["content"] = prompt
            body["options"].update(num_ctx=CONTEXT, num_predict=OUTPUT, num_batch=matched.BATCH)
            cases.append(dict(label=f"r{repeat}_{task}_{level}", task=task, round=repeat, effort=level,
                              family=programming.TASKS[task].family, part=ID, request=body,
                              prompt_sha256=fingerprint(prompt), repeat_of=f"r1_{task}_{level}" if repeat == 2 else None))
    data.update(id=ID, configuration="programming-effort-v1", fixture="python-repairs-v1",
                scorer="typed-expressions-v1", predecessor=PASS, predecessor_sha256=PASS_DIGEST,
                prerequisite="Reviewed matched windows 30/30, all earlier evidence and fresh locked admission",
                question="Which adjacent efforts repeatedly fix a programming task the other misses?",
                run_directory=f".local/runs/{ID}/<unique-run-id>/", cases=cases, efforts=list(EFFORTS),
                estimated_minutes=[45, 100], queue_seconds=7200, max_requests=len(cases), output_tokens=OUTPUT,
                max_evaluated_input=MAX_INPUT, required_batch=matched.BATCH, required_microbatch=matched.BATCH,
                comparison="Same six prompts twice per effort. Report gains and regressions in both rounds. "
                           "Count malformed answers and output exhaustion separately from semantic errors.",
                advance_if="Compare only verified measurements. Require 12/12 correct for a candidate. "
                           "Keep measuring after quality misses or verified output exhaustion only.",
                display_guidance="Use gnome-session-inhibit --inhibit=idle and keep the iGPU display active.")
    return data


def assess(case, prior):
    """Treat terminal budget exhaustion as an observed quality limit, never an edit failure."""
    metrics = case["metrics"]
    count, generated = metrics["prompt_eval_count"], metrics["eval_count"]
    case["input_verified"] = (type(count) is int and 0 < count <= MAX_INPUT and
                              all(c["metrics"]["prompt_eval_count"] == count for c in prior if c["task"] == case["task"]))
    if not case["input_verified"]:
        raise RuntimeError("Invalid or unmatched evaluated input for " + case["task"])
    reason = metrics["done_reason"]
    if (reason not in ("stop", "length") or case["normal_stop"] is not (reason == "stop")
            or type(generated) is not int or not 0 < generated <= OUTPUT
            or (reason == "length" and generated != OUTPUT)):
        raise RuntimeError("Unexpected programming completion or output count")
    case["quality"] = programming.score(case["task"], case["submission"], case["tool_calls"], generated == OUTPUT)
    case["answer"] = case["quality"]["outcome"] == "pass"


def summary(records):
    verified = [c for c in records if c.get("comparison_verified")]
    by_key = {(c["task"], c["effort"], c["round"]): c["quality"]["outcome"] for c in verified}
    times = {(c["task"], c["effort"], c["round"]): c["request_seconds"] for c in verified}
    levels = {}
    for effort in EFFORTS:
        rows = [c for c in verified if c["effort"] == effort]
        counts = Counter(c["quality"]["outcome"] for c in rows)
        levels[effort] = dict(correct=counts["pass"], measured=len(rows), planned=len(TASKS)*len(ROUNDS),
                              outcomes=dict(counts), median_seconds=median(c["request_seconds"] for c in rows) if rows else None)
    pairs = {}
    for lower, higher in zip(EFFORTS, EFFORTS[1:]):
        groups = {k: [] for k in ("gains", "regressions", "both_pass", "both_miss", "mixed",
                                  "regression_answer_difference", "limited", "missing")}
        for task in TASKS:
            a, b = ([by_key.get((task, effort, r)) for r in ROUNDS] for effort in (lower, higher))
            if None in a + b:
                group = "missing"
            elif any(x not in ("pass", "wrong_edit", "wrong_regression") for x in a + b):
                group = "limited"
            elif len(set(x == "pass" for x in a)) > 1 or len(set(x == "pass" for x in b)) > 1:
                group = "mixed"
            elif "wrong_regression" in a + b and "pass" in a + b:
                group = "regression_answer_difference"
            elif a[0] == "pass":
                group = "both_pass" if b[0] == "pass" else "regressions"
            else:
                group = "gains" if b[0] == "pass" else "both_miss"
            groups[group].append(task)
        deltas = [times[task, higher, r] - times[task, lower, r] for task in groups["both_pass"] for r in ROUNDS]
        groups["both_pass_delta_seconds"] = (dict(n=len(deltas), median=median(deltas), minimum=min(deltas),
                                                  maximum=max(deltas)) if deltas else None)
        pairs[lower + "_to_" + higher] = groups
    planned = len(TASKS)*len(ROUNDS)*len(EFFORTS)
    qualified = [e for e, v in levels.items() if v["correct"] == v["planned"]] if len(verified) == planned else []
    return dict(planned=planned, attempted=len(records), verified=len(verified), by_effort=levels,
                adjacent=pairs, perfect_efforts=qualified)


def review(runs):
    return review_programming(runs, plan(), scorer_source(), assess, summary)


def review_programming(runs, current, source, assess_case, summarize, emit=print):
    return review_comparison(runs, current, source, assess_case,
                             lambda path, inventory, rows: summarize(rows), programming_report,
                             ("task", "family", "round"), emit)


def review_comparison(runs, current, source, assess_case, recompute, reporter, fields, emit=print):
    """Check cold measurement evidence and rescore before reporting a comparison."""
    root = runs / current["id"]
    paths = list(root.glob("*"))
    if len(paths) != 1:
        raise ValueError(f"Expected one comparison run under {root}")
    path, = paths
    start = json.loads((path / "start.json").read_text())
    saved = start["plan"]
    # Preserve the exact cooling contract of the four pre-change evidence sets.
    if path.name in {"ad6eba8e21bd49bf88b54ef387791979", "c2c83375c40a4c1e9f76bd1c005f9e26",
                      "ba69a164fd4d45a693dbb37211243f19", "630dfb8942b743489b2609978197ee92"}:
        current = dict(current, cooling_checks_seconds=list(policy.ADMISSION_CHECKS),
                       cooling="Hottest required sensor <60 C early or <=70 C at 120 s")
    if (any(saved[key] != value for key, value in current.items() if key not in ("mode", "live_enabled", "shutdown"))
            or start["scorer_sha256"] != fingerprint(source)
            or start["prompt_sha256"] != fingerprint(json.dumps(current["cases"], sort_keys=True))):
        raise ValueError("Unexpected comparison plan, fixtures or scorer")
    windows.check_service(start["inventory"])
    data = json.loads((path / "result.json").read_text())
    rows = data["cases"]
    if not (path / "samples.jsonl").stat().st_size or len(rows) > current["max_requests"]:
        raise ValueError("Invalid comparison history")
    emit(path)
    emit("case outcome prompt generated load_s visible_s total_s prompt_tok/s gen_tok/s min_free_GiB release")
    for i, (spec, case) in enumerate(zip(current["cases"], rows)):
        label = spec["label"]
        context = spec["request"]["options"]["num_ctx"]
        if (case != json.loads((path / (label + "_result.json")).read_text())
                or any(case[k] != spec[k] for k in ("label", "part", "effort", "prompt_sha256", "repeat_of", *fields))):
            raise ValueError(f"Inconsistent comparison case: {label}")
        metrics = case.get("metrics", {})
        free = case.get("min_free_vram_bytes")
        if case["comparison_verified"]:
            dispatch = json.loads((path / (label + "_dispatch.json")).read_text())
            response = json.loads((path / (label + "_response.json")).read_text())
            scored = dict(case)
            assess_case(scored, rows[:i])
            if (any(case[k] != response[k] for k in ("label", "submission", "tool_calls", "metrics", "quality",
                    "answer", "input_verified", "hardware", "output_allowance", "dispatch_monotonic", "normal_stop",
                    "load_seconds", "first_visible_seconds", "request_seconds", "observed_context"))
                    or dispatch["label"] != label or dispatch["monotonic"] != case["dispatch_monotonic"]
                    or dispatch["prompt_sha256"] != spec["prompt_sha256"] or dispatch["max_requests"] != 1
                    or dispatch["requested_context"] != context or case["requested_context"] != context
                    or case["observed_context"] != context or case["output_allowance"] != spec["request"]["options"]["num_predict"]
                    or case["quality"] != scored["quality"] or case["answer"] is not scored["answer"]
                    or case["passed"] is not scored["answer"] or not case["input_verified"] or not case["hardware"]
                    or not desktop.finite(free) or free <= policy.ADVANCE_FREE_VRAM_BYTES or not case["headroom"]
                    or case["release"] != "verified" or case["cleanup_error"] or case.get("error")
                    or not matched.controlled(case, metrics["prompt_eval_count"])):
                raise ValueError(f"Unverified comparison result: {label}")
        elif i < len(rows) - 1 or case["passed"]:
            raise ValueError("Unverified call before continued execution")
        emit(label, case.get("quality", {}).get("outcome", "unmeasured"),
              metrics.get("prompt_eval_count"), metrics.get("eval_count"), case.get("load_seconds"),
              case.get("first_visible_seconds"), case.get("request_seconds"),
              metrics.get("prompt_reported_tps"), metrics.get("generation_reported_tps"),
              round(free / desktop.GIB, 3) if free is not None else None, case["release"])
        if case["comparison_verified"] and case["quality"].get("counterexamples"):
            emit("  counterexamples", json.dumps(scored["quality"]["counterexamples"]))
    result = recompute(path, start["inventory"], rows)
    complete = len(rows) == result["planned"] and all(c["comparison_verified"] for c in rows)
    if (data["result"] != result or data["comparison_verified"] is not complete
            or data["passed"] is not (complete and all(c["answer"] for c in rows) and data["status"] == "completed")
            or (data["status"] == "completed" and (not complete or data["release"] != "verified"
                or data["error"] or data["cleanup_error"] or not data["hardware"] or not data["headroom"]
                or not data["input_verified"] or data["answer"] is not all(c["answer"] for c in rows)
                or {p.name for p in path.glob("*_dispatch.json")} != {c["label"] + "_dispatch.json" for c in rows}))):
        raise ValueError("Inconsistent comparison summary")
    for pair, groups in data["result"].get("adjacent", {}).items():
        for outcome in ("gains", "regressions"):
            if groups[outcome]:
                emit(pair.replace("_", " "), outcome, ", ".join(groups[outcome]))
    emit(reporter(current, data, path))
    return 0 if complete and data["status"] == "completed" else 2
