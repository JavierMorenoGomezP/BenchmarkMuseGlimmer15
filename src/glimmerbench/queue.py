"""Shared terminal lifecycle. Only fixture callers until the live driver is qualified."""
import subprocess
import time


def power_off():
    subprocess.run(["systemctl", "--no-ask-password", "poweroff"], check=True, timeout=10)


def countdown(delay=time.sleep, poweroff=power_off, announce=print):
    try:
        for remaining in range(120, 0, -1):
            if remaining % 10 == 0 or remaining <= 5:
                announce(f"Powering off in {remaining} seconds. Ctrl+C cancels.", flush=True)
            delay(1)
    except KeyboardInterrupt:
        announce("Power-off cancelled.", flush=True)
        return False
    poweroff()
    return True


def run_queue(parts, *, lock, admit, start, execute, cleanup, finalize, sleep=False,
              shutdown=countdown):
    """Callers provide the shared lock and durable evidence callbacks.

    admit checks the complete selection under lock. start must persist the queue
    start before returning. execute persists each part start and terminal state.
    cleanup returns the observed release status even on interruption.
    """
    parts = tuple(parts)
    if not parts or len(set(parts)) != len(parts):
        raise ValueError("Select a nonempty ordered queue of distinct parts")
    with lock:
        admit(parts)
        start(parts)
        status = "failed"
        try:
            for part in parts:
                execute(part)
            status = "completed"
        except KeyboardInterrupt:
            status = "paused"
            raise
        finally:
            release = "unverified"
            try:
                release = cleanup()
            finally:
                finalize(status, release)
                if sleep:
                    shutdown()
