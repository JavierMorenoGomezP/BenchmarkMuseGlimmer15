# How to admit, score and release a request

The live CLI enforces fresh admission under all required client locks, a separate sampler and request process, durable starts and bounded release verification. The offline preview and inventory commands never send chat. Later parts require separate qualification.

## Admission under a common lock

1. On the owner’s host, verify the expected repository/profile/fixture versions. Use the fixed numeric loopback listener, active Ollama service and local model. Reject redirects, remote/cloud tags, changed tag digest, template, weight quantization, runtime, device or critical settings. Check the observed serving context independently of the model limit. Pin the actual backend when first observable.
2. Hold an exclusive, nonblocking inference lock from admission through final cleanup and optional countdown. On this desktop LocalAIProg and Qwen4 already use the same inode at the Qwen4 checkout’s `.local/smoke/smoke.lock`. Qwen 3.8 uses `/tmp/ollabench-<uid>.lock`. To interoperate on this installation, acquire the active clients’ existing locks in a fixed order without modifying either checkout. An independent installation can configure its participating clients to share a lock. A new private lock alone leaves a race. Check for independent inference processes, established connections, occupied device and resident models under lock and during the test. Avoid stopping or unloading any foreign client.
3. Review unresolved attempts and boot changes, including previous-boot kernel and service events after a reboot or unexpected stop. Current-boot GPU/display, kernel, OOM or recent service fault requires review. Preserve the fault record, including REG_WAIT. No inherited waiver. Require readable journals, empty /api/ps, idle dedicated GPU, automatic fan/clocks, verified 272 W cap, stable baseline, zero paging activity over the baseline interval (three samples at 1 Hz), ≥512 MiB disk space and all required sensor labels. A runtime-suspended sensor reading is unknown. A strictly read-only verified render-node wake can supply a fresh awake baseline. No fan, cap, clock or service writes.
4. Save the selected queue, versioned fixture/scorer hashes, effective settings, seed, build fingerprint, baseline, boot correlation and request bound in an owner-only run directory. Fsync a start event and the containing directory **before** sending bytes. A process kill at each boundary must leave an auditable state. One authorized queue, one chat at a time, zero automatic retries. Explicit resume can skip completed parts only after checking predecessor evidence, version and terminal release. Preserve every failed attempt. Uncertain starts or missing terminal records block a new request pending recovery review.

## Sharing client locks

By default the lock paths use the benchmark login. If another local account owns the participating clients, record its login name as a single line in the benchmark checkout's ignored `.local/client-user`. Use the account that owns the actual LocalAIProg/Qwen4 lock. The runner resolves that account through the system user database and checks the expected UID and regular file type. It opens the owner's Qwen4 and legacy files read-only, rejects symlinks at the lock file and retains coverage of the caller's own legacy and any existing local Qwen4 lock. All acquisitions are exclusive and nonblocking. The monitor and queue still run as the benchmark login.

The client owner can grant directory traversal and read access to these specific lock files. Run the following in the **client owner's** Bash session. Replace the first line with the benchmark login. Traversal allows reaching known paths subject to their own permissions. Check the directory permissions first. This operation does not copy files, grant directory listing rights through the new entry or truncate existing locks. If the owner’s temporary legacy lock disappears after reboot, repeat this setup when the clients are idle.

```bash
bench_user=BENCHMARK_LOGIN
(
  set -euC
  umask 077
  id "$bench_user" >/dev/null
  repo="$HOME/Projects/BenchmarkQwen435BA3b"
  smoke="$repo/.local/smoke/smoke.lock"
  legacy="/tmp/ollabench-$(id -u).lock"
  [[ -f "$smoke" && -O "$smoke" && ! -L "$smoke" ]] || { echo "Check the original Qwen4 lock"; exit 1; }
  if [[ ! -e "$legacy" && ! -L "$legacy" ]]; then
    : > "$legacy"
  fi
  [[ -f "$legacy" && -O "$legacy" && ! -L "$legacy" ]] || { echo "Check the legacy lock"; exit 1; }
  setfacl -m "u:$bench_user:--x" "$HOME" "$HOME/Projects" "$repo" "$repo/.local" "$repo/.local/smoke"
  setfacl -m "u:$bench_user:r--" "$smoke" "$legacy"
)
```

Preflight opens the required files without taking locks or creating files. Only live admission may create the caller's own legacy file. It cannot create the other account's locks. Any access failure blocks inference. The benchmark login also needs journal and package access in an ordinary shell. Run the benchmark unprivileged.

## Reviewing a display startup event

Inspect the current and previous kernel boots using monotonic timestamps. Match the PCI address to the integrated device in the preflight host report and inspect any other fault categories. A recurrence outside initialization, a dedicated GPU event, reset, hang or unexplained display instability needs investigation.

```bash
journalctl -k -b 0 -o short-monotonic --grep='Initialized amdgpu|REG_WAIT|GPU reset|ring .*timeout|GPU fault'
journalctl -k -b -1 -o short-monotonic --grep='Initialized amdgpu|REG_WAIT|GPU reset|ring .*timeout|GPU fault'
```

After reviewing an isolated repeat of the documented startup event, record the review for that boot and verify the resulting snapshot.

```bash
PYTHONPATH=src python3 -m glimmerbench record-display-review
PYTHONPATH=src python3 -m glimmerbench preflight --wake-gpu
```

The receipt lives under ignored `.local/reviews/`. Eligibility requires the pinned kernel, the exact message on the identified iGPU, a single matching driver initialization within the preceding second, the first 10 s of boot, and at least 120 s since the event. The current kernel screen must have exactly one GPU/display match and zero other matches. The receipt binds the event to its exact journal cursor and boot. Later occurrences, other faults and missing visibility still block. Future live monitoring must stop on any new fault. The optional sensor wake uses a verified dedicated render node opened read-only and closes it after sampling.

## Independent sampling and stopping

Run a separate watchdog process on a monotonic 1 Hz cadence before loading, during requests, between cases and through release. Track each signal separately. A critical reading stops immediately. Three consecutive warning samples of the same signal stop the queue. A warning at admission, release or when considering a larger case blocks advance. Respect a lower hardware critical reading.

| Signal | Warning | Critical |
|---|---:|---:|
| Available system RAM | ≤6 GiB | ≤4 GiB |
| Free dedicated VRAM | ≤3 GiB | ≤2 GiB |
| Full memory PSI avg10 | ≥5% | ≥20% |
| GPU edge / junction / memory | ≥80 / 100 / 90 °C | ≥90 / 105 / 100 °C |
| iGPU edge | ≥85 °C | ≥95 °C |
| CPU Tctl | — | ≥85 °C |

Stop for paging growth, unavailable required telemetry, stale sample (≥4 s), new serious fault, competing client, changed identity, truncated input, invalid stream or any deadline. Set whole-request and whole-queue monotonic deadlines independently of socket inactivity. No token can reset them. On Ctrl+C during execution or a stop, close only the owned connection and bound worker cancellation/join to five seconds. Continue observing idle expiry and recovery. If work might still be running, retain the incomplete evidence and block subsequent work.

Between tests check the hottest required sensor at 10, 30, 50, 70, 90, 110 and 120 s. Continue early only below 60 °C. At 120 s continue at or below 70 °C, stop above it. Watchdog and critical limits remain active during the wait. Reserve sufficient time for cleanup before admitting another case.

## First request and three independent scores

Use the single request printed by `preview phase01p01_first_load`. Cold means absent from Ollama residency. Filesystem caches may be warm. The selected 4K context, low effort and 512-token allowance deliberately bound the cost of the first observation. External evidence includes a 512-token output with no visible answer. Do not retry with a larger allowance in the same part.

- **Hardware completion:** observe the pinned digest and 4,096 context resident during the call, the expected GPU activity, a normal terminal stream event, no faults, and elapsed time ≤180 s. Collect placement and resource evidence even on an incorrect answer. A very short residency may escape polling and leave load unverified.
- **Answer:** boundary-v1, exact-integer-v1. After trimming whitespace the only visible content must be `12`. Require normal stop, positive integer prompt count ≤512, positive generation count <512 and no tool calls, errors, prompt truncation or dangling stream. Ignore separate reasoning text for scoring. Preserve whether reasoning consumed the budget. A token limit, malformed terminal record, empty output or disconnect cannot pass.
- **Release:** 5 s keep-alive expiry, zero explicit unloads. Within 45 s of termination require at least three seconds of consecutively empty residency observations following a verified load, idle device and no competing client, no warning, no new paging or net swap growth, RAM within 1 GiB and free VRAM within 512 MiB of baseline or better. If any observation is missing or residency returns, record release unverified. Keep the three scores separate and require all three before advancing.

Allow 300 s for the entire first queue including cancellation and release. Estimated 1–3 minutes if it passes. Timing limits are design choices. With a live `--sleep` invocation, finish cleanup handling, finalize evidence and keep the lock for one additional visible 120-second countdown after success, failure or manual pause. Ctrl+C **during the countdown** cancels power-off. A refusal before a durable start never enters the countdown. The common runner invokes normal systemd power-off once and surfaces authorization errors.

## 04 · 4K resident reuse

Verify the exact 03d and 03e evidence files and refuse any additional history under either ID. Their same-boot pairing is historical. Check the current boot afresh, including previous-boot review, iGPU display and zero enabled XTX outputs. Search up to 120 s for 30 continuous idle seconds under all required locks with unchanged host and Ollama cgroup paging counters. The independent watchdog continues through cooling and recovery.

Use `boundary-reuse-v1` and `exact-integer-reuse-v1`. Each request opens a fresh chat with only the user prompt, automatic placement, the profile digest, 4,096 context, ≤512 evaluated input, 512 output, low effort, temperature 0 and seed 7900. The first request uses the original boundary prompt and a three-minute keep-alive. Repeat the same bytes, then replace only `range(7)` with `range(9)` in the prompt and set five-second expiry. Require exact answers **12, 12, 20** under the first-load terminal checks. Fsync a dispatch record before each send and a separate result for each attempted case, including failures. Stop on the first failure or pause. Never replay a partial queue.

Require the intended resident tag, digest, context and a single observed Ollama worker, identified by PID and kernel start time. From the first observed residency, check every sample through both cooling waits, before each warm dispatch and throughout each warm call. Loss or replacement ends the comparison. A short warm call may fit between GPU polls. Require GPU activity during the series and normal, monitored completion of all three requests for the hardware score. A stale but normally terminated answer fails quality independently. Release has its own score.

Allow 180 s per call and 900 s total including admission, cooling, cancellation and release. Reserve five seconds for cancellation and time for natural expiry. Allow 45 s for recovery after the final terminal response. While three-minute expiry may still apply, including an interrupted last stream, allow up to 225 s within the queue limit. Use the same three-second recovery requirement, without sending an unload. A lost monitor, a replacement during release or an expired deadline leaves release unverified. Keep all required locks through terminal handling and the optional single countdown.

Read `cases` in `result.json`. Compare each warm `load_seconds`, `first_visible_seconds` and `request_seconds` with the cold case in this queue. Raw runtime durations are in nanoseconds. The two reported rates divide each runtime count by its corresponding duration. Unknown cache accounting leaves uncached throughput unknown. Only a runtime-reported `prompt_cached_count` supplies `cached_prompt_tokens`. A faster warm call alone cannot establish a cache hit. If load persists or timing is missing, review residency and timing before drawing a conclusion. Even three passes support only this small fixture. Defer allocation until explicit review.

## 05 · Cold context allocation

The `cold-allocation-v1` queue asks whether the service reports the requested window for a short request. It cannot establish effective capacity for large inputs. Require the exact reviewed 03d, 03e and 04 evidence, iGPU display and the same locked 30-second quiet baseline within 120 s. Use one independent watchdog, original paging counters and baseline across both cases. Keep automatic placement, the profile digest, `boundary-v1` prompt, `exact-integer-v1` scorer, low effort, seed 7900, temperature 0, ≤512 prompt tokens, 512 output and 5 s keep-alive. Only `num_ctx` changes.

1. Dispatch a cold 8,192-token request. Require the expected digest, actual resident context, stable worker identity after residency appears, observed GPU activity, normal stop and exact 12. Record the response before cleanup. Allow up to 45 s for natural expiry and verified release under the existing idle, memory, paging and three-second stability checks. Save the outcome even if interrupted.
2. Require minimum sampled free dedicated VRAM **strictly above 4 GiB** from the pre-dispatch observation through 8K release. A smaller margin can leave 8K individually passing but prohibits 16K. Enforce the full cooling schedule from release with continuous idle checks. Verify display routing again. Reserve at least 180 s for the next request, 5 s for cancellation and 45 s for release.
3. Only after these checks, run the identical cold case at 16,384. Re-establish context and activity from new samples and verify release separately. Record the same headroom flag at 16K for review. The strict 4 GiB step rule applies to the increase from 8K. A successful allocation alone does not authorize fill testing.

For this phase an observed dedicated power reading above the profile cap counts as a warning. Record the peak and count per case. Three consecutive such readings stop the queue. An active warning blocks admission, advancement and verified idle recovery. A changed configured cap or missing power channel remains an immediate stop. This monitoring choice follows the isolated readings documented in [state](state.md) and makes no assumption about their cause.

The 720-second wall includes admission, both calls, cooling and cleanup. Stop at the first failed gate, with no retry or unload. Keep the last individually passing context in `result.last_passing_context` and review the failed axis before another experiment. The common optional shutdown countdown runs once after terminal handling.

## 06 · Input occupancy and effort

One owner-run `phase03p02_occupancy` queue uses configuration `occupancy-effort-v1`. It tests how much Python text the model can search accurately and how requested effort affects latency, generation length and headroom. It measures independent cold calls. Keep the 05 lock, admission, identity, iGPU routing, watchdog, power, paging, thermal, cooling, cancellation and release checks. Verify the pinned 03d, 03e, 04 and 05 evidence before admission. Preserve one baseline and the original paging counters throughout.

Use the same model digest and automatic placement, one fresh streamed chat per case, temperature 0, seed 7900, truncation disabled and 5 s expiry. The fixed 2,048-token output budget gives all four efforts the same room for reasoning. Leave another 512 tokens free in the requested context. The `lookup-v1` generator creates a deterministic Python dictionary of six-digit key/value pairs. The final print statement asks for the first, middle or last key. The answer comes from the generator. No code is executed. Row counts estimate template overhead and tokenization from the local vocabulary and 185-token control. Require the actual reported prompt count within ±2% of target and the full output allowance plus reserve to fit. A missing count or size mismatch stops the comparison.

| Block | Context | Input targets | Conditions | Calls |
|---|---:|---|---|---:|
| 06 | 16,384 | 2,048 / 6,144 / 10,240 | Low at three positions per size. Middle at 2K and 10K also gets medium, high and xhigh. | 15 |
| 06a | 16,384 | 10,240 | Repeat the low case with the smallest observed free VRAM three times. Break ties by earliest dispatch. | 3 |
| 06b | 32,768 | Same three targets, then 20,480 | Repeat block 06 changing only the window, then low at all three positions at 20K. | 18 |

At each window the matched middle prompt runs low through xhigh at 2K and in reverse order at 10K. Match exact prompt hashes and keep the answer key fixed. These are requested effort settings. Record separate reasoning presence without retaining reasoning text. The preview abbreviates the tables and includes hashes and byte counts. The start manifest retains full fixtures and repeat candidates. Record the selected original case at repeat dispatch.

**Advance only after a pass.** Require the observed resident identity and context, GPU activity and normal termination. Score the exact integer alone with `lookup-integer-v1`, no tool calls, clipping or exhausted output budget. Verify release separately within 45 s. Require **more than 3 GiB free dedicated VRAM** at every sample from pre-dispatch through release. One sample at or below 3 GiB prevents advancement even after a correct answer and verified cleanup. At or below 2 GiB stop immediately. Three consecutive same-signal warnings still stop active work. This threshold reserves no memory. Apply the full cooling schedule after release and recheck display routing before dispatching again.

Estimate 25–55 minutes. Limit the whole queue to 36 requests and 5,400 s including admission, cooling and cleanup. Reserve 180 s for the next request, 5 s for cancellation and 45 s for release before every dispatch. No retry or explicit unload. One optional power-off countdown follows finalization. On a stop or interruption preserve the full directory, inspect the last dispatch, response, case, telemetry and terminal files, and review recovery before designing a new attempt. A later invocation cannot silently restart the queue.

Report passed cases out of planned, actual counts, latencies, reported rates, headroom and the three-repeat range. Only credit low input targets with all three positions passed. For complete four-effort sets compare paired total time minus low, with median, range and coverage across the four window/input pairs. Total includes loading. Inspect load and first-visible times separately. Each matched condition has one observation. The repeat block characterizes one low case only. A pass supports choosing inputs for programming trials. An error limits the observed scope and requires review. This test cannot establish a coding default, sustained throughput or a maximum usable context.

## Evidence and comparisons

Use ignored `.local/runs/<experiment-id>/<unique-run-id>/` for the immutable start, per-case events, independent samples and terminal status. Put sanitized decisions and evidence IDs in the register/state. Persist elapsed load, first visible answer and total wall time. Report prompt tokens divided by prompt-eval seconds and generated tokens divided by eval seconds separately. If a counter includes cached inputs, subtract only a separately reported cached count for uncached PP. Unknown cache accounting makes this rate unknown. Report cold/warm status, allocated context, evaluated prompt count, generated count, visible count if exposed, budget, stop reason, output correctness and release status. A byte estimate is only an admission estimate. Verify actual prompt counts, including chat template and history. Reserve 512 tokens beyond input and output in sizing studies.

Record selected backend, /api/ps size/size_vram, sampled dedicated VRAM and host RAM/GTT, swap counters, PSI, sensor maxima, GPU watts and any identifiable target/draft/projector/KV buffer sizes. A library on disk, a configured KV format or a RAM/VRAM byte split alone cannot establish the active backend, component placement or percentage of computation on GPU. Record unknowns explicitly. Keep transient logs and private identifiers out of tracked evidence. Discard reasoning text.

Use the same fixtures, order-balanced matched conditions and identical scorers within each comparison. Report counts and paired medians/ranges with failures in the denominator. Script preceding assistant turns for comparisons that require identical history. Freeze held-out cases before scoring. Never execute generated commands or code directly. Publish both a standalone developer context and machine-readable profile only with the measured task scope, observed split threshold, limits, and evidence IDs. If no candidate qualifies, record that outcome.
