"""Passive Linux discovery. Unknown or ambiguous readings stay unavailable."""
import math
import os
import stat
import time
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess

from . import policy, profile

GPU_IDLE_ISSUE = "Dedicated GPU idleness unverified"
GIB = 1024**3
SETTINGS = ("HOST", "CONTEXT_LENGTH", "KV_CACHE_TYPE", "NO_CLOUD", "NUM_PARALLEL",
            "MAX_LOADED_MODELS", "FLASH_ATTENTION", "LLM_LIBRARY", "VULKAN")
FAULTS = {
    "GPU/display": r"REG_WAIT|GPU (?:reset|hang|fault)|ring .+timeout|VM_L2_PROTECTION_FAULT|"
                   r"amdgpu.*\b(?:faults?|errors?|timeouts?)\b|failed to pin framebuffer|"
                   r"SMU.*(?:hung|hanged|bus error)|MES.*(?:failed|unrecoverable)|VK_ERROR_",
    "memory": r"oom[-._ ]kill|out of memory|killed process|failed to allocate",
    "kernel": r"kernel panic|(?:soft|hard) lockup|hardware error\]|machine check exception|"
              r"thermal shutdown|PCIe Bus Error|AER:.*(?:uncorrected|fatal)",
    "service": r"level=ERROR|runner process has terminated|truncat(?:ing|ed).*(?:input|prompt)",
}


def command(*args):
    try:
        p = subprocess.run(args, capture_output=True, timeout=6, text=True, errors="replace")
        if p.returncode == 0:
            return p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def number(path, divisor=1):
    raw = read(path)
    try:
        return int(raw) / divisor if divisor != 1 else int(raw)
    except (ValueError, TypeError):
        return None


def gpu(device):
    matches = [p for p in Path("/sys/class/drm").glob("card[0-9]*/device")
               if read(p / "device") == device and read(p / "vendor") == "0x1002"]
    if len(matches) != 1:
        return {}
    root, = matches
    hw = [p for p in root.glob("hwmon/hwmon*") if read(p / "name") == "amdgpu"]
    data = {"device": device, "pci": root.resolve().name, "driver": (root / "driver").resolve().name,
            "state": read(root / "power/runtime_status"),
            "total": number(root / "mem_info_vram_total"), "used": number(root / "mem_info_vram_used"),
            "busy_pct": number(root / "gpu_busy_percent"),
            "clock": read(root / "power_dpm_force_performance_level")}
    if len(hw) == 1:
        h, = hw
        data.update(power_cap_w=number(h / "power1_cap", 10**6),
                    power_w=number(h / "power1_average", 10**6), fan_mode=number(h / "pwm1_enable"))
        for label in ("edge", "junction", "mem"):
            stems = [p.name[:-6] for p in h.glob("temp*_label") if read(p) == label]
            if len(stems) == 1:
                data[label] = number(h / (stems[0] + "_input"), 1000)
                data[label + "_crit"] = number(h / (stems[0] + "_crit"), 1000)
    return data


def sample():
    p = profile()
    fields = dict(re.findall(r"^(\w+):\s+(\d+) kB$", read(Path("/proc/meminfo")) or "", re.M))
    psi = re.search(r"^full avg10=([0-9.]+) ", read(Path("/proc/pressure/memory")) or "", re.M)
    cpu = [f for h in Path("/sys/class/hwmon").glob("hwmon*") if read(h / "name") == "k10temp"
           for f in h.glob("temp*_label") if read(f) == "Tctl"]
    mem = {k: int(fields[k]) * 1024 if k in fields else None
           for k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")}
    vmstat = dict(re.findall(r"^(pswpin|pswpout) (\d+)$", read(Path("/proc/vmstat")) or "", re.M))
    return {"kernel": platform.release(), "dedicated": gpu(p["dedicated_device"]),
            "integrated": gpu(p["integrated_device"]), "memory_bytes": mem,
            "swap_pages": {k: int(v) for k, v in vmstat.items()},
            "psi_full_avg10": float(psi[1]) if psi else None,
            "cpu_c": number(cpu[0].with_name(cpu[0].name[:-6] + "_input"), 1000)
            if len(cpu) == 1 else None,
            "cpu_crit": number(cpu[0].with_name(cpu[0].name[:-6] + "_crit"), 1000)
            if len(cpu) == 1 else None,
            "disk_free_bytes": shutil.disk_usage(".").free}


def awake_sample():
    """Hold only the selected dedicated render node open during the host sample."""
    p = profile()
    d = gpu(p["dedicated_device"])
    if d.get("state") != "suspended":
        snapshot = sample()
        measured = snapshot["dedicated"]
        if measured.get("state") != "suspended" and all(
                measured.get(k) is not None for k in ("power_w", "edge", "junction", "mem", "busy_pct")):
            return snapshot
        # Autosuspend may race the first state read. Take one verified awake
        # measurement before reporting missing channels to the caller.
    if d.get("driver") != "amdgpu" or not 23*GIB <= (d.get("total") or 0) <= 25*GIB:
        raise ValueError("Dedicated device identity unavailable for telemetry wake")
    root = Path("/sys/bus/pci/devices") / d["pci"]
    nodes = list((root / "drm").glob("renderD[0-9]*"))
    if len(nodes) != 1:
        raise ValueError("Cannot identify a unique dedicated render node")
    node, = nodes
    dev = Path("/dev/dri") / node.name
    expected = read(node / "dev")
    def matches(info):
        return (stat.S_ISCHR(info.st_mode)
                and f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}" == expected)
    if not matches(dev.lstat()):
        raise ValueError("Dedicated render node mismatch")
    fd = os.open(dev, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not matches(os.fstat(fd)):
            raise ValueError("Opened render node mismatch")
        time.sleep(1)
        return sample()
    finally:
        os.close(fd)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def concerns(s):
    issues = []
    p = profile()
    d, i = s["dedicated"], s["integrated"]
    mem = s["memory_bytes"]
    if s["kernel"] != p["kernel"]:
        issues.append("Kernel differs from profile")
    if (d.get("device"), d.get("driver"), i.get("device"), i.get("driver")) != (
            p["dedicated_device"], "amdgpu", p["integrated_device"], "amdgpu"):
        issues.append("GPU role or driver unverified")
    total, used = d.get("total"), d.get("used")
    if not (finite(total) and finite(used) and 23*GIB <= total <= 25*GIB
            and 0 <= used < total and total - used > 3*GIB):
        issues.append("VRAM identity, availability or headroom")
    if not finite(mem["MemAvailable"]) or mem["MemAvailable"] <= 6*GIB:
        issues.append("RAM availability or headroom")
    if not finite(s["psi_full_avg10"]) or not 0 <= s["psi_full_avg10"] < 5:
        issues.append("Memory pressure unavailable or elevated")
    if (None in (mem["SwapFree"], mem["SwapTotal"]) or set(s["swap_pages"]) != {"pswpin", "pswpout"}):
        issues.append("Swap telemetry unavailable")
    if (d.get("power_cap_w") != p["power_cap_w"] or d.get("clock") != "auto"
            or d.get("fan_mode") != 2 or not finite(d.get("power_w"))):
        issues.append("Dedicated power or cooling unverified")
    if d.get("busy_pct") != 0:
        issues.append(GPU_IDLE_ISSUE)
    if s["disk_free_bytes"] < 512 * 1024**2:
        issues.append("Less than 512 MiB free disk")
    for label, value, ceiling, hw in (
        ("CPU Tctl", s["cpu_c"], 85, s["cpu_crit"]),
        ("dedicated edge", d.get("edge"), 80, d.get("edge_crit")),
        ("dedicated junction", d.get("junction"), policy.JUNCTION_WARNING_C, d.get("junction_crit")),
        ("dedicated memory", d.get("mem"), 90, d.get("mem_crit")),
        ("integrated edge", i.get("edge"), 85, i.get("edge_crit")),
    ):
        limit = min(ceiling, hw) if finite(hw) and hw > 0 else ceiling
        if not finite(value) or not 0 < value < limit:
            issues.append(label + " temperature unavailable or elevated")
    return issues


def service(*, expected_kv=None):
    raw = command("systemctl", "show", "ollama.service", "-p", "ActiveState", "-p", "MainPID",
                  "-p", "Environment")
    props = dict(line.split("=", 1) for line in (raw or "").splitlines() if "=" in line)
    pid = props.get("MainPID", "")
    active = (props.get("ActiveState") == "active" and pid.isdecimal()
              and read(Path("/proc") / pid / "comm") == "ollama")
    try:
        fields = shlex.split(props.get("Environment", ""))
    except ValueError:
        fields = []
    env = dict(f.split("=", 1) for f in fields if "=" in f)
    settings = {k: env.get("OLLAMA_" + k) for k in SETTINGS}
    listeners = command("ss", "-H", "-ltn", "sport = :11434")
    rows = (listeners or "").splitlines()
    loopback = len(rows) == 1 and rows[0].split()[3:4] == ["127.0.0.1:11434"]
    clients = command("ss", "-Htn", "state", "established", "sport = :11434")
    data = {"active": active, "loopback": loopback, "unit_settings": settings,
            "established": len(clients.splitlines()) if clients is not None else None}
    issues = []
    if not active or not loopback:
        issues.append("Active service and sole loopback listener unverified")
    if data["established"] != 0:
        issues.append("Competing client or connection visibility unknown")
    for k, v in {"NO_CLOUD":"1", "NUM_PARALLEL":"1", "MAX_LOADED_MODELS":"1",
                 "KV_CACHE_TYPE":expected_kv or profile()["configured_kv"]}.items():
        if settings[k] != v:
            issues.append("Unit setting differs or unknown: " + k)
    return data, issues


def journal(scope, *select):
    base = ("journalctl", "--no-pager", "-q", "-o", "cat", *select)
    if not command(*base, "-n", "1"):
        return None
    # Ask journald to filter before returning text. Store counts only.
    counts = {}
    for kind, pattern in FAULTS.items():
        result = subprocess.run([*base, *scope, "--case-sensitive=no", "--grep", pattern],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6)
        # journalctl --grep returns 1 for a readable journal with zero matches.
        if result.returncode not in (0, 1) or result.stderr:
            return None
        counts[kind] = len(result.stdout.splitlines())
    return counts
