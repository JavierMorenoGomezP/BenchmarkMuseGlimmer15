"""Paired, distinct repairs per family across all four reasoning efforts."""
from collections import Counter
import inspect
from statistics import median

from . import harder_repairs as repairs, programming
from . import phase01p01_first_load as first, phase03p02_occupancy as occupancy
from . import phase03p04_matched_windows as matched, phase04p01_effort as effort

ID = "phase04p01a_harder_repairs"
PREVIOUS = "ad6eba8e21bd49bf88b54ef387791979"
PREVIOUS_DIGEST = "4be10ad65c3d4d0be71a0a3fd670948a462d8a893abc6b1f19d575b6193e66da"
CONTEXT, OUTPUT = 32768, 16384
MAX_INPUT = CONTEXT - OUTPUT - occupancy.RESERVE
EFFORTS = effort.EFFORTS
FAMILIES = {}
for name, repair in repairs.REPAIRS.items():
    FAMILIES.setdefault(repair.family, []).append(name)


def prerequisite(runs):
    effort.prerequisite(runs)
    root = runs / effort.ID
    path = root / PREVIOUS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed programming evidence: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PREVIOUS_DIGEST:
        raise RuntimeError("Unexpected or changed programming history")
    # Two xhigh length limits are valid measurements in the reviewed comparison.
    if effort.review_programming(runs, effort.plan(), effort.scorer_source(), effort.assess,
                                 effort.summary, emit=lambda *args: None):
        raise RuntimeError("Incomplete programming comparison")
    return PREVIOUS


def plan(sleep=False):
    data = effort.plan(sleep)
    cases = []
    for variant in (0, 1):
        for i, (family, tasks) in enumerate(FAMILIES.items()):
            task = tasks[variant]
            prompt = repairs.prompt(task)
            levels = EFFORTS[i:] + EFFORTS[:i]
            for level in levels[::-1] if variant else levels:
                body = first.plan()["request"]
                body["think"] = level
                body["messages"][0]["content"] = prompt
                body["options"].update(num_ctx=CONTEXT, num_predict=OUTPUT, num_batch=matched.BATCH)
                cases.append(dict(label=f"v{variant+1}_{task}_{level}", task=task, round=variant+1,
                                  effort=level, family=family, part=ID, request=body,
                                  prompt_sha256=effort.fingerprint(prompt), repeat_of=None))
    data.update(id=ID, configuration="harder-repairs-32k-v1", fixture="paired-repairs-v1",
                scorer="typed-transitions-v1", predecessor=PREVIOUS, predecessor_sha256=PREVIOUS_DIGEST,
                prerequisite="Reviewed programming comparison 48/48 verified, earlier evidence and fresh admission",
                question="Which adjacent effort solves both distinct repairs in a family the other gets wrong?",
                run_directory=f".local/runs/{ID}/<unique-run-id>/", cases=cases, families=FAMILIES,
                estimated_minutes=[45, 110], queue_seconds=9000, chat_seconds=300,
                max_requests=len(cases), output_tokens=OUTPUT, max_evaluated_input=MAX_INPUT,
                comparison="Same prompt across four efforts. Reverse effort order on the second distinct task "
                           "per family. Require two passes versus two wrong edits for a family gain or regression.",
                advance_if="Compare verified calls only. Separate output, format and prediction misses. "
                           "Continue after quality misses only with verified controls and release. "
                           "Shortlist 8/8 efforts for the output allowance study.")
    return data


def assess(case, prior):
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
    case["quality"] = repairs.score(case["task"], case["submission"], case["tool_calls"], generated == OUTPUT)
    case["answer"] = case["quality"]["outcome"] == "pass"


def _classify(a, b):
    if None in a + b:
        return "missing"
    if any(x not in ("pass", "wrong_edit", "wrong_regression") for x in a + b):
        return "limited"
    if "wrong_regression" in a + b:
        return "prediction_miss"
    if len(set(a)) > 1 or len(set(b)) > 1:
        return "mixed"
    if a[0] == b[0]:
        return "both_pass" if a[0] == "pass" else "both_miss"
    return "gains" if b[0] == "pass" else "regressions"


def summary(records):
    verified = [c for c in records if c.get("comparison_verified")]
    outcomes = {task: {} for task in repairs.REPAIRS}
    times = {}
    for c in verified:
        task, level = c["task"], c["effort"]
        outcomes[task][level] = c["quality"]["outcome"]
        times[task, level] = c["request_seconds"]
    levels = {}
    for level in EFFORTS:
        counts = Counter(row[level] for row in outcomes.values() if level in row)
        durations = [seconds for (_, e), seconds in times.items() if e == level]
        levels[level] = dict(correct=counts["pass"], measured=len(durations), planned=len(outcomes),
                             outcomes=dict(counts), median_seconds=median(durations) if durations else None)
    pairs = {}
    for lower, higher in zip(EFFORTS, EFFORTS[1:]):
        groups = {k: [] for k in ("gains", "regressions", "both_pass", "both_miss", "mixed",
                                  "prediction_miss", "limited", "missing")}
        for family, tasks in FAMILIES.items():
            a, b = ([outcomes[t].get(e) for t in tasks] for e in (lower, higher))
            groups[_classify(a, b)].append(family)
        deltas = [times[t, higher] - times[t, lower] for t, row in outcomes.items()
                  if row.get(lower) == row.get(higher) == "pass"]
        groups["both_pass_delta_seconds"] = (dict(n=len(deltas), median=median(deltas), minimum=min(deltas),
                                                  maximum=max(deltas)) if deltas else None)
        pairs[lower + "_to_" + higher] = groups
    planned = len(outcomes) * len(EFFORTS)
    perfect = [e for e, v in levels.items() if v["correct"] == v["planned"]] if len(verified) == planned else []
    return dict(planned=planned, attempted=len(records), verified=len(verified), by_effort=levels,
                adjacent=pairs, by_task=outcomes, perfect_efforts=perfect)


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (programming, repairs, assess, _classify, summary, matched.controlled, matched.parse_journal))


def review(runs):
    return effort.review_programming(runs, plan(), scorer_source(), assess, summary)
