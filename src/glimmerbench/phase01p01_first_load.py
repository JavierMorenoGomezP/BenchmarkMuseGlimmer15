"""Versioned preview and terminal evidence checks for the first text request."""
from . import profile

ID = "phase01p01_first_load"
FIXTURE = "boundary-v1"
SCORER = "exact-integer-v1"
PROMPT = ("Python 3: what integer does sum(i for i in range(7) if i % 2 == 0) "
          "return? Answer with the integer alone.")
MAX_OUTPUT = 512


def plan(sleep=False):
    return {
        "id": ID, "fixture": FIXTURE, "scorer": SCORER, "mode": "offline preview",
        "question": "Can the pinned cold text model answer and release within desktop limits?",
        "placement": "automatic", "estimated_minutes": [1, 3], "max_evaluated_input": 512,
        "prerequisite": "phase00p02_live_guards passed and clean host admission under shared locks",
        "stop_on": ["cancel or deadline", "missing or stale telemetry", "critical resource reading",
                    "three consecutive same-signal warnings", "fault, paging, identity change or competing client",
                    "truncation, invalid stream or unverified release"],
        "advance_if": "Observed intended load, exact answer, healthy resources and verified idle release",
        "run_directory": ".local/runs/" + ID + "/<unique-run-id>/",
        "expected_visible": "12", "max_requests": 1, "retries": 0,
        "chat_seconds": 180, "release_seconds": 45, "queue_seconds": 300,
        "endpoint": "http://127.0.0.1:11434/api/chat",
        "request": {"model": profile()["tag"], "messages": [{"role": "user", "content": PROMPT}],
                    "stream": True, "truncate": False, "think": "low", "keep_alive": "5s",
                    "options": {"num_ctx": 4096, "num_predict": MAX_OUTPUT,
                                "temperature": 0, "seed": 7900}},
        "shutdown": ("Live queue would finalize evidence and cleanup, hold the lock and count "
                     "down 120 seconds once. Ctrl+C cancels power-off. Preview has no effects."
                     if sleep else "No power-off requested."),
        "live_enabled": False,
    }


def answer_passes(visible, final, *, tool_calls=False, expected="12", max_input=512, max_output=MAX_OUTPUT):
    """Require a complete exact integer within the selected fixture budgets."""
    if not isinstance(final, dict):
        return False
    count = final.get("eval_count")
    prompt = final.get("prompt_eval_count")
    return (final.get("model") == profile()["tag"] and final.get("done") is True
            and final.get("done_reason") == "stop" and not final.get("error")
            and not final.get("truncated")
            and type(prompt) is int and 0 < prompt <= max_input
            and type(count) is int and 0 < count < max_output
            and not tool_calls and isinstance(visible, str) and visible.strip() == expected)
