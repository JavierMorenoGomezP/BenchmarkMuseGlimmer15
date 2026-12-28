# Muse Glimmer 1.5 on a 24 GB Radeon

This benchmark will determine which programming requests the installed Ollama build can answer correctly, how long they take, and when LocalAIProg should split a task. **The instrumented cold request stopped on paging before an answer.** The current profile pins the build and identifies the existing editor preset as a candidate. The next parts repeat the idle and cold measurements with the display on integrated graphics.

## From the repository root

Python 3.11+ on Ubuntu. The CLI and tests use the standard library. Run these commands in the same shell.

```bash
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench profile
python3 -m unittest discover -s tests -v
python3 -m glimmerbench preview phase01p01d_igpu_idle
python3 -m glimmerbench preview phase01p01d_igpu_idle --sleep
python3 -m glimmerbench preflight
```

Preflight reads local metadata, resources and journal fault categories. It prints a unique file path under `.local/preflight/` and returns 2 when it finds blockers. If the idle dedicated GPU is suspended, use `python3 -m glimmerbench preflight --wake-gpu` to briefly wake it for sensor reads. The [journal review procedure](docs/protocol.md#reviewing-a-display-startup-event) covers the isolated integrated-display startup timeout. The command leaves the GPU power policy under system control. To review the most recent report from this checkout:

```bash
python3 -m json.tool "$(ls -t .local/preflight/*.json | head -1)"
```

## Next live test

Run the zero-chat control first. It observes 30 seconds of idle activity after admission and checks recovery.

```bash
PYTHONPATH=src python3 -m glimmerbench run phase01p01d_igpu_idle
```

After a passing control on the same boot, run the instrumented cold comparison. It waits up to 120 s for a continuous 30-second idle window before starting the queue. A pre-start refusal preserves the control and sends zero chat requests.

```bash
PYTHONPATH=src python3 -m glimmerbench preview phase01p01e_igpu_load
PYTHONPATH=src python3 -m glimmerbench run phase01p01e_igpu_load
```

Both commands leave the PC on. Append `--sleep` only for power-off after queue cleanup and one cancellable 120-second countdown. Powering off after the control ends the same-boot comparison. Ctrl+C during execution pauses the queue. Inspect the printed run directory's `result.json` and `samples.jsonl`; a started part cannot be dispatched a second time without review.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
