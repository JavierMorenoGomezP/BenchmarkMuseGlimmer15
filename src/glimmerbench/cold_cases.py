"""Sequential, monitored cold calls with independent release after every request."""
import time

from . import desktop, paging, profile, phase03p02_occupancy as occupancy
from . import phase00p02_live_guards as guard, phase03p03_windows as windows
from . import phase03p04_matched_windows as matched, phase04p01_effort as effort
from . import phase04p01a_harder_repairs as harder, phase04p02_output as output
from . import phase06p01_expansion as expansion, phase06p01a_retrieval as retrieval
from . import phase04p03_code_windows as code_windows, phase08p01_campaigns as campaigns

GENERATED_PROMPTS = (expansion, retrieval, code_windows)
COMPARISONS = {module.ID: module for module in (effort, harder, output, *GENERATED_PROMPTS)}
MEASURED_SERIES = (occupancy.ID, windows.ID, matched.ID, *COMPARISONS, *campaigns.IDS.values())


def check_display(s, label, call_seconds):
    """Wait only between released calls, never with a model loaded."""
    try:
        outputs = paging.display_outputs()
    except paging.InactiveDisplay as exc:
        if s.plan["id"] not in MEASURED_SERIES:
            raise
        seconds = s.plan["display_wait_seconds"]
        started = time.monotonic()
        reserve = call_seconds + s.plan["release_seconds"] + 5
        end = min(started + seconds, s.deadline - reserve)
        if end <= started:
            raise TimeoutError("Insufficient queue budget to wait for display") from exc
        s.store.write(label + "_display_wait", dict(monotonic=started, deadline=end, reason=str(exc)))
        print(f"{exc} Waiting up to {end - started:.0f}s before {label}.", flush=True)
        while True:
            s.case_release = "unverified"
            try:
                obs = s.snapshot(end)
            except TimeoutError:
                if time.monotonic() >= end and time.monotonic() - s.last_sample < 4:
                    s.case_release = "verified"
                    raise TimeoutError(f"Display wake deadline before {label}: {exc}") from None
                raise
            if s.evaluate(obs) or not guard.recovered(obs, s.base):
                raise RuntimeError("Idle recovery lost while waiting for display")
            s.case_release = "verified"
            try:
                outputs = paging.display_outputs()
                break
            except paging.InactiveDisplay:
                continue
        if outputs != s.plan["enabled_outputs"]:
            raise RuntimeError(f"Display routing changed after wake: {outputs}")
        s.store.write(label + "_display_wake", dict(monotonic=time.monotonic(), enabled_outputs=outputs))
        s.case_release = "unverified"
        s.cool_between_cases(resident=False)
        s.case_release = "verified"
        outputs = paging.display_outputs()
    if outputs != s.plan["enabled_outputs"]:
        raise RuntimeError(f"Display routing changed: {outputs}")


def observe(record, obs):
    """Include allocation transients before residency, and recovery through release."""
    gpu = obs["host"]["dedicated"]
    if len(obs["resident"]) == 1:
        record["observed_context"] = obs["resident"][0].get("context_length")
    if not desktop.finite(gpu.get("total")) or not desktop.finite(gpu.get("used")):
        raise RuntimeError("Missing VRAM telemetry")
    free = gpu["total"] - gpu["used"]
    record["min_free_vram_bytes"] = min(record.get("min_free_vram_bytes", free), free)
    if record.get("part") in (expansion.ID, retrieval.ID, code_windows.ID, *campaigns.IDS.values()):
        available = obs["host"]["memory_bytes"]["MemAvailable"]
        if type(available) is not int or available <= 0:
            raise RuntimeError("Missing RAM telemetry")
        record["min_available_ram_bytes"] = min(record.get("min_available_ram_bytes", available), available)
    watts = gpu.get("power_w")
    if desktop.finite(watts):
        record["peak_power_w"] = max(record.get("peak_power_w", watts), watts)
        if watts > profile()["power_cap_w"]:
            record["over_cap_samples"] += 1


def execute(s):
    """Keep the original baseline and paging counters across all cold requests."""
    measured = s.plan["id"] in MEASURED_SERIES
    comparison = COMPARISONS.get(s.plan["id"])
    threshold = s.plan["limits"]["step_minimum_free_vram_bytes_exclusive"]
    for index, case in enumerate(s.plan["cases"]):
        if s.plan["id"] == occupancy.ID:
            case = occupancy.resolve(case, s.plan["cases"], s.case_results)
        call_seconds = case.get("chat_seconds", s.plan["chat_seconds"])
        if comparison is expansion and case["request"]["options"]["num_ctx"] == expansion.MILLION:
            if s.million_gate is None:
                decision = expansion.million_gate(s.case_results, s.inventory["model"]["model_context"])
                s.store.write("million_gate", decision)
                s.million_gate = decision
            if not s.million_gate["allow"]:
                return
        if index:
            # A monitoring gap or reoccupation during cooling invalidates continued idleness.
            s.case_release = "unverified"
            s.cool_between_cases(resident=False)
            s.case_release = "verified"
            check_display(s, case["label"], call_seconds)
        if s.deadline - time.monotonic() < call_seconds + s.plan["release_seconds"] + 5:
            raise TimeoutError("Insufficient queue budget for another cold call and release")
        s.loaded = s.gpu_activity = s.expired = False
        s.resident_worker = None
        s.expected_context = case["request"]["options"]["num_ctx"]
        s.case_release = None
        s.dispatched = False
        label = case["label"]
        record = dict(label=label, requested_context=s.expected_context, observed_context=None,
                      hardware=False, answer=None, over_cap_samples=0)
        if measured:
            record.update(part=case["part"], effort=case["effort"],
                          repeat_of=case.get("repeat_of"), prompt_sha256=case["prompt_sha256"],
                          output_allowance=case["request"]["options"]["num_predict"], input_verified=False)
            if comparison is expansion:
                record.update(target_input=case["target_input"], fill_percent=case["fill_percent"],
                              position=case["position"], chat_seconds=call_seconds, comparison_verified=False)
            elif comparison in (retrieval, code_windows):
                record.update({field: case[field] for field in comparison.FIELDS})
                record["comparison_verified"] = False
            elif comparison:
                record.update(task=case["task"], family=case["family"], round=case["round"],
                              comparison_verified=False)
            else:
                record.update(target_input=case["target_input"], position=case["position"])
            if s.plan["id"] == matched.ID:
                record.update(sweep=case["sweep"], comparison_verified=False)
        s.progress.announce(index, label)
        s.active_case = record
        try:
            body = comparison.request(case) if comparison in GENERATED_PROMPTS else case["request"]
            response = s.chat(body, label=label, expected=None if comparison else case["expected_visible"])
            record.update(response)
            record["hardware"] = bool(response["normal_stop"] and s.loaded and s.gpu_activity)
            if comparison:
                comparison.assess(record, s.case_results)
                record["hardware"] = bool(s.loaded and s.gpu_activity and record["observed_context"] == s.expected_context)
            elif measured:
                count = response["metrics"]["prompt_eval_count"]
                record["input_verified"] = occupancy.input_verified(count, case["target_input"], s.expected_context)
                if s.plan["id"] == matched.ID:
                    record["input_verified"] = (record["input_verified"] and count == matched.EVALUATED
                                                and count + record["output_allowance"] + occupancy.RESERVE <= s.expected_context)
                if not record["input_verified"]:
                    raise RuntimeError(f"Unverified prompt size: {label} reported {count}")
            if not comparison and not response["normal_stop"]:
                reason = response["metrics"]["done_reason"]
                if reason == "length":
                    allowance = case["request"]["options"]["num_predict"]
                    detail = "no visible answer" if response["first_visible_seconds"] is None else "partial answer"
                    raise RuntimeError(f"Output limit reached ({allowance} tokens, {detail}): {label}")
                raise RuntimeError(f"Abnormal completion ({reason}): {label}")
            if not record["hardware"]:
                raise RuntimeError(f"Missing resident context or GPU activity: {label}")
            if not comparison and not record["answer"]:
                raise RuntimeError(f"Incorrect or incomplete answer: {label}")
        except BaseException as exc:
            record["error"] = type(exc).__name__ + ": " + str(exc)
            s.paging_at_stop = getattr(s, "paging_delta", None)
            raise
        finally:
            # Persist the response before the independent release check begins.
            try:
                s.store.write(label + "_response", record)
            finally:
                s.case_release = s.cleanup() if s.dispatched else "unverified"
                record.update(release=s.case_release, cleanup_error=s.cleanup_error,
                              paging_delta=getattr(s, "paging_delta", None))
                record["headroom"] = record.get("min_free_vram_bytes", 0) > threshold
                record["passed"] = record["hardware"] and record["answer"] and s.case_release == "verified"
                if measured:
                    record["passed"] = bool(record["passed"] and record["input_verified"] and record["headroom"])
                s.active_case = None
                try:
                    if s.plan["id"] == matched.ID and record["passed"]:
                        matched.qualify(record, s.last_sample, s.deadline)
                    if (comparison and record["hardware"] and record["input_verified"] and record["headroom"]
                            and s.case_release == "verified" and "error" not in record):
                        matched.qualify(record, s.last_sample, s.deadline, record["metrics"]["prompt_eval_count"])
                finally:
                    if s.plan["id"] in (matched.ID, *COMPARISONS):
                        record["passed"] = record["passed"] and record["comparison_verified"]
                    s.case_results.append(record)
                    s.store.write(label + "_result", record)
        if s.case_release != "verified":
            if s.release_interrupted:
                raise KeyboardInterrupt
            raise RuntimeError(f"Unverified release: {label}")
        if record.get("comparison_error"):
            raise RuntimeError(f"{label}: {record['comparison_error']}")
        if measured and not record["headroom"]:
            raise RuntimeError(f"Minimum free VRAM did not exceed {threshold / desktop.GIB:g} GiB: {label}")
        if not measured and index == 0 and not record["headroom"]:
            raise RuntimeError("8K minimum free VRAM did not exceed 4 GiB. Skipping 16K.")
