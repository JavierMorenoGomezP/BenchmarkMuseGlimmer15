"""A cold call, its exact warm repeat and a one-literal warm variant."""
from copy import deepcopy
import hashlib

from . import paging
from . import phase01p01_first_load as first

ID = "phase02p01_reuse"
PASS = "3316b89203544e139c5887c30ebae24f"
FINGERPRINTS = {
    "start.json":"bc9b20d627f8d2eeff87cb80be02a670663acf728f29bbf0f88bae8dfc1a7cb0",
    "dispatch.json":"f8cbe0c0287a3341a0218e6bea986cfb46fcc2e915f547ab7a9b990a8e490649",
    "result.json":"cab6c381a57ae1ac011539594666a8e5b29f8d56d6d9dde8976ab6134cb74a59",
    "samples.jsonl":"f076dbc2cb7f863d0e903dc53d8f1fa224809e7fc151f34fe1685695c6d0d8ab",
}


def prerequisite(runs):
    root = runs / paging.IGPU_LOAD
    if set(root.iterdir()) != {root/PASS}:
        raise RuntimeError("Review unexpected cold-load run history")
    for name, digest in FINGERPRINTS.items():
        if hashlib.sha256((root/PASS/name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Reviewed cold-load evidence differs: {name}")
    return PASS


def plan(sleep=False):
    data = paging.plan(paging.IGPU_LOAD, sleep)
    body = data.pop("request")
    del data["expected_visible"]
    cases = []
    for label, prompt, answer, keep in (
        ("cold",first.PROMPT,"12","3m"),
        ("warm_identical",first.PROMPT,"12","3m"),
        ("warm_changed",first.PROMPT.replace("range(7)", "range(9)"),"20","5s"),
    ):
        request = deepcopy(body)
        request["messages"][0]["content"] = prompt
        request["keep_alive"] = keep
        cases.append(dict(label=label, request=request, expected_visible=answer))
    return {**data, "id":ID, "fixture":"boundary-reuse-v1", "scorer":"exact-integer-reuse-v1",
            "question":"Does the same resident worker answer repeated and changed inputs correctly and faster?",
            "prerequisite":"Reviewed passing iGPU-display cold load and fresh admission",
            "predecessor":PASS, "cases":cases, "max_requests":3, "queue_seconds":900,
            "estimated_minutes":[3,8], "run_directory":f".local/runs/{ID}/<unique-run-id>/",
            "advance_if":"3/3 exact, observed intended residency, no resource stops and verified release"}


def require_resident(obs, worker):
    if (len(obs["resident"]) != 1 or obs["worker_count"] != 1
            or not worker or obs.get("worker_identity") != worker):
        raise RuntimeError("Resident worker lost or changed during reuse comparison")
