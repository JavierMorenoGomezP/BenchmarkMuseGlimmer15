# Session handoff · 2026-12-28

**Latest result:** 03c (36d2d738) dispatched one cold request on the previous boot. At the stop the host recorded +5 swap-in and +5,293 swap-out pages, Ollama recorded +0 and +62 respectively and 32 major faults. No scored answer; release unverified. A later invocation was refused before dispatch because the one-shot run directory already existed. Both the previous kernel and service fault screens were clean on review.

**Next action:** repeat the paired control and cold test on the current boot, where DRM reports one enabled HDMI output on the iGPU and none on the RX 7900 XTX. Preflight returned zero blockers after review of the isolated iGPU startup display event. Compare results with 03b/03c; reboot and background workload also changed. The display move alone cannot be identified as the cause. The new IDs preserve all original attempts.

```bash
PYTHONPATH=src python3 -m glimmerbench run phase01p01d_igpu_idle
# After a passing idle control, on the same boot:
PYTHONPATH=src python3 -m glimmerbench run phase01p01e_igpu_load
```

**Previous cold result:** the controlled post-reboot repeat 2b52d86e completed 31 idle samples spanning 30.007 s with stable paging, then failed during cold load. The table uses monotonic offsets from dispatch and differences from the corresponding run baseline. Pages are 4,096 bytes.

| Attempt | First violating sample | Host swap-in / swap-out | Available RAM at stop | Answer / release |
|---|---:|---|---:|---|
| First cold call ce5e5d73 | +0.90 s | +80 / 0 pages | 25.84 GiB | Unscored / unverified |
| Post-reboot 2b52d86e | +4.91 s | 0 / +284 pages | 27.44 GiB | Unscored / unverified |

During the repeat the journal reported the ROCm backend, an RX 7900 XTX fit estimate of 16,558 MiB and projector sizing. Memory-mapped target tensor loading began at +1.25 s. At +5.14 s Ollama logged cancellation before the server became ready. The fit figures are estimates. No sample observed target residency or a completed answer. At +5.91 s the Ollama worker and peer had disappeared, with swap-out now +286 pages. The existing recovery gate requires unchanged paging counters. No verified release, decode speed, active draft, or coding-quality result follows. The trigger was swap-out on the second attempt; the sampled RAM and VRAM had ample headroom. The existing host-wide counters cannot determine which workload paged.

## REV-20261227 · Integrated display startup

On each of four consecutive boots the journal showed one optc31_disable_crtc REG_WAIT timeout on the integrated graphics device, 0.185–0.208 s after its amdgpu initialization. The current instance was at 7.637 s of uptime. The dedicated GPU initialized at a different PCI address. The current-boot fault screen found only that display entry. This identifies the source and timing. The underlying driver timeout remains unexplained. The AMD driver function disables the display timing generator. [Linux driver source](https://sources.debian.org/src/linux/7.0.4-1/drivers/gpu/drm/amd/display/dc/optc/dcn31/dcn31_optc.c)

Recorded a private receipt for this one reviewed journal cursor and boot. The preflight preserves the count and reports the event as an advisory. A passive snapshot while the dedicated GPU was suspended could not read its sensors. A fresh `preflight --wake-gpu` returned 0 with the dedicated GPU 0% busy, edge/junction/memory 35/43/46 °C and power cap 272 W. Ollama had zero resident models or clients. All 20 offline tests passed. Review instructions appear in the [protocol](protocol.md#reviewing-a-display-startup-event).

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

Local snapshots are ignored by Git. Both cold tests use the same 180-second request, 45-second release and 300-second queue budgets. The command at the top is the currently eligible part.
