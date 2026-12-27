# How to admit, score and release a request

The first-load CLI enforces fresh admission under both existing client locks, a separate sampler and request process, durable starts and bounded release verification. The offline preview and inventory commands never send chat. Later parts require separate qualification.

## Admission under a common lock

1. On the owner’s host, verify the expected repository/profile/fixture versions. Use the fixed numeric loopback listener, active Ollama service and local model. Reject redirects, remote/cloud tags, changed tag digest, template, weight quantization, runtime, device or critical settings. Check the observed serving context independently of the model limit. Pin the actual backend when first observable.
2. Hold an exclusive, nonblocking inference lock from admission through final cleanup and optional countdown. On this desktop LocalAIProg and Qwen4 already use the same inode at the Qwen4 checkout’s `.local/smoke/smoke.lock`. Qwen 3.8 uses `/tmp/ollabench-<uid>.lock`. To interoperate on this installation, acquire the active clients’ existing locks in a fixed order without modifying either checkout. An independent installation can configure its participating clients to share a lock. A new private lock alone leaves a race. Check for independent inference processes, established connections, occupied device and resident models under lock and during the test. Avoid stopping or unloading any foreign client.
3. Review unresolved attempts and boot changes, including previous-boot kernel and service events after a reboot or unexpected stop. Current-boot GPU/display, kernel, OOM or recent service fault requires review. Preserve the fault record, including REG_WAIT. No inherited waiver. Require readable journals, empty /api/ps, idle dedicated GPU, automatic fan/clocks, verified 272 W cap, stable baseline, zero paging activity over the baseline interval (three samples at 1 Hz), ≥512 MiB disk space and all required sensor labels. A runtime-suspended sensor reading is unknown. A strictly read-only verified render-node wake can supply a fresh awake baseline. No fan, cap, clock or service writes.
4. Save the selected queue, versioned fixture/scorer hashes, effective settings, seed, build fingerprint, baseline, boot correlation and request bound in an owner-only run directory. Fsync a start event and the containing directory **before** sending bytes. A process kill at each boundary must leave an auditable state. One authorized queue, one chat at a time, zero automatic retries. Explicit resume can skip completed parts only after checking predecessor evidence, version and terminal release. Preserve every failed attempt. Uncertain starts or missing terminal records block a new request pending recovery review.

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

Allow 300 s for the entire first queue including cancellation and release. Estimated 1–3 minutes if it passes. Timing limits are design choices. With a future live `--sleep` invocation, finish cleanup handling, finalize evidence and keep the lock for one additional visible 120-second countdown after success, failure or manual pause. Ctrl+C **during the countdown** cancels power-off. A refusal before a durable start never enters the countdown. The common runner invokes normal systemd power-off once and surfaces authorization errors.

## Evidence and comparisons

Use ignored `.local/runs/<experiment-id>/<unique-run-id>/` for the immutable start, per-case events, independent samples and terminal status. Put sanitized decisions and evidence IDs in the register/state. Persist elapsed load, first visible answer and total wall time. Report prompt tokens divided by prompt-eval seconds and generated tokens divided by eval seconds separately. If a counter includes cached inputs, subtract only a separately reported cached count for uncached PP. Unknown cache accounting makes this rate unknown. Report cold/warm status, allocated context, evaluated prompt count, generated count, visible count if exposed, budget, stop reason, output correctness and release status. A byte estimate is only an admission estimate. Verify actual prompt counts, including chat template and history. Reserve 512 tokens beyond input and output in sizing studies.

Record selected backend, /api/ps size/size_vram, sampled dedicated VRAM and host RAM/GTT, swap counters, PSI, sensor maxima, GPU watts and any identifiable target/draft/projector/KV buffer sizes. A library on disk, a configured KV format or a RAM/VRAM byte split alone cannot establish the active backend, component placement or percentage of computation on GPU. Record unknowns explicitly. Keep transient logs and private identifiers out of tracked evidence. Discard reasoning text.

Use the same fixtures, order-balanced matched conditions and identical scorers within each comparison. Report counts and paired medians/ranges with failures in the denominator. Script preceding assistant turns for comparisons that require identical history. Freeze held-out cases before scoring. Never execute generated commands or code directly. Publish both a standalone developer context and machine-readable profile only with the measured task scope, observed split threshold, limits, and evidence IDs. If no candidate qualifies, record that outcome.
