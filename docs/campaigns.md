# Running the 64K campaigns

Use the [register](experiments.md) to choose the next experiment. Start with **A alone** if you want to use its results to revise later experiments. All campaigns use the same local build, one client lock set, one independent watchdog at a time and the existing desktop, paging, cooling and release rules. Nothing here changes the service, installs software or grants permission to start inference.

| Campaign | Question | Calls | Initial ETA | Maximum per part | Service KV / Flash Attention |
|---|---|---:|---:|---:|---|
| A | Which high settings work best and when does xhigh help? | 280 + 0–36 | 10 h 24 min | 18 h | q4_0 / on |
| E | Does the resident model follow revisions over six turns? | 72 | 2 h 20 min | 4 h | q4_0 / on |
| O | Which dependencies survive overflow? | 12 | 25 min | 4 h | q4_0 / on |
| B | Does q8 improve the same 24 tasks? | 24 | 44 min | 4 h | q8_0 / on |
| C | Does full precision improve on q8? | 24 | 44 min | 4 h | f16 / on |
| D | What does disabling accelerated attention change? | 24 | 44 min | 4 h | f16 / off |

Estimates include expected reasoning and inter-test overhead. They can change substantially. Each campaign has its own wall limit. Selecting A, E and O together allows up to **26 hours** in the initial invocation. An optional 120-second power-off countdown follows the whole queue. Each individually selected follow-up allows four hours. The order of B, C and D matters. E and O can follow A independently.

## Terminal commands

Use a terminal in the active Ubuntu desktop session. Keep the integrated display awake and other inference clients idle. The GNOME wrapper can delay screen locking.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview A
python3 -m glimmerbench campaign preflight A
```

Look for an empty `blockers` list. Campaign preflight wakes the GPU to read sensors and checks the requested service profile. Live admission also replays prerequisites and checks the display and idle baseline under lock.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run A
python3 -m glimmerbench campaign review A
```

Alternatively, select a compatible sequence in a single invocation. Use E before O to leave the deliberate overflow probes until last. This example opts into shutdown.

```bash
python3 -m glimmerbench campaign preview A E O --sleep
python3 -m glimmerbench campaign preflight A E O
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run A E O --sleep
```

If A already completed, select just `E O` for the new batch. Use the same names for preview, preflight and run. Review any saved campaigns together with `python3 -m glimmerbench campaign review A E O`. A run with measured quality misses exits 2, even if it is complete. Review returns 0 for complete verified evidence. Check status and release separately from accuracy.

## Interruptions and recovery

Press Ctrl+C once. Wait for bounded cancellation, natural release, a durable terminal record and the status line. With `--sleep`, a started queue also requests normal power-off after failure or pause. Ctrl+C **during the countdown** cancels power-off. Preview, help and refusal before start cannot power off. Without the flag the machine stays on.

Review the stopped campaign. After a clean pause with verified release, run preflight again and repeat the same selection with `--resume`. Append `--sleep` again only if desired.

```bash
python3 -m glimmerbench campaign review A
python3 -m glimmerbench campaign preflight A
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run A --resume
# For an interrupted combined invocation, use this instead
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run A E O --resume
```

Resume skips completed campaigns and replays every verified case from immutable attempts, including valid wrong answers. The interrupted case runs again. For E the first resumed turn is a fresh load with saved conversation history. It is labelled cold. A pause preserves the part's remaining time, excluding the gap. A **budget** stop means the next full call and recovery could not fit. Only a separate explicit resume starts an additional four-hour part. There is no automatic continuation after the deadline. A hardware fault, damaged history, unverified cleanup or missing terminal record requires review and blocks resume. Never delete evidence to bypass this check.

## When to review

1. **After A**, inspect paired gains, losses and time by difficulty. Compare the chosen settings on the twelve fresh validation tasks. A strong result only on tuning prompts is insufficient. Separate length stops from wrong edits and bad predictions. Review 40K–47K accuracy before making large project snapshots the default. E and O use the original q4 baseline unless deliberately revised in a new version.
2. **After E**, look for stale state, failed reversions and degraded later turns. Check O separately for lost dependencies. A shift request alone does not establish that shifting occurred. Keep both overflow options off for normal work until recovery is demonstrated.
3. **After B**, compare exact matched results, paired times and minimum VRAM against A. C requires strictly more than 4 GiB measured free across B. This adds 1 GiB of transition headroom to the ordinary 3 GiB gate. A pass permits testing f16 and does not guarantee fit.
4. **After C**, decide whether the quality or performance justifies spending time on the attention comparison. D uses f16 so a quantized V cache cannot force acceleration on. Review D against C.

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

**B, C and D** repeat 24 identical high-effort primary prompts. Verify target KV precision, attention, resident size, batch, microbatch, prompt counts, draft configuration and release. Require complete prior measurements before the next service tier. Compare correctness before latency. **O** isolates three marker positions. Each has a 60K control, a 72K history with truncation requested and two near-full inputs with shifting off/on. Only these intentional probes relax the normal sizing rule. Preserve stream, journal and fault stops even if the runtime refuses a probe. **E** has six ledger and six Python editor sessions at 8K or 32K starting input. Each has six turns with real prior assistant messages, three-minute residency between turns and 5 s expiry at the end. Verify the same worker across each uninterrupted session, then verify release.

Starts, dispatches, bounded submissions, outcomes, runtime controls, samples and terminal seals live under the campaign ID in ignored `.local/runs/`. A failed run cannot overwrite them. Keep model reasoning text out of evidence. New material settings or scoring changes need a new version.
