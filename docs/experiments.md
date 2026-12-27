# Experiment register

**Next is order 03, one owner-started cold request.** Read the first-load preview before execution. Execution order indicates a dependency, never authorization. Local evidence IDs refer to the dated entries in [state](state.md). Later IDs are proposals to revisit after each preceding decision.

| Order | Stable ID | Prerequisite | Decision question | Status | Evidence ID | Decision |
|---:|---|---|---|---|---|---|
| 01 | phase00p01_inventory | Exact tag installed, metadata access | Can we identify the build and observe the desktop? | completed | INV-20261227, FIX-20261227, REV-20261227 | Identity confirmed. Reviewed this boot’s iGPU display entry. Awake inventory passed. |
| 02 | phase00p02_live_guards | 01 | Can the runner contain and account for a single request? | completed | GUARD-20261227 | Offline guards passed and fresh host admission succeeded under both locks. |
| 03 | phase01p01_first_load | 02 passed, reviewed journal, fresh clean admission | Can one text request finish correctly and release? | ready | — | One bounded chat with automatic expiry. Require all three scores before considering reuse. |
| 04 | phase02p01_reuse | 03 passes all three scores | Does a resident model answer repeated and changed inputs correctly? | proposed | — | Measure startup and cache effects. |
| 05 | phase03p01_allocation | 04 passes | Can the editor's 16K window be allocated with headroom? | proposed | — | Test 8K then 16K conditionally. |
| 06 | phase03p02_occupancy | 05 passes | At what verified input size should the editor split? | proposed | — | Test actual fill within the accepted window. |
| 07 | phase04p01_effort | 06 yields a passing input range | Which effort solves programming fixtures at acceptable cost? | proposed | — | Compare matched low and medium efforts. |
| 08 | phase04p02_output | 07 yields a viable effort | What output allowance preserves an answer on difficult edits? | proposed | — | Compare output limits on identical tasks. |
| 09 | phase05p01_holdout | 08 yields a frozen candidate | Does the candidate qualify on unseen code? | proposed | — | Qualify or withhold the candidate. |
| 10 | phase05p02_session | 09 passes | Can the candidate sustain an editor session across revisions? | proposed | — | Publish observed limits and split rules if confirmed. |

## Parts and bounds

All live parts share the resource, cancellation and recovery gates in [protocol](protocol.md). Each uses one slot, one request in flight, synthetic text, seed 7900 and temperature 0. Hold model, engine, service, KV config, cap, cooling and placement constant unless the row changes a setting. Every live part needs its own offline preview with fixtures, version, thresholds and budgets before implementation can move it to ready. Later estimates below are scheduling bounds, not measured latencies. All ordinary calls have a 180 s maximum including load. A part stops when either its request or wall limit is reached.

| Part | Unit and change | Quality and advance rule | Estimate / hard wall / maximum inference calls |
|---|---|---|---|
| 00p01 | One passive service/host snapshot plus offline fixtures. Version/tags/show/ps only. | Record full digest, separate model and serving context, GPU roles, resource and fault visibility. Unknowns block live admission. | Seconds / 2 min operator limit / 0 |
| 00p02 | Synthetic stream, mock clock, process and lock fixtures. Simulate every refusal, timeout, lost monitor, cancellation, reboot and release outcome in protocol. | All fixtures pass. Demonstrate lock contention with both historical clients and durable records across injected failures. Require clean read-only host admission before 01p01. | Seconds per fixture / 5 min suite / 0 |
| 01p01 | One cold boundary-v1 integer fixture. 4,096 context, ≤512 evaluated input, 512 output, low effort, 5 s idle expiry. | Exact 12, normal terminal event below budget, observed digest/context, resource and release gates all pass. Otherwise stop and diagnose the failed axis. | Plan 1–3 min / 5 min including release / 1 |
| 02p01 | One cold call and two resident calls (identical then single changed literal with a new known result). Keep preceding budgets. Extend residency for these three calls only. | 3/3 exact including the changed answer. Separate cache-hit counts if available, verify release once at session end. | 3–8 min / 15 min / 3 |
| 03p01 | Same tiny cold fixture at 8,192 then 16,384. Context alone changes. | 1/1 exact and verified release at each size, >4 GiB minimum free VRAM before stepping up. Stop at first miss, keep last passing window. | 3–8 min / 12 min / 2 |
| 03p02 | One keyed retrieval with distractors near start, middle and end of synthetic code at each of ~2K, 6K and 10K input (3 separate questions per size). Context fixed at 16K, low/512. | Match actual evaluated input within ±2% of each target and require 3/3 exact per size. Record first failing size and retain preceding passing size. If 16K unavailable, version a smaller design. | 8–20 min / 45 min / 9 |
| 04p01 | Two matched three-task blocks (cross-file change, boundary regression, API contract). Same rendered inputs ≤ min(10,240, passing fill), 16K/4,096. Compare low and medium, reverse order in block two. | All 6 answers per effort must match typed edit/behavior keys including mandatory regression. Among passing choices use lower median paired time to final answer. If none pass, review failure classes before proposing another effort. | 15–35 min / 60 min / 12 |
| 04p02 | Repeat one matched three-task block at 2,048 vs 4,096 output with frozen effort. Change only allowance. | 3/3 exact, no truncation for a budget to qualify. Prefer smaller passing budget. Compare complete candidate with the historical editor preset and flag any untested differences. | 8–20 min / 30 min / 6 |
| 05p01 | Freeze settings/scorer and test six unseen inputs, two per task family. | 6/6 exact, each release verified, all calls within bounds. Any miss withholds default. Report numerator, denominator and failure. | 10–25 min / 35 min / 6 |
| 05p02 | Two independent four-turn sessions on held-out code. Cold, follow-up, early edit, return with revised state. Include a monitored idle interval to reach ten minutes per session. | 8/8 exact, no stale state or resource stop, verified release twice. Publish qualified scope, minimum headroom, observed latency range, maximum tested duration and split threshold. Otherwise narrow scope. | 20–35 min / 50 min / 8 |

Later phases may add a part such as P01a between P01 and P02. Give it its own version, prerequisite, order and evidence ID. A changed backend, draft/KV policy or materially different prompt opens a separately reviewed comparison. None of the large external windows is an implied next step.
