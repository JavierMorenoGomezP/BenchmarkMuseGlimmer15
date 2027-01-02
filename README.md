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
python3 -m glimmerbench campaign preview I --temporary-profiles --brief
# Review requires the saved local evidence.
python3 -m glimmerbench campaign review A F E O B C G H G8 H8 --brief
python3 -m glimmerbench review phase03p02_occupancy
python3 -m glimmerbench review phase03p03_windows
python3 -m glimmerbench review phase03p04_matched_windows
python3 -m glimmerbench review phase04p01_effort
python3 -m glimmerbench review phase04p01a_harder_repairs
python3 -m glimmerbench review phase04p02_output
python3 -m glimmerbench review phase06p01a_retrieval
python3 -m glimmerbench review phase04p03_code_windows
# Exit 2 is expected for this stopped run.
python3 -m glimmerbench review phase06p01_expansion
```

[Campaign I](docs/campaigns.md#terminal-commands) is ready for a 184-request comparison of multi-file repairs at 64K with Q4 and Q8 KV. The guide covers the one-use profile helper, explicit resume, review and optional power-off.

## Latest result

The [programming window study](docs/state.md#08c--programming-window-results) completed 36/36 with 33 correct. At 40K input, 64K and 128K gave identical repairs and nearly identical times. The [64K baseline](docs/state.md#08d--completed-64k-baseline) verified 284 calls with 273 correct. F scored 23/32 on selected challenges, E scored 94/96 across six-turn conversations and O scored 8/15 including deliberate overflow. B scored 54/56 with Q8 versus 47/56 with Q4. C scored 51/56 with f16. D stopped during loading at 1.28 GiB free with Flash Attention off. D128 loaded at batch 128 but crossed the 3 GiB margin during prompt processing. On q4_0, [G and H](docs/state.md) scored 96/96 on new tasks and 188/192 on 12-turn sessions. All four misses involved one ambiguous Java instruction. The [Q8 repeats](docs/state.md) scored 95/96 and 187/192 in 3 h 15 min. Both cache profiles produced 12/16 perfect sessions.

The [128K retrieval comparison](docs/state.md#08b--retrieval-reliability-results) verified all 43 calls and release. Medium answered all nine tested 64K–96K lookups correctly. The four matched output controls had the same outcomes as their dynamic counterparts. See the [configuration inventory](docs/programming-configuration.md) for the controls available on this build.

The [large-context test](docs/state.md#08a--large-window-occupancy-stopped) verified 24 calls at 192K and 256K. All eight 25% fill lookups passed, compared with three of 16 at higher fills. The first 512K call stopped below the 3 GiB free VRAM margin. Release was unverified and 1M was never attempted.

The [output comparison](docs/state.md#08--output-allowance-results) verified all 96 calls. At high effort, 12,288 was the smallest tested output allowance that passed all eight short repairs in each of the 32K, 64K and 128K windows. The 16,384 control also passed and took less total request time.

The [harder programming comparison](docs/state.md#07a--harder-programming-results) verified all 32 cold calls and release. High alone passed 8/8 at 32K context with 16,384 output tokens. Low passed 5/8, medium 3/8 and xhigh 7/8. Programming runs and reviews now end with a table. Full details remain in each run’s private `result.json`.

The [programming comparison](docs/state.md#07--programming-results) verified 48 cold calls. Low, medium and high each passed all 12 attempts on six Python repairs. Low finished fastest in every matched group. Xhigh passed 10/12 and twice reached 8,192 tokens without answering the rotating parity lane task.

All 36 planned lookup cases passed across six attempts, including three cold repeats. At low effort the model retrieved values at the start, middle and end of 20,482 input tokens in a 32K window. Across 15 matched prompts the 32K window used about 58 MiB more dedicated VRAM than 16K. All four requested efforts answered the matched lookups correctly. Low was fastest in each comparison.

The [large-window run](docs/state.md#06c--large-window-results) passed 6/6, including a 65,534-token middle lookup at 128K. For the matched 20,482-token input, 64K through 128K took 26.18–26.27 s. The runtime changed its batch size between the smaller and larger windows.

The [matched comparison](docs/state.md#06d--matched-window-results) passed 30/30 at low, medium and high. With the same 10,241-token prompt and verified 512 batch and microbatch, median generation rates changed by less than 0.3% from 16K to 128K at each effort. Low returned the answer fastest. Two 16K xhigh attempts exhausted their output limits before answering.

LocalAIProg is the separate editor named in the [project brief](docs/first-session.md). Its proposed Glimmer settings are recorded in [the reference index](REFERENCES.md). It shares the GPU with the benchmark. See [sharing client locks](docs/protocol.md#sharing-client-locks) for separate Linux accounts.

## Continue the benchmark

Start with the [experiment register](docs/experiments.md) and [current state](docs/state.md). The [protocol](docs/protocol.md) specifies how a request qualifies, the [research notes](docs/research.md) give the closest AMD measurements, and the [reference index](REFERENCES.md) pins the earlier desktop campaigns. The [original first-session brief](docs/first-session.md) is preserved. Update the machine-readable profile and publish a short standalone AI context only when holdout and operating-limit evidence supports a measured recommendation.
