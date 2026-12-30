"""A cold call, its exact warm repeat and a one-literal warm variant."""
from copy import deepcopy
import hashlib

from . import paging, policy, profile
from . import phase01p01_first_load as first

ID = "phase02p01_reuse"
CONTROL = "0417ea2d23df43d5a5fee19b2451d45d"
CONTROL_FINGERPRINTS = {
    "start.json": "c7de481175cf7ed404656bb7bb8cc2ee8158408576e316b96c0e1f377b45daa6",
    "result.json": "50477ce2c4a359faa4ad5a4051c2a458af2bc65c36a20098fbbe03f407b31416",
    "samples.jsonl": "251f9c0b2627f07859a582b93d7979b6412443243e7e86eb9c2b8c50db8b0b6b",
}
PASS = "3316b89203544e139c5887c30ebae24f"
FINGERPRINTS = {
    "start.json": "bc9b20d627f8d2eeff87cb80be02a670663acf728f29bbf0f88bae8dfc1a7cb0",
    "dispatch.json": "f8cbe0c0287a3341a0218e6bea986cfb46fcc2e915f547ab7a9b990a8e490649",
    "result.json": "cab6c381a57ae1ac011539594666a8e5b29f8d56d6d9dde8976ab6134cb74a59",
    "samples.jsonl": "f076dbc2cb7f863d0e903dc53d8f1fa224809e7fc151f34fe1685695c6d0d8ab",
}
LONG_EXPIRY = 180


def prerequisite(runs):
    # The reviewed load manifest binds the control to the same historical boot.
    for part, run, hashes in ((paging.IGPU_IDLE, CONTROL, CONTROL_FINGERPRINTS),
                              (paging.IGPU_LOAD, PASS, FINGERPRINTS)):
        verify_run(runs, part, run, hashes)
    return PASS


def verify_run(runs, part, run, hashes):
    root = runs / part
    path = root / run
    if not path.is_dir():
        raise RuntimeError(f"Restore reviewed evidence directory: {path}")
    if set(root.iterdir()) != {path}:
        raise RuntimeError(f"Review unexpected run history in {root}")
    for name, digest in hashes.items():
        file = path / name
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Missing or changed reviewed evidence: {file}")


def plan(sleep=False):
    data = paging.plan(paging.IGPU_LOAD, sleep)
    body = data.pop("request")
    del data["expected_visible"]
    cases = []
    for label, prompt, answer, keep in (
        ("cold", first.PROMPT, "12", "3m"),
        ("warm_identical", first.PROMPT, "12", "3m"),
        ("warm_changed", first.PROMPT.replace("range(7)", "range(9)"), "20", "5s"),
    ):
        request = deepcopy(body)
        request["messages"][0]["content"] = prompt
        request["keep_alive"] = keep
        cases.append(dict(label=label, request=request, expected_visible=answer,
                          prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
    return {
        **data, "id": ID, "fixture": "boundary-reuse-v1", "scorer": "exact-integer-reuse-v1",
        "question": "Does residency remove cold-load cost and preserve the answer after an input change?",
        "prerequisite": "Reviewed iGPU idle and cold passes and fresh admission under both locks",
        "control": CONTROL, "predecessor": PASS, "model_digest": profile()["digest"],
        "cases": cases, "max_requests": 3, "queue_seconds": 900, "estimated_minutes": [3, 8],
        "long_release_seconds": LONG_EXPIRY + data["release_seconds"],
        "limits": {
            "warning_critical_free_gib": {"ram": [6, 4], "vram": [3, 2]},
            "warning_critical_psi_full_avg10": [5, 20],
            "warning_critical_c": {"edge": [80, 90], "junction": [policy.JUNCTION_WARNING_C, policy.JUNCTION_STOP_C],
                                   "mem": [90, 100],
                                   "integrated": [85, 95], "cpu": [None, 85]},
            "lower_sensor_limits_apply": True, "max_swap_pages_delta": 0,
            "watchdog_stale_seconds": 4, "power_cap_w": profile()["power_cap_w"],
        },
        "cooling_checks_seconds": list(policy.COOLING_CHECKS),
        "cooling": "All five sensors <66 C at a 3 s check within 120 s. Above 85 C at finish, "
                   "hold 20 s first. Report sensors >65 C in orange after 30 s of waiting.",
        "stop_on": data["stop_on"] + ["resident worker loss or replacement", "incorrect answer"],
        "recovery": "Cancel owned request within 5 s. Observe natural expiry and 3 s stable idle. No unload.",
        "run_directory": f".local/runs/{ID}/<unique-run-id>/",
        "advance_if": "3/3 exact, same resident worker, no resource stops and verified release. Review timing separately.",
        "comparison": "Compare reported load, first visible and total seconds. Cache counts require runtime evidence.",
    }


def require_resident(obs, worker):
    # guard.evaluate checks model tag, digest and context on the same observation.
    if (len(obs["resident"]) != 1 or obs["worker_count"] != 1
            or not worker or obs.get("worker_identity") != worker):
        raise RuntimeError("Resident worker lost or changed during reuse comparison")
