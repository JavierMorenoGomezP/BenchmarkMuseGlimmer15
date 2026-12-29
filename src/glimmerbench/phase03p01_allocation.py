"""Cold context allocation with a constant short input and a conditional step up."""
from copy import deepcopy
import hashlib
import time

from . import desktop, paging, profile, phase01p01_first_load as first, phase02p01_reuse as reuse

ID = "phase03p01_allocation"
PASS = "3f42f745cc7248b484cceb7e13d658a7"
FINGERPRINTS = {
    "cold_dispatch.json": "bd5c49879e2a04e2d5a704991c4aca7d5f2110a17ed70e96df70ec754c112a45",
    "cold_result.json": "7ccd9883c0ba8e45da08a1de199c38ba5684dcfc7b900f75c081838eab46f8bd",
    "result.json": "30958a0f40007d515aaabe4ae0f619055a45d7ed8ea34406f93610579f75cd2a",
    "samples.jsonl": "94d8fca2fe146e76dbe25bc81c61fc37e4413f668a14147fc3bc328e5bad79a2",
    "start.json": "6e5c270b0e0895c0331d80a6777784d7e42c292592790ecd725ceb8db6c4422d",
    "warm_changed_dispatch.json": "8b50124a8881232ad8332f4e08caa2fedda9a00eaa6ab807e58c3bc103321a87",
    "warm_changed_result.json": "441ca346136f09d6e343cb1734eb4bca48b8202e31e6e953ac843a09fb889ffb",
    "warm_identical_dispatch.json": "7f49d908518d98282a97199e5c818dfe834a4aac6a4c86e123ad6a49e52cef27",
    "warm_identical_result.json": "634ad777fd5636aea2a4987e6e08d8f2566a7176414c0786b3e8bd0a6235de3b",
}
STEP_BYTES = 4 * desktop.GIB


def prerequisite(runs):
    reuse.prerequisite(runs)
    reuse.verify_run(runs, reuse.ID, PASS, FINGERPRINTS)
    return PASS


def plan(sleep=False):
    data = paging.plan(paging.IGPU_LOAD, sleep)
    common = reuse.plan(sleep)
    body = data.pop("request")
    expected = data.pop("expected_visible")
    cases = []
    for context in (8192, 16384):
        request = deepcopy(body)
        request["options"]["num_ctx"] = context
        cases.append(dict(label=f"cold_{context}", request=request, expected_visible=expected,
                          prompt_sha256=hashlib.sha256(first.PROMPT.encode()).hexdigest()))
    return {
        **data, "id": ID, "configuration": "cold-allocation-v1",
        "question": "Can 8192 and then 16384 context be allocated for the same tiny cold request?",
        "prerequisite": "Reviewed 4K reuse pass, iGPU display and fresh admission under shared locks",
        "predecessor": PASS, "model_digest": common["model_digest"], "cases": cases,
        "max_requests": 2, "queue_seconds": 720, "estimated_minutes": [3, 8],
        "run_directory": f".local/runs/{ID}/<unique-run-id>/",
        "limits": {**common["limits"], "step_minimum_free_vram_bytes_exclusive": STEP_BYTES,
                   "consecutive_over_cap_stop": 3},
        "cooling_checks_seconds": common["cooling_checks_seconds"], "cooling": common["cooling"],
        "recovery": "Cancel owned worker within 5 s. After each call verify 3 s stable idle within 45 s. No unload.",
        "stop_on": data["stop_on"] + ["incorrect answer", "unobserved context or GPU activity",
                                      "8K minimum free VRAM <=4 GiB", "three consecutive over-cap samples"],
        "advance_if": "Exact 12, observed requested context, verified release, >4 GiB minimum free VRAM "
                      "and healthy cooling before 16K. Review before occupancy testing.",
    }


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
    """Keep the original baseline and paging counters across both cold requests."""
    for index, case in enumerate(s.plan["cases"]):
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
        s.active_case = record
        try:
            response = s.chat(case["request"], label=label, expected=case["expected_visible"])
            record.update(response)
            record["hardware"] = bool(response["normal_stop"] and s.loaded and s.gpu_activity)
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
                record["headroom"] = record.get("min_free_vram_bytes", 0) > STEP_BYTES
                record["passed"] = record["hardware"] and record["answer"] and s.case_release == "verified"
                s.active_case = None
                s.case_results.append(record)
                s.store.write(label + "_result", record)
        if s.case_release != "verified":
            if s.release_interrupted:
                raise KeyboardInterrupt
            raise RuntimeError(f"Unverified release: {label}")
        if index == 0 and not record["headroom"]:
            raise RuntimeError("8K minimum free VRAM did not exceed 4 GiB. Skipping 16K.")
