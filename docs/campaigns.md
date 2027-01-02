# Running the 64K campaigns

[A, F, E, O, B, C, G, H, G8 and H8](state.md) are complete. D stopped before residency on its first load. D128 stopped during prompt processing. Every part requires shared client locks, a fresh idle baseline, the independent watchdog and one request at a time.

| Campaign | Batch | Verified | Correct | Time | KV / Flash Attention |
|---|---:|---:|---:|---:|---|
| B, completed | 512 | 56 | 54 | 76 min | q8_0 / on |
| C, completed | 512 | 56 | 51 | 80 min | f16 / on |
| D, stopped | 512 | 0 | — | 1.4 min | f16 / off |
| D128, stopped | 128 | 0 | — | 41 s | f16 / off |

D128 has a four-hour limit and 56 cold requests. The initial ETA allows 50% extra request time over the A and F references plus 16 seconds per case for release and cooling. Throughput without Flash Attention is unknown. A stop ends the invocation. Quality misses remain measurements.

## Terminal commands

### Campaign I · Engineering at 64K

Use the active Ubuntu desktop, keep the display on the integrated GPU and close all other inference clients. The GNOME inhibitor can delay idle locking. `I` selects I4A, I4B, I8A and I8B in order. **184 cold requests, about 9 h 39 min initially**, maximum four hours per part and 16 hours per invocation. Timing is estimated from earlier cold calls with extra time for difficulty, effort, prefill and release. A part can stop early to reserve time for the next full request and cleanup.

**Terminal 1** — Preview offline, then check admission and evidence. Continue only with an empty blockers list. See [shared locks and boot review](protocol.md#sharing-client-locks) after reboot.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview I --temporary-profiles --brief
python3 -m glimmerbench campaign preflight I --temporary-profiles
```

**Terminal 2** — Inspect the [one-use helper](../tools/ollama_profiles.py) in a trusted checkout. It runs with administrator privileges and can restart the idle local Ollama service. Start it as the same desktop account, authorize it and leave this terminal open.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
pkexec /usr/bin/python3 -I -S "$PWD/tools/ollama_profiles.py"
```

**Terminal 1** — Within 15 minutes of the ready message start the queue. The helper stays connected during the Q4 controls. It permits one switch to Q8 with Flash Attention enabled using the existing B profile, then restores the original Q4 settings on exit. Verify restoration in both terminals.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run I --temporary-profiles
```

For optional normal power-off append `--sleep` to that run command. One 120-second countdown follows cleanup on success, failure or pause. Ctrl+C during the countdown cancels shutdown. Without the flag the PC stays on.

**Review** — A completed run can exit 2 because an answer missed a check. Review hardware status and release separately. Omit `--brief` to list individual outcomes.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
PYTHONPATH=src python3 -m glimmerbench campaign review I --brief
```

**Resume** — Press Ctrl+C once in the runner to pause. After a clean pause or budget stop, review results and confirm verified release and profile restoration. Repeat the two terminal procedure with a fresh helper and `--resume` added to preview, preflight and run. All verified answers, including incorrect ones, are carried. Only the unfinished case is repeated. Do not retry hardware stops. To run individual parts select their names in queue order instead of `I`. Omit `--temporary-profiles` and the helper for a Q4-only selection. Q8 requires the corresponding completed Q4 control or its inclusion earlier in the same queue.

### Campaign I protocol

`engineering-v1` uses forty `pipelines-v1` tickets, ten service families at four levels with two to five seeded defects. Each packet has six public expression modules, a dependency manifest, authoritative contracts, failing traces and independent support files. Families exercise priority exceptions, concurrent lease transitions, capped billing, offline routing, package resolution, interval costs, tombstone migration, transactional rollback, retries and replica convergence. Python, Java, SQL and TypeScript use restricted expression syntax, with mixed languages in the top two levels. Scheduling and transactions are deterministic snapshots. The benchmark does not compile arbitrary projects or execute submitted code.

`patch-waves-v1` parses the submitted JSON and type-checks expressions using only declared imports. Require the exact set of faulty modules, all six public values correct over 2,744 input combinations against independent oracles, the earliest parallel rebuild schedule including downstream dependents and three exact output predictions. Keep the 2,048-character visible submission limit separate from model token exhaustion. Score quality independently of hardware and cleanup. This development set is separate from the final holdout.

Use the [standard controls](#experiment-contract), 8K, 16K, 32K and 40K rendered input targets, high and xhigh in alternating order and reversed on Q8. Offline vocabulary sizing used the measured 152-token overhead from G8/H8. Require actual input within 1% and equal prompt hashes and measured counts across matched calls. Q8 adds 12 medium calls on short packets and 12 xhigh calls on challenging tickets with a dynamic allowance of 65,536 minus floor(1.01 × input target) minus 512. Compare medium with high, and dynamic with fixed xhigh on those same tickets. Keep the fixed 16,384-token budget for all other requests. Require reviewed G8/H8 evidence, verified startup and runtime KV, active Flash Attention, 5 s expiry, verified release, no paging and more than 3 GiB free VRAM. Quality misses advance, hardware failures stop. No automatic retries.

Prefer high unless xhigh repeatedly fixes the same class of failures without comparable losses. Inspect gains and losses at fixed effort before selecting a KV profile. Separate invalid submissions, wrong expressions, redundant changes, rebuild errors, prediction errors and token exhaustion. Timing comparisons use matched common passes. The profile order is fixed and one observation per setting cannot establish repeatability.

### G8 and H8 · Completed Q8 repeats

Review the completed measurements with `PYTHONPATH=src python3 -m glimmerbench campaign review G H G8 H8 --brief`. The launch commands below document the completed runs.

### Archived Q8 commands

Keep other Ollama clients closed and use the integrated display in your Ubuntu desktop session. The GNOME inhibitor can delay idle locking. In terminal 1, check the original q4_0 service and the sealed reference runs.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview G8 H8 --temporary-profiles --brief
python3 -m glimmerbench campaign preflight G8 H8 --temporary-profiles
```

Continue only with `"blockers": []`. In terminal 2, review [the helper](../tools/ollama_profiles.py) in a trusted checkout and authorize its one-use administrative session. It restarts the idle Ollama service using a temporary systemd override under `/run`.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
pkexec /usr/bin/python3 -I -S "$PWD/tools/ollama_profiles.py"
```

Leave terminal 2 open. Once it reports ready, start the queue in terminal 1 within 15 minutes.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run G8 H8 --temporary-profiles
```

Expect one verified B profile (Q8 with Flash Attention) for both parts and a single restoration to q4_0. The helper waits up to 30 seconds for a lingering worker during restoration. It never forces a busy service to restart. The runner checks the restored process startup journal as well as the unit. Check both terminals for confirmation. If either release or restoration fails, stop for review.

```bash
python3 -m glimmerbench campaign review G8 H8 --brief
```

The PC stays on by default. Append `--sleep` to the run command only for optional power-off. Ctrl+C pauses the queue. After verified cleanup and restoration from a pause or time stop, add `--resume` to preview, preflight and run, using a fresh helper. Keep both names to skip finished work. A resumed conversation restarts cold with its saved history. Hardware failures block resume.

**Comparison protocol.** G8 and H8 use the [G and H protocol](#g-and-h-protocol) with q8_0 KV and Flash Attention on. Keep all other request settings, order, fixtures and scoring. The Q4 wall times give an initial estimate of 116 + 81 minutes. The combined 295-minute ceiling and four-hour part limits still apply. The selected references must match their reviewed seals before the profile switch. G8 requires identical prompts and measured input counts for all 96 calls. H8 matches the initial packet and count in each of 16 sessions, then uses its own replies for the remaining turns. Compare gains and losses on complete sessions. Use uninterrupted common perfect sessions for latency. Java turn 12 remains in the score and appears separately because of the [two possible readings](state.md). Favor Q8 if it preserves accuracy and headroom without a material latency penalty. Review any new failures before changing the recommendation.

### Archived Q4 commands

**G and H completed.** Use the review command below for saved results. The following launch instructions document the original runs on q4_0. No profile helper is needed. Leave other clients closed and the display on the integrated GPU. Run in the active Ubuntu desktop. The inhibitor delays idle blanking and may delay screen locking.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview G H --brief
python3 -m glimmerbench campaign preflight G H
```

Continue only with an empty blockers list.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run G H
```

This leaves the PC on. Append `--sleep` only for optional normal power-off after the queue. Ctrl+C pauses the run. Review before resuming. After a clean pause or budget stop add `--resume` to preview, preflight and run. A new invocation gets a fresh combined time limit. Completed cases are carried and an interrupted request runs again. A resumed conversation replays saved visible answers and marks its first resumed request cold. Hardware faults require separate review. Either campaign can also run alone.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
PYTHONPATH=src python3 -m glimmerbench campaign review G H --brief
```

### G and H protocol

Both use the standard monitored 64K controls below, q4_0 KV, runtime-confirmed Flash Attention, 16,384 combined reasoning and answer tokens, batch 512, draft 4, seed 7900 and temperature 0. No automatic retries. Compare high and xhigh. Verify the running q4_0 process from its startup journal in addition to the service unit. Keep more than 3 GiB VRAM free, zero paging and all [desktop protections](protocol.md). Each campaign has a four-hour limit. The combined invocation allows 295 minutes including admission and recovery before any optional shutdown countdown. The runner reserves the full next request and cleanup allowance and may stop early. A and E timings informed estimates by effort, size and turn. New workloads may differ.

**G** (`tickets-v1`, 96 cold calls, about 154 min). Twelve tickets cover Python, Java, TypeScript and SQL. For each, repair two linked expressions and predict four rows. Check all 968 combinations of the five inputs with the restricted interpreter. Two crew scheduling and two account reconciliation questions use exhaustive enumeration and an independent revision merge. Answers must be exact and correctly typed. Use deterministic synthetic repository files at 16K, 28K and 40K rendered input, rotating size order. Check actual input within 1% and require paired prompt hashes and measured counts to match. Report effort gains, losses and time on common passes per size. Repeated sizes test robustness of the same sixteen tasks. Prefer high unless xhigh repeatedly improves the same task without introducing losses.

**H** (`revisions-v1`, 192 calls, about 120 min). For each language, start at 8K and 32K with both efforts in counterbalanced order. Each of the 16 conversations has 12 turns, including a temporary replacement, rollback, exception and precedence reversal. Verify each revision over 1,176 inputs plus three predictions. Preserve the worker for turns 1–11 with three-minute expiry, then use five-second expiry and verify release. Apply E's history bounds and 512-token reserve. Score against the requested state even after a wrong reply. Responses differ between arms, so compare complete 12/12 sessions and failures by turn. Separate cold restarts from uninterrupted sessions. If state is lost, recommend explicit checkpoints at the affected edits. No generated program is run. These are exploratory development fixtures, separate from the final holdout.

### Earlier D128 recovery

**D128 stopped. Do not resume or rerun it.** Its temporary override was removed but the original q4_0 process still needed restoration at review time. Close other inference clients. Check for an empty model list and no active connections.

```bash
ollama ps
ss -Htn state established 'sport = :11434'
```

The original q4_0 profile was verified before G and H. If still running the temporary f16 profile on another recovery, restart only while the service is idle and the configured unit has returned to q4_0. Verify the current process startup log shows `OLLAMA_KV_CACHE_TYPE:q4_0`.

```bash
sudo systemctl try-restart ollama.service
pid=$(systemctl show ollama.service -p MainPID --value)
journalctl -b -u ollama.service "_PID=$pid" -g 'server config' -n 1 -o cat | grep -o 'OLLAMA_KV_CACHE_TYPE:[^ ]*'
```

### Archived D128 procedure

The commands below document the original attempt. Both D and D128 remain blocked after hardware stops.

Use Bash in the active Ubuntu desktop session. Close other inference clients and keep the integrated display awake. The GNOME wrapper can delay screen locking.

**1. Preview and check the existing q4_0 service** in the benchmark terminal.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview D128 --temporary-profiles --brief
python3 -m glimmerbench campaign preflight D128 --temporary-profiles
```

Look for an empty `blockers` list. Preflight reads metadata and checks the A, F, B and C evidence and the exact reviewed D stop. The queue checks the effective f16 settings after the switch. Leave out `--brief` to see the full schedule.

**2. Start the administrator helper** as the same desktop account in a separate terminal. Inspect [the helper](../tools/ollama_profiles.py) before authorizing it. Run from a trusted checkout. It runs with administrator privileges and can restart the system Ollama service.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
pkexec /usr/bin/python3 -I -S "$PWD/tools/ollama_profiles.py"
```

Approve the local administrator prompt and leave this terminal open. Wait for the ready message. Start the queue within 15 minutes. The helper accepts one local connection from the launching user. D128 uses the helper’s existing D profile. The batch size is set in each request. It requires the reviewed q4_0 starting configuration, an idle loopback service, no workers and no other established clients. It uses a temporary systemd drop-in under `/run`, reloads unit definitions and restarts the idle service at each switch. Keep all other clients closed.

**3. Start D128** in the benchmark terminal as your regular user.

```bash
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run D128 --temporary-profiles
```

This invocation leaves the computer on. For optional power-off append `--sleep` to the run command. After completion, failure or pause, the runner requests restoration before any optional countdown. The helper also attempts restoration on disconnection. It removes only its own override and refuses to restart a busy or replaced process. If restoration is unverified, inspect both terminals and check the service before further work. A forced kill can leave temporary state until reboot. No persistent service unit or authorization policy is installed.

**4. Review** after the queue, or after reboot if you opted into shutdown.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
PYTHONPATH=src python3 -m glimmerbench campaign review B C D128 --brief
```

A run with measured quality misses exits 2 even if complete. Review returns 0 for completed verified evidence. Check status and release separately from accuracy.

## Interruptions and recovery

Press Ctrl+C once in the benchmark terminal and allow cleanup and restoration to finish. With `--sleep`, a started queue also requests normal power-off after failure or pause. Ctrl+C **during the 120-second countdown** cancels power-off. Pre-start refusal, preview and preflight cannot power off.

After reviewing a clean pause or time stop, repeat steps 1–3 with `--resume` on preview, preflight and run. Start a fresh helper after preflight. Use the same names. Earlier completed parts are skipped.

```bash
cd ~/Projects/BenchmarkMuseGlimmer15
export PYTHONPATH="$PWD/src"
python3 -m glimmerbench campaign preview D128 --temporary-profiles --resume --brief
python3 -m glimmerbench campaign preflight D128 --temporary-profiles --resume
# Start a new helper in the second terminal before continuing.
gnome-session-inhibit --inhibit=idle --app-id=glimmerbench --reason="Glimmer display check" python3 -m glimmerbench campaign run D128 --temporary-profiles --resume
```

Resume skips completed campaigns and replays every verified case from immutable attempts, including valid wrong answers. The interrupted case runs again. For E the first resumed turn is a fresh load with saved conversation history. It is labelled cold. A pause preserves the part's remaining time, excluding the gap. A **budget** stop means the next full call and recovery could not fit. Only a separate explicit resume starts an additional four-hour part. There is no automatic continuation after the deadline. A hardware fault, damaged history, unverified cleanup or missing terminal record requires review and blocks resume. Never delete evidence to bypass this check.

Do not use `D --resume` for the batch-512 memory failure. D128 has its own evidence directory and starts at case 1. The [reviewed stop before case 129](state.md#08d--reviewed-stop-before-case-129) is the only failed attempt eligible for explicit continuation. Both the attempt ID and the digest of the complete original evidence must match. The new attempt links to that seal and requires full admission. The historical unverified release stays visible.

If any sensor returns to 66 °C or above just before dispatch, the campaign keeps the request unsent and waits for another safe three-second check within the original cooling window. The 20-second hot hold, warning and 120-second deadline do not restart. A cold case cancelled before dispatch requires three seconds of stable monitored idle. An unexpected worker or model blocks cleanup verification.

## When to review

1. **After F**, inspect gains and losses at each fixed draft depth and each fixed effort. Check whether the formerly exhausted calls finish at xhigh. Keep high and draft 4 unless a change repeats the improvement without regressions. Confirm any proposed default on unseen code.
2. **After E**, inspect missed turns and cold restarts. Look for stale rules after module switches, incorrect reversion or TypeScript event ordering. Compare effort by whole session because later prompts include different replies.
3. **After O**, compare marker recovery by location with the 40K and 60K controls. A shift request alone cannot establish that shifting occurred. Keep both overflow options off for normal work until recovery is demonstrated.
4. **After B**, compare exact matched results, paired times and minimum VRAM against A. C requires strictly more than 4 GiB measured free across B. This adds 1 GiB of transition headroom to the ordinary 3 GiB gate. A pass permits testing f16 and does not guarantee fit.
5. **After D128**, compare the full configuration with C. Both batch size and Flash Attention changed. A batch-128 control with attention on is needed for an isolated attention comparison.

For owner-managed service profiles, omit `--temporary-profiles` and select just one of B, C or D. Configure the matching service KV type and Flash Attention setting before its preflight. Shell variables applied only to the client cannot change the active service. Restore q4_0 and Flash Attention on/auto before other experiments.

## Experiment contract

**D128** (`attention-batch128-v1`) binds the completed C seal and the [reviewed D failure](state.md#08f08ha--f16-and-attention). Repeat D’s 24 controls and 32 challenges at 64K, f16, Flash Attention off. Change only `num_batch` from 512 to 128. Require both batch and microbatch 128 in the runtime log. The first call is the allocation check and counts toward the 56. Require more than 3 GiB free across every case, keep the 2 GiB immediate stop and all common limits. Compare matching prompt hashes, input counts, answers and times against C by effort and draft arm. Preserve the original D result and never carry a failed measurement. If the smaller batch still fails, stop and review the evidence before further testing.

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

**B, C and D** each repeat 24 high-effort primary prompts from A plus all 32 F calls at high and xhigh with draft 4 and 8. The q4 reference scored 24/24 on the broad controls and 3/8, 7/8, 6/8 and 7/8 on those respective effort/depth pairs. The 16,384-token cap and 512 batch stay fixed. Report paired gains, losses and time on common passes separately for each arm. Match the rendered hash, controls and observed input counts within each arm against A/F for B, B for C and C for D. Inspect headroom before adopting a profile. Prefer a precision or attention change only for reproducible gains with adequate headroom.

**O** isolates three marker positions. Each has 40K and 60K controls, a 72K history with truncation requested and two near-full inputs with shifting off/on. Use the same 3,072-token allowance for the 150-integer sequence and reasoning. Only the deliberate probes relax normal sizing. The report distinguishes truncation and logged shifts from answer correctness. Preserve stream, journal and fault stops even if the runtime refuses a probe.

**E** has four ledger sessions and four Python editor sessions at 8K or 32K starting input. Four TypeScript editor sessions at 16K or 32K each run at both high and xhigh, with counterbalanced order. Every session has six turns with real prior assistant messages, three-minute residency between turns and 5 s expiry at the end. Verify the same worker across each uninterrupted session, then verify release. Score each ledger state exactly and each edit with the corresponding language interpreter and trace oracle. A cold restart restores history and is identified in the session summary.

Starts, dispatches, bounded submissions, outcomes, runtime controls, samples and terminal seals live under the campaign ID in ignored `.local/runs/`. A failed run cannot overwrite them. Keep model reasoning text out of evidence. New material settings or scoring changes need a new version.
