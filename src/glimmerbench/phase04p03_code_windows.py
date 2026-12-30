"""Paired cold repairs with a fixed output allowance and varying project sizes."""
import inspect
from itertools import combinations, cycle, permutations
from statistics import median

from . import desktop, programming, project_repairs as repairs
from . import phase01p01_first_load as first, phase03p02_occupancy as occupancy
from . import phase03p03_windows as windows, phase03p04_matched_windows as matched
from . import phase04p01_effort as effort, phase06p01a_retrieval as previous

ID = "phase04p03_code_windows"
PREVIOUS = "23ac65537d1d48918144ee13e3f9b950"
PREVIOUS_DIGEST = "71543d57f272628ba71df3603148a3795b29cc0d21b6232c8f5d7f253a9ddfb8"
MATRIX = {12: (32, 64, 128), 40: (64, 128), 88: (128,)}
SECONDS = {12: 420, 40: 480, 88: 600}
OUTPUT = 16384
FIELDS = ("task", "target_input", "chat_seconds")


def prerequisite(runs):
    previous.prerequisite(runs)
    root = runs / previous.ID
    path = root / PREVIOUS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed retrieval evidence: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PREVIOUS_DIGEST:
        raise RuntimeError("Unexpected or changed retrieval history")
    if previous.review(runs, emit=lambda *args: None) != 0:
        raise RuntimeError("Incomplete retrieval comparison")
    return PREVIOUS


def input_ceiling(target):
    return target * (100 + occupancy.TOLERANCE_PERCENT) // 100


def make_case(task, target, context):
    k = target // 1024
    if (task not in repairs.PROJECTS or target != k*1024 or context % 1024
            or context//1024 not in MATRIX.get(k, ())
            or input_ceiling(target) + OUTPUT + occupancy.RESERVE > context):
        raise ValueError("Invalid project repair dimensions")
    body = first.plan()["request"]
    del body["messages"]
    body.update(think="high", shift=False)
    body["options"].update(num_ctx=context, num_batch=matched.BATCH, num_predict=OUTPUT, draft_num_predict=4)
    return dict(label=f"in{k:03d}k_ctx{context//1024:03d}k_{task}", part=ID, repeat_of=None,
                task=task, target_input=target, effort="high", request=body, chat_seconds=SECONDS[k],
                prompt_sha256=effort.fingerprint(repairs.prompt(task, target)))


def plan(sleep=False):
    data = windows.plan(sleep)
    cases = []
    for k, contexts in MATRIX.items():
        # Six tasks cover all six orders at 12K and alternate the first window at 40K.
        for task, order in zip(repairs.PROJECTS, cycle(permutations(contexts))):
            cases.extend(make_case(task, k*1024, ctx*1024) for ctx in order)
    data["stop_on"].remove("wrong integer")
    data["stop_on"].append("invalid completion, unmatched input counts or missing runtime controls")
    data.update(id=ID, fixture="project-v1", configuration="code-windows-v1", scorer="project-v1",
                question="Which window preserves correct multi-file repairs as more code is included?",
                prerequisite="Reviewed retrieval comparison, intact history and fresh locked idle admission",
                predecessor=PREVIOUS, predecessor_sha256=PREVIOUS_DIGEST,
                run_directory=f".local/runs/{ID}/<unique-run-id>/", cases=cases,
                contexts=[k*1024 for k in MATRIX[12]], efforts=["high"], max_requests=len(cases),
                estimated_minutes=[90, 210], estimated_seconds=9000, queue_seconds=12600,
                chat_seconds=max(SECONDS.values()), required_batch=matched.BATCH, required_microbatch=matched.BATCH,
                output_tokens=OUTPUT, max_evaluated_input=input_ceiling(max(MATRIX)*1024),
                prompt_recipe="Six seeded projects, identical across windows at each size. Expand unrelated plugins "
                              "while retaining the contract, policy, two modules and two prediction inputs.",
                comparison="Require every typed behavior check and both predictions. Compare paired outcomes and "
                           "latency on common successes. The 88K input tests only the 128K window.",
                advance_if="Continue after quality misses only with verified runtime, input, resources and release.")
    return data


def request(spec):
    task, target = spec["task"], spec["target_input"]
    if spec != make_case(task, target, spec["request"]["options"]["num_ctx"]):
        raise RuntimeError("Code window case changed before dispatch")
    return dict(spec["request"], messages=[dict(role="user", content=repairs.prompt(task, target))])


def assess(case, prior):
    task, target = case["task"], case["target_input"]
    spec = make_case(task, target, case["requested_context"])
    if (case["output_allowance"] != OUTPUT or case["prompt_sha256"] != spec["prompt_sha256"]
            or case["effort"] != spec["effort"]):
        raise RuntimeError("Project settings changed")
    metrics = case["metrics"]
    count = metrics["prompt_eval_count"]
    if (type(count) is not int or abs(count-target)*100 > occupancy.TOLERANCE_PERCENT*target
            or count + OUTPUT + occupancy.RESERVE > case["requested_context"]
            or any(r["metrics"]["prompt_eval_count"] != count for r in prior
                   if r["target_input"] == target and r["task"] == task)):
        raise RuntimeError(f"Unverified project input for {task}: {target} requested, {count} evaluated")
    case["input_verified"] = True
    generated, reason = metrics["eval_count"], metrics["done_reason"]
    if (type(generated) is not int or not 0 < generated <= OUTPUT or reason not in ("stop", "length")
            or case["normal_stop"] is not (reason == "stop") or (reason == "length" and generated != OUTPUT)):
        raise RuntimeError("Invalid project completion or generation count")
    case["quality"] = repairs.score(task, case["submission"], case["tool_calls"], generated == OUTPUT)
    case["answer"] = case["quality"]["outcome"] == "pass"


def summary(records):
    verified = [r for r in records if r["comparison_verified"]]
    groups, pairs = [], []
    for k, contexts in MATRIX.items():
        by_window = {}
        for ctx in contexts:
            rows = {r["task"]: r for r in verified
                    if r["target_input"] == k*1024 and r["requested_context"] == ctx*1024}
            by_window[ctx] = rows
            if rows:
                values = rows.values()
                groups.append(dict(input_k=k, context_k=ctx, verified=len(rows),
                                   correct=sum(r["answer"] for r in values),
                                   outcomes={t: r["quality"]["outcome"] for t, r in rows.items()},
                                   median_seconds=median(r["request_seconds"] for r in values),
                                   prompt_tps=median(r["metrics"]["prompt_reported_tps"] for r in values),
                                   generation_tps=median(r["metrics"]["generation_reported_tps"] for r in values),
                                   min_free_gib=min(r["min_free_vram_bytes"] for r in values)/desktop.GIB))
        for small, large in combinations(contexts, 2):
            a, b = by_window[small], by_window[large]
            common = sorted(a.keys() & b.keys())
            if not common:
                continue
            deltas = [b[t]["request_seconds"] - a[t]["request_seconds"] for t in common
                      if a[t]["answer"] and b[t]["answer"]]
            pairs.append(dict(input_k=k, small_k=small, large_k=large, matched=len(common),
                              gains=[t for t in common if b[t]["answer"] and not a[t]["answer"]],
                              losses=[t for t in common if a[t]["answer"] and not b[t]["answer"]],
                              both_correct=len(deltas), median_delta_seconds=median(deltas) if deltas else None,
                              delta_range_seconds=[min(deltas), max(deltas)] if deltas else None))
    return dict(planned=sum(map(len, MATRIX.values()))*len(repairs.PROJECTS), attempted=len(records),
                verified=len(verified), correct=sum(r["answer"] for r in verified), groups=groups, pairs=pairs)


def report(plan, data, path):
    result = data["result"]
    lines = [f'\n{ID} | {data["status"].upper()} | Release {data["release"]}',
             f'{result["verified"]}/{result["planned"]} verified | {result["correct"]} correct',
             "Input   Window   Correct   Median   Prompt/s   Gen/s   Min free VRAM"]
    for row in result["groups"]:
        lines.append(f'{row["input_k"]:>4}K   {row["context_k"]:>5}K   {row["correct"]}/{row["verified"]}'
                     f'     {row["median_seconds"]:>6.1f}s   {row["prompt_tps"]:>7.1f}   '
                     f'{row["generation_tps"]:>5.1f}   {row["min_free_gib"]:.2f} GiB')
        misses = [f"{t} {outcome}" for t, outcome in row["outcomes"].items() if outcome != "pass"]
        if misses:
            lines.append("       " + ", ".join(misses))
    if result["pairs"]:
        lines.append("Larger minus smaller window | median time difference on common successes")
    for p in result["pairs"]:
        delta = p["median_delta_seconds"]
        timing = f"{delta:+.1f}s" if delta is not None else "n/a"
        lines.append(f'{p["input_k"]}K input, {p["small_k"]}K to {p["large_k"]}K | '
                     f'{len(p["gains"])} gains, {len(p["losses"])} losses | {timing} (n={p["both_correct"]})')
    lines.extend(e for e in (data["error"], data["cleanup_error"]) if e)
    lines.append(f'Full results  {path / "result.json"}')
    return "\n".join(lines)


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (programming, repairs, input_ceiling, make_case, assess, summary, matched.controlled, matched.parse_journal))


def review(runs):
    return effort.review_comparison(runs, plan(), scorer_source(), assess,
                                    lambda path, inventory, rows: summary(rows), report, FIELDS)
