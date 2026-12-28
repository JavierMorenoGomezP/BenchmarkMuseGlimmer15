"""One controlled repeat of the reviewed paging stop on a new boot."""
import hashlib
import json
from pathlib import Path

from . import phase01p01_first_load as first

ID = "phase01p01a_post_reboot"
PREDECESSOR = "ce5e5d7381de4a2d8e0df8fc60110c77"
REVIEWED = {
    "start.json": "e2e8b6f78b06d4c0ee7156f2e4a3dec4d4f40a37688ab36c2e28a6642a5be20e",
    "dispatch.json": "d71843438d730449439a4f5a6251332b3421f2c332ff18f0ad0827b45caf2264",
    "samples.jsonl": "00812fd4ef304ecf05e38c9a52a9bd88f29837bd2561f170cbfb8971fe597702",
    "result.json": "97e26092871ac6a431103b4d700e875af50b84858e2ec3eba5756e0de694237e",
}


def check_predecessor(root, current_boot):
    previous = root / PREDECESSOR
    if set(root.iterdir()) != {previous}:
        raise RuntimeError("Unexpected first-load history. Review all attempts.")
    for name, digest in REVIEWED.items():
        if hashlib.sha256((previous / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Reviewed first-load evidence changed: " + name)
    if json.loads((previous / "start.json").read_bytes())["boot"] == current_boot:
        raise RuntimeError("The reviewed repeat requires a new boot")


def plan(sleep=False):
    return {**first.plan(sleep), "id": ID, "predecessor": PREDECESSOR,
            "prerequisite": "Reviewed first-load paging stop, reboot and clean admission",
            "question": "After 30 seconds of idle observation on the new boot, can the same cold request pass?",
            "quiet_baseline_seconds": 30, "estimated_minutes": [1, 4],
            "run_directory": f".local/runs/{ID}/<unique-run-id>/"}
