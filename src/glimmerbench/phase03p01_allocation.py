"""Cold context allocation with a constant short input and a conditional step up."""
from copy import deepcopy
import hashlib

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
