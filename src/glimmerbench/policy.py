"""Pure checks for the future request supervisor. All times use a monotonic clock."""
from math import isfinite

ADMISSION_CHECKS = (10, 30, 50, 70, 90, 110, 120)
COOLING_CHECKS = tuple(range(3, 121, 3))
HOT_FINISH_C = 85
HOT_HOLD_SECONDS = 20
JUNCTION_WARNING_C = 95
JUNCTION_STOP_C = 100


def stop_reason(now, deadline, last_sample, *, monitor_alive, cancelled):
    if cancelled:
        return "cancelled"
    if not all(isinstance(t, (int, float)) and isfinite(t) for t in (now, deadline)):
        return "clock unavailable"
    if now >= deadline:
        return "timeout"
    if (not monitor_alive or not isinstance(last_sample, (int, float))
            or not isfinite(last_sample) or not 0 <= now - last_sample < 4):
        return "monitor lost or stale"
    return None


def temperatures(host):
    gpu = host["dedicated"]
    return {"CPU": host["cpu_c"], "GPU edge": gpu["edge"], "GPU junction": gpu["junction"],
            "GPU memory": gpu["mem"], "iGPU": host["integrated"]["edge"]}


def cooling_decision(seconds, required, *, admission=False):
    """Caller supplies all five ordered CPU, discrete and integrated sensor readings."""
    if seconds not in (ADMISSION_CHECKS if admission else COOLING_CHECKS):
        raise ValueError("Outside cooling schedule")
    if len(required) != 5 or any(type(t) not in (int, float) or not isfinite(t) or t <= 0
                                 for t in required):
        return "stop"
    hottest = max(required)
    if not admission:
        return "continue" if hottest < 66 else ("stop" if seconds == 120 else "wait")
    if seconds == 120:
        return "continue" if hottest <= 70 else "stop"
    return "continue" if hottest < 60 else "wait"


# New workload advancement policy. The completed cold-allocation-v1 protocol
# retains its original 4 GiB criterion to keep historical previews reproducible.
ADVANCE_FREE_VRAM_BYTES = 3 * 1024**3
