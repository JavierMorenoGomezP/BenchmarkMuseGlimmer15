# Session handoff · 2026-12-27

**Last result:** completed the offline foundation and passive inventory. The final host preflight at 16:16 UTC returned **2 (blocked)**. Ollama was idle, but the dedicated GPU was 60% busy and had only 3.75 GiB free. The current kernel journal contained a GPU/display REG_WAIT timeout. GPU activity was also present four minutes earlier. No Glimmer inference requests have been made by this benchmark. No programming preset has qualified.

**One next action:** implement and fixture-test `phase00p02_live_guards` against the [admission, cancellation and release contract](protocol.md). This work can proceed offline while the GPU is busy. Before enabling the first live command, independently review the current-boot fault and obtain a fresh idle baseline. The [experiment register](experiments.md) contains the ordered prerequisites and gates.

## INV-20261227 · Metadata only

| Observation | Result and scope |
|---|---|
| Repository | New Glimmer Git root, branch main, no commits, origin points to BenchmarkMuseGlimmer15 on GitHub. All three handoff files matched the starter. Qwen4 HEAD 194b1b8 and Qwen 3.8 HEAD e24049b matched the full pins in REFERENCES.md. |
| Host | Ubuntu 26.04.1 LTS, kernel 7.0.0-56-generic, Ryzen 9 7900X3D, nominal 32 GB RAM. Dedicated Navi 31 amdgpu device 1002:744c with 23.98 GiB VRAM, consistent with the owner's RX 7900 XTX. PCI device ID alone covers several Navi 31 models. Separate amdgpu iGPU has 512 MiB VRAM. Display on iGPU is historical. |
| Service | Active Ollama 0.40.26 at sole listener 127.0.0.1:11434. /api/ps empty, zero observed established connections. Unit properties specify cloud disabled, one slot, one loaded model, Q4_0 KV and 32,768 context. Packaged ROCm 7.2 and Vulkan backends are available on disk. Effective inference backend, KV format and layer placement remain unknown. |
| Model | Installed muse-glimmer-1.5:latest digest 3f2693b5ab12fd2daa553a1ea6f1866cde3c0e3687283c31a637ffdff82e2edf. GGUF Q4_K_S, 27,854,794,240 parameters. Model advertises 1,048,576 tokens, /api/show serving context is 32,768. Advertised low/medium/high/xhigh, default xhigh. Package sampling defaults temperature 1, top_k 64, top_p 0.95. Template fingerprint in profile. |
| Components | Verified manifest sizes against file sizes. Text weights 15,686,273,440 bytes, projector 1,664,293,760, draft 1,883,980,192. These are file sizes. Bytes resident, KV allocation, active projector and draft acceptance require a live observation. |
| Resources | At 16:16 UTC, RAM available 17.20 GiB of 29.93 GiB OS-visible, swap used ~0.30 GiB of 8.00 GiB, PSI full avg10 0.00%. Current paging rate needs a sustained baseline. Dedicated GPU sampled 140 W at a 272 W cap with auto clocks/fan. Edge/junction/memory 55/63/68 °C, iGPU edge 52 °C, CPU Tctl 58.9 °C. These readings describe other desktop activity. |
| Fault screen | One GPU/display match in the current kernel boot and one in the preceding boot. Both included a display REG_WAIT timeout. No matching kernel memory faults or recent service errors in the screened intervals. Cause, impact and attribution remain open. No old Qwen exception applies. |
| Editor baseline | Candidate medium, 16,384 context, 10,240 input cap, 4,096 output, temperature 0, seed 7900, automatic placement. Origin and scope in REFERENCES.md. No local measured throughput, answer quality, release, context limit or split recommendation yet. |

## FIX-20261227 · Offline evidence

The standard-library suite passed 16 tests. It exercises metadata schema/build and device mismatches, occupied service/listener, memory/thermal pressure, stale sampling and timeout/cancel decisions, exact terminal answers and truncation, cooling endpoints, and the common queue's 120-second opt-in power-off. Queue tests mock clocks and shutdown, including success, failure, pause, countdown interruption, multi-part completion, pre-start refusal, absent flag and authorization failure. The request preview has no transport. Only the four metadata routes are available in the preflight client.

The remaining live gate requires real interoperable lock acquisition, durable per-attempt records and interrupted-start review, a separate watchdog with peer/fault and paging checks, a bounded stream worker and verified idle/memory recovery after cancellation or normal expiry. Exercise the integrated path with fake streams, fake host signals and crash injection before exposing a live command. A unit test of a timeout decision alone cannot establish that a blocked socket is cancellable.

## Reproduce from Ubuntu

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench profile
python3 -m unittest discover -s tests -v
python3 -m glimmerbench preview phase01p01_first_load
python3 -m glimmerbench preview phase01p01_first_load --sleep
python3 -m glimmerbench preflight
python3 -m json.tool "$(ls -t .local/preflight/*.json | head -1)"
```

Local snapshots are ignored by Git. The first proposed chat is capped at one request, low effort, 4,096 context, 512 output, 180 s for the request, 45 s for release, and 300 s for the queue. An eventual live run will store its evidence under `.local/runs/phase01p01_first_load/<unique-run-id>/`. The current CLI supports preview and metadata only. The optional shutdown behavior is described in the preview and tested with mocks.
