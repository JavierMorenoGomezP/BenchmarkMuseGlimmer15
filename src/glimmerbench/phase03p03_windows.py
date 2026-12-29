"""Initial context expansion with a fixed lookup and a half-window lookup per tier."""
import json

from . import desktop, phase03p02_occupancy as occupancy, policy

ID = "phase03p03_windows"
CONTEXTS = (65536, 98304, 131072)
CONTROL = occupancy.EXTENDED_TARGET
PASS = "06b978f7a5de4a6499ac5755b2b7ba07"
PASS_DIGEST = "50d8432b040f04aab330872bffbaa118c2c5a1dca27ebbe1d781b271ce4806f0"
SERVING_CONTEXT = 32768


def prerequisite(runs):
    """Only the six reviewed occupancy directories qualify, including the final seven passes."""
    occupancy.prerequisite(runs)
    root = runs / occupancy.ID
    for name in (*occupancy.REVIEWED, PASS):
        if not (root / name).is_dir():
            raise RuntimeError(f"Restore reviewed evidence directory: {root / name}")
    if {p.name for p in root.iterdir()} != {*occupancy.REVIEWED, PASS}:
        raise RuntimeError(f"Unexpected occupancy history in {root}")
    prefix = occupancy.reviewed_prefix(root)
    path = root / PASS
    if occupancy.evidence_digest(path) != PASS_DIGEST:
        raise RuntimeError(f"Changed occupancy completion evidence: {path}")
    old = json.loads((path / "start.json").read_text())["plan"]
    result = json.loads((path / "result.json").read_text())
    cases = prefix + result["cases"]
    expected = occupancy.plan()["cases"]
    if (old["reviewed_history"] != occupancy.REVIEWED or old["cases"] != expected[len(prefix):]
            or result["resume_from"] != occupancy.REVIEWED_STOP or result["carried_cases"] != len(prefix)
            or result["status"] != "completed" or result["release"] != "verified"
            or result["error"] or result["cleanup_error"] or result["passed"] is not True
            or [c["label"] for c in cases] != [c["label"] for c in expected]
            or not all(c["passed"] is True and c["release"] == "verified" for c in cases)
            or result["result"] != occupancy.summary(cases, len(expected))):
        raise RuntimeError("Incomplete occupancy prerequisite")
    return PASS


def plan(sleep=False):
    data = occupancy.plan(sleep)
    del data["repeat_rule"]
    cases = []
    for context in CONTEXTS:
        for target in (CONTROL, context // 2):
            case = occupancy.make_case(context, target, "middle", "low")
            case["part"] = ID
            cases.append(case)
    data.update(
        id=ID, configuration="initial-windows-v1", cases=cases, efforts=["low"],
        question="Can each larger context serve the matched 20K lookup and a half-window lookup?",
        prerequisite="Reviewed 36/36 occupancy series, unchanged service and fresh iGPU admission under all locks",
        predecessor=PASS, predecessor_sha256=PASS_DIGEST, serving_context=SERVING_CONTEXT,
        run_directory=f".local/runs/{ID}/<unique-run-id>/", max_requests=len(cases),
        estimated_minutes=[6, 18], queue_seconds=2400,
        max_evaluated_input=max(c["target_input"] for c in cases) * (100 + occupancy.TOLERANCE_PERCENT) // 100,
        comparison="Within each observed context, run the fixed 20K middle lookup then the half-window middle lookup. "
                   "Compare only the fixed prompt across contexts. No full-window claim.",
        advance_if="Both calls per tier must pass exact answer, observed context, verified input, "
                   ">3 GiB free VRAM and verified release. Stop on first miss. Review after 128K.",
    )
    return data


def check_service(inventory):
    """The service default is a control. Only observed residency proves a larger per-call window."""
    model = inventory.get("model", {})
    settings = inventory.get("service", {}).get("unit_settings", {})
    if (model.get("serving_context") != SERVING_CONTEXT
            or settings.get("CONTEXT_LENGTH") != str(SERVING_CONTEXT)
            or type(model.get("model_context")) is not int or model["model_context"] < max(CONTEXTS)):
        raise RuntimeError("Expected the reviewed 32768 serving default and model support through 131072")


def summary(records):
    verified = [ctx for ctx in CONTEXTS if
                [c["target_input"] for c in records if c["requested_context"] == ctx and c["passed"]]
                == [CONTROL, ctx // 2]]
    return dict(planned=2 * len(CONTEXTS), attempted=len(records),
                passed=sum(c["passed"] for c in records), exact_answers=sum(c["answer"] is True for c in records),
                verified_contexts=verified, last_passing_context=max(verified, default=None))


def verify_pass(path, spec, case):
    label = spec["label"]
    ctx = spec["request"]["options"]["num_ctx"]
    dispatch = json.loads((path / (label + "_dispatch.json")).read_text())
    response = json.loads((path / (label + "_response.json")).read_text())
    if (dispatch["label"] != label or dispatch["requested_context"] != ctx or dispatch["max_requests"] != 1
            or dispatch["prompt_sha256"] != spec["prompt_sha256"]
            or any(case[k] != spec[k] for k in ("part", "target_input", "effort", "position", "prompt_sha256"))
            or case["requested_context"] != ctx or case["observed_context"] != ctx):
        raise ValueError(f"Incorrect window or prompt: {label}")
    # Release sampling can change power and memory extrema after the response file is written.
    for key in ("label", "metrics", "visible_integer", "answer", "hardware", "normal_stop", "input_verified",
                "load_seconds", "first_visible_seconds", "request_seconds", "prompt_sha256", "observed_context"):
        if response[key] != case[key]:
            raise ValueError(f"Response disagrees with case result: {label} {key}")
    metrics = case["metrics"]
    free = case["min_free_vram_bytes"]
    allowance = spec["request"]["options"]["num_predict"]
    if (case["visible_integer"] != spec["expected_visible"] or metrics["done_reason"] != "stop"
            or case["output_allowance"] != allowance or response["output_allowance"] != allowance
            or type(metrics["eval_count"]) is not int or not 0 < metrics["eval_count"] < allowance
            or not occupancy.input_verified(metrics["prompt_eval_count"], spec["target_input"], ctx)
            or metrics["prompt_eval_count"] + allowance + occupancy.RESERVE > ctx
            or not all(case[k] is True for k in ("hardware", "answer", "normal_stop", "headroom", "input_verified"))
            or not desktop.finite(free) or free <= policy.ADVANCE_FREE_VRAM_BYTES
            or case["release"] != "verified" or case.get("cleanup_error")):
        raise ValueError(f"Unverified window pass: {label}")


def review(runs):
    return review_series(runs, plan(), summary)


def validate_series(path, current, summarize, verify_extra, prior):
    """Validate the saved plan, lineage and every credited case before review or resume."""
    if not (path / "result.json").is_file():
        raise ValueError("No terminal evidence. Inspect dispatch, response and sample files before recovery.")
    start = json.loads((path / "start.json").read_text())
    saved = start["plan"]
    for key in ("id", "cases", "model_digest", "configuration", "fixture", "scorer", "predecessor",
                "predecessor_sha256", "limits", "queue_seconds", "chat_seconds", "release_seconds",
                "reserve_tokens", "max_requests", "retries", "release_policy",
                "power_policy", "thermal_policy", "display_policy", "max_evaluated_input"):
        if saved[key] != current[key]:
            raise ValueError(f"Unexpected window plan: {key}")
    for key in ("input_tolerance_percent", "expected_evaluated_input", "required_batch", "required_microbatch",
                "output_tokens", "output_tokens_by_effort", "resume_from", "resume_sha256", "carried_cases",
                "earlier_attempts", "efforts"):
        if saved.get(key) != current.get(key):
            raise ValueError(f"Unexpected window plan: {key}")
    check_service(start["inventory"])
    data = json.loads((path / "result.json").read_text())
    records = data["cases"]
    if prior and (data.get("resume_from") != current["resume_from"] or data.get("carried_cases") != len(prior)
                  or data.get("attempted_this_run") != len(records)
                  or data.get("resumed_at_case") != current["cases"][0]["label"]):
        raise ValueError("Inconsistent window resume lineage")
    specs = current["cases"][:len(records)]
    if ([r["label"] for r in records] != [s["label"] for s in specs]
            or any(not r["passed"] for r in records[:-1]) or data["result"] != summarize(prior + records)
            or not (path / "samples.jsonl").stat().st_size):
        raise ValueError("Inconsistent window history or missing telemetry")
    if verify_extra:
        verified = len(records) == current["max_requests"] and all(c["comparison_verified"] for c in records)
        if data["comparison_verified"] is not verified or (data["passed"] and not verified):
            raise ValueError("Inconsistent comparison status")
    for spec, case in zip(specs, records):
        label = spec["label"]
        if json.loads((path / (label + "_result.json")).read_text()) != case:
            raise ValueError(f"Inconsistent case result: {label}")
        if case["passed"]:
            verify_pass(path, spec, case)
            if verify_extra:
                verify_extra(path, spec, case)
    if data["passed"] and (data["status"] != "completed" or data["release"] != "verified"
                           or data["error"] or data["cleanup_error"]
                           or not all(data[k] is True for k in ("hardware", "answer", "input_verified", "headroom"))
                           or {p.name for p in path.glob("*_dispatch.json")} != {s["label"] + "_dispatch.json" for s in specs}
                           or len(records) != current["max_requests"] or not all(c["passed"] for c in records)):
        raise ValueError("Incomplete window completion")
    return data


def review_series(runs, current, summarize, verify_extra=None, comparisons=None, *, prefix=None):
    """Check durable records before crediting a tier. Partial runs remain visible."""
    root = runs / current["id"]
    prior = prefix or []
    paths = [p for p in root.glob("*") if p.name != current.get("resume_from")
             and p.name not in current.get("earlier_attempts", {})]
    if len(paths) != 1:
        raise ValueError(f"Expected one attempt under {root}")
    path, = paths
    print(path)
    data = validate_series(path, current, summarize, verify_extra, prior)
    records = data["cases"]
    if verify_extra:
        print("case batch microbatch draft_accepted/generated", end=" ")
    print("requested observed target evaluated generated load_s visible_s total_s prompt_tps gen_tps "
          "min_free_GiB peak_W hardware input answer release passed")
    for index, case in enumerate(prior + records):
        if prior and index == len(prior):
            print("--- resumed attempt ---")
        label = case["label"]
        metrics = case.get("metrics", {})
        count = metrics.get("prompt_eval_count")
        free = case.get("min_free_vram_bytes")
        if verify_extra:
            info = case.get("runtime_settings", {})
            print(label, info.get("n_batch"), info.get("n_ubatch"),
                  f"{info.get('draft_accepted')}/{info.get('draft_generated')}", end=" ")
        values = [case["requested_context"], case["observed_context"], case["target_input"], count,
                  metrics.get("eval_count"), case.get("load_seconds"), case.get("first_visible_seconds"),
                  case.get("request_seconds"), metrics.get("prompt_reported_tps"), metrics.get("generation_reported_tps"),
                  free / desktop.GIB if free is not None else None, case.get("peak_power_w"),
                  case["hardware"], case["input_verified"], case["answer"], case["release"], case["passed"]]
        print(*(round(v, 3) if isinstance(v, float) else v for v in values))
    print(json.dumps({k: v for k, v in data.items() if k != "cases"}, indent=2))
    if comparisons:
        comparisons(prior + records)
    return 0 if data["passed"] else 2
