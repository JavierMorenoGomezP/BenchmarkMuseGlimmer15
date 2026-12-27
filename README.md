# Muse Glimmer 1.5 on a 24 GB Radeon

This benchmark will determine which programming requests the installed Ollama build can answer correctly, how long they take, and when LocalAIProg should split a task. **No local inference has run.** The current profile pins the build and identifies the existing editor preset as a candidate. The first request is available as an offline preview.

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

Preflight reads local metadata, resources and journal fault categories. It prints a unique file path under `.local/preflight/` and returns 2 when it finds blockers. A suspended GPU can have unavailable sensors. The command leaves the GPU power policy under system control. To review the most recent report from this checkout:

```bash
python3 -m json.tool "$(ls -t .local/preflight/*.json | head -1)"
```

The CLI exposes no live inference command yet. Both previews are offline. In a future explicitly started hardware queue, `--sleep` requests normal Ubuntu power-off after cleanup and one cancellable 120-second countdown.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
