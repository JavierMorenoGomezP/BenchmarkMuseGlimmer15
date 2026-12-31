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
| GPU edge / junction / memory | ≥80 / 95 / 90 °C | ≥90 / 100 / 100 °C |
| iGPU edge | ≥85 °C | ≥95 °C |
| CPU Tctl | — | ≥85 °C |

The dedicated GPU hotspot uses `junction-95-100-v2`. Three consecutive samples at or above 95 °C stop active work. A single sample at or above 100 °C stops it immediately. A lower reported critical value takes priority. These are software thresholds. The [AMDGPU driver](https://docs.kernel.org/gpu/amdgpu/thermal.html) reports separate critical and emergency sensor values.

Stop for paging growth, unavailable required telemetry, stale sample (≥4 s), new serious fault, competing client, changed identity, truncated input, invalid stream or any deadline. Set whole-request and whole-queue monotonic deadlines independently of socket inactivity. No token can reset them. On Ctrl+C during execution or a stop, close only the owned connection and bound worker cancellation/join to five seconds. Continue observing idle expiry and recovery. If work might still be running, retain the incomplete evidence and block subsequent work.

For inter-test cooling, use the CPU, dedicated GPU edge, junction and memory, and integrated GPU edge. A terminal sample or a post-release reading **above 85 °C** adds a monitored 20 s hold before the 120 s cooling window. Otherwise start that window immediately. For cold requests the wait follows verified release. For warm calls preserve residency throughout. Use the independent watchdog samples at 3 s intervals from 3 through 120 s and proceed only when **all five readings are below 66 °C**. If still waiting after 30 s including the hold, print one orange line listing every sensor above 65 °C at the next check. Stop if the last check fails. For phase08 campaigns a rebound to 66 °C before dispatch returns to the remaining checks of the original window. Earlier parts stop on rebound. Watchdog, critical limits, locks, zero paging and queue deadlines apply throughout. This replaces the earlier inter-test schedule. Initial admission retains the original checks at 10, 30, 50, 70, 90, 110 and 120 s, below 60 °C early or through 70 °C at 120 s.

Each case announces the estimated local finish time of the whole queue. A suffix such as `+1` counts calendar days from queue start. Distribute the initial estimate by input, effort and output budget. Scale the remaining weights by observed versus expected elapsed time, including release and cooling, with one average case of prior weight. ETA excludes the optional shutdown countdown and never changes the monotonic deadlines.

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

One owner-run `phase03p02_occupancy` queue uses configuration `occupancy-effort-v1`. It tests how much Python text the model can search accurately and how requested effort affects latency, generation length and headroom. It measures independent cold calls. Keep the 05 lock, admission, identity, iGPU routing, watchdog, configured power cap, paging, thermal, cooling, cancellation and release checks. Verify the pinned 03d, 03e, 04 and 05 evidence before admission. Preserve one baseline and the original paging counters throughout.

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

### Occupancy power monitoring

Under `occupancy-power-v2`, the benchmark checks the configured 272 W cap and logs measured watts throughout admission, work and cleanup. The [Linux AMDGPU sensor documentation](https://docs.kernel.org/gpu/amdgpu/thermal.html) distinguishes the selected cap (`power1_cap`) from reported average power (`power1_average`). The watchdog samples about once per second. It cannot determine the duration of a peak between samples.

Record the peak and count of readings above the configured cap per case, including release. Measured wattage alone never creates a warning, cancels a call or blocks admission, cooling or release, even for sustained readings. A changed or unavailable cap, missing power reading, changed fan or clock mode, or critical temperature still stops the test. Keep all other warning streaks and resource gates. This is a benchmark decision. It does not change the device settings or establish sustained stability.

### Reviewed occupancy resume

**Closed.** The [sixth attempt](state.md#06b--occupancy-complete) completed cases 30–36. The following rules document the final authorized continuation. The sixth directory blocks further resumes.

The first two attempts stopped during case 4 cleanup. The third stopped on measured power. The [fourth attempt](state.md#06b--case-22-release-stop) passed cases 4–21 and stopped during case 22 cleanup. The [fifth attempt](state.md#06b--display-stop-before-case-30) passed cases 22–29 before the display check stopped the queue. Only `fa7602b1038e49b6b4b5231f057e7e7a` was eligible for one explicit `--resume RUN_ID`. Under the client locks require the five reviewed directories, pinned digests over all filenames and file hashes, ordered parent links, matching workload, original limits for each attempt, per-case passes and all five stop outcomes, including verified release of case 29 and no dispatch for 30. Preserve all directories. Repeat all prerequisite checks and establish a fresh idle baseline, cooling and zero paging under the independent watchdog. Pre-start refusal dispatches nothing. An extra attempt directory blocks another resume, even after interruption.

Use `occupancy-release-v4` for the occupancy and initial large-window lookups. The watchdog reads host resources before checking residency and processes. Those observations can span different stages of unloading. Worker identity remains mandatory throughout residency. After normal completion, only the first empty residency sample may show one different identified Ollama service worker. Require no peers, foreign workers or warnings, valid telemetry, stable paging and all active resource limits. Record transition time, GPU activity and VRAM use. Do not count this sample toward idle or require RAM and VRAM to have returned to baseline yet. Require the worker to be gone at the next sample. Persistent or returning workers, renewed residency, lost monitoring or a competing client invalidate release.

Keep the original 45 s deadline. Require three continuous seconds with empty residency, no worker or peers, 0% GPU activity, free VRAM within 512 MiB of baseline or better, available RAM within 1 GiB or better and all other recovery checks passing. Never kill a service process or issue an unload.

Under `occupancy-display-v2`, require an enabled iGPU display and zero enabled XTX outputs at admission. Recheck the counts after the idle baseline and between calls. If both GPUs have zero enabled outputs between calls and the iGPU still reports a connected monitor, record the affected case and ports, prompt the owner to wake the display and wait once for up to 120 s within the queue budget. Keep the locks, watchdog, resource checks and idle requirement throughout. An enabled XTX output, missing device, no connected iGPU display, changed enabled counts on wake or failed monitoring stops the queue. On wake record the counts, repeat the normal cooling checks and recheck routing before continuing. Never dispatch while waiting or change desktop settings.

The sixth run stored its parent ID and five digests. It began with a fresh cold 32K high-effort request for case 30 (10K middle). Its limits were seven calls, 180 s per call and 5,400 s for the invocation. No automatic retries. The sixth run's `cases` contains only new records. Combine the original three verified cases with the 18 verified cases from the fourth attempt, eight from the fifth and new outcomes in order. Retain the failed cases separately. Both 2K effort comparisons and the 32K comparison at 10K input span separate attempts and may reflect different baseline conditions. Treat timings as descriptive.

## 06c · Initial large windows

`phase03p03_windows` tests whether each larger per-request window becomes resident and supports exact middle retrieval at two input sizes. Use one explicit ascending queue. The independent variable in the first call of each pair is `num_ctx`. The second changes the input within that window. Both calls start with no resident model.

| Calls | Requested and required resident context | Matched input target | Half-window input target |
|---|---:|---:|---:|
| 1–2 | 65,536 | 20,480 | 32,768 |
| 3–4 | 98,304 | 20,480 | 49,152 |
| 5–6 | 131,072 | 20,480 | 65,536 |

Require the pinned predecessor chain through all six occupancy attempts and the terminal 36/36 pass. Record the last run ID and digest. Verify both the unit setting and reported serving default remain 32,768 and the pinned model supports 131,072 or more. Leave the service untouched. A default alone cannot establish the active window. Check the observed model digest, worker, GPU activity and exact resident context during each request. A rejected request, clamped context, lost worker or absent observation cannot pass.

Use configuration `initial-windows-v1`, the existing `lookup-v1` generator and `lookup-integer-v1` scorer. Reuse the exact 32K middle control (20,482 evaluated tokens historically, answer 665033). Within each half-window prompt look up the middle key of a newly sized deterministic table. All requests use one fresh user message, automatic placement, low effort, seed 7900, temperature 0, truncation disabled, 2,048 output, 512 reserve and 5 s expiry. Require actual input within ±2% of its target, exact visible integer and normal stop below the output limit. Save the prompt hash, actual counts, timings, rates and minimum free VRAM separately for each call.

Keep the shared locks, independent watchdog, zero paging, configured 272 W cap with measured watts logged, junction warning at 95 °C and immediate stop at 100 °C, other resource limits, iGPU display checks and cooling schedule from 06b. Require **>3 GiB** minimum sampled free VRAM on every case and verified release under `occupancy-release-v4` before advancing. Apply the same monitored display wake interval between calls. Estimate 6–18 minutes. Limit this queue to six calls and 2,400 s including admission, cooling and release, with 180 s per request, 5 s for cancellation and 45 s for release. No retries, unload or automatic continuation. One optional power-off countdown follows finalization.

Stop at the first failure. Preserve partial records and report the last context with both calls verified. A later invocation is blocked pending review. Compare latency and headroom across windows only on the fixed prompt. The second calls change both input size and window across pairs. One observation per condition cannot establish full capacity, sustained stability or programming quality. Review before order 07.

## 06d · Matched windows and efforts

`phase03p04_matched_windows` compares prompt and generation rates across allocated windows at the same evaluated input and requested effort. The initial `matched-windows-v1` run used the exact `lookup-v1` middle prompt from the earlier 10K comparisons. Only `num_ctx` and `think` vary across requests. Keep the current model, runtime, automatic placement, configured Q4_0 KV, one fresh user message, seed 7900, temperature 0, truncation disabled, 2,048 output, 512 reserve, 5 s expiry and explicit `num_batch=512`. No service changes.

| Sweep | Context order | Effort order at each context | Calls |
|---|---|---|---:|
| Up | 16,384 → 32,768 → 65,536 → 98,304 → 131,072 | low, medium, high, xhigh | 20 |
| Down | 131,072 → 98,304 → 65,536 → 32,768 → 16,384 | xhigh, high, medium, low | 20 |

The return sweep reverses the entire first sweep. Each observation starts without a resident model, including the two adjacent 128K xhigh calls. These are scheduled repeats. Failures never trigger a retry. Require the exact 06c evidence digest and all its predecessors. Repeat the 06c service, lock, sensor and idle checks. Keep the same independent monitoring, paging, display, power, thermal, cooling and release rules, including more than 3 GiB minimum sampled free VRAM for each case.

Score with `matched-lookup-v1`. Require the exact integer 524479, normal stop below the output limit, exactly 10,241 prompt tokens, positive runtime counts and durations, verified context, GPU activity and verified release. For each otherwise passing call, read the latest 32 relevant current-boot Ollama journal entries with a timeout of at most 1.5 s. Filter by monotonic dispatch through release. Require one logging process, one successful chat, one matching prompt count and two observations each of context, batch and microbatch (target and drafter). Both contexts must match the request. Both batch and microbatch must be 512. Save normalized counts and optional draft acceptance counts, excluding raw log text. Missing, ambiguous or different settings stop the comparison. Preserve the independent hardware, answer and release outcomes.

Estimate 30–75 minutes. Allow at most 40 calls and 7,200 s including admission and recovery. Each call retains the 180 s limit, 5 s cancellation and 45 s release window. The common opt-in countdown runs once after finalization. On a stop, preserve evidence and review before any further attempt. There is no automatic continuation.

### Historical continuation after the first 16K xhigh stop

The first continuation used `matched-windows-v2` and `matched-lookup-v2` with explicit `--resume 9a5487b90ce34b2380df6d056acc5b0a`. Require the reviewed directory alone, its exact file digest, verified release, three revalidated passes and the fourth request's 2,048-token length stop. Repeat all live admission checks. Keep the failed dispatch in the original evidence and start a new directory at case 4. The 37 remaining calls include all ten xhigh observations. Estimate 35–90 minutes, with a 7,200 s queue limit, 180 s per call and zero automatic retries. Keep all recovery and safety limits above. Another stop requires a new review.

Allow 5,120 output tokens at xhigh across every window and both sweeps. Retain 2,048 for low, medium and high. The smallest context fits 10,241 evaluated input + 5,120 output + 512 reserve with 511 tokens to spare. Require a normal stop strictly below the corresponding allowance. A length stop with no visible answer still fails. Keep the original prompt, target, sampling settings, batch checks and all other pass criteria. Compare windows within the same effort. Flag the session break after the first three baselines and avoid attributing cross-effort differences solely to reasoning effort.

### Three-effort continuation

The three-effort run used `matched-windows-v3` and `matched-lookup-v3` with `--resume 4d5a540a75734301b812c7e9366b9894`. The second 16K xhigh stop exhausted 5,120 tokens. Verify both reviewed directories by digest, their linked attempts, failed outcomes, verified release and three earlier passes. Reject missing, modified or later evidence. Run the full admission checks again.

Keep the original question for low, medium and high. Remove xhigh from both sweeps and retain the three original 16K passes. Start at 32K low. Use the same 10,241-token prompt, 2,048 output, 512 reserve, exact answer, batch settings, rate, resource and release checks. Keep the 180 s call deadline, 5 s cancellation, 45 s release and 7,200 s queue limit. Estimate 20–60 minutes for up to 27 new cold calls. Stop on any failure, including output exhaustion. No retries.

A v3 pass requires all 30 cases and 15 pairs across the three efforts. Report both xhigh failures and leave the original four-effort comparison incomplete. Review the three-effort result before deciding on a separate xhigh test. Account for the break between the initial 16K observations and the rest of the up sweep.

Review both raw observations, then median and range by effort and context. Compare each rate with 16K in the same sweep and effort using percent change. Compare total latency by subtraction in seconds. Exclude incomplete pairs from comparisons and show attempted, passed and verified-pair counts. Inspect generated length and draft acceptance alongside speed. These two observations per condition cannot establish statistical significance, sustained throughput, full-window accuracy or a programming default.

### Continuation after the display timeout

Use `matched-windows-v4` with the unchanged `matched-lookup-v3` scorer and explicit `--resume 53b61fe40af446e7b83377256ef2aec7`. Require exactly the three reviewed directories and their pinned digests. Verify both earlier stops, the 11 passing cases, the between-call display timeout, verified release and absence of a twelfth dispatch. Check all prerequisites and live admission again under both locks. Preserve every attempt and start a new directory at 96K high.

Use the [GNOME wrapper](state.md#owner-commands) for temporary idle inhibition. Automatic screen locking may be delayed while it runs. The active iGPU display, zero XTX outputs, monitored 120 s wake wait, cooling, watchdog and all other gates remain mandatory. If prompted to wake the display, move the mouse before the deadline. The wrapper leaves persistent settings unchanged.

The remaining 19 cold requests are identical to the v3 suffix. Estimate 15–45 minutes with 7,200 s maximum, 180 s per call, 5 s cancellation, 45 s release and zero automatic retries. Stop and review on any failure. A pass still requires 30 correct, verified calls and 15 pairs. Account for the session breaks after cases 3 and 11. The original xhigh comparison stays incomplete.

## 07 · Programming quality and reasoning

`phase04p01_effort` asks which repairs a higher requested effort solves reproducibly after the adjacent lower effort fails. Use `programming-effort-v1`, `python-repairs-v1` and `typed-expressions-v1`. Revalidate the four matched-window attempts ending in `36cb9d16d44c49cf9b8a786a99c7b8a4`, all 30 passing cases, 15 pairs and earlier prerequisites. Preserve the two xhigh failures in the lookup record.

| Family | First task | Second task |
|---|---|---|
| Cross-file consistency | Cursor ordering, ties and lookahead | Write and invert alternating rows with a rotating parity lane |
| Boundary conditions | Signed half-open tile coverage | Detect wrap, duplicates and ambiguous sequence numbers |
| API contracts | Conditional PATCH and effective version changes | Token bucket saturation, charges and fractional refill progress |

One cold chat per task and effort per round. Rotate the first effort across tasks, then reverse all 24 calls in round two. Hold the model, runtime, placement, 16,384 context, batch and microbatch 512, temperature 0, seed 7900 and 5 s expiry fixed. Use identical prompt bytes per task. The two rounds measure repeatability at one seed. They are not independent samples of general coding ability.

All levels get 8,192 tokens including reasoning because the earlier xhigh lookup exhausted 5,120. Inputs are short synthetic code fragments. Verify at most 7,680 evaluated input tokens and the same count across all eight observations per task. Keep a 512-token reserve. Verify both batch settings, observed context, prompt count and positive timing counters against the same runtime controls as 06d. This configuration differs from the proposed editor budget of 4,096.

Require a JSON object with two Python expression edits and four typed regression predictions. The scorer parses at most 2,048 visible characters. It checks a small allowlist of integer and boolean operations, rejects arbitrary calls and evaluates only the allowed operations on fixed synthetic vectors against trusted reference functions. Each expression is limited to 256 ASCII characters and 160 syntax nodes. Never run model code or commands. Both repairs must pass every vector and all regression predictions must match including type. Retain the bounded submission privately for offline rescoring and discard reasoning text. Report the first failing input, expected result and actual result for each failed edit.

An adjacent **gain** requires two wrong edits at the lower effort and two complete passes at the higher effort on the same task. A **regression** reverses these outcomes. Report ties, mixed repeats, regression-answer differences, missing observations and limited comparisons separately. Invalid format, tool calls and output exhaustion never establish an edit advantage. Report per-effort outcomes out of 12, median request time and paired time differences on tasks both levels always passed. If all 48 measurements verify, consider levels with 12/12 correct for the output test. If none qualify, review the failure examples and budgets first. These fixtures do not qualify an editor default.

Estimate 45–100 minutes. Cap at 48 calls, 180 s each and 7,200 s overall, zero retries. Preserve 06d locks, independent watchdog, iGPU display checks, >3 GiB free VRAM, zero paging, configured 272 W cap, thermal limits, cooling, 5 s cancellation and verified release within 45 s. A terminal response at exactly 8,192 tokens counts as exhausted. Continue after a quality miss only with verified hardware, input, runtime controls, headroom and release. A premature length stop, stream error, monitor failure, resource stop, deadline or unverified control stops the queue. Preserve the run for review. A second invocation is blocked. The common opt-in power-off countdown runs once after finalization.

## 07a · Harder programming repairs

`phase04p01a_harder_repairs` asks whether a higher requested effort can solve both distinct tasks in a family that the adjacent lower effort fails to repair. Use `harder-repairs-32k-v1`, `paired-repairs-v1` and `typed-transitions-v1`. Recheck the earlier chain, the exact 07 evidence directory `ad6eba8e21bd49bf88b54ef387791979` and all 48 verified measurements including both xhigh length limits.

| Family | First task | Second task |
|---|---|---|
| API migration | Reconcile seconds and milliseconds, defaults, conflicts and versioned writes | Translate mixed pagination conventions and return compatible continuation data |
| Event order | Resolve wrapped sequence numbers, epochs, deletion and writer ties | Apply snapshots, drain a reorder buffer and identify missing data |
| Reservations | Replace or expire a lease under a version and capacity constraint | Transfer inventory atomically under stale revisions, retries and key conflicts |
| Optimization | Schedule jobs with time, budget and switching costs | Partition shipments with capacity constraints, penalties and a single coupon |

Each effort gets the same eight prompts, once each. Run the first task from each family before the second tasks. Rotate low, medium, high and xhigh across families and reverse the within-family order on the second task. Use fresh cold chats, pinned model and automatic placement, 32,768 context, 16,384 output including reasoning, 512 reserve, batch and microbatch 512, seed 7900, temperature 0 and 5 s expiry. Require identical positive evaluated counts per task across efforts, at most 15,872. Verify both runtime contexts, batch settings, prompt count and timing evidence as in 07. The larger allowance gives xhigh more room after the 07 length limits. Different prompts and settings prevent attributing changes since 07 to the allowance alone.

Require four to six typed Python expressions and two exact output arrays. Use the 07 restricted interpreter and size limits. Score the complete state transition against independent reference behavior on the two examples and held-out inputs. Fixture generation uses fixed domains and seeds 7900–7902 and 7904–7906. For optimization, the model fills transitions in a supplied memoized solver. Compare its best value, secondary minimum count and exact number of optimal plans with exhaustive enumeration of small instances. Also check the merge expressions independently on ties and unequal candidates. Save bounded submissions, scorer and prompt hashes and failing examples for offline review. Never execute submitted code directly.

Report the eight outcomes per effort, elapsed medians, paired differences on common passes and each task's outcomes. A family gain requires two higher passes and two lower wrong edits. Reverse for a regression. Separate split results, prediction-only misses, budget or format limits and missing observations. Only shortlist 8/8 efforts after 32 verified measurements. If no effort qualifies, inspect failure cases before designing 08. This measures bounded repair behavior on these fixtures. Keep the final holdout independent.

Estimate 45–110 minutes. Limit 32 calls to 300 s each including load, 9,000 s overall and zero retries. The longer per-call limit accommodates the doubled output budget given the prior 90.77 s xhigh length stops. Retain all 07 admission, locks, independent monitoring, iGPU display, >3 GiB free VRAM, zero paging, configured 272 W cap, thermal and cooling checks. Reserve 5 s for cancellation and 45 s for verified release per call. Continue after a quality miss or terminal exhaustion at exactly 16,384 only if all controls and release verify. A premature length stop, failed control, resource stop, interrupted stream, timeout or failed release ends the queue. Preserve the directory and review before any further attempt. Duplicate invocation is blocked. The common optional power-off countdown follows finalization once.

## 08 · Output allowance

`phase04p02_output` asks which tested token allowance preserves all eight repairs at high effort in each allocated window and across the three windows. Use `matched-output-v1` with the original `paired-repairs-v1` prompts and `typed-transitions-v1` scorer. Revalidate the earlier chain and the exact 07a directory `c2c83375c40a4c1e9f76bd1c005f9e26`. Require 32 verified measurements and 8/8 for high. Preserve the other efforts’ misses.

| Allocated context | Output tokens including reasoning | Cold requests |
|---|---|---:|
| 32,768 | 4,096 / 8,192 / 12,288 / 16,384 | 32 |
| 65,536 | 4,096 / 8,192 / 12,288 / 16,384 | 32 |
| 131,072 | 4,096 / 8,192 / 12,288 / 16,384 | 32 |

Keep the pinned model, automatic placement, high effort, temperature 0, seed 7900, batch and microbatch 512 and 5 s expiry. Use the same short inputs to isolate the effect of allocated context and output allowance. Require the exact 07a evaluated counts, including template, for each task. Timeout uses 635, replica 593, lease 637, itinerary 868, paging 582, watermark 557, transfer 630 and packing 790. Reserve 512 tokens beyond input and output. In four sweeps rotate the allowance by task and sweep index, giving each allowance two tasks per sweep. Run each task and allowance at all three windows consecutively, rotating the starting window and reversing the sequence on alternate sweeps. Verify observed context, GPU activity, runtime controls and rates for each call.

Apply the same typed scoring and independent checks as 07a. A terminal response at the case allowance counts as exhausted, even if it includes visible text. A premature length stop or excess generation invalidates the measurement and stops the queue. Continue after a quality miss only with verified hardware, input, runtime controls, headroom and release. Record per-task outcomes, per-condition medians and paired request-time deltas against the 16,384 control on common passes. Negative deltas mean faster than control. Keep the aggregate all-answers flag separate from comparison completion.

Only choose a limit after all 96 measurements verify. Require a fresh 8/8 control at 16,384 in each window before choosing that window's smallest passing allowance. For one shared setting take the smallest allowance that actually passed 8/8 in every window. A failed control prevents a shared recommendation and requires review. This study tests short repairs at one seed. Confirm a candidate on unseen work before recommending it for the editor.

Estimate 135–270 minutes with a 27,000 s queue deadline, 300 s per call and zero retries. Keep the shared locks, independent watchdog, active iGPU display, monitored cooling, >3 GiB free VRAM, zero paging, configured 272 W cap, thermal and fault stops from 07a. Reserve 5 s to cancel and 45 s for verified release. Stop on any failed gate. Preserve the run for review after interruption. Duplicate runs are blocked. The common opt-in power-off countdown happens once after cleanup and finalization.

## 08a · Large-window occupancy

The owner moved `phase06p01_expansion` ahead of programming holdout and chose 192K for the first tier. Use `large-occupancy-v2`, `lookup-v1` and `measured-lookup-v2`. This replaces the unrun fixed 16,384-token plan. Revalidate the exact output evidence `ba69a164fd4d45a693dbb37211243f19` and earlier chain. Require the reviewed 32,768 serving default and advertised model support through 524,288. Keep the service configuration unchanged. Verify the actual resident window on each call.

| Allocated context | 25% prompt | 50% prompt | 75% prompt | Requests |
|---|---:|---:|---:|---:|
| 196,608 | 49,152 | 98,304 | 147,456 | 12 |
| 262,144 | 65,536 | 131,072 | 196,608 | 12 |
| 524,288 | 131,072 | 262,144 | 393,216 | 12 |
| 1,048,576 | 262,144 | 524,288 | 786,432 | 12 conditional |

For each row run the three fills in ascending order. Rotate low, medium, high and xhigh within each fill. Keep the pinned model, automatic placement, seed 7900, temperature 0, batch and microbatch 512 and 5 s expiry. Each request is a fresh cold chat. Use the same dynamic allowance across the four efforts for each prompt. The allowance covers both reasoning and visible output.

Before dispatch, compute the maximum accepted input as `target + floor(target / 1000)` because the evaluated count arrives with the terminal response. Set `num_predict = num_ctx - maximum_accepted_input - 512`. This preserves the 512-token reserve even at the upper edge of the 0.1% tolerance. Check the actual prompt and generation counts on every response. The runtime may finish earlier. The advertised context size alone cannot establish the maximum generation length.

| Window | Output at 25% fill | Output at 50% fill | Output at 75% fill |
|---|---:|---:|---:|
| 192K | 146,895 | 97,694 | 48,493 |
| 256K | 196,031 | 130,429 | 64,828 |
| 512K | 392,573 | 261,370 | 130,167 |
| 1M conditional | 785,658 | 523,252 | 260,846 |

Changing the fill also changes the allowance. Compare effort within each condition and report both limits and actual usage when comparing conditions.

Use the same deterministic Python dictionary lookup as 06c. Each key is unique and the value is generated from the seed, target and row. The key to retrieve is in the middle. Generate approximately one pair per seven tokens after template overhead. The compact preview and manifest contain the recipe, prompt hashes, expected answers, options and deadlines. Verify the generated text against its hash before sending it. Never execute the generated Python. This measures retrieval and resource use under load. It cannot establish long-program repair quality.

Count actual prompt tokens including the template. Require an absolute difference no greater than 0.1% of the target token count and exact equality across calls with the same target. Reject truncation, missing counts, missing or conflicting runtime settings, unverified context, invalid rates or stream failures. Score the exact integer independently. A wrong answer, tool call or terminal exhaustion at exactly the requested allowance counts as a quality miss. Continue only after verified hardware, input, runtime controls, headroom and release. A premature length stop ends the queue with the requested and reported counts for review.

### Conditional 1M admission

After all 36 measurements verify, compare each of the 12 matched fill and effort pairs at 256K and 512K. For free dedicated VRAM and available host RAM separately, find the largest drop between the per-call minima, treating a gain as zero. Subtract twice that drop from the lowest observed 512K value because the next increase is twice as large. Require projected VRAM **strictly above 3 GiB**, projected available RAM **strictly above 6 GiB** and advertised model support for 1,048,576 tokens. This estimate cannot guarantee allocation. Keep all monitoring and stop rules active.

Write `million_gate.json` before any 1M dispatch. A negative decision completes the 36-call comparison with a documented skip. A positive decision allows the last 12 calls under the same queue deadline and locks. Invalid or missing measurements stop the run. Review recomputes the decision and checks for dispatches beyond the admitted tier. No standalone 1M entry point or automatic retry.

If reasoning stays short, estimate 3–7 hours through 512K or 6–14 hours including 1M. Long generations could exceed these estimates. Bound the queue at 86,400 s including admission and recovery. Each call gets 300 s plus the maximum accepted input divided by 200 and the output allowance divided by 60, rounding each term up. These planning rates give deadlines of 1,848 to 14,708 s. The queue stops before dispatch if the remaining time cannot cover the full call and recovery. The overall bound can end the experiment before all cases run. Reserve 5 s for cancellation and 45 s for verified release. Keep all 08 lock, watchdog, display, thermal, configured 272 W cap, zero paging, >3 GiB free VRAM and cooling gates. Stop and review on any safety or measurement failure. One optional power-off countdown follows finalization. Use the actual fill, effort, correctness, throughput, latency and resource records to identify tested operating limits before proposing more work.

## 08b · Retrieval reliability

The owner selected `phase06p01a_retrieval` at fixed 131,072 context. Test exact middle retrieval at selected sizes and efforts, then compare four matched output allowances. Version `retrieval-v1` requires the exact reviewed 08a stop, the earlier evidence chain, a fresh clean inventory, empty residency and a new 30 s monitored idle baseline. The failed 512K call remains unverified. It contributes no passes and is never retried.

| Target input | Dynamic efforts | Dynamic allowance | Fixed control |
|---:|---|---:|---|
| 16,384 | xhigh | 114,160 | — |
| 32,768 | high, xhigh | 97,760 | xhigh |
| 65,536 | medium, high, xhigh | 64,959 | xhigh |
| 81,920 | low, medium, high | 48,559 | high |
| 98,304 | low, medium, high | 32,158 | high |
| 104,448 | low | 26,008 | — |

Use three distinct `lookup-v2` fixtures per size. Each uses deterministic six-digit keys and values derived from seed 7900, target and variant. Ask for the value at the middle key. Rotate effort order and use identical prompts within a variant. For variant 2 of the four selected pairs, run both caps adjacently, alternating which comes first. Change only the output allowance in the request. The 39 primary cases share the 08a dynamic formula. The four controls request 24,576 tokens. Keep reasoning and visible tokens within the shared allowance. Stop on premature length termination. A normal length exhaustion at the requested cap is a quality miss.

Use the same pinned model, automatic placement, service default, temperature 0, seed 7900, batch and microbatch 512, one fresh cold chat and 5 s expiry as 08a. Verify actual prompt size within 0.1% and equal across calls of the same size, resident context, rates, runtime controls, prompt hashes and exact integer independently. Count 3/3 as a pass only for those tested prompts. Report misses and limits separately. Compare time, generated count and outcome within each control pair. Use inconsistent results to guide splitting. Avoid ranking efforts from unmatched input sets or extrapolating to code repair.

Estimate 190 minutes, potentially longer with extended reasoning. Use the 08a per-call deadline formula (874–2,285 s), a 43-call maximum and 43,200 s queue deadline, with 5 s for cancellation and 45 s for verified release. Preserve shared locks, iGPU routing, watchdog, thermal limits, zero paging, >3 GiB VRAM, configured 272 W cap, inter-test cooling and per-case evidence. Continue past quality misses only with verified measurements and release. Stop on any resource, deadline, stream, measurement or cleanup failure. No automatic retries or resume. Review the saved attempt before further work. One optional power-off countdown follows finalization.

## 08c · Programming windows

`phase04p03_code_windows` uses `code-windows-v1` with `project-v1` fixtures and scorer. Verify the pinned 08b directory `23ac65537d1d48918144ee13e3f9b950`, its offline review and earlier evidence chain. A complete measurement can include wrong answers. Require the same locked idle admission, pinned model and service, 32,768 serving default, support through 131,072, automatic placement and iGPU-only display as 08b.

| Target rendered input | Allocated windows | Calls | Request deadline |
|---:|---|---:|---:|
| 12,288 | 32,768, 65,536, 131,072 | 18 | 420 s |
| 40,960 | 65,536, 131,072 | 12 | 480 s |
| 90,112 | 131,072 | 6 | 600 s |

Run six synthetic projects per cell in increasing input tiers. The tasks cover job cancellation, transaction rollback, package resolution, cache refresh, event ordering and allocation. Keep the four relevant files and the two prediction examples fixed within each task. Place the contract, decision module, policy and application module near 10%, 33%, 67% and 90% of the plugin sequence. Add unrelated code, tests and replay inputs deterministically using seed 7900. Rotate through all six window orders at 12K, then alternate which window runs first at 40K. At a given input size compare the same project's identical prompt bytes. The larger snapshots test sensitivity to extra material and increased distance between dependencies. They do not measure unrestricted repository editing.

Use a single fresh cold chat per case, high effort, temperature 0, seed 7900, 5 s expiry, requested draft depth 4 and batch 512. Disable truncation and shifting. Keep the shared reasoning and output allowance at 16,384 and leave at least 512 tokens unused. Offline sizing used the installed tokenizer vocabulary and estimated template overhead from historical prompts. Require evaluated input within 2% of target and equal across windows for each task and size. Check prompt hashes, observed context, GPU activity, journal context, batch and microbatch 512, prompt count and rate evidence. Treat draft depth as a request unless independently confirmed.

Require one JSON object with edits and two typed result arrays. Score expressions with the existing bounded scalar interpreter against both examples and a hidden grid of inputs, without running submitted Python. Require all returned values and types to match, including both predictions. Distinguish invalid format, tool calls, wrong edits, incorrect predictions and exhaustion. Retain counterexamples and separate hardware, quality and release outcomes. A full-cap answer counts as exhausted. Premature length termination stops the queue.

Plan about 150 minutes using prior cold load, prompt and generation rates plus release and cooling. The queue deadline is 12,600 s including admission and recovery. Reserve the entire next call deadline, 5 s cancellation and 45 s release before dispatch. Stop early if that budget is unavailable. Preserve the watchdog, zero paging, >3 GiB free VRAM, configured 272 W cap, thermal stops, inter-test cooling and per-case evidence. Continue past quality misses only with verified measurements and release. Stop on any resource, deadline, stream, measurement or cleanup failure. No automatic retries or resume. Review any partial evidence before proposing a continuation. Optional power-off adds one 120 s countdown after finalization.

Compare correct counts out of six within each complete cell. Report gains and losses for the same tasks and the median and range of larger minus smaller request times on common successes. Prefer correctness first, then lower latency and the smallest sufficient context if tied. Use 88K only to assess 128K feasibility. If the larger projects lose repairs, compare smaller relevant file selections before recommending an editor limit. Leave the final holdout untouched.

## 08d–08i · 64K campaigns

The [campaign protocol and command guide](campaigns.md) defines the seven phase08 parts, their controls, quality tests, conditional dispatches, time limits, service gates and checkpoint rules. Apply the same independent monitoring, baseline, display, cooling, paging, lock and recovery controls as 08c. Use campaign-specific service admission and measured journal settings. Only O deliberately probes the context boundary. No hardware failure triggers a retry.

The optional [B/C/D administrator helper](campaigns.md#terminal-commands) operates only before admission, between completed parts after release, and during final restoration. The owner authorizes it separately for one connection. It checks the service process, listener, workers, model inventory and connections before a restart. The runner retains the inference locks and repeats admission for each service profile. Restoration must be attempted before the queue's optional countdown, with any failure reported. A missing helper or rejected first profile before a durable start cannot request power-off.

## Evidence and comparisons

Use ignored `.local/runs/<experiment-id>/<unique-run-id>/` for the immutable start, per-case events, independent samples and terminal status. Put sanitized decisions and evidence IDs in the register/state. Persist elapsed load, first visible answer and total wall time. Report prompt tokens divided by prompt-eval seconds and generated tokens divided by eval seconds separately. If a counter includes cached inputs, subtract only a separately reported cached count for uncached PP. Unknown cache accounting makes this rate unknown. Report cold/warm status, allocated context, evaluated prompt count, generated count, visible count if exposed, budget, stop reason, output correctness and release status. A byte estimate is only an admission estimate. Verify actual prompt counts, including chat template and history. Reserve 512 tokens beyond input and output in sizing studies.

Record selected backend, /api/ps size/size_vram, sampled dedicated VRAM and host RAM/GTT, swap counters, PSI, sensor maxima, GPU watts and any identifiable target/draft/projector/KV buffer sizes. A library on disk, a configured KV format or a RAM/VRAM byte split alone cannot establish the active backend, component placement or percentage of computation on GPU. Record unknowns explicitly. Keep transient logs and private identifiers out of tracked evidence. Discard reasoning text.

Use the same fixtures, order-balanced matched conditions and identical scorers within each comparison. Report counts and paired medians/ranges with failures in the denominator. Script preceding assistant turns for comparisons that require identical history. Freeze held-out cases before scoring. Never execute generated commands or code directly. Publish both a standalone developer context and machine-readable profile only with the measured task scope, observed split threshold, limits, and evidence IDs. If no candidate qualifies, record that outcome.
