# Reference index for the Glimmer benchmark

## The target on this PC

Last observed on 26 December 2026. Recheck before proposing a first load. Ubuntu 26.04.1 LTS, Ryzen 9 7900X3D, 32 GB RAM, dedicated Radeon RX 7900 XTX 24 GB, display on integrated graphics, configured GPU cap 272 W. The last observed kernel was 7.0.0-56-generic and Ollama was 0.40.26 at 127.0.0.1:11434, with cloud disabled, one slot, one loaded model and Q4_0 KV configured.

Installed tag `muse-glimmer-1.5:latest`, observed tag digest `3f2693b5ab12fd2daa553a1ea6f1866cde3c0e3687283c31a637ffdff82e2edf`. Ollama reported 27.9B parameters, Q4_K_S weights, a 1,048,576-token model context and low/medium/high/xhigh reasoning, default xhigh. The package included a text model, vision projector and draft weights. Inventory alone does not establish which components were active in a text request.

The existing LocalAIProg Glimmer preset is a **candidate**. It requests medium effort, 16,384 context, 10,240 input cap, 4,096 output, temperature 0, seed 7900 and automatic placement. It passed metadata and resource checks. The integration session performed zero Glimmer inference requests. Programming performance, quality and effective placement remain open. The editor uses a byte estimate before chat and verifies the reported prompt count afterward. Use actual rendered or evaluated tokens and report any measurement limitations in controlled fill tests.

## Previous work to read

Use the following pinned snapshots for reproducibility. The local repositories are read-only references. Use links and relative paths when sharing the project. Carry over licensed code only after checking provenance and its fixtures.

| Source | Read first | What it contributes |
| --- | --- | --- |
| [Qwen4 snapshot](https://github.com/JavierMorenoGomezP/BenchmarkQwen435BA3b/tree/194b1b82da9363d0f14f53184005ce794b50d0b6), local `~/Projects/BenchmarkQwen435BA3b` | `docs/protocol.md`, `docs/state.md`, `docs/evidence.csv` | Safety thresholds, controlled comparisons, scoring decisions, resource failures and release investigations. A correct answer can have an unverified release. |
| Same snapshot | `configs/localai-prog.json`, `src/llmbench/programming.py`, `tests/test_programming.py` | Existing Glimmer candidate, build identity and actual request settings. The editor preset is a useful comparison target for the final recommendation. |
| Same snapshot | `src/llmbench/desktop.py`, `monitor.py`, `runner.py`, `evidence.py` in the same package, `tests/test_phase1_load.py` | Independent sensor sampling, competing-client checks, watchdog, cancellation, release and durable records. Inspect tests alongside code. |
| Same snapshot | `src/llmbench/phase5_queue.py`, `tests/test_phase5_queue.py` | Explicit part selection, checkpointing and the cancellable two-minute power-off countdown. Earlier experiment IDs and retry exceptions belong to the old campaign. |
| Same snapshot | `tests/test_phase3p2_fill.py`, `Qwen4-AI-Context.md`, `configs/qwen4.toml` | Examples of occupancy verification and a concise measured handoff. Qwen-specific prompts, placement, MTP and limits need fresh Glimmer evidence. |
| [Qwen 3.8 snapshot](https://github.com/JavierMorenoGomezP/BenchmarkQwen3827B/tree/e24049b87ff487d4d88086f53fed9f89d56f7d2d), local `~/Projects/BenchmarkQwen3827B` | `README.md`, `benchmark.toml`, `ollabench/monitor.py`, `tests/test_thermal.py` | Earlier Ollama-only architecture, thermal fixtures and methodology on this desktop. |

Optional local reading in the Qwen4 checkout includes `.local/handoff/Qwen4Report.pdf`, `.local/references/Qwen38-AI-context.md` and `.local/references/Qwen38-final-report.pdf`. These are generated or local reference files. The pinned documentation above is sufficient to begin on a fresh checkout. Leave the old raw run directories, archives, virtual environments and model blobs in place.

## Starting points for the next chat's research

Begin with the [Ollama model listing](https://ollama.com/library/muse-glimmer-1.5), follow its publisher and upstream model-card links, and consult the [Ollama chat API](https://docs.ollama.com/api/chat). Find dated third-party measurements independently. The next chat should maintain its research summary in `docs/research.md`, record the search date and make applicability to the installed build explicit.
