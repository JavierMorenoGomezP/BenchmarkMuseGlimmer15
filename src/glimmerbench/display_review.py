"""Recognize an individually reviewed display-init event in the current kernel boot."""
import json
from pathlib import Path
import re
import time

from . import desktop, profile

REVIEW = Path(".local/reviews/display-init.json")


def candidate(counts):
    # The receipt is only eligible while this is the sole screened kernel event.
    if counts != {k: int(k == "GPU/display") for k in desktop.FAULTS}:
        return None
    p = profile()
    gpu = desktop.gpu(p["integrated_device"])
    pci = gpu.get("pci", "")
    if (desktop.platform.release() != p["kernel"] or gpu.get("driver") != "amdgpu"
            or not re.fullmatch(r"[a-f0-9]{4}:[a-f0-9]{2}:[a-f0-9]{2}\.[0-7]", pci)):
        return None
    init = rf"\[drm\] Initialized amdgpu 3\.64\.0 for {re.escape(pci)} on minor [0-9]+"
    timeout = (f"amdgpu {pci}: [drm] REG_WAIT timeout 1us * 100000 tries "
               "- optc31_disable_crtc line:145")
    raw = desktop.command("journalctl", "--no-pager", "-q", "-k", "-b", "0", "-o", "json",
                          "--output-fields=MESSAGE", "--grep", "Initialized amdgpu|REG_WAIT")
    boot = (desktop.read(Path("/proc/sys/kernel/random/boot_id")) or "").replace("-", "")
    if not raw or not re.fullmatch("[0-9a-f]{32}", boot):
        return None
    try:
        rows = [json.loads(line) for line in raw.splitlines()]
        started, = [r for r in rows if re.fullmatch(init, r["MESSAGE"])]
        event, = [r for r in rows if "REG_WAIT" in r["MESSAGE"]]
        start, end = (int(r["__MONOTONIC_TIMESTAMP"]) for r in (started, event))
        if (event["MESSAGE"] != timeout or any(r["_BOOT_ID"] != boot for r in (started, event))
                or not (0 < start < end <= 10_000_000 and end - start <= 1_000_000)
                or time.monotonic() - end / 1e6 < 120
                or not isinstance(event["__CURSOR"], str) or not event["__CURSOR"]):
            return None
        return {"boot": boot, "cursor": event["__CURSOR"], "monotonic_us": end, "message": timeout}
    except (ValueError, KeyError, TypeError):
        return None


def recorded(entry):
    if entry is None:
        return False
    try:
        return json.loads(REVIEW.read_text()) == entry
    except (OSError, ValueError):
        return False


def record():
    import subprocess
    try:
        entry = candidate(desktop.journal([], "-k", "-b", "0"))
    except (OSError, subprocess.TimeoutExpired):
        entry = None
    if entry is None:
        raise ValueError("No eligible isolated integrated-display startup event in this boot")
    REVIEW.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Concurrent writes or an interrupted write can only invalidate a receipt.
    REVIEW.write_text(json.dumps(entry) + "\n")
