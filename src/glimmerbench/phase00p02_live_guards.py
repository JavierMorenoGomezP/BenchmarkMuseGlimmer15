"""Admission, independent observations and durable evidence for the first cold call."""
from contextlib import ExitStack, contextmanager
import ctypes
import fcntl
import json
import os
from pathlib import Path
import pwd
import signal
import stat
import time
from uuid import uuid4

from . import desktop, metadata, policy, profile
from . import phase01p01_first_load as first

ID = "phase00p02_live_guards"
ROOT = Path(".local/runs") / first.ID
CLIENT_USER = Path(".local/client-user")
SMOKE = Path("Projects/BenchmarkQwen435BA3b/.local/smoke/smoke.lock")
LEGACY_DIR = Path("/tmp")


def client_owner():
    try:
        account = CLIENT_USER.read_text().strip()
    except FileNotFoundError:
        return os.getuid(), Path.home()
    try:
        user = pwd.getpwnam(account)
    except (KeyError, ValueError):
        raise RuntimeError(f"Unknown shared lock owner in {CLIENT_USER}") from None
    return user.pw_uid, Path(user.pw_dir)


def lock_files(qwen=None, legacy=None):
    """Resolve participating clients by account, never by an arbitrary fallback file."""
    uid = os.getuid()
    owner, home = client_owner() if qwen is None else (uid, Path.home())
    yield qwen or home / SMOKE, owner, False
    if owner != uid:
        # Keep the caller's own client coverage if it also has a Qwen4 installation.
        local = Path.home() / SMOKE
        try:
            local.lstat()
        except FileNotFoundError:
            pass
        else:
            yield local, uid, False
        yield LEGACY_DIR / f"ollabench-{owner}.lock", owner, False
    yield legacy or LEGACY_DIR / f"ollabench-{uid}.lock", uid, True


@contextmanager
def lock_file(path, owner, create, *, probe=False):
    flags = os.O_RDWR if create else os.O_RDONLY
    if create and not probe:
        flags |= os.O_CREAT
    try:
        fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError as exc:
        if probe and create and isinstance(exc, FileNotFoundError):
            yield None
            return
        raise RuntimeError(f"Cannot open shared inference lock {path} ({exc.strerror}). "
                           "Check the client account and lock permissions.") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != owner:
            raise RuntimeError(f"Unexpected shared lock owner or type at {path}")
        yield fd
    finally:
        os.close(fd)


def lock_access_issues():
    """Check access without creating or acquiring locks, even inside admission."""
    issues = []
    try:
        for spec in lock_files():
            try:
                with lock_file(*spec, probe=True):
                    pass
            except (OSError, RuntimeError) as exc:
                issues.append(str(exc))
    except (OSError, RuntimeError) as exc:
        issues.append(str(exc))
    return issues


@contextmanager
def shared_locks(qwen=None, legacy=None):
    with ExitStack() as stack:
        for spec in lock_files(qwen, legacy):
            fd = stack.enter_context(lock_file(*spec))
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Evidence:
    def __init__(self, root=ROOT):
        self.root = root
        self.path = root / uuid4().hex

    def admit(self):
        if self.root.exists() and any(self.root.iterdir()):
            raise RuntimeError("First-load attempt already exists. Review evidence before designing another attempt.")

    def start(self, manifest):
        self.path.mkdir(mode=0o700, parents=True)
        for directory in (self.root.parent.parent.parent, self.root.parent.parent, self.root.parent, self.root):
            sync_dir(directory)
        self.write("start", manifest)

    def write(self, name, data):
        with (self.path / (name + ".json")).open("x") as f:
            json.dump(data, f, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        sync_dir(self.path)


def child_guard(parent):
    # A supervisor crash must also close its child's client connection.
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise RuntimeError("Supervisor unavailable")
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def ollama_workers():
    resident_workers = []
    for path in Path("/proc").glob("[0-9]*/comm"):
        if desktop.read(path) in ("llama-server", "ollama_llama_ser"):
            groups = desktop.read(path.with_name("cgroup"))
            if not groups or not any(line.endswith("/ollama.service") for line in groups.splitlines()):
                return resident_workers, True
            stat_line = desktop.read(path.with_name("stat")) or ""
            fields = stat_line.rpartition(") ")[2].split()
            # PID plus kernel process start time distinguishes PID reuse.
            identity = (path.parent.name, fields[19]) if len(fields) > 19 else None
            resident_workers.append(identity)
    return resident_workers, False


def observation():
    host = desktop.awake_sample()
    rows = metadata.model_rows(metadata.read_metadata("ps"))
    resident = [{k: row.get(k) for k in ("name", "digest", "context_length", "size", "size_vram")}
                for row in rows]
    peers = desktop.command("ss", "-Htn", "state", "established", "sport = :11434")
    if peers is None:
        raise RuntimeError("Cannot verify Ollama connections")
    endpoints = [row.split()[-1] for row in peers.splitlines()]
    workers, foreign = ollama_workers()
    return dict(host=host, resident=resident, peers=endpoints, independent=foreign, worker_count=len(workers),
                worker_identity=workers[0] if len(workers) == 1 else None,
                kernel=desktop.journal([], "-k", "-b", "0"),
                service=desktop.journal(["--since", "2 minutes ago"], "-u", "ollama", "-b", "0"))


def monitor(send, parent, collect_paging=False):
    child_guard(parent)
    while True:
        t = time.monotonic()
        obs = observation()
        if collect_paging:
            from .paging import service_sample
            obs["ollama_cgroup"] = service_sample()
        send.send((t, obs))
        time.sleep(max(0, t + 1 - time.monotonic()))


def evaluate(obs, baseline, kernel, peer, streaks, *, context=4096, monitor_power=False):
    h = obs["host"]
    if obs["kernel"] != kernel or kernel is None or obs["service"] is None or any(obs["service"].values()):
        raise RuntimeError("New journal fault or lost visibility")
    if obs["independent"] or obs["worker_count"] > 1 or any(endpoint != peer for endpoint in obs["peers"]):
        raise RuntimeError("Competing inference client or worker")
    rows = obs["resident"]
    p = profile()
    if rows and (len(rows) != 1 or rows[0]["name"] != p["tag"]
                 or rows[0]["digest"] not in (p["digest"], "sha256:" + p["digest"])
                 or rows[0]["context_length"] != context):
        raise RuntimeError("Unexpected resident identity or context")
    if h["swap_pages"] != baseline["swap_pages"] or h["memory_bytes"]["SwapFree"] < baseline["memory_bytes"]["SwapFree"]:
        raise RuntimeError("Paging changed")
    # Idleness is evaluated at admission and release; GPU activity is expected during chat.
    d = h["dedicated"]
    if not desktop.finite(d["busy_pct"]) or not 0 <= d["busy_pct"] <= 100:
        raise RuntimeError("GPU activity unavailable")
    issues = desktop.concerns({**h, "dedicated": {**d, "busy_pct": 0}})
    free = d["total"] - d["used"]
    if (free <= 2*desktop.GIB or h["memory_bytes"]["MemAvailable"] <= 4*desktop.GIB
            or h["psi_full_avg10"] >= 20):
        raise RuntimeError(f"Critical memory limit. Free VRAM {free/desktop.GIB:.2f} GiB, "
                           f"available RAM {h['memory_bytes']['MemAvailable']/desktop.GIB:.2f} GiB, "
                           f"full memory PSI avg10 {h['psi_full_avg10']}%")
    for group, sensor, default in ((d, "edge", 90), (d, "junction", policy.JUNCTION_STOP_C),
                                   (d, "mem", 100), (h["integrated"], "edge", 95)):
        v = group.get(sensor)
        if not desktop.finite(v) or v <= 0 or v >= min(default, group.get(sensor+"_crit") or default):
            raise RuntimeError("Critical or missing thermal reading")
    warnings = {"RAM availability or headroom", "Memory pressure unavailable or elevated",
                "VRAM identity, availability or headroom", "dedicated edge temperature unavailable or elevated",
                "dedicated junction temperature unavailable or elevated", "dedicated memory temperature unavailable or elevated",
                "integrated edge temperature unavailable or elevated"}
    if (not desktop.finite(h["psi_full_avg10"]) or h["psi_full_avg10"] < 0
            or not 23*desktop.GIB <= d["total"] <= 25*desktop.GIB or not 0 <= d["used"] <= d["total"]):
        raise RuntimeError("Invalid resource telemetry")
    if monitor_power:
        warning = "Dedicated GPU power above configured cap"
        warnings.add(warning)
        if desktop.finite(d.get("power_w")) and d["power_w"] > p["power_cap_w"]:
            issues.append(warning)
    for issue in warnings:
        streaks[issue] = streaks.get(issue, 0) + 1 if issue in issues else 0
    if set(issues) - warnings or any(n >= 3 for n in streaks.values()):
        raise RuntimeError("Resource stop: " + ", ".join(issues))
    return issues


def idle_resources(h, base, *, waiting_for_gpu=False):
    issues = desktop.concerns(h)
    busy = h["dedicated"]["busy_pct"]
    if waiting_for_gpu and desktop.finite(busy) and 0 < busy <= 100 and issues == [desktop.GPU_IDLE_ISSUE]:
        issues = []
    return (not issues
            and h["dedicated"]["used"] <= base["dedicated"]["used"] + desktop.GIB//2
            and h["memory_bytes"]["MemAvailable"] >= base["memory_bytes"]["MemAvailable"] - desktop.GIB
            and h["swap_pages"] == base["swap_pages"]
            and h["memory_bytes"]["SwapFree"] >= base["memory_bytes"]["SwapFree"])


def recovered(obs, base, *, waiting_for_gpu=False):
    return (not obs["resident"] and not obs["worker_count"] and not obs["peers"]
            and idle_resources(obs["host"], base, waiting_for_gpu=waiting_for_gpu))
