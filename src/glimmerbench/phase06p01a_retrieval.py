"""Fresh middle lookups at fixed context with four paired budget controls."""
from collections import Counter
from functools import lru_cache
import hashlib
import inspect
import json
from statistics import median

from . import phase01p01_first_load as first, phase03p02_occupancy as occupancy
from . import phase03p03_windows as windows, phase03p04_matched_windows as matched
from . import phase04p01_effort as effort, phase06p01_expansion as previous

ID = "phase06p01a_retrieval"
PREVIOUS = "630dfb8942b743489b2609978197ee92"
PREVIOUS_DIGEST = "62e25caf331c707deb941fc89f0163d0e6fcc2df4aaa5424adcf15da7eb8a979"
CONTEXT = 131072
FIXED = 24576
MATRIX = {
    16: ("xhigh",),
    32: ("high", "xhigh"),
    64: ("medium", "high", "xhigh"),
    80: ("low", "medium", "high"),
    96: ("low", "medium", "high"),
    102: ("low",),
}
VARIANTS = (1, 2, 3)
# Alternate which allowance comes first. Choose the pairs before seeing any answers.
PAIRS = ((32, "xhigh"), (64, "xhigh"), (80, "high"), (96, "high"))
FIELDS = ("target_input", "variant", "budget", "position", "chat_seconds")


def prerequisite(runs):
    previous.prerequisite(runs)
    root = runs / previous.ID
    path = root / PREVIOUS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed expansion evidence: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PREVIOUS_DIGEST:
        raise RuntimeError("Unexpected or changed expansion history")
    # This pinned run stopped before 512K prefill completed. Never credit that call.
    data = json.loads((path / "result.json").read_text())
    if (data["status"] != "failed" or data["release"] != "unverified"
            or data["result"]["verified"] != 24 or data["result"]["attempted"] != 25
            or data["cases"][-1]["label"] != "ctx524288_fill25_low"
            or data["result"]["million_gate"] is not None):
        raise RuntimeError("Unexpected expansion stop")
    previous.review(runs, emit=lambda *args: None)  # A reviewed stop returns 2, corruption raises.
    return PREVIOUS


@lru_cache(maxsize=18)
def fixture(target, variant):
    """Fixed-width pairs as in lookup-v1, with distinct keys and values per variant."""
    if target not in {k*1024 for k in MATRIX} or variant not in VARIANTS:
        raise ValueError("Unknown retrieval fixture")
    count = round((target - 182) / 7)
    seed = f"lookup-v2:7900:{target}:{variant}".encode()
    offset = int.from_bytes(hashlib.sha256(seed).digest()[:4], "big")
    lines = []
    for i in range(count):
        key = 100000 + (i * 7919 + offset) % 400000
        digest = hashlib.sha256(seed + b":" + str(i).encode()).digest()
        value = 500000 + int.from_bytes(digest[:4], "big") % 500000
        lines.append(f"{key}: {value},\n")
        if i == count // 2:
            query, answer = key, str(value)
    prompt = ("Python 3. Look up the exact value printed by this code. Answer with the integer alone.\n"
              "values = {\n" + "".join(lines) + f"}}\nprint(values[{query}])")
    return prompt, answer


def allowance(target, budget):
    available = previous.output_allowance(CONTEXT, target)
    if budget == "dynamic":
        return available
    if budget == "fixed" and FIXED <= available:
        return FIXED
    raise ValueError("Invalid retrieval allowance")


def make_case(k, level, variant, budget):
    target = k * 1024
    prompt, answer = fixture(target, variant)
    cap = allowance(target, budget)
    body = first.plan()["request"]
    del body["messages"]
    body["think"] = level
    body["options"].update(num_ctx=CONTEXT, num_predict=cap, num_batch=matched.BATCH)
    return dict(label=f"in{k:03d}k_v{variant}_{level}_{budget}", part=ID, repeat_of=None,
                target_input=target, position="middle", variant=variant, budget=budget, effort=level,
                request=body, expected_visible=answer, prompt_sha256=effort.fingerprint(prompt),
                chat_seconds=previous.call_deadline_seconds(target, cap))


def plan(sleep=False):
    data = windows.plan(sleep)
    del data["output_tokens"]
    cases = []
    for k, levels in MATRIX.items():
        for variant in VARIANTS:
            start = (variant-1) % len(levels)
            for level in levels[start:] + levels[:start]:
                budgets = ["dynamic"]
                if variant == 2 and (k, level) in PAIRS:
                    budgets.insert(PAIRS.index((k, level)) % 2, "fixed")
                cases.extend(make_case(k, level, variant, budget) for budget in budgets)
    data["stop_on"].remove("wrong integer")
    data["stop_on"].append("invalid completion, unmatched input counts or missing runtime controls")
    data.update(id=ID, fixture="lookup-v2", configuration="retrieval-v1", scorer="retrieval-v1",
                question="How consistently does each effort retrieve a middle value, and does extra output help?",
                prerequisite="Reviewed expansion stop and recovery, intact history and fresh locked idle admission",
                predecessor=PREVIOUS, predecessor_sha256=PREVIOUS_DIGEST,
                run_directory=f".local/runs/{ID}/<unique-run-id>/", cases=cases,
                contexts=[CONTEXT], efforts=list(occupancy.EFFORTS), max_requests=len(cases),
                estimated_minutes=[100, 240], estimated_seconds=11400,
                queue_seconds=43200, chat_seconds=max(c["chat_seconds"] for c in cases),
                required_batch=matched.BATCH, required_microbatch=matched.BATCH, input_tolerance_percent=0.1,
                max_evaluated_input=previous.input_ceiling(max(MATRIX)*1024),
                output_policy="39 dynamic cases use 131072 minus the upper input tolerance and 512 reserve. "
                              "Four matching controls use 24576. Both include reasoning.",
                deadline_policy="300 s plus maximum input at 200 tokens/s and allowance at 60 tokens/s, rounded up.",
                prompt_recipe="Three seeded lookup-v2 dictionaries per target, same middle query across efforts and caps.",
                comparison="Score exact integers per size and effort. Report fixed controls separately with matched times.",
                advance_if="Continue after quality misses only with verified runtime, input, resources and release.")
    return data


def request(spec):
    target = spec["target_input"]
    prompt, _ = fixture(target, spec["variant"])
    if spec != make_case(target//1024, spec["effort"], spec["variant"], spec["budget"]):
        raise RuntimeError("Retrieval case changed before dispatch")
    return dict(spec["request"], messages=[dict(role="user", content=prompt)])


def assess(case, prior):
    metrics = case["metrics"]
    target, variant = case["target_input"], case["variant"]
    cap = allowance(target, case["budget"])
    prompt, expected = fixture(target, variant)
    if (case["output_allowance"] != cap or case["requested_context"] != CONTEXT
            or case["prompt_sha256"] != effort.fingerprint(prompt)):
        raise RuntimeError("Retrieval allowance, context or prompt changed")
    count = metrics["prompt_eval_count"]
    if (type(count) is not int or abs(count-target)*1000 > target
            or count + cap + occupancy.RESERVE > CONTEXT
            or any(r["metrics"]["prompt_eval_count"] != count for r in prior if r["target_input"] == target)):
        raise RuntimeError(f"Unverified retrieval input: {target} requested, {count} evaluated")
    case["input_verified"] = True
    generated, reason = metrics["eval_count"], metrics["done_reason"]
    if (type(generated) is not int or not 0 < generated <= cap or reason not in ("stop", "length")
            or case["normal_stop"] is not (reason == "stop")):
        raise RuntimeError("Invalid retrieval completion or generation count")
    if reason == "length" and generated < cap:
        raise RuntimeError(f"Early runtime length stop: {generated} generated, {cap} requested")
    if generated == cap:
        outcome = "length"
    elif case["tool_calls"]:
        outcome = "tool_call"
    elif (case["submission"] or "").strip() == expected:
        outcome = "pass"
    else:
        outcome = "wrong_answer"
    case["quality"] = dict(outcome=outcome)
    case["answer"] = outcome == "pass"


def summary(records):
    verified = [r for r in records if r["comparison_verified"]]
    groups, pairs = [], []
    for k, levels in MATRIX.items():
        for level in levels:
            rows = [r for r in verified if r["target_input"] == k*1024 and r["effort"] == level]
            primary = [r for r in rows if r["budget"] == "dynamic"]
            if primary:
                groups.append(dict(input_k=k, effort=level, verified=len(primary),
                                   evaluated=primary[0]["metrics"]["prompt_eval_count"],
                                   outcomes=dict(Counter(r["quality"]["outcome"] for r in primary)),
                                   median_seconds=median(r["request_seconds"] for r in primary)))
            if (k, level) in PAIRS:
                pair = {r["budget"]: dict(outcome=r["quality"]["outcome"], seconds=r["request_seconds"],
                                           generated=r["metrics"]["eval_count"], allowance=r["output_allowance"])
                        for r in rows if r["variant"] == 2}
                if pair:
                    pairs.append(dict(input_k=k, effort=level, results=pair))
    return dict(planned=sum(map(len, MATRIX.values()))*len(VARIANTS)+len(PAIRS), attempted=len(records),
                verified=len(verified), correct=sum(r["answer"] for r in verified), groups=groups, pairs=pairs)


def report(plan, data, path):
    result = data["result"]
    lines = [f'\n{ID} | {data["status"].upper()} | Release {data["release"]}',
             f'{result["verified"]}/{result["planned"]} verified | {result["correct"]} correct including controls',
             "Dynamic    Input   Effort    Correct   Limits   Median"]
    for row in result["groups"]:
        counts = row["outcomes"]
        lines.append(f'{row["input_k"]:>4}K   {row["evaluated"]:>7,}   {row["effort"]:<7}'
                     f'  {counts.get("pass",0)}/{row["verified"]}       {counts.get("length",0)}'
                     f'      {row["median_seconds"]:.1f}s')
    if result["pairs"]:
        lines.append("Matched controls | outcome, generated/allowed tokens, time")
        for pair in result["pairs"]:
            cells = []
            for budget in ("dynamic", "fixed"):
                r = pair["results"].get(budget)
                detail = f'{r["outcome"]} {r["generated"]:,}/{r["allowance"]:,} {r["seconds"]:.1f}s' if r else "pending"
                cells.append(f"{budget} {detail}")
            lines.append(f'{pair["input_k"]}K {pair["effort"]} | ' + " | ".join(cells))
    lines.extend(e for e in (data["error"], data["cleanup_error"]) if e)
    lines.append(f'Full results  {path / "result.json"}')
    return "\n".join(lines)


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (fixture, previous.input_ceiling, previous.output_allowance, allowance, assess, summary,
                    matched.controlled, matched.parse_journal))


def review(runs, emit=print):
    return effort.review_comparison(runs, plan(), scorer_source(), assess,
                                    lambda path, inventory, rows: summary(rows), report, FIELDS, emit)
