"""Sequential, monitored cold calls with independent release after every request."""
import time

from . import desktop, paging, profile, phase03p02_occupancy as occupancy


def observe(record, obs):
    """Include allocation transients before residency, and recovery through release."""
    gpu = obs["host"]["dedicated"]
    if len(obs["resident"]) == 1:
        record["observed_context"] = obs["resident"][0].get("context_length")
    if not desktop.finite(gpu.get("total")) or not desktop.finite(gpu.get("used")):
        raise RuntimeError("Missing VRAM telemetry")
    free = gpu["total"] - gpu["used"]
    record["min_free_vram_bytes"] = min(record.get("min_free_vram_bytes", free), free)
    watts = gpu.get("power_w")
    if desktop.finite(watts):
        record["peak_power_w"] = max(record.get("peak_power_w", watts), watts)
        if watts > profile()["power_cap_w"]:
            record["over_cap_samples"] += 1


def execute(s):
    """Keep the original baseline and paging counters across all cold requests."""
    measured = s.plan["id"] == occupancy.ID
    threshold = s.plan["limits"]["step_minimum_free_vram_bytes_exclusive"]
    for index, case in enumerate(s.plan["cases"]):
        if measured:
            case = occupancy.resolve(case, s.plan["cases"], s.case_results)
        if index:
            # A monitoring gap or reoccupation during cooling invalidates continued idleness.
            s.case_release = "unverified"
            s.cool_between_cases(resident=False)
            s.case_release = "verified"
            if paging.display_outputs() != s.plan["enabled_outputs"]:
                raise RuntimeError("Display routing changed")
        if s.deadline - time.monotonic() < s.plan["chat_seconds"] + s.plan["release_seconds"] + 5:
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
            record.update(part=case["part"], target_input=case["target_input"],
                          effort=case["effort"], position=case["position"],
                          repeat_of=case.get("repeat_of"), prompt_sha256=case["prompt_sha256"],
                          output_allowance=case["request"]["options"]["num_predict"], input_verified=False)
            print(f'[{index + 1}/{len(s.plan["cases"])}] {label}', flush=True)
        s.active_case = record
        try:
            response = s.chat(case["request"], label=label, expected=case["expected_visible"])
            record.update(response)
            record["hardware"] = bool(response["normal_stop"] and s.loaded and s.gpu_activity)
            if measured:
                count = response["metrics"]["prompt_eval_count"]
                record["input_verified"] = occupancy.input_verified(count, case["target_input"], s.expected_context)
                if not record["input_verified"]:
                    raise RuntimeError(f"Unverified prompt size: {label} reported {count}")
            if not record["hardware"]:
                raise RuntimeError(f"Missing normal stop, resident context or GPU activity: {label}")
            if not record["answer"]:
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
                s.case_results.append(record)
                s.store.write(label + "_result", record)
        if s.case_release != "verified":
            if s.release_interrupted:
                raise KeyboardInterrupt
            raise RuntimeError(f"Unverified release: {label}")
        if measured and not record["headroom"]:
            raise RuntimeError(f"Minimum free VRAM did not exceed {threshold / desktop.GIB:g} GiB: {label}")
        if not measured and index == 0 and not record["headroom"]:
            raise RuntimeError("8K minimum free VRAM did not exceed 4 GiB. Skipping 16K.")
