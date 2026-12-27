# Muse Glimmer 1.5 on a 24 GB Radeon

This benchmark will determine which programming requests the installed Ollama build can answer correctly, how long they take, and when LocalAIProg should split a task. **No local inference has run.** The current profile pins the build and identifies the existing editor preset as a candidate. The first cold request is ready for an explicit owner run.

## From the repository root

Python 3.11+ on Ubuntu. The CLI and tests use the standard library. Run these commands in the same shell.

```bash
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench profile
python3 -m unittest discover -s tests -v
python3 -m glimmerbench preview phase01p01_first_load
python3 -m glimmerbench preview phase01p01_first_load --sleep
python3 -m glimmerbench preflight
```

Preflight reads local metadata, resources and journal fault categories. It prints a unique file path under `.local/preflight/` and returns 2 when it finds blockers. If the idle dedicated GPU is suspended, use `python3 -m glimmerbench preflight --wake-gpu` to briefly wake it for sensor reads. The [journal review procedure](docs/protocol.md#reviewing-a-display-startup-event) covers the isolated integrated-display startup timeout. The command leaves the GPU power policy under system control. To review the most recent report from this checkout:

```bash
python3 -m json.tool "$(ls -t .local/preflight/*.json | head -1)"
```

## First live test

From the checkout root, run exactly one of these alternatives. The ordinary command leaves the PC on.

```bash
PYTHONPATH=src python3 -m glimmerbench run phase01p01_first_load
```

Append `--sleep` only if you want normal Ubuntu power-off after the queue ends and its 120-second countdown expires. Ctrl+C during the run pauses the queue and starts cleanup. Ctrl+C during the countdown cancels shutdown. A pre-start refusal never starts a countdown.

The first cold chat uses low effort, 4,096 context and at most 512 generated tokens. Allow 1–3 minutes, up to 5 minutes for the queue. The runner prints its directory under `.local/runs/phase01p01_first_load/`. Inspect `result.json` for hardware completion, answer and release. A missing result indicates interruption. Keep the directory for review. The one-shot command refuses a second attempt after a durable start. End-of-call journal polling and one-second samples can miss brief peaks, connections and placement changes.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
