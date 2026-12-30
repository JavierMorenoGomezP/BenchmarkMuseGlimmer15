"""Estimate queue completion independently of the monotonic safety deadlines."""
from datetime import datetime
import time


def case_seconds(case):
    """Planning weights, not token limits. Include cold setup, release and cooling."""
    request = case.get("request", {})
    options = request.get("options", {})
    effort = case.get("effort", request.get("think", "low"))
    target = case.get("target_input", 512)
    cap = options.get("num_predict", 2048)
    # Large lookup traces varied much more by effort than by window size.
    typical = {"low": 400, "medium": 4500, "high": 10500, "xhigh": 16500}[effort]
    if target >= 80 * 1024 and effort in ("high", "xhigh"):
        typical *= 2
    # Allow a small tail for long generations when more room is available.
    generation = min(typical, cap) + 0.05 * max(0, cap - typical) if effort in ("high", "xhigh") else min(typical, cap)
    if case.get("label", "").startswith("warm_"):
        return 5
    return 23 + target / 790 + generation / 70


def finish_time(start_date, now, remaining):
    finish = datetime.fromtimestamp(now + remaining)
    days = (finish.date() - start_date).days
    return finish.strftime("%H:%M") + (f" +{days}" if days > 0 else "")


class Progress:
    def __init__(self, plan, carried=0):
        self.offset = carried
        self.cases = plan.get("cases") or [{"label": plan["id"]}]
        estimates = plan.get("estimated_minutes_with_million", plan["estimated_minutes"])
        total = plan.get("estimated_seconds", sum(estimates) * 30)
        weights = [case_seconds(case) for case in self.cases]
        factor = total / sum(weights)
        self.seconds = [w * factor for w in weights]
        self.started = time.monotonic()
        self.start_date = datetime.fromtimestamp(time.time()).date()

    def announce(self, index, label):
        # Include the observed intervals between starts (release and cooling too).
        # One average case of prior weight dampens an unusually slow first load.
        elapsed = time.monotonic() - self.started
        prior = sum(self.seconds) / len(self.seconds)
        scale = (elapsed + prior) / (sum(self.seconds[:index]) + prior) if index else 1
        remaining = sum(self.seconds[index:]) * scale
        eta = finish_time(self.start_date, time.time(), remaining)
        print(f"[{self.offset + index + 1}/{self.offset + len(self.cases)}] {label} | ETA {eta}", flush=True)
