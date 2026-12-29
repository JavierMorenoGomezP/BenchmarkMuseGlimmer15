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
python3 -m glimmerbench preview phase03p02_occupancy
python3 -m glimmerbench preview phase03p02_occupancy --sleep
```

## Latest result

Both 8K and 16K allocation cases passed with verified release. Minimum free VRAM was 4.77 and 4.74 GiB respectively, using only 185 prompt tokens each. The next queue tests actual inputs in 16K and 32K windows, with low, medium, high and xhigh on matched prompts. It requires more than 3 GiB of sampled free VRAM for each case. See the [owner commands](docs/state.md#owner-commands) and [experiment register](docs/experiments.md) for the limits and later work.

LocalAIProg is the separate editor named in the [project brief](docs/first-session.md). Its proposed Glimmer settings are recorded in [the reference index](REFERENCES.md). It shares the GPU with the benchmark. See [sharing client locks](docs/protocol.md#sharing-client-locks) for separate Linux accounts.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
