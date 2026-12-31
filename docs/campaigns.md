# Running the 64K campaigns

[Campaign A](state.md#08d--completed-64k-baseline) completed. Run F next or select F E O together. These three follow-ups use the current service profile. Version 2 binds the reviewed A evidence and preserves the original A contract. All parts require exclusive locks, an independent watchdog and one request at a time.

| Campaign | Question | Calls | Initial ETA | Maximum per part | Service KV / Flash Attention |
|---|---|---:|---:|---:|---|
| A, completed | Which high settings work best and when does xhigh help? | 284 measured | 5 h 23 min actual | 18 h | q4_0 / on |
| F | Do effort and draft depth interact on difficult cases? | 32 | 1 h 19 min | 4 h | q4_0 / on |
| E | Can six-turn ledger and code sessions maintain state? | 96 | 3 h 32 min | 4 h | q4_0 / on |
| O | Which dependencies survive overflow? | 15 | 32 min | 4 h | q4_0 / on |
| B | Does q8 improve on q4? | 32 | 1 h | 4 h | q8_0 / on |
| C | Does f16 improve on q8? | 32 | 1 h | 4 h | f16 / on |
| D | Does disabling Flash Attention help? | 32 | 1 h | 4 h | f16 / off |

Estimates include expected reasoning and inter-test overhead. The F E O queue has 143 calls, an initial estimate of 5 h 23 min and up to 12 hours total across three separately bounded parts. The ETA adapts to actual durations. An optional 120-second power-off countdown follows the whole queue. A time stop ends the invocation even if later parts were selected.

## Terminal commands

Use Bash in the active Ubuntu desktop session. Keep the integrated display awake and other inference clients idle. The GNOME wrapper can delay screen locking. Set the array to any ordered subset of F E O, for example `parts=(F)` or `parts=(E O)`. Use O last to keep intentional overflow separate from normal work. Use `--brief` for compact output or omit it to inspect each case.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
parts=(F E O)
python3 -m glimmerbench campaign preview "${parts[@]}" --brief
python3 -m glimmerbench campaign preflight "${parts[@]}"
```

Look for an empty `blockers` list. Preflight wakes the GPU, reads the service profile and verifies prerequisites. Live admission also checks the display and idle baseline under lock.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run "${parts[@]}"
python3 -m glimmerbench campaign review "${parts[@]}" --brief
```

For optional power-off use this run command instead.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run "${parts[@]}" --sleep
```

A run with measured quality misses exits 2 even if it is complete. Review returns 0 for complete verified evidence. Check status and release separately from accuracy.

## Interruptions and recovery

Press Ctrl+C once. Wait for bounded cancellation, natural release, a durable terminal record and the status line. With `--sleep`, a started queue also requests normal power-off after failure or pause. Ctrl+C **during the countdown** cancels power-off. Preview, help and refusal before start cannot power off. Without the flag the machine stays on.

Restore the same working directory, PYTHONPATH and array after opening a new terminal. After a clean pause with verified release, preview the continuation and preflight again. Append `--sleep` again only if desired.

```bash
python3 -m glimmerbench campaign review "${parts[@]}" --brief
python3 -m glimmerbench campaign preview "${parts[@]}" --resume --brief
python3 -m glimmerbench campaign preflight "${parts[@]}"
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run "${parts[@]}" --resume
```

Resume skips completed campaigns and replays every verified case from immutable attempts, including valid wrong answers. The interrupted case runs again. For E the first resumed turn is a fresh load with saved conversation history. It is labelled cold. A pause preserves the part's remaining time, excluding the gap. A **budget** stop means the next full call and recovery could not fit. Only a separate explicit resume starts an additional four-hour part. There is no automatic continuation after the deadline. A hardware fault, damaged history, unverified cleanup or missing terminal record requires review and blocks resume. Never delete evidence to bypass this check.

The [reviewed stop before case 129](state.md#08d--reviewed-stop-before-case-129) is the only failed attempt eligible for explicit continuation. Both the attempt ID and the digest of the complete original evidence must match. The new attempt links to that seal and requires full admission. The historical unverified release stays visible.

If any sensor returns to 66 °C or above just before dispatch, the campaign keeps the request unsent and waits for another safe three-second check within the original cooling window. The 20-second hot hold, warning and 120-second deadline do not restart. A cold case cancelled before dispatch requires three seconds of stable monitored idle. An unexpected worker or model blocks cleanup verification.

## When to review

1. **After F**, inspect gains and losses at each fixed draft depth and each fixed effort. Check whether the formerly exhausted calls finish at xhigh. Keep high and draft 4 unless a change repeats the improvement without regressions. Confirm any proposed default on unseen code.
2. **After E**, inspect missed turns and cold restarts. Look for stale rules after module switches, incorrect reversion or TypeScript event ordering. Compare effort by whole session because later prompts include different replies.
3. **After O**, compare marker recovery by location with the 40K and 60K controls. A shift request alone cannot establish that shifting occurred. Keep both overflow options off for normal work until recovery is demonstrated.
4. **After B**, compare exact matched results, paired times and minimum VRAM against A. C requires strictly more than 4 GiB measured free across B. This adds 1 GiB of transition headroom to the ordinary 3 GiB gate. A pass permits testing f16 and does not guarantee fit.
5. **After C**, decide whether the quality or performance justifies spending time on the attention comparison. D uses f16 so a quantized V cache cannot force acceleration on. Review D against C.

B, C and D each need a separate owner-managed Ollama configuration and fresh preflight. Use `OLLAMA_KV_CACHE_TYPE` and `OLLAMA_FLASH_ATTENTION` for the corresponding service profile. Explicitly enable Flash Attention for C and disable it for D. Auto is acceptable for an on profile only if runtime evidence confirms it. Shell variables set only on the benchmark process cannot reconfigure an existing system service. The harness never restarts it. Restore the original profile before running A, E, O or older tests. Use the following sequence separately for each profile, replacing B with C or D as appropriate.

```bash
python3 -m glimmerbench campaign preview B
python3 -m glimmerbench campaign preflight B
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run B
python3 -m glimmerbench campaign review B
```

## Experiment contract

Campaign v1 pins order 08c and revalidates its predecessors. The default is 65,536 context, high effort, 16,384 total generation including reasoning, temperature 0, seed 7900, batch and microbatch 512, draft depth 4, automatic placement, no shift or truncation and 5 s expiry. The actual controls are checked against the service journal and measured inputs. Keep more than 3 GiB free VRAM, zero paging and all [protocol](protocol.md) guards. The watchdog remains active during cooling and cleanup. The maximum chat time in seconds is 120 plus target input divided by 400 and cap divided by 40 (25 without drafting), rounding each quotient down. Reserve 5 s cancellation plus 45 s release or 225 s while retaining a session. No automatic hardware retries.

**A** covers six families with four cases at each of three difficulties. Python, Java, TypeScript and SQL require bounded scalar edits and exact predictions on three rows. Hard cases add independent language traces involving asynchronous cancellation, atomic operations, microtasks and SQL joins with window functions. A restricted interpreter checks up to 700 hidden inputs. Submitted programs never run. These tasks measure constrained programming and tracing, not whole-project builds. Scheduling uses exact permutations with tie-breaking. Document tasks reconcile conflicting revisions. Inputs mix relevant files with synthetic numeric trace records. Require measured input within 1% and 512 spare tokens. The selected fixtures are distinct from the final development holdout in order 09.

| A block | Calls | Controls |
|---|---:|---|
| Primary and paired | 72 + 36 | High on every problem, xhigh on two of four per family and difficulty. Alternate order. |
| Size and order | 24 | Two problems at 2K, 8K, 16K, 32K, 40K and 47K. Four others at three file positions in 40K. |
| Sampling | 48 | Eight matched tasks, temperatures 0.2 and 1.0, three seeds 7900–7902. Baseline temperature 0 appears in primary. |
| Runner | 32 | On the same eight, vary only batch to 256 or 1024, or only draft to 0 or 8. |
| Budget | 24 + 8 | Fixed 8K, 12K and 24K plus a dynamic allowance. The primary has 16K. |
| Validation | 36 | Twelve new variants, each with baseline high, selected high and selected xhigh. |

Pick one fixed setting from the matched baseline, runner, sampling and fixed budgets by correct fraction, then median time, then baseline preference. This tests single changes. Dynamic budgets remain descriptive. Preview shows placeholders until the selection is known. Every dispatched row records the resolved controls. Keep the validation scores separate from tuning and rescue scores.

After validation, allow up to 36 deduplicated rescues of primary, paired, size, order and validation cases. Length exhaustion goes to 98,304 at the same effort with dynamic output. A wrong edit, prediction or answer at high goes to xhigh if a comparable attempt is missing. Request 24K output at 64K when it fits, otherwise dynamic at 96K. A new 64K xhigh exhaustion or a wrong 96K high result can escalate once to 96K xhigh. The dynamic cap is context minus floor(1.01 × target input) minus 512. Skip malformed responses and intentional tuning failures. Each rescue links to its source. Estimate 16 extra calls at 225 seconds initially using the 3/36 misses in 08c and allowing for harder tasks. Recompute from observed outcomes and case-weighted elapsed time.

**F** fixes the context at 65,536, generation cap at 16,384, batch at 512, temperature at zero and seed at 7900. It crosses high and xhigh with draft 4 and 8, rotating the order across eight cold prompts. A cases 093 and 094 tested TypeScript, 109 and 110 exhausted on Python, and 128 exhausted on scheduling. The controls are 111 and 127 and the baseline counterpart 268 of the draft-8 regression. Case 117 duplicated 093. Report effort differences within each draft depth and depth differences within each effort. This deliberately difficult subset measures repeatability and cannot estimate overall accuracy.

**B, C and D** each repeat 24 high-effort primary prompts plus the eight F prompts at high and draft 4. A scored 24/24 and 3/8 respectively. Keep the groups separate. Offline comparison requires equal controls, rendered prompt hashes and measured prompt counts against the predecessor. Verify target KV precision, attention, resident size, batch, microbatch, prompt counts, draft configuration and release. Require complete prior measurements before the next service tier. Compare correctness before latency.

**O** isolates three marker positions. Each has 40K and 60K controls, a 72K history with truncation requested and two near-full inputs with shifting off/on. Use the same 3,072-token allowance for the 150-integer sequence and reasoning. Only the deliberate probes relax normal sizing. The report distinguishes truncation and logged shifts from answer correctness. Preserve stream, journal and fault stops even if the runtime refuses a probe.

**E** has four ledger sessions and four Python editor sessions at 8K or 32K starting input. Four TypeScript editor sessions at 16K or 32K each run at both high and xhigh, with counterbalanced order. Every session has six turns with real prior assistant messages, three-minute residency between turns and 5 s expiry at the end. Verify the same worker across each uninterrupted session, then verify release. Score each ledger state exactly and each edit with the corresponding language interpreter and trace oracle. A cold restart restores history and is identified in the session summary.

Starts, dispatches, bounded submissions, outcomes, runtime controls, samples and terminal seals live under the campaign ID in ignored `.local/runs/`. A failed run cannot overwrite them. Keep model reasoning text out of evidence. New material settings or scoring changes need a new version.
