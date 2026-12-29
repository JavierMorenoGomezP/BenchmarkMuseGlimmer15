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
python3 -m glimmerbench preview phase03p04_matched_windows --resume 53b61fe40af446e7b83377256ef2aec7
python3 -m glimmerbench preview phase03p04_matched_windows --resume 53b61fe40af446e7b83377256ef2aec7 --sleep
# Review requires the saved local evidence.
python3 -m glimmerbench review phase03p02_occupancy
python3 -m glimmerbench review phase03p03_windows
```

## Latest result

All 36 planned lookup cases passed across six attempts, including three cold repeats. At low effort the model retrieved values at the start, middle and end of 20,482 input tokens in a 32K window. Across 15 matched prompts the 32K window used about 58 MiB more dedicated VRAM than 16K. All four requested efforts answered the matched lookups correctly. Low was fastest in each comparison.

The [large-window run](docs/state.md#06c--large-window-results) passed 6/6, including a 65,534-token middle lookup at 128K. For the matched 20,482-token input, 64K through 128K took 26.18–26.27 s. The runtime changed its batch size between the smaller and larger windows. The [matched comparison](docs/protocol.md#06d--matched-windows-and-efforts) checks 16K–128K at all four reasoning efforts with the same 10,241-token prompt and verified batch settings. The first three 16K calls passed. The 16K xhigh request returned no visible answer at either 2,048 or 5,120 output tokens. Eleven low, medium and high calls passed before the iGPU display went inactive. Resume at 96K high with 19 calls left. Use the GNOME idle inhibitor in the linked commands to keep the monitor awake. Xhigh remains unresolved. See [owner commands](docs/state.md#owner-commands) for preview, run and review.

LocalAIProg is the separate editor named in the [project brief](docs/first-session.md). Its proposed Glimmer settings are recorded in [the reference index](REFERENCES.md). It shares the GPU with the benchmark. See [sharing client locks](docs/protocol.md#sharing-client-locks) for separate Linux accounts.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
