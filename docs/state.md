# Session handoff · 2026-12-29

**Next action** — Review the offline preview and fresh desktop preflight, then run `phase03p02_occupancy` once if clear. See [owner commands](#owner-commands). Order 05 is complete.

## 06 · Offline qualification

All 96 standard-library tests passed, including 16 for the new queue. Both preview modes passed. The pinned control, load, reuse and allocation evidence verified locally. No new live measurements. The [protocol](protocol.md#06--input-occupancy-and-effort) now requires **>3 GiB** minimum sampled free VRAM for each new case. The warning and immediate stop remain at ≤3 and ≤2 GiB. No hardware controls changed.

The queue compares low, medium, high and xhigh on matched middle lookups at about 2K and 10K actual input in both 16K and 32K contexts. It also checks lookup position, 6K and 20K input and three independent repeat loads. The local vocabulary estimate was within three tokens of each target. Only runtime counts qualify. One failure stops later cases, including 32K if 16K fails. Larger windows and sustained active sessions remain separate proposals.

## 05 · Cold allocation · 2026-12-29 11:02 UTC

Owner run `phase03p01_allocation/05058edd41d9442d86af2cf23a25abad` passed. Both per-case files match the queue summary. Both calls started with no model resident, used 185 prompt tokens and generated 72 tokens with low reasoning and a 512-token cap. Each returned exactly 12 and released independently.

| Requested and observed context | Load / total seconds | Reported prompt / generation tokens per second | Peak used / minimum free VRAM (GiB) | Peak power |
|---|---|---|---|---|
| 8,192 | 3.270 / 4.234 | 683.8 / 104.2 | 19.215 / 4.769 | 285 W |
| 16,384 | 3.281 / 4.241 | 683.2 / 104.9 | 19.245 / 4.740 | 288 W |

Across 39 samples, dedicated VRAM returned to about 0.026 GiB used after each release. Minimum available RAM was 26.29 GiB. No host or service swap-in/out was observed. The service recorded one major page fault over the queue. GPU junction peaked at 64 °C. Both power excursions were isolated single samples above the unchanged 272 W cap. Their duration and cause remain unknown.

Separate evidence from the local Ollama service journal, 11:02:25–11:03:11 UTC, confirms ROCm, target 53/53 and draft 6/6 layers offloaded and DFlash2 accepting 56 of 60 draft tokens in each request. The target used Q4_0 K and V. Its 13 full-context layers grew from 29.26 to 58.51 MiB of GPU KV buffers. The other 39 layers used the same 32.93 MiB sliding-window buffer in both cases. The draft used a 60 MiB F16 sliding-window buffer. These observations supplement the null backend fields in the saved result. Buffer sizes alone do not account for all GPU memory.

The approximately 30 MiB difference in sampled peak usage concerns short prompts only. The original 4 GiB rule checked whether to attempt 16K after 8K. It did not reserve VRAM. It added 1 GiB above the general warning threshold, with no measured requirement for that extra amount. Both cases exceeded it. Order 06 adopts the lower threshold above and preserves the historical allocation rule.

## FIX-20261229-05 · Allocation preview and power review

Reviewed the dedicated GPU samples around cold loading in the two successful 4K runs. In 03e the three successive readings were 59, 279 and 65 W. In 04 they were 39, 286 and 66 W. Each trace had one reading above the unchanged 272 W configured cap. These samples do not establish duration or cause. Keep the cap and existing protections unchanged. For order 05, log each excursion and stop on three consecutive readings above the configured cap. The [allocation protocol](protocol.md#05--cold-context-allocation) defines the advancement rule.

All 80 offline tests passed, including 16 allocation tests. Both CLI preview modes passed. The pinned control, cold and reuse evidence was verified locally. This offline qualification preceded the owner run above.

## 04 · Resident reuse · 2026-12-29 10:43 UTC

Owner-run `phase02p01_reuse/3f42f745cc7248b484cceb7e13d658a7` passed hardware, 3/3 exact answers and verified release. Each per-case file matches the summary. Three fresh chats used automatic placement, 4,096 context, low reasoning, 512 output, seed 7900 and temperature 0. Each reported 185 prompt tokens. Latencies exclude admission, cooling and cleanup.

| Case | Expected / observed | Load | First visible | Total | Generated tokens | Reported prompt / generation tokens per second |
|---|---|---:|---:|---:|---:|---:|
| Cold range(7) | 12 / 12 | 20.130 s | 21.181 s | 21.182 s | 72 | 657.1 / 94.0 |
| Identical resident repeat | 12 / 12 | 0.544 ms | 0.626 s | 0.626 s | 72 | 2678.1 / 129.9 |
| Resident range(9) | 20 / 20 | 0.479 ms | 0.806 s | 0.807 s | 74 | 745.7 / 133.0 |

Loading accounted for 95.0% of the cold request. Retaining the worker saved about 20 s per follow-up. The changed answer rules out a stale 12 in this example. All three showed separate reasoning. Visible token counts, prompt-cache counts, active backend, effective KV format, projector and draft use were unreported. The identical repeat had faster prompt evaluation, but no confirmed cache hit. One short series cannot establish sustained speed, an optimal keep-alive or programming quality.

The 31 admission samples covered 30.006 s. Across 58 subsequent samples, 32 consecutive resident observations had the same worker, digest and 4K context. Free dedicated VRAM reached a minimum of 5.30 GiB and available system RAM 26.77 GiB. Maximum sampled GPU edge/junction/memory temperatures were 40/58/54 °C. Both host and Ollama swap-in/out deltas were zero. Ollama recorded 553 major page faults, 550 by the first resident sample. One dedicated power reading reached 286 W near the end of cold loading. The configured cap read 272 W throughout. The sample alone cannot establish duration or cause. No configured stop fired.

## Desktop preflight · 2026-12-29 10:40 UTC

The refreshed login verified the model package, journal access and the Qwen4 lock. Two blockers remained. The owner’s temporary legacy lock was missing after reboot, and the current kernel had one display event. That preflight preceded the successful 10:43 UTC run.

The current and preceding boots each showed one integrated GPU `optc31_disable_crtc` REG_WAIT timeout, respectively 0.224 s and 0.246 s after iGPU initialization. The current event occurred 7.121 s into boot and met the existing review criteria. Both kernel screens had zero other matches, and both Ollama service screens were clean. The driver timeout remains unexplained. This review applies only to the inspected event. Check for display instability before recording a receipt and repeat the review after any reboot.

## Restored evidence · 2026-12-28

The two original directories are present under `.local/runs/`. The load manifest references the passing control on its own boot. All four cold-load fingerprints match and the three reviewed control files are now pinned as well.

| Experiment | Evidence ID | Observed outcome |
|---|---|---|
| 03d · phase01p01d_igpu_idle | 0417ea2d23df43d5a5fee19b2451d45d | 30.008 s idle control passed. Verified release. |
| 03e · phase01p01e_igpu_load | 3316b89203544e139c5887c30ebae24f | Hardware passed, exact 12, verified release. Load 20.13 s, first visible 21.18 s, total request 21.18 s. |

Both runs show zero observed host and Ollama swap-in/out deltas. The load recorded 507 service major faults. It reported 185 prompt and 72 generated tokens, 665.08 and 93.65 tokens/s respectively, and separate reasoning. Visible tokens and cache count were unreported. The display used the iGPU. Reboot and background load also changed since 03c, so the display move alone cannot explain the difference. One cold answer establishes neither warm latency nor coding reliability.

## FIX-20261229 · Offline qualification

Python 3.14.4 on Ubuntu meets the 3.11 minimum. The CLI and tests run directly from `src` without package installation. All 64 offline tests passed, including 20 for reuse. Both preview modes were checked. These offline checks preceded the owner’s live run.

The owner's 10:19 UTC preflight confirmed the expected loopback service, pinned model metadata and active GPU telemetry. It could not verify package files or read current kernel, recent service or previous kernel journals. The subsequent attempt stopped opening the shared lock before queue start. That refusal produced no dispatch or run directory. The previous evidence boot differs from the current boot.

The benchmark login differs from the Qwen owner. This checkout identifies the client owner in ignored `.local/client-user`. See [sharing client locks](protocol.md#sharing-client-locks). Preflight reports lock access, package permission failures and unavailable prior kernel history. Never use a private substitute or reuse an earlier boot's display review.

## Owner commands

These commands preview the next queue offline. Previewing with the power-off flag has no side effects.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 --version
python3 -m glimmerbench profile
python3 -m unittest discover -s tests -v
python3 -m glimmerbench preview phase03p02_occupancy
python3 -m glimmerbench preview phase03p02_occupancy --sleep
```

On the desktop, check access, review both boots for faults and inspect the fresh metadata report. Resolve missing access or unreviewed events before running. For an isolated display startup event, follow the [review procedure](protocol.md#reviewing-a-display-startup-event) only after inspecting that boot.

```bash
id -nG
ls -l /dev/dri/renderD*
ls -l /usr/share/ollama/.ollama/models/manifests/registry.ollama.ai/library/muse-glimmer-1.5/latest
for boot in -1 0; do
  journalctl -k -b "$boot" -o short-monotonic --grep='Initialized amdgpu|REG_WAIT|GPU reset|ring .*timeout|GPU fault|oom-kill|Out of memory'
  journalctl -u ollama -b "$boot" -o short-monotonic --grep='level=ERROR|runner process has terminated|truncat.*input'
done
python3 -m glimmerbench preflight --wake-gpu
```

### Run once after a clean preflight

Choose **one** command. The first leaves the PC on.

```bash
python3 -m glimmerbench run phase03p02_occupancy
```

Alternatively, request normal power-off after terminal handling and one visible 120-second countdown.

```bash
python3 -m glimmerbench run phase03p02_occupancy --sleep
```

Expect 25–55 minutes, at most 36 chats, 180 s each and 90 minutes total before any countdown. Ctrl+C during execution pauses and starts cleanup. If you selected power-off, Ctrl+C **during the countdown** cancels it. Each cold case has a 45 s release window within the queue limit. No explicit unload or automatic retry.

### Review offline

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench review phase03p02_occupancy
python3 -m json.tool .local/runs/phase03p02_occupancy/*/result.json
```

Check the achieved input sizes, individual scores, minimum free VRAM and peak power before interpreting paired differences. Review exits with code 2 for an unsuccessful queue or missing/inconsistent evidence. If interrupted, inspect the last dispatch, response, per-case result and samples under `.local/runs/phase03p02_occupancy/`. Preserve everything and review recovery before further testing. See the [experiment register](experiments.md) for subsequent decisions.

## Earlier cold attempts

03c (36d2d738) dispatched one cold request before the display move. At the stop the host recorded +5 swap-in and +5,293 swap-out pages, Ollama recorded +0 and +62 respectively and 32 major faults. There was no scored answer and release was unverified. A later invocation was refused before dispatch because the one-shot run directory already existed. Both the previous kernel and service fault screens were clean on review.

The controlled post-reboot repeat 2b52d86e completed 31 idle samples spanning 30.007 s with stable paging, then failed during cold load. The table uses monotonic offsets from dispatch and differences from the corresponding run baseline. Pages are 4,096 bytes.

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
