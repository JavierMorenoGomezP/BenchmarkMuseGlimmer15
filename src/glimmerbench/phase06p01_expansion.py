"""Measured occupancy at 192K through 512K with conditional 1M admission."""
from collections import Counter
from functools import lru_cache
import inspect
import json
from statistics import median

from . import desktop, policy, phase01p01_first_load as first, phase03p02_occupancy as occupancy
from . import phase03p03_windows as windows, phase03p04_matched_windows as matched
from . import phase04p01_effort as effort, phase04p02_output as previous

ID = "phase06p01_expansion"
PREVIOUS = "ba69a164fd4d45a693dbb37211243f19"
PREVIOUS_DIGEST = "7630b08415adae55dcc1ef7dc4ccf7c1f9422bcb2450a407b6aa6d8660b1396a"
CONTEXTS = (196608, 262144, 524288, 1048576)
MILLION = CONTEXTS[-1]
FILLS = (25, 50, 75)
EFFORTS = occupancy.EFFORTS
BASE_CALLS = 3 * len(FILLS) * len(EFFORTS)
MAX_CALLS = 4 * len(FILLS) * len(EFFORTS)
RAM_FLOOR = 6 * desktop.GIB


def prerequisite(runs):
    previous.prerequisite(runs)
    root = runs / previous.ID
    path = root / PREVIOUS
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed output evidence: {path}")
    if set(root.iterdir()) != {path} or occupancy.evidence_digest(path) != PREVIOUS_DIGEST:
        raise RuntimeError("Unexpected or changed output history")
    if effort.review_programming(runs, previous.plan(), previous.scorer_source(), previous.assess,
                                 previous.summary, emit=lambda *args: None):
        raise RuntimeError("Incomplete output comparison")
    return PREVIOUS


def check_service(inventory):
    windows.check_service(inventory)
    if inventory["model"]["model_context"] < CONTEXTS[-2]:
        raise RuntimeError("Expansion requires model support through 512K")


@lru_cache(maxsize=12)
def fixture(target):
    # Identical input across effort levels. The recipe and hash keep the manifest small.
    return occupancy.fixture(target, "middle")


def input_ceiling(target):
    # The measured count only arrives after dispatch. Cover the full +0.1% tolerance.
    return target + target // 1000


def output_allowance(context, target):
    cap = context - input_ceiling(target) - occupancy.RESERVE
    if cap <= 0:
        raise ValueError("Insufficient space for output and reserve")
    return cap


def call_deadline_seconds(target, allowance):
    # Separate conservative throughput assumptions for prefill and generation.
    return 300 + (input_ceiling(target) + 199) // 200 + (allowance + 59) // 60


def plan(sleep=False):
    data = windows.plan(sleep)
    del data["output_tokens"]
    cases = []
    for ctx in CONTEXTS:
        for i, fill in enumerate(FILLS):
            target = ctx * fill // 100
            allowance = output_allowance(ctx, target)
            prompt, expected = fixture(target)
            digest = effort.fingerprint(prompt)
            for level in EFFORTS[i:] + EFFORTS[:i]:
                body = first.plan()["request"]
                body.pop("messages")  # Regenerate from the frozen recipe only at dispatch.
                body["options"].update(num_ctx=ctx, num_predict=allowance, num_batch=matched.BATCH)
                body["think"] = level
                cases.append(dict(label=f"ctx{ctx}_fill{fill}_{level}", part=ID, repeat_of=None, target_input=target,
                                  fill_percent=fill, position="middle", effort=level, request=body,
                                  expected_visible=expected, prompt_sha256=digest, conditional=ctx == MILLION,
                                  chat_seconds=call_deadline_seconds(target, allowance)))
    data["stop_on"].remove("wrong integer")
    data["stop_on"].append("invalid completion, unmatched input counts or missing runtime controls")
    data.update(id=ID, configuration="large-occupancy-v2", scorer="measured-lookup-v2",
                question="How do actual fill, allocated context and reasoning effort affect exact retrieval and cost?",
                predecessor=PREVIOUS, predecessor_sha256=PREVIOUS_DIGEST,
                prerequisite="Reviewed 96-call output run, intact history, model support through 512K and fresh admission",
                run_directory=f".local/runs/{ID}/<unique-run-id>/", cases=cases, efforts=list(EFFORTS),
                contexts=list(CONTEXTS), fill_percent=list(FILLS), base_requests=BASE_CALLS, max_requests=MAX_CALLS,
                estimated_minutes=[180, 420], estimated_minutes_with_million=[360, 840], queue_seconds=86400,
                chat_seconds=max(c["chat_seconds"] for c in cases),
                output_policy="Per call, num_ctx minus maximum accepted input (target plus 0.1% rounded down) "
                              "minus 512 reserve. Reasoning and visible output share this allowance.",
                deadline_policy="300 s plus maximum input at 200 tokens/s and output allowance at 60 tokens/s, "
                                "each rounded up. Queue wall time takes precedence over individual budgets.",
                required_batch=matched.BATCH, required_microbatch=matched.BATCH, input_tolerance_percent=0.1,
                max_evaluated_input=input_ceiling(MILLION*3//4),
                prompt_recipe="lookup-v1, seed 7900. Unique six-digit Python dictionary keys with synthetic values, "
                              "middle lookup. Verify SHA-256 before sending one fresh user message.",
                comparison="Verify actual evaluated prompt within 0.1% of target and equal across efforts. "
                           "Record exact answers separately from wrong answers and output exhaustion.",
                advance_if="Continue after quality misses only with verified controls and release. "
                           "Stop for a monitoring, runtime, input, resource or release failure.",
                million_gate=dict(required_verified_calls=BASE_CALLS, required_model_context=MILLION,
                                  min_projected_free_vram_bytes_exclusive=policy.ADVANCE_FREE_VRAM_BYTES,
                                  min_projected_available_ram_bytes_exclusive=RAM_FLOOR,
                                  projection="For each resource subtract twice the largest matched loss from "
                                             "256K to 512K from its 512K minimum. Never credit gains."))
    return data


def request(spec):
    options = spec["request"]["options"]
    if options["num_predict"] != output_allowance(options["num_ctx"], spec["target_input"]):
        raise RuntimeError("Unexpected output allowance before dispatch")
    prompt, expected = fixture(spec["target_input"])
    if effort.fingerprint(prompt) != spec["prompt_sha256"] or expected != spec["expected_visible"]:
        raise RuntimeError("Expansion prompt or lookup changed")
    return dict(spec["request"], messages=[dict(role="user", content=prompt)])


def assess(case, prior):
    metrics = case["metrics"]
    ctx, target = case["requested_context"], case["target_input"]
    allowance = output_allowance(ctx, target)
    if case["output_allowance"] != allowance:
        raise RuntimeError("Recorded output allowance disagrees with context and target")
    count = metrics["prompt_eval_count"]
    case["input_verified"] = (type(count) is int and abs(count - target)*1000 <= target
                              and count + allowance + occupancy.RESERVE <= ctx
                              and all(r["metrics"]["prompt_eval_count"] == count
                                      for r in prior if r["target_input"] == target))
    if not case["input_verified"]:
        raise RuntimeError(f"Unverified occupancy for {case['label']}: target {target}, evaluated {count}")
    case["actual_fill_percent"] = 100 * count / ctx
    generated, reason = metrics["eval_count"], metrics["done_reason"]
    if (type(generated) is not int or not 0 < generated <= allowance or reason not in ("stop", "length")
            or case["normal_stop"] is not (reason == "stop")):
        raise RuntimeError("Invalid lookup completion or generation count")
    if reason == "length" and generated < allowance:
        raise RuntimeError(f"Early runtime length stop: {generated} generated, {allowance} requested")
    if generated == allowance:
        outcome = "length"
    elif case["tool_calls"]:
        outcome = "tool_call"
    elif (case["submission"] or "").strip() == fixture(target)[1]:
        outcome = "pass"
    else:
        outcome = "wrong_answer"
    case["quality"] = dict(outcome=outcome)
    case["answer"] = outcome == "pass"


def million_gate(records, model_context):
    """Project the cost of the next 512K from matched 256K growth, before any 1M dispatch."""
    if len(records) != BASE_CALLS or not all(
            r["comparison_verified"] and r["hardware"] and r["headroom"] and r["input_verified"]
            and r["release"] == "verified" and not r.get("cleanup_error") and not r.get("error")
            for r in records):
        raise RuntimeError("Incomplete expansion measurements before 1M")
    by_key = {(r["requested_context"], r["fill_percent"], r["effort"]): r for r in records}
    pairs = [(fill, level) for fill in FILLS for level in EFFORTS]
    if set(by_key) != {(ctx, *key) for ctx in CONTEXTS[:-1] for key in pairs}:
        raise RuntimeError("Missing or repeated expansion conditions")
    reasons = []
    if type(model_context) is not int or model_context < MILLION:
        reasons.append("model context below 1M")
    decision = dict(model_context=model_context, reasons=reasons)
    for resource, field, floor in (("vram", "min_free_vram_bytes", policy.ADVANCE_FREE_VRAM_BYTES),
                                   ("ram", "min_available_ram_bytes", RAM_FLOOR)):
        small = [by_key[262144, *key].get(field) for key in pairs]
        large = [by_key[524288, *key].get(field) for key in pairs]
        if not all(type(v) is int and v > 0 for v in small + large):
            raise RuntimeError(f"Missing {resource} measurements before 1M")
        loss = max(0, max(a - b for a, b in zip(small, large)))
        projected = min(large) - 2*loss
        decision[resource] = dict(min_512k_bytes=min(large), largest_loss_bytes=loss,
                                  projected_bytes=projected, required_above_bytes=floor)
        if projected <= floor:
            reasons.append(f"projected {resource.upper()} at or below {floor/desktop.GIB:g} GiB")
    decision["allow"] = not reasons
    return decision


def summary(records, decision):
    verified = [r for r in records if r["comparison_verified"]]
    planned = BASE_CALLS if decision is not None and not decision["allow"] else MAX_CALLS
    groups = []
    for ctx in CONTEXTS:
        for fill in FILLS:
            rows = [r for r in verified if r["requested_context"] == ctx and r["fill_percent"] == fill]
            if not rows:
                continue
            groups.append(dict(context=ctx, fill=fill, evaluated=rows[0]["metrics"]["prompt_eval_count"],
                               actual_percent=rows[0]["actual_fill_percent"],
                               output_allowance=rows[0]["output_allowance"],
                               max_generated=max(r["metrics"]["eval_count"] for r in rows),
                               outcomes={r["effort"]:r["quality"]["outcome"] for r in rows},
                               median_seconds=median(r["request_seconds"] for r in rows),
                               min_free_vram_bytes=min(r["min_free_vram_bytes"] for r in rows)))
    return dict(planned=planned, attempted=len(records), verified=len(verified), million_gate=decision,
                correct=sum(r["answer"] for r in verified), groups=groups,
                by_effort={level:dict(Counter(r["quality"]["outcome"] for r in verified if r["effort"] == level))
                           for level in EFFORTS})


def scorer_source():
    return "".join(inspect.getsource(item) for item in
                   (occupancy.fixture, input_ceiling, output_allowance, call_deadline_seconds, assess,
                    million_gate, summary, matched.controlled, matched.parse_journal))


def report(plan, data, path):
    result = data["result"]
    lines = [f'\n{ID}  |  {data["status"].upper()}  |  Release {data["release"]}',
             f'{result["verified"]}/{result["planned"]} verified  |  {result["correct"]} correct',
             "Window   Fill    Input  Out cap  Max gen    Low    Med   High  Xhigh  VRAM GiB"]
    symbols = {"pass": "ok", "length": "limit", "wrong_answer": "wrong", "tool_call": "tool"}
    for g in result["groups"]:
        ctx = "1M" if g["context"] == MILLION else f'{g["context"]//1024}K'
        scores = [g["outcomes"].get(e) for e in EFFORTS]
        cells = "".join(f'{symbols.get(s,"-"):>7}' for s in scores)
        lines.append(f'{ctx:>6} {g["actual_percent"]:5.2f}% {g["evaluated"]:8,} {g["output_allowance"]:8,}'
                     f' {g["max_generated"]:8,}{cells}  {g["min_free_vram_bytes"]/desktop.GIB:8.2f}')
    gate = result["million_gate"]
    if gate:
        lines.append("1M  " + ("admitted" if gate["allow"] else "skipped - " + ", ".join(gate["reasons"])))
        lines.append("Projected free at 1M  " + "  |  ".join(
            f'{k.upper()} {gate[k]["projected_bytes"]/desktop.GIB:.2f} GiB' for k in ("vram","ram")))
    else:
        lines.append("1M  not evaluated")
    lines.extend(e for e in (data["error"], data["cleanup_error"]) if e)
    lines.append(f'Full results  {path / "result.json"}')
    return "\n".join(lines)


def _review_summary(path, inventory, rows):
    check_service(inventory)
    for row in rows:
        if row["comparison_verified"]:
            count = row["metrics"]["prompt_eval_count"]
            if (row["actual_fill_percent"] != 100 * count / row["requested_context"]
                    or type(row["min_available_ram_bytes"]) is not int
                    or row["min_available_ram_bytes"] <= 4 * desktop.GIB):
                raise ValueError("Invalid measured fill or memory evidence")
    gate_path = path / "million_gate.json"
    decision = None
    if gate_path.exists():
        decision = million_gate(rows[:BASE_CALLS], inventory["model"]["model_context"])
        if decision != json.loads(gate_path.read_text()):
            raise ValueError("Inconsistent 1M decision")
    if not decision or not decision["allow"]:
        if len(rows) > BASE_CALLS or any(path.glob(f"ctx{MILLION}_*_dispatch.json")):
            raise ValueError("Unauthorized 1M dispatch in evidence")
    return summary(rows, decision)


def review(runs, emit=print):
    return effort.review_comparison(runs, plan(), scorer_source(), assess, _review_summary, report,
                                    ("target_input", "fill_percent", "position", "chat_seconds"), emit)
