"""Correlate host paging with Ollama's cgroup-v2 counters."""
import hashlib
import json
from pathlib import Path

from . import phase01p01_first_load as first
from . import phase01p01a_post_reboot as repeat

IDLE = "phase01p01b_idle_paging"
LOAD = "phase01p01c_load_paging"
IGPU_IDLE = "phase01p01d_igpu_idle"
IGPU_LOAD = "phase01p01e_igpu_load"
IDLE_PARTS = (IDLE, IGPU_IDLE)
IDS = (IDLE, LOAD, IGPU_IDLE, IGPU_LOAD)
LAST_LOAD = "36d2d73860e840778e04dfe48f112004"
LOAD_FILES = {
    "start.json": "60b1b446c133ce2009df39f92487e6cfa9466c8c37704498671d9fd11d36fefd",
    "result.json": "1516aa585bfd0a1d6eaafcca795ba21080a6f29784987bdb8dbae94420df6702",
    "samples.jsonl": "b4533769771cdffae937476c88794746e8a23f3e410d33f18a90bcbc85770af8",
    "dispatch.json": "2d74d8667f0e38c9aa4ca89bb9827ec89d831d4690bdd3affc73c6724c51e04d",
}
PREVIOUS = "2b52d86e4b6c41828fb82a91c147b3be"
GROUP = Path("/sys/fs/cgroup/system.slice/ollama.service")
COUNTERS = ("pswpin", "pswpout", "pgmajfault")
FILES = {
    "start.json": "bec007ed54a28267eb4235d03e5bde86a33a3580146f0fd39049c865b1d94ec8",
    "samples.jsonl": "2dd4d7ef0ea8a0e7a1c84e784ec3cb6e1977e7e97ea8363dd50e21b6b23ef77f",
    "dispatch.json": "48e3cc7c76c3dc51fd75916d06b0a5cceabc807d1721e3ac61253da5ab37f308",
    "result.json": "97e26092871ac6a431103b4d700e875af50b84858e2ec3eba5756e0de694237e",
}


def service_sample(group=GROUP):
    inode = group.stat().st_ino
    stats = dict(line.split() for line in (group/"memory.stat").read_text().splitlines())
    data = {k:int(stats[k]) for k in COUNTERS}
    data.update(swap_bytes=int((group/"memory.swap.current").read_text()),
                memory_bytes=int((group/"memory.current").read_text()))
    if min(data.values()) < 0 or group.stat().st_ino != inode:
        raise ValueError("Invalid or replaced Ollama memory cgroup")
    return {"inode":inode, **data}


def plan(part, sleep=False):
    if part not in IDS:
        raise ValueError("Unknown paging test")
    data = first.plan(sleep)
    data.update(id=part, run_directory=f".local/runs/{part}/<unique-run-id>/",
                telemetry="System and Ollama cgroup swap-in/out, cgroup memory, swap and major faults",
                predecessor=PREVIOUS, quiet_baseline_seconds=30)
    if part in IDLE_PARTS:
        for key in ("request","endpoint","expected_visible","fixture","scorer","max_evaluated_input","chat_seconds"):
            del data[key]
        data.update(question="Do paging counters stay stable through 30 additional idle seconds?",
                    max_requests=0, control_seconds=30, queue_seconds=210, estimated_minutes=[1, 2],
                    prerequisite="Reviewed post-reboot paging stop and fresh admission",
                    advance_if="Clean control interval, verified idle release, unchanged paging counters")
    else:
        data.update(question="Which paging counters change during the same cold text request?",
                    prerequisite="Passing same-boot idle control and fresh admission",
                    idle_window_search_seconds=120,
                    estimated_minutes=[1, 4], queue_seconds=420, advance_if="Verified load, exact answer, verified release")
    if part in (IGPU_IDLE, IGPU_LOAD):
        data.update(display_condition="Display on integrated GPU; zero enabled XTX outputs",
                    predecessor=LAST_LOAD)
        if part == IGPU_IDLE:
            data["prerequisite"] = "Reviewed cold paging stop and fresh admission with iGPU display"
    return data


class InactiveDisplay(RuntimeError):
    """A monitor is still connected to the iGPU, but neither GPU has active outputs."""


def display_outputs(drm=Path("/sys/class/drm")):
    outputs = {}
    integrated = []
    for card in drm.glob("card*"):
        if not card.name[4:].isdigit():
            continue
        device = (card/"device/device").read_text().strip()
        connectors = list(drm.glob(card.name + "-*"))
        if not connectors and device in ("0x164e", "0x744c"):
            raise RuntimeError(f"No display connectors found for {device}")
        states = [(c/"enabled").read_text().strip() for c in connectors]
        if any(state not in ("enabled", "disabled") for state in states):
            raise RuntimeError(f"Unknown display enablement on {card.name}: {states}")
        outputs[device] = outputs.get(device, 0) + states.count("enabled")
        if device == "0x164e":
            integrated.extend(connectors)
    igpu, xtx = outputs.get("0x164e"), outputs.get("0x744c")
    if xtx != 0 or not igpu:
        detail = f"Enabled outputs iGPU={igpu}, XTX={xtx}"
        if igpu == xtx == 0:
            connected = [c.name for c in integrated if (c/"status").read_text().strip() == "connected"]
            if connected:
                raise InactiveDisplay(f"{detail}. Connected iGPU ports: {connected}. Wake the display.")
            detail += ". No connected iGPU display detected"
        raise RuntimeError(f"{detail}. Require an active iGPU display and no enabled XTX output")
    return outputs


def prerequisites(part, runs, boot):
    igpu = part in (IGPU_IDLE, IGPU_LOAD)
    root = runs/LOAD if igpu else runs/repeat.ID
    reviewed = LAST_LOAD if igpu else PREVIOUS
    files = LOAD_FILES if igpu else FILES
    if set(root.iterdir()) != {root/reviewed}:
        raise RuntimeError("Unexpected predecessor run history")
    for name, digest in files.items():
        if hashlib.sha256((root/reviewed/name).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Reviewed evidence changed")
    if part in (LOAD, IGPU_LOAD):
        idle = IGPU_IDLE if igpu else IDLE
        controls = list((runs/idle).glob("*"))
        if len(controls) != 1:
            raise RuntimeError("One completed idle control is required")
        control, = controls
        start = json.loads((control/"start.json").read_bytes())
        result = json.loads((control/"result.json").read_bytes())
        if (start["boot"] != boot or start["plan"]["id"] != idle or result.get("passed") is not True
                or result.get("release") != "verified" or result.get("status") != "completed"
                or result.get("result", {}).get("idle_seconds", 0) < 30):
            raise RuntimeError("A passing idle control on this boot is required")
        return control.name
    return reviewed
