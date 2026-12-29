# Muse Glimmer 1.5 on a 24 GB Radeon

This benchmark will determine which programming requests the installed Ollama build can answer correctly, how long they take, and when LocalAIProg should split a task. The iGPU-display control and one cold 4K integer request passed with verified release. The cold call spent 20.13 of 21.18 seconds loading. With the same worker resident, the repeat took 0.626 s and the changed input took 0.807 s. Both answers were correct and release was verified. The editor preset remains a candidate.

## From the repository root

Use Ubuntu and Python 3.11 or newer. Running from source needs only the standard library. The package build dependency in `pyproject.toml` is unnecessary for these commands.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 --version
python3 -m glimmerbench profile
python3 -m unittest discover -s tests -v
python3 -m glimmerbench preview phase03p03_windows
python3 -m glimmerbench preview phase03p03_windows --sleep
# Review requires the six local evidence directories.
python3 -m glimmerbench review phase03p02_occupancy
```

## Latest result

All 36 planned lookup cases passed across six attempts, including three cold repeats. At low effort the model retrieved values at the start, middle and end of 20,482 input tokens in a 32K window. Across 15 matched prompts the 32K window used about 58 MiB more dedicated VRAM than 16K. All four requested efforts answered the matched lookups correctly. Low was fastest in each comparison.

See the [measured results](docs/state.md#06b--occupancy-complete) and [owner commands](docs/state.md#owner-commands). The next [six-call queue](docs/protocol.md#06c--initial-large-windows) tests 64K, 96K and 128K before programming tasks. Each window gets the same 20K middle lookup followed by a half-window lookup at low effort. The runner verifies the actual resident context and stops at the first failed gate.

LocalAIProg is the separate editor named in the [project brief](docs/first-session.md). Its proposed Glimmer settings are recorded in [the reference index](REFERENCES.md). It shares the GPU with the benchmark. See [sharing client locks](docs/protocol.md#sharing-client-locks) for separate Linux accounts.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
