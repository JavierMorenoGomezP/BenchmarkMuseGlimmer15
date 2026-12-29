"""Matched high-effort repairs at four output allowances and three allocated contexts."""
from collections import Counter
from copy import deepcopy
import inspect
import json
from statistics import median

from . import harder_repairs as repairs, programming
from . import phase03p02_occupancy as occupancy, phase03p04_matched_windows as matched
from . import phase04p01_effort as effort, phase04p01a_harder_repairs as previous

ID = "phase04p02_output"
PREVIOUS = "c2c83375c40a4c1e9f76bd1c005f9e26"
PREVIOUS_DIGEST = "8c242b0b7740b3cd082e6e6926f5c9b4a9a3a3d85236e3ace16c5e88b93c71a6"
CONTEXTS = (32768, 65536, 131072)
OUTPUTS = (4096, 8192, 12288, 16384)
CONTROL = OUTPUTS[-1]
# Counts include the chat template, verified on every high-effort call in 07a.
INPUTS = dict(timeout=635, replica=593, lease=637, itinerary=868,
              paging=582, watermark=557, transfer=630, packing=790)


def prerequisite(runs):
    previous.prerequisite(runs)
    root = runs / previous.ID
    path = root / PREVIOUS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed harder repair evidence: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PREVIOUS_DIGEST:
        raise RuntimeError("Unexpected or changed harder repair history")
    if effort.review_programming(runs, previous.plan(), previous.scorer_source(), previous.assess,
                                 previous.summary, emit=lambda *args: None):
        raise RuntimeError("Incomplete harder repair comparison")
    data = json.loads((path / "result.json").read_text())
    counts = {c["task"]: c["metrics"]["prompt_eval_count"] for c in data["cases"] if c["effort"] == "high"}
    if counts != INPUTS or "high" not in data["result"]["perfect_efforts"]:
        raise RuntimeError("High effort did not qualify on the eight matched repairs")
    return PREVIOUS


def plan(sleep=False):
    data = previous.plan(sleep)
    templates = {c["task"]: c for c in data["cases"] if c["effort"] == "high"}
    cases = []
    # Every sweep has two tasks per allowance. Each task rotates through all four.
    # Rotate and reverse the three contexts within matched task/allowance triples.
    for sweep in range(len(OUTPUTS)):
        for i, task in enumerate(INPUTS):
            cap = OUTPUTS[(i + sweep) % len(OUTPUTS)]
            start = (i + sweep) % len(CONTEXTS)
            order = CONTEXTS[start:] + CONTEXTS[:start]
            for ctx in order[::-1] if sweep % 2 else order:
                spec = deepcopy(templates[task])
                spec["request"]["options"].update(num_ctx=ctx, num_predict=cap)
                spec.update(label=f"ctx{ctx}_out{cap}_{task}", part=ID, round=sweep+1)
                cases.append(spec)
    del data["output_tokens"]
    data.update(id=ID, configuration="matched-output-v1", predecessor=PREVIOUS,
                predecessor_sha256=PREVIOUS_DIGEST, run_directory=f".local/runs/{ID}/<unique-run-id>/",
                prerequisite="Reviewed 07a with high 8/8, intact history and fresh locked admission",
                question="What is the smallest tested high-effort output allowance passing all eight repairs "
                         "at each allocated context and across all three?",
                cases=cases, efforts=["high"], contexts=list(CONTEXTS), output_allowances=list(OUTPUTS),
                control_output_tokens=CONTROL, expected_input_by_task=dict(INPUTS), max_evaluated_input=max(INPUTS.values()),
                max_requests=len(cases), estimated_minutes=[135, 270], queue_seconds=27000,
                comparison="Same eight short prompts and typed scorer as 07a. Rotate allowances across four sweeps. "
                           "Match each task's evaluated input and batch settings across all 12 conditions.",
                advance_if="Require 96 verified calls. Each qualifying window needs 8/8 at the 16384 control. "
                           "Choose the smallest allowance passing 8/8 in every window for holdout. "
                           "Continue after quality misses and exact output exhaustion only with all gates verified.")
    return data


def assess(case, prior):
    metrics = case["metrics"]
    ctx, cap = case["requested_context"], case["output_allowance"]
    count = metrics["prompt_eval_count"]
    case["input_verified"] = (ctx in CONTEXTS and cap in OUTPUTS and type(count) is int
                              and count == INPUTS[case["task"]] and count + cap + occupancy.RESERVE <= ctx)
    if not case["input_verified"]:
        raise RuntimeError("Unexpected context, allowance or evaluated prompt size for " + case["task"])
    reason, generated = metrics["done_reason"], metrics["eval_count"]
    if (reason not in ("stop", "length") or case["normal_stop"] is not (reason == "stop")
            or type(generated) is not int or not 0 < generated <= cap
            or (reason == "length" and generated != cap)):
        raise RuntimeError("Unexpected programming completion or output count")
    case["quality"] = repairs.score(case["task"], case["submission"], case["tool_calls"], generated == cap)
    case["answer"] = case["quality"]["outcome"] == "pass"


def summary(records):
    verified = [r for r in records if r.get("comparison_verified")]
    by_key = {(r["requested_context"], r["output_allowance"], r["task"]): r for r in verified}
    planned = len(CONTEXTS) * len(OUTPUTS) * len(INPUTS)
    complete = (len(verified) == len(records) == planned and
                all((ctx, cap, task) in by_key for ctx in CONTEXTS for cap in OUTPUTS for task in INPUTS))
    windows = {}
    common = set(OUTPUTS)
    for ctx in CONTEXTS:
        budgets = {}
        passing = []
        for cap in OUTPUTS:
            rows = [by_key[ctx, cap, t] for t in INPUTS if (ctx, cap, t) in by_key]
            outcomes = {r["task"]: r["quality"]["outcome"] for r in rows}
            counts = Counter(outcomes.values())
            if counts["pass"] == len(INPUTS):
                passing.append(cap)
            # Pair times only when both the measured repair and its control passed.
            deltas = []
            for row in rows:
                control = by_key.get((ctx, CONTROL, row["task"]))
                if cap != CONTROL and row["answer"] and control and control["answer"]:
                    deltas.append(row["request_seconds"] - control["request_seconds"])
            budgets[str(cap)] = dict(measured=len(rows), correct=counts["pass"], planned=len(INPUTS),
                                     outcomes=dict(counts), by_task=outcomes,
                                     median_seconds=median(r["request_seconds"] for r in rows) if rows else None,
                                     delta_vs_control_seconds=dict(n=len(deltas), median=median(deltas),
                                         minimum=min(deltas), maximum=max(deltas)) if deltas else None)
        control_passed = CONTROL in passing
        eligible = passing if complete and control_passed else []
        windows[str(ctx)] = dict(by_output=budgets, control_passed=control_passed,
                                 smallest_passing_output=min(eligible, default=None))
        common.intersection_update(eligible)
    return dict(planned=planned, attempted=len(records), verified=len(verified),
                by_context=windows, smallest_common_output=min(common, default=None))


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (programming, repairs, assess, summary, matched.controlled, matched.parse_journal))


def review(runs):
    return effort.review_programming(runs, plan(), scorer_source(), assess, summary)
