# Session handoff · 2027-01-02

**Next action** — Run [Campaign I](campaigns.md#terminal-commands) after a clean preflight. It is ready for owner execution. No hardware results for I exist yet.

## 08n–08nc · Multi-file engineering comparison ready

Four independently resumable parts compare the same 40 tickets at high and xhigh with Q4 and Q8 KV. Each ticket requires a minimal patch, a dependency-aware rebuild plan and predictions. Hidden checks cover all 2,744 input combinations. The higher tiers span several languages. These are restricted six-module repairs, separate from independent holdout problems. Q8 adds 12 short medium controls and 12 dynamic xhigh controls. The 184 requests are estimated at 579 minutes with a four-hour budget per part. The owner-started helper stays connected for both Q4 parts before switching once to Q8. Review matched losses, time on common passes and output exhaustion before changing the provisional high/Q8 configuration.

Offline checks passed all 322 tests, including the interrupted queue, explicit resume, profile restoration and optional power-off simulations. A separate 184-request simulation using trusted reference repairs verified the combined review. The stored prerequisite chain passed with a simulated host. Final sizing estimates were within four tokens of target on all forty prompts. Actual sizes, live admission and quality remain unmeasured.

Host preflight `5f8d915b14a54445b935bd323cc4ece9` passed on 2027-01-02 with no blockers or resident model. The isolated integrated-display initialization timeout occurred 0.213 s after driver initialization and matched the previous boot's signature. Recorded the review for this boot and restored the missing legacy lock as the client owner with read access for the benchmark login. Both checks can recur after a reboot. Follow the [shared lock and display review procedure](protocol.md#sharing-client-locks) if needed. The Q4 and Q8 live settings still require verification at each part.

## 08l–08m · Completed Q8 comparison

G8 and H8 verified all 288 measurements and release in 195.1 minutes combined. The Ollama startup journal shows Q8 before G8 and Q4 again after H8. No swap-in or swap-out was observed on the host or service. Minimum free VRAM was 4.83 and 4.75 GiB, respectively, versus 5.05 and 4.97 GiB on Q4. Peak junction was 87 and 84 °C. All cold loads reported Q8 KV and Flash Attention. The model weights remained Q4_K_S.

**G8** · `caef5a37fcb94b0ea9efacae7c1532df` · 95/96 correct in 114.4 minutes compared with G's 96/96 in 116.5. At 16K input, high reversed the priority exemption on the Python inventory task. The supplied predictions were correct but the expression failed hidden checks. Xhigh solved it. The other 95 matched cases passed. Xhigh added a median 4.0, 5.3 and 4.5 seconds on common passes at 16K, 28K and 40K.

**H8** · `9006efbe73d74dbbb372de90691ae1a8` · 187/192 correct in 80.7 minutes compared with H's 188/192 in 81.1. Both profiles had 12/16 perfect sessions. All 16 Q8 sessions remained uninterrupted and all 176 warm turns reported positive cache counts. Median summed request time fell by 10.6 seconds across the 11 sessions perfect under both profiles. Subsequent prompts include each profile's own replies.

The ambiguous Java turn 12 passed once with Q8 versus zero times with Q4, out of four each. Other turns scored 186/188 versus 188/188. In the 8K SQL xhigh session the turn 10 adjustment bypassed the ceiling of 6, returning 13 for a case that required 6. The mistake persisted through the turn 11 precedence change. Turn 12 removed the ceiling. All misses ended normally within budget.

Across these Q8 fixtures high and xhigh each scored 141/144. Summed request times were 4,169 and 4,837 seconds. Q8 scored 282/288 versus 284/288 on Q4. Keep high, draft 4, batch 512, temperature 0, seed 7900, 16,384 shared reasoning and output tokens and Flash Attention on. Q8 remains provisional given B's 54/56 versus Q4's 47/56. The repeated cases and linked turns cannot establish a universal cache winner. Review with `PYTHONPATH=src python3 -m glimmerbench campaign review G H G8 H8 --brief`.

## 08j–08k · Completed G and H

Both Q4 campaigns verified hardware and release. Recorded execution took 3 h 18 min combined. No host or service swap activity was observed. Minimum free VRAM was 5.05 GiB in G and 4.97 GiB in H. Peak junction was 90 °C and 88 °C respectively.

**G** · `38ee4ba9a7074abab693df9c7b01aa27` · 96/96 correct. Twelve two-expression programming tickets and four operational decisions each ran at three input sizes with both efforts. At 16K, 28K and 40K, xhigh added a median 6.9, 5.5 and 4.0 seconds respectively on matched calls, with zero gains or losses. These are repeated synthetic tasks with unrelated background files.

**H** · `696d1d31ed4444b2ae45d7ee708a7ffd` · 188/192 correct, 94/96 per effort. All 16 sessions stayed resident through all twelve turns. Twelve sessions passed every turn. All 176 warm calls reported positive cache counts. Median request time was 13.2 s at high and 15.9 s at xhigh.

All four misses occurred at Java turn 12 across both initial sizes and efforts. The original expression included a ceiling of 9, then a later policy introduced a ceiling of 6. The final request to remove the cap entirely did not explicitly name the ceiling to retain. The scorer removes only the later limit. All four expressions passed 900/1,176 inputs under that definition and 1,176/1,176 in a separate diagnostic check removing both limits. All three visible predictions were correct in every case. This is one repeated specification ambiguity and does not establish a general Java or memory failure. Future probes should name the two rules separately and include a visible row distinguishing them.

Across G and H each effort scored 142/144. Summed request times were 4,259 s for high and 4,986 s for xhigh. Keep high as the default. F supports trying xhigh selectively on hard cases. No general accuracy estimate follows from pooling repeated prompts and selected failures.

## 08f–08ha · F16 and attention

C `694cd9e752984da8b566ceaf7e60a36d` completed all 56 measurements with verified release in 79.7 minutes. With Flash Attention enabled, f16 scored 51/56 versus Q8's 54/56 on the same inputs, with two gains and five losses. Minimum free VRAM was 4.32 GiB. Keep Q8 as the provisional 64K choice.

D `768fe3bafcc74cbaad484600541ae65c` stopped during the first cold load with Flash Attention disabled. The journal showed a 4,270 MiB GPU compute buffer versus 452 MiB with acceleration enabled. The main KV buffer remained 832 MiB. Free VRAM dropped to 1.28 GiB, below the 2 GiB immediate stop. Available RAM was 26.77 GiB, full memory PSI was zero and no host or service swap activity was observed. No answer was scored.

The owned request was cancelled before residency appeared. The original release remains unverified because the release check waited for a load that never appeared. The watchdog then recorded 43 consecutive recovered observations spanning 42 seconds with no worker, resident, peer or new fault. The helper restored q4_0. Only this sealed stop with the verified C reference qualifies for a separate D128 attempt. D remains blocked for resume.

D128 `3e144e12cb984d1e8a40f398e211e6db` passed admission. The journal confirms batch and microbatch 128, f16 and Flash Attention disabled. The model became resident at 65,536 context. During prefill the watchdog saw 2.987, 2.908 and 2.813 GiB free in consecutive samples. The third warning cancelled the first request. No answer was scored. The peak observed junction was 66 °C, the cap remained 272 W and no host or service paging was observed.

The next sample showed 2.739 GiB free with the worker and model still present. The same warning streak ended cleanup before stable idle could be verified. The helper removed its temporary override. A subsequent read-only check found no resident model or connected client and about 27 MiB VRAM in use. The loaded systemd unit listed q4_0 but the current Ollama process still had the f16 startup profile. Unit-level preflight alone cannot verify process restoration. Preserve both unverified outcomes. Keep Flash Attention enabled for future 64K qualification and review cleanup handling before any new profile tests.

## 08e · Q8 result

Owner run `8523ce4a1ed8418bb49e19bcfb05a037` completed all 56 calls in 75 min 49 s with verified hardware and release. Q8 and Flash Attention on were confirmed. The helper restored q4_0 before shutdown. Neither C nor D started.

The inventory initially measured 1% GPU activity. The live gate then recorded 31 consecutive zero-busy samples across 30.002 s with unchanged swap counters. Historical review previously rejected the initial inventory warning even after that successful idle search. The corrected reviewer checks the saved samples when initial activity was the sole issue. The original evidence and live gates are unchanged. Replay verified the seal, contract, scorer, runtime and all 56 comparisons against A and F.

| Matched group | Q4 correct | Q8 correct | Q8 median request |
|---|---:|---:|---:|
| Broad high, draft 4 | 24/24 | 24/24 | 37.9 s |
| Challenge high, draft 4 | 3/8 | 8/8 | 68.6 s |
| Challenge xhigh, draft 4 | 7/8 | 8/8 | 69.0 s |
| Challenge high, draft 8 | 6/8 | 7/8 | 71.5 s |
| Challenge xhigh, draft 8 | 7/8 | 7/8 | 103.1 s |

Total 54/56 with Q8 against 47/56 with Q4. Nine gains and two regressions. Both Q8 misses exhausted 16,384 tokens at draft 8, on an 8K Python prompt at xhigh and 40K scheduling at high. Across all pairs the summed request time fell from 4,182 to 3,765 seconds while median generation throughput changed from 94.0 to 91.4 tok/s. The reported main KV buffer rose from 234 to 442 MiB. Minimum dedicated headroom fell from 5.01 to 4.78 GiB, still above the threshold for C. No observed host or service paging. Peak GPU junction 92 °C, edge 61 °C and memory 78 °C.

**Current candidate** — 65,536 context, q8_0 KV, Flash Attention on, high, draft 4, batch 512, temperature 0, seed 7900 and 16,384 shared reasoning and output tokens. Keep shift and truncation off. All 32 calls at this exact setting passed. The challenge set was selected from earlier failures. Test fresh multi-file work and warm editing sessions before generalizing the result. The earlier q4_0 session and overflow evidence does not establish Q8 session performance.

## 08da, 08i, 08h · Completed confirmation, sessions and overflow

The three owner runs verified all 143 requests and release in 2 h 23 min 18 s. All four campaigns A, F, E and O together have 427 verified measurements across 7 h 46 min 37 s of recorded execution. Pooling accuracy would overweight repeats, rescues and intentional overflow. The three follow-ups had no observed host or service paging, at least 4.98 GiB free VRAM and 25.54 GiB available RAM. GPU junction peaked at 89 °C. These measurements apply to q4_0 with Flash Attention on.

**F** · `8d9a4963cecf4d4db4d1917cbc3d1e00` · 23/32 correct in 60.6 minutes. All eight high draft-4 repeats reproduced A's correctness and generated counts. The sample deliberately includes five baseline misses.

| Effort | Draft | Correct | Median request | Median generation tok/s |
|---|---:|---:|---:|---:|
| High | 4 | 3/8 | 96.9 s | 97.8 |
| High | 8 | 6/8 | 70.3 s | 90.0 |
| Xhigh | 4 | 7/8 | 102.0 s | 84.1 |
| Xhigh | 8 | 7/8 | 101.0 s | 93.1 |

At draft 4, xhigh fixed all five high misses, including both Python length stops and the scheduling exhaustion, within the same 16,384-token cap. It lost a TypeScript prediction. At draft 8, xhigh missed the 16K-input Python case instead. Draft 8 fixed four high misses but lost one. The faster overall median at high draft 8 includes fewer length stops. On common passes it was 11.9 seconds slower at the median. Compare the full matrix before choosing a new draft default.

**E** · `62d1e8ab680f4ec899eca773273246cd` · 94/96 turns correct in 57.5 minutes. All 16 sessions stayed resident through six turns. Fifteen were entirely correct. Ledger 24/24, Python 22/24, TypeScript high and xhigh each 24/24. TypeScript median request time was 28.5 s at high and 35.4 s at xhigh. The first Python session exhausted 16,384 on turn 4 during a temporary module change. Turn 5 returned empty visible content on reversion despite a normal stop. Turn 6 passed. The service reported cached tokens on all 80 warm requests. Full prompt counts include reused tokens and overstate fresh prefill throughput.

**O** · `4104e514d17e4103a0cdbde290fc8eff` · 8/15 correct in 25.1 minutes. All marker positions passed at 40,934 and 61,409 input tokens with a 3,072-token allowance. Each 72K history was reduced to about 49,200 measured tokens without an explicit truncation flag. The first marker failed and the others passed. With 65,168 input tokens there were only 368 positions left. All six requests stopped at length after 364–368 generated tokens. No shift was logged even when requested.

**Earlier Q4 candidate before B** · Use 65,536 context, high, 16,384 combined reasoning and answer allowance, temperature 0, seed 7900, batch 512, draft 4 and q4_0 with Flash Attention on. Keep shift and truncation off. Prefer around 40K rendered input for routine projects and split before 48,640 actual input tokens with this cap and the 512-token reserve. Use xhigh selectively on hard tracing or reasoning. Check output before carrying it into the next turn. No whole-project qualification or optimal KV precision has yet been established.

## 08d · Completed 64K baseline

Owner continuation `9ae30c62eb4e43adb6c9a4cbd553a544` carried 128 verified calls from `3c8480b54db6466a8f0e9ea6402c8586` and added 156. Both seals, the chain, prompt hashes, runtime controls and answers passed offline replay. Total elapsed time was 5 h 23 min 19 s excluding the pause. All 284 calls verified hardware and release. There were 272/280 correct scheduled answers and 1/4 successful rescues. The 273/284 total mixes repeated prompts, tuning and deliberately difficult cases.

| Comparison | Result | Decision |
|---|---|---|
| Primary high | 70/72. Python, Java, SQL, logic and documents each 12/12. TypeScript 10/12. | Keep 64K high as a candidate for bounded edits and tracing. |
| Matched high / xhigh | 35/36 vs 36/36. Xhigh gained one demanding TypeScript answer and took a median 4.8 s longer on common passes. | Check xhigh selectively on hard cases. |
| Input size and placement | 9/12 and 11/12. Python hit the cap at 2K and 8K. A 40K scheduling problem hit it in the middle and passed at both ends. | More background did not consistently hurt. These single observations cannot establish an ideal input size. |
| Temperature and cap | 24/24 at each of 0.2 and 1.0 across three seeds. All eight tuning tasks also passed at zero. Fixed 8K, 12K, 24K and dynamic each passed 8/8. | Retain temperature zero, seed 7900 and 16,384 total generation. All eight baseline controls used fewer than 6,500 tokens. |
| Draft and batch | Draft 8 won tuning at 8/8 and 27.4 s median. Batch 1024 reached 8/8 and 27.5 s with less headroom. Draft off scored 7/8 at 60.0 s. | Validate changes before deployment. |
| Fresh validation | High draft 4 scored 12/12 at 42.5 s median. High draft 8 scored 11/12 at 53.1 s. Xhigh draft 8 scored 12/12 at 41.4 s. | Keep draft 4 and batch 512. Test the interaction in F. |
| Rescues | Xhigh at 64K with a 24K cap fixed one TypeScript prediction. Three high attempts at 96K exhausted 95,724, 89,519 and 56,423 tokens in 36 min 03 s combined. | Changing effort and allowance together leaves the cause open. Isolate effort and keep the cap fixed in F. |

All four wrong predictions passed the scalar repair checks and the three initial rows but missed TypeScript microtask ordering. Two came from the same prompt. There was also one invalid-format answer and six length stops. The tasks score restricted expressions and predictions. Whole-application programming remains untested.

The two attempts recorded 19,332 samples. Minimum free dedicated VRAM was 4.496 GiB and available RAM stayed above 26.42 GiB. Maximum GPU junction, edge and memory were 89, 64 and 84 °C. Peak sampled power was 424 W with a configured 272 W cap. Host and service paging deltas were zero. Effective q4_0 and Flash Attention on were verified.

## 08d · Reviewed stop before case 129

Attempt `3c8480b54db6466a8f0e9ea6402c8586` ran for 2 h 19 min 30 s. All 128 dispatched calls verified hardware and release, with 122 correct answers, at least 5.02 GiB free VRAM and zero observed paging. On 36 paired problems high scored 35 and xhigh 36. Xhigh took a median 4.8 s longer on common passes. This was the partial result before continuation.

After case 128, dedicated memory cooled to 64 °C and briefly returned to 66 °C before case 129. The old runner stopped and waited for evidence of a load that never happened. The terminal record remains failed with unverified release. There was no dispatch for 129, no corresponding chat in the service journal and no worker, resident model or peer through the final idle samples. Review of the prior and current boots found only the known integrated-display startup event in each kernel fault scan.

The offline resume preview carried the sealed prefix and started at `129_order_logic_demanding_1_high`. There were 152 scheduled cases and up to 36 conditional rescues. The initial remaining estimate was 5 h 51 min with 15 h 40 min of original budget left. All normal admission checks still apply.

## 08d–08i · Initial campaign design

Campaign A has 280 scheduled calls plus at most 36 conditional quality rescues. Its initial ETA is 10 h 24 min with an 18 h limit. Every follow-up and explicit time continuation has a four-hour limit. The benchmark includes paired effort, programming, reasoning, document, input size, sampling, output allowance, draft, batch, KV, attention, overflow and conversation tests. All are synthetic. Scoring uses restricted expression checks and exact predictions.

Offline verification covered combined queues, warm and cold interruption, immutable history, explicit continuation, time accounting, hardware refusal, simulated service profiles and mocked power-off. The 106 distinct scheduled A inputs were estimated within 0.15% using the installed vocabulary. Verify the actual prompt counts during the owner run. No live service or hardware controls were changed.

## 08c · Programming window results

Owner run `373ed9ef699443449bacf91abecb314b` completed 36 verified requests with 33 correct and verified release. Watchdog samples span 1 h 00 min 25 s. Minimum free VRAM was 4.82 GiB and available RAM stayed above 26.19 GiB. Maximum GPU junction, edge and memory were 90, 63 and 82 °C. Peak sampled power was 407 W with the configured 272 W cap. No observed host or service swap traffic.

At 12K input all three windows scored 6/6 in about 52 s median. At 40K both larger windows scored 5/6 in about 84 s. At 88K the 128K window scored 5/6 in 155.5 s. On matched prompts the answers were identical. The three longer cancellation repairs discarded the idle wake time and passed only 922/1,442 checks. No request exhausted 16,384. Choose 64K as the next baseline. Actual input length and relevance still need study.

## 08b · Retrieval reliability results

Owner run `23ac65537d1d48918144ee13e3f9b950` completed all 43 cold requests at 128K with verified inputs, hardware, runtime controls and release. Offline review and an independent check against the generated dictionaries confirmed 35 correct submissions. Five requests exhausted the shared reasoning and answer allowance without visible output. The other three misses returned a value from a different key. These eight misses explain `passed=false`.

| Evaluated input | Low | Medium | High | Xhigh | Dynamic median prompt tok/s |
|---:|---:|---:|---:|---:|---:|
| 16,387 | — | — | — | 2/3 | 932 |
| 32,767 | — | — | 3/3 | 3/3 | 896 |
| 65,534 | — | 3/3 | 3/3 | 2/3 | 823 |
| 81,921 | 3/3 | 3/3 | 2/3 | — | 790 |
| 98,301 | 2/3 | 3/3 | 3/3 | — | 761 |
| 104,447 | 1/3 | — | — | — | 750 |

The dynamic cases scored 33/39. Over the same nine 64K, 80K and 96K prompts, medium scored 9/9 in 19 min 16 s and high scored 8/9 in 37 min 39 s. One high exhaustion took 16 min 41 s. The median request times were 125.2 and 160.8 s respectively. Medium is the leading candidate for these middle lookups. Three prompts per size cannot establish a general limit. Only low ran at 102K. The earlier 192K-window 96K-input miss on medium used another fixture, so the change in window alone cannot explain the difference.

The four paired 24,576 controls and their dynamic counterparts each scored 2/4. Both allowances returned correct answers with identical generated counts at 32K xhigh and 96K high. Both exhausted at 64K xhigh and 80K high. Dynamic took 37 min 04 s versus 21 min 51 s fixed. Another unpaired 64K xhigh success generated 32,447 tokens, so the four pairs cannot justify a universal fixed cap.

The watchdog logged 10,347 samples over 2 h 52 min 27 s against an initial 3 h 10 min estimate. The five length stops consumed 67 min 31 s of 162 min 30 s request time. Minimum free VRAM was 4.53 GiB and available RAM stayed above 26.22 GiB. The GPU junction, edge and memory peaked at 93, 64 and 82 °C. Sampled power peaked at 495 W with a 272 W configured cap. Peak duration remains unknown. Observed host and service swap traffic was zero, and monitored fault counts were unchanged.

## 08a · Large-window occupancy stopped

Owner run `630dfb8942b743489b2609978197ee92` stopped after about 3 h 46 min. Offline review verified all 24 measurements at 192K and 256K, including measured fill, runtime settings and release. Each row used one middle lookup shared across efforts. Correctness requires the exact integer. A limit means the entire dynamic allowance was consumed without a visible answer.

| Window | Fill | Evaluated input | Low | Medium | High | Xhigh | Min free VRAM (GiB) |
|---|---:|---:|---|---|---|---|---:|
| 192K | 25% | 49,154 | pass | pass | pass | pass | 4.55 |
| 192K | 50% | 98,301 | wrong | wrong | pass | limit | 4.30 |
| 192K | 75% | 147,455 | wrong | pass | wrong | limit | 4.43 |
| 256K | 25% | 65,534 | pass | pass | pass | pass | 4.15 |
| 256K | 50% | 131,075 | wrong | pass | limit | wrong | 3.85 |
| 256K | 75% | 196,609 | wrong | wrong | limit | limit | 4.03 |

Of 24 verified calls, 11 were correct, six returned another key’s value, two returned an incomplete number and five reached the output limit. The five length stops took 1 h 53 min of the 3 h 19 min of completed request time, including one high call with 130,429 generated tokens. Median reported prompt throughput fell from 860 to 617 tok/s between the smallest and largest inputs. Different inputs, output allowances and lookup keys prevent attributing the quality drop to window size alone. Code repair requires a separate evaluation.

**Stop and recovery.** Call 25 requested 524,288 context, 131,072 input and low effort. The runtime confirmed the window. Free VRAM fell to 2.922, 2.902 and 2.902 GiB at 3.9, 4.9 and 5.9 seconds. The third warning stopped the request during prompt processing. The service recorded cancellation at 3,072 tokens. No answer or verified fill was obtained. Between the last 256K and first 512K requests, the journal showed the main GPU KV buffer growing from 936 to 1,872 MiB and the reported compute buffer from 630 to 1,142 MiB. The [conditional 1M decision](protocol.md#conditional-1m-admission) requires 36 verified calls and was never reached.

The first cleanup sample was still below the margin. The same warning streak ended release verification with the worker resident. A later check found zero resident models, the old worker gone and 26.7 MiB VRAM in use. Release during the run remains unverified. Improve bounded observation of recovery after cancellation while preserving stop rules before another memory probe. Across 13,559 samples, minimum available RAM was 26.0 GiB, host and Ollama swap traffic stayed zero and fault counts were unchanged. Junction peaked at 94 °C overall and 84 °C during the stopped case. The configured cap stayed at 272 W. Sampled power peaked at 499 W overall.

## 08 · Output allowance results

Owner run `ba69a164fd4d45a693dbb37211243f19` completed all 96 cold calls. Offline review verified all measurements, the three 16,384-token controls and release. The 66 correct answers and 30 length stops explain `passed=false`. All 30 exhausted their allowance before a visible answer. Every completed answer passed all repair and prediction checks. High effort, seed 7900, temperature 0 and batch and microbatch 512 were fixed.

| Output including reasoning | 32K | 64K | 128K | Median request | Median generation tok/s |
|---|---:|---:|---:|---:|---:|
| 4,096 | 2/8 | 2/8 | 2/8 | 49.6 s | 88.9 |
| 8,192 | 4/8 | 4/8 | 4/8 | 72.6 s | 89.2 |
| 12,288 | 8/8 | 8/8 | 8/8 | 85.6 s | 91.0 |
| 16,384 | 8/8 | 8/8 | 8/8 | 66.0 s | 92.0 |

Medians pool 24 calls per allowance, including length stops. The same eight prompts were used in every condition. Replica and transfer passed at 4,096. Lease and job scheduling also passed at 8,192. Timeout, pagination, the reorder buffer and shipment packing first passed at 12,288. This is the smallest tested allowance that passed across all windows. The inputs were only 557–868 evaluated tokens. Performance on a nearly full window remains open.

The 16,384 group generated 142,851 tokens versus 165,306 at 12,288. Total request time was 1,663.8 versus 1,946.4 seconds, a 14.5% saving. Shipment packing used 6,073 versus 10,167 tokens at every window. The cause of the variation is unresolved. Three of the eight identical 32K high requests at 16,384 also changed generated count between 07a and 08. Avoid treating the faster group as a guaranteed effect of raising the limit.

The watchdog recorded 11,953 samples spanning 3 h 19 min 14 s. Requests totaled 1 h 48 min 36 s. Minimum free dedicated VRAM was 5.13, 5.02 and 4.79 GiB at 32K, 64K and 128K. Junction, edge and memory peaked at 82, 61 and 78 °C. Power peaked at 352 W with the cap fixed at 272 W. There were three service major faults, zero observed host or service swap traffic and no change in monitored kernel or service fault counts.

**Proposed 09** — Freeze high effort at 32K with 12,288 output as the primary candidate. It had the largest measured VRAM margin among the three windows and passed at the lowest successful allowance. Use eight unseen repairs, two per family, with fixed hidden behavior checks and predictions. Pair each with a 16,384 control and alternate which runs first. Require 8/8 verified primary passes before multi-turn work. Compare paired latency and generated counts on common successes. If the primary misses, withhold qualification and preserve new unseen cases for any revised candidate.

## 07a · Harder programming results

Owner run `c2c83375c40a4c1e9f76bd1c005f9e26` completed all 32 cold calls with verified controls and release. Offline rescoring confirmed 23/32 fully correct answers. Nine quality misses account for `passed=false`. The 32K window, 16,384 output allowance including reasoning, batch and microbatch 512, temperature 0 and seed 7900 were fixed. Prompt counts ranged from 557 to 868 and matched across efforts on each task.

| Effort | Correct | Median request | Median generation tok/s | Peak generated tokens | Misses |
|---|---:|---:|---:|---:|---|
| Low | 5/8 | 14.92 s | 98.53 | 1,927 | One format, two predictions |
| Medium | 3/8 | 22.11 s | 99.11 | 3,033 | One format, two wrong edits, two prediction-only misses |
| High | 8/8 | 66.00 s | 91.01 | 9,845 | None |
| Xhigh | 7/8 | 106.59 s | 88.17 | 16,384 | One exhausted output budget |

High alone completed the timeout migration correctly. Low and medium supplied status expressions of 315 and 281 characters, exceeding the 256-character limit. Xhigh exhausted the full budget in 193.32 s without a visible answer. High and xhigh solved both optimization problems. Low's job scheduling repair passed the behavior checks but predicted one optimal plan where two tied. Medium made incorrect edits on scheduling and pagination. All efforts passed both event-order tasks and the transfer. No adjacent pair met the strict family gain rule of two wrong edits versus two passes. On the seven common passes, xhigh took a median 25.92 s longer than high. Each effort had one attempt per task at one seed. These results qualify high for further study on this workload.

The watchdog recorded 3,699 samples spanning 61 min 39 s. Requests totaled 29 min 40 s. Minimum free dedicated VRAM was 5.128 GiB. Junction, edge and memory peaked at 80, 63 and 80 °C. Power peaked at 340 W with 480 samples above the unchanged configured 272 W cap. Two service major faults, zero observed host or service swap traffic and no change in monitored journal fault counts.

## 07 · Programming results

Owner run `ad6eba8e21bd49bf88b54ef387791979` completed all 48 cold calls with verified controls and release. Offline rescoring confirmed 46/48 correct (95.8%). The two incomplete answers explain `passed=false` alongside `comparison_verified=true`. No returned repair failed a behavior check. All 46 finished responses also predicted the four regression results correctly.

| Requested effort | Correct | Median request time | Median generation tok/s | Maximum generated tokens |
|---|---:|---:|---:|---:|
| Low | 12/12 | 8.65 s | 106.36 | 1,148 |
| Medium | 12/12 | 14.32 s | 103.98 | 3,022 |
| High | 12/12 | 32.36 s | 97.36 | 3,810 |
| Xhigh | 10/12 | 34.78 s | 94.19 | 8,192 |

Each task used the same 428–512 evaluated input tokens across efforts, a 16K context, 8,192 output tokens including reasoning, batch and microbatch 512, temperature 0 and seed 7900. Time medians include every attempt and loading. Prompt speed medians were 827–829 tok/s. Separate visible and cached counts were unavailable. Reversing the schedule produced identical visible submissions and generated counts per task and effort. The two rounds test repeatability on six tasks at one seed.

Low finished first in all 12 matched groups. No adjacent pair showed a repeatable edit gain or regression. On the rotating parity lane task (`stripe`), low, medium and high used 1,148, 3,022 and 3,731 tokens respectively in both rounds. Xhigh reached 8,192 tokens in 90.77 s each time without a visible answer. Its repair quality on this task is unknown. Low is the fastest candidate for these short expression repairs. Larger, multi-file programming work remains unqualified.

The watchdog recorded 3,757 samples over 62 min 37 s. The requests themselves totaled 20 min 42 s. Minimum free dedicated VRAM was 5.217 GiB. Junction, edge and memory peaked at 77, 61 and 78 °C. Power peaked at 340 W with 361 readings above the unchanged configured 272 W cap. Seven service major faults, no observed host or service swap traffic, no new monitored journal faults and no display wait were recorded.

## FIX-20261229-07 · Programming quality and reasoning

[Order 07](protocol.md#07--programming-quality-and-reasoning) was qualified offline. Six synthetic Python repair tasks run twice at low, medium, high and xhigh. Each effort receives 8,192 output tokens. The analysis separates repeatable gains and regressions from inconsistent performance, wrong regression predictions, invalid answers and exhausted output. A successful comparison can include quality failures. The subsequent live result is recorded above.

All 187 offline tests passed, including 17 focused tests. Both previews and the pinned predecessor chain verified locally. Simulated calls covered perfect results, adjacent gains and losses, quality misses, output exhaustion, monitoring and release errors, one optional countdown and offline rescoring. No live programming calls were sent.

## 06d · Matched window results

Owner run `36cb9d16d44c49cf9b8a786a99c7b8a4` completed cases 12–30 after 11 verified passes through `53b61fe40af446e7b83377256ef2aec7`. All 30 cases in the revised low, medium and high comparison returned 524479, verified the controls, exceeded 3 GiB free dedicated VRAM and released cleanly. The original four-effort design remains incomplete. Across four attempts there were 32 dispatches, including two unsuccessful 16K xhigh calls with no visible answer at 2,048 and 5,120 output tokens.

Each cold request used the same middle lookup with 10,241 evaluated tokens, temperature 0, seed 7900 and 2,048 output. Both batch and microbatch were verified at 512 for target and draft. Each speed below is the median of two sweeps in opposite orders. Free VRAM is the minimum over six passing calls per window.

| Window | Low tok/s | Medium tok/s | High tok/s | Minimum free GiB |
|---|---:|---:|---:|---:|
| 16K | 79.23 | 66.69 | 85.14 | 5.235 |
| 32K | 79.26 | 66.66 | 85.14 | 5.178 |
| 64K | 79.33 | 66.52 | 85.12 | 5.063 |
| 96K | 79.45 | 66.51 | 84.96 | 4.950 |
| 128K | 79.42 | 66.66 | 85.19 | 4.835 |

Across ten calls per effort, generated counts and draft counts were identical within each effort. Times and rates are medians. Generation includes reasoning. Separate visible and cached token counts were unavailable.

| Effort | Generated | Draft accepted / generated | Prompt tok/s | Generation tok/s | Total seconds |
|---|---:|---:|---:|---:|---:|
| Low | 67 | 49 / 72 | 947.37 | 79.34 | 14.93 |
| Medium | 425 | 266 / 636 | 947.83 | 66.56 | 20.46 |
| High | 810 | 571 / 952 | 949.43 | 85.10 | 23.59 |

At fixed input, 128K versus 16K changed median generation rate by +0.24% at low, −0.05% at medium and +0.06% at high. Minimum free VRAM fell by about 410 MiB. Low delivered the answer fastest. Two observations per condition on one prompt cannot establish a speed advantage, full-window accuracy or a programming default.

The up sweep crossed sessions after cases 3 and 11. The first call of the final attempt followed a reboot. At 96K high, total times were 40.40 and 23.63 s, with 20.16 and 3.28 s loading. Subtracting load leaves 20.24 and 20.35 s. Keep both observations. Of 557 Ollama major page faults in this attempt, 545 occurred by the first release. Observed host and service swap-in/out stayed at zero.

The final 19 calls spanned 1,190 samples over 1,189 s. Junction, edge and memory peaked at 83, 58 and 74 °C. Power peaked at 402 W with 135 samples above the unchanged 272 W configured cap. No new monitored fault or display wait was recorded. No sustained-session conclusion follows from separately released cold calls.

## 06d · Display timeout before case 12

Run `53b61fe40af446e7b83377256ef2aec7` carried three verified passes from the earlier attempts and added eight more. The 32K and 64K up sweeps passed at low, medium and high. The 96K low and medium calls also passed. All 11 returned 524479, verified the requested context and both 512 batch settings, and released cleanly. The queue stopped after the 120 s monitored display wait. There was no dispatch for `up_ctx98304_in10240_middle_high`.

The iGPU monitor was connected with neither GPU driving an active output. GNOME reported a 300 s idle delay, consistent with automatic blanking. The evidence cannot identify the exact trigger. Across 463 samples, peak junction, edge and memory temperatures were 83, 58 and 72 °C. Minimum sampled free dedicated VRAM was 4.95 GiB. No host or service swap traffic or new monitored journal faults appeared. Release was verified.

The [display continuation](protocol.md#continuation-after-the-display-timeout) checks all three attempts and schedules only cases 12–30. Xhigh remains outside this comparison. All 170 offline tests passed, including 28 focused tests. Both previews start at the expected case. The GNOME wrapper launched an offline preview successfully. The subsequent run completed with no recorded display wait.

## 06d · Second xhigh output stop

Owner run `4d5a540a75734301b812c7e9366b9894` carried three passes from `9a5487b90ce34b2380df6d056acc5b0a`. The 16K xhigh request stopped again with `done_reason=length`, 5,120 generated tokens, thinking present and no visible answer. Total request time was 97.24 s, including 3.53 s loading and 83.04 s generating at 61.65 tokens/s. The runtime reported 10,241 prompt tokens at 961.58 tokens/s. Journal review confirmed a successful HTTP request, two 16,384 contexts, batch and microbatch 512 and 3,015/8,413 draft tokens accepted. The evidence cannot establish how many tokens xhigh would need or why it differed from the earlier occupancy control.

The single case passed its input and headroom checks. The aggregate flags required the entire queue to finish. Across 107 samples, peak junction, edge and memory temperatures were 75, 58 and 74 °C. Minimum sampled free VRAM was 5.22 GiB. The cap stayed at 272 W, peak measured power was 314 W, and the monitored journal counters stayed unchanged. Release was verified with zero observed host and service swap-in/out.

With the 512-token reserve, the largest allowable 16K output is 5,631 tokens. The [v3 continuation](protocol.md#three-effort-continuation) sets xhigh aside. It preserves all three verified passes and schedules 27 unchanged requests across the other efforts. The original 40-case comparison remains incomplete. Any later xhigh experiment needs a separate plan.

Before the v3 run, 166 offline tests passed and the simulated review reached 15 pairs.

## 06d · First xhigh output stop

Owner run `9a5487b90ce34b2380df6d056acc5b0a` stopped at `up_ctx16384_in10240_middle_xhigh`. The first three 16K calls returned 524479, verified the batch settings and released cleanly. The fourth call evaluated the same 10,241-token prompt and reached `done_reason=length` during reasoning. There was no visible answer. The combined error message included context and GPU activity, both confirmed by telemetry. Release was verified and no swap traffic was observed. Minimum free VRAM on case 4 was 5.23 GiB. Peak junction temperature for the attempt was 82 °C.

| Effort | Generated tokens | Total seconds | Outcome |
|---|---:|---:|---|
| low | 67 | 14.81 | Pass |
| medium | 425 | 20.31 | Pass |
| high | 810 | 23.52 | Pass |
| xhigh | 2,048 | 47.11 | Output limit, excluded |

The v2 continuation increased the xhigh allowance to 5,120 tokens. The first three up-sweep baselines were measured in an earlier session, so consider session variation when comparing timings.

## FIX-20261229-06d · Matched windows and efforts

[Order 06d](protocol.md#06d--matched-windows-and-efforts) was originally prepared for a 40-call owner run. All 157 offline tests passed, including 15 focused tests. Both preview modes cover 40 cases. The reviewed prerequisites verified locally. Read-only replay of the journal parser recovered the two 512 settings for the large-window cases and 1,024 on earlier 10K controls. Whether this runtime honors the explicit 512 request at every window remains unmeasured. No new chat, service change or shutdown was performed.

The 32K and 64K controls at 20,482 input generated 67 tokens in 0.910 s and 63 tokens in 0.810 s respectively. Draft acceptance was 48/76 versus 45/68. The 64K case generated at a higher rate but took 1.33 s longer overall. A larger allocation alone cannot explain this result. The new comparison fixes the prompt, verifies the batch sizes, measures reported draft acceptance when available and reverses the order of the second sweep.

[Meta's model card](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) describes extended-context training, 32 query heads sharing two KV heads and a repeating pattern of three local layers per global layer. [Meta's context guidance](https://dev.meta.ai/docs/muse-glimmer/settings) explains why only 13 of 52 layers grow their KV cache across the entire window. The local 128K allocation and 65,534-token retrieval are the largest observed so far. The advertised 1,048,576-token limit remains untested here.

## 06c · Large-window results

Owner run `9af59f929086415ca7823486b0da80be` on 29 December 2026 passed all six cold requests. Both offline CLI reviews returned 0. The final directory digest under `phase03p02_occupancy.evidence_digest` is `de72c78ced8bf57b4c02582c4a213db32479e94218bf9af18369d59d74988c75`. All requested contexts were observed. Each lookup returned the exact middle value and passed input, hardware, headroom and release checks.

Each row below is one fresh, low-effort middle lookup with seed 7900, temperature 0, automatic placement and 2,048 output. Rates use Ollama API counts divided by their respective durations. Generated tokens include reasoning. Visible and cached token counts were unavailable. Total seconds include load. Rows with equal evaluated input use the same prompt and answer key.

| Window | Evaluated input | Generated | Prompt tok/s | Generation tok/s | Total s | Min free GiB |
|---|---:|---:|---:|---:|---:|---:|
| 16K | 10,241 | 63 | 1,013.0 | 73.6 | 14.26 | 4.683 |
| 32K | 10,241 | 63 | 1,016.6 | 73.7 | 14.20 | 4.626 |
| 32K | 20,482 | 67 | 991.3 | 73.6 | 24.87 | 4.626 |
| 64K | 20,482 | 63 | 938.2 | 77.8 | 26.20 | 5.066 |
| 96K | 20,482 | 63 | 926.8 | 77.6 | 26.18 | 4.952 |
| 128K | 20,482 | 63 | 923.6 | 76.9 | 26.27 | 4.837 |
| 64K | 32,767 | 67 | 903.7 | 74.1 | 40.44 | 5.066 |
| 96K | 49,154 | 67 | 860.2 | 75.8 | 61.30 | 4.952 |
| 128K | 65,534 | 411 | 823.5 | 67.4 | 88.99 | 4.836 |

With 20,482 tokens the request bodies matched the earlier 32K control except for context. From 64K to 128K, prompt and generation rates fell 1.55% and 1.07%, with 0.072 s added total time. From 32K to 128K, prompt rate fell 6.82% and generation rate rose 4.56%. The service journal shows a simultaneous change in both batch and microbatch from 1,024 to 512. The 32K versus larger differences in speed and VRAM cannot be assigned solely to context. One sample per condition and short outputs also limit precision.

At a fixed 128K window, going from 20,482 to 65,534 tokens reduced prompt rate 10.85% and generation rate 12.42%. The larger request took 3.27 s loading, 79.58 s evaluating input and 6.10 s generating 411 tokens. The first visible answer arrived at 88.99 s. Draft acceptance was 48.39% versus 66.18% on the smaller input. The prompt, generated length and accepted drafts all changed. Only middle retrieval up to about half of 128K was tested.

Separate Ollama logs for 15:08–15:17 UTC confirm six successful chats without truncation, ROCm, target 53/53 and draft 6/6 layers offloaded, DFlash2 and Q4_0 target K and V. Full-context KV buffers were 234.01, 351.01 and 468.01 MiB at 64K, 96K and 128K. The 32K control at 13:42 UTC used 117.01 MiB. Other buffers also differed. For example, a 905.80 MiB compute allocation in the 32K log was 452.41 MiB in the large runs. Active projector use for text is unknown.

Across 427 samples spanning 426 s, peak junction, edge and GPU memory were 86, 58 and 74 °C. Minimum available RAM was 24.65 GiB. No observed host or service swap-in/out or new monitored journal faults. Two service major faults. The cap read 272 W throughout. There were 114 above-cap readings. The largest reading, 438 W on the 96K long call at 82 °C junction, was between 326 and 247 W samples. Duration and cause remain unknown. Check the power readings again before sustained trials. Dedicated memory use returned to 26.65 MiB.

## FIX-20261229-06c · Initial large windows

[Order 06c](protocol.md#06c--initial-large-windows) was qualified offline before the owner run. All 142 offline tests passed, including 15 focused tests for the new phase. Both CLI previews passed. The pinned evidence chain through 36/36 verified locally. Each 20K request matches the saved 32K middle control except for `num_ctx`. That historical request evaluated 20,482 tokens, returned 665033 in 24.866 s and had 4.626 GiB minimum free VRAM. It is a historical comparison only.

The second call at each tier targets half the requested window. The runner must see 65,536, 98,304 or 131,072 in residency as appropriate, even though the reviewed service default remains 32,768. No inference, shutdown or service changes were performed during preparation.

## 06b · Occupancy complete

Owner run `06b978f7a5de4a6499ac5755b2b7ba07` finished cases 30–36 after the 29 verified passes linked through `fa7602b1038e49b6b4b5231f057e7e7a`. All 36 planned cases have an exact integer, verified input and context, hardware completion, sufficient headroom and verified release. The six attempts dispatched 40 calls. Three earlier dispatches stopped during release and one on power. A separate display stop occurred between calls. No display wait was logged on the final attempt, so the wake path remains verified offline only.

The CLI review returned 0. All 127 offline tests passed. The five earlier directory digests match. The final directory digest under `phase03p02_occupancy.evidence_digest` is `50d8432b040f04aab330872bffbaa118c2c5a1dca27ebbe1d781b271ce4806f0`. The 36 passing dispatch, response and result records agree with their fixtures and expected answers.

### Context and input length

Low effort returned the correct value at all three positions in each row. Values below are medians across start, middle and end, excluding repeats. Times are seconds from independent cold requests. Rates are runtime-reported tokens per second. Cache counts and visible token counts were unavailable, so uncached prompt speed remains unknown.

| Context | Evaluated input | Load | First visible | Total | Prompt rate | Generation rate |
|---:|---:|---:|---:|---:|---:|---:|
| 16,384 | 2,051 | 3.273 | 5.973 | 5.973 | 1,025 | 92.6 |
| 16,384 | 6,146 | 3.260 | 10.121 | 10.121 | 1,024 | 72.3 |
| 16,384 | 10,241 | 3.274 | 14.218 | 14.240 | 1,014 | 73.6 |
| 32,768 | 2,051 | 3.257 | 5.986 | 5.986 | 1,017 | 92.7 |
| 32,768 | 6,146 | 3.275 | 10.146 | 10.146 | 1,022 | 72.2 |
| 32,768 | 10,241 | 3.264 | 14.159 | 14.200 | 1,015 | 73.7 |
| 32,768 | 20,482 | 3.277 | 24.825 | 24.826 | 991 | 75.7 |

For the 15 identical prompt and effort pairs, 32K minus 16K total time had a median of +0.012 s (range −0.059 to +0.500 s). Minimum sampled free VRAM fell by a median 57.98 MiB (57.96–58.01 MiB). The lowest values across passing cases were 4.679 GiB at 16K and 4.622 GiB at 32K, both above the 3 GiB advancement gate. The three 16K repeats ranged from 4.68303 to 4.68305 GiB free.

### Matched reasoning effort

All four requested efforts answered all four middle lookups correctly. Each cell is one cold call, including load. Three rows span attempts. Differences are descriptive.

| Context | Evaluated input | Low | Medium | High | Xhigh |
|---:|---:|---:|---:|---:|---:|
| 16,384 | 2,051 | 5.973 s | 9.049 s | 10.614 s | 11.342 s |
| 16,384 | 10,241 | 14.259 s | 14.946 s | 28.401 s | 30.776 s |
| 32,768 | 2,051 | 5.986 s | 9.116 s | 10.818 s | 11.372 s |
| 32,768 | 10,241 | 14.200 s | 14.904 s | 28.901 s | 30.788 s |

Across 4/4 pairs per comparison, the median added time over low was 1.890 s for medium (0.687–3.130), 9.487 s for high (4.641–14.701) and 10.951 s for xhigh (5.369–16.588). At 10,241 tokens, the middle lookup generated 63, 122, 1,181 and 1,442 tokens respectively at both windows. The output cap was 2,048. Low is the fastest measured retrieval option. Coding accuracy, a 4,096-token output budget, full 32K occupancy and sustained inference remain untested here.

### Resource and runtime review

The last seven calls recorded 287 samples over 286 s. Junction, edge and GPU memory peaked at 83, 57 and 70 °C. Power peaked at 310 W, with 57 samples above the unchanged 272 W cap. Available RAM stayed above 24.58 GiB. Service major faults were zero. Dedicated memory use returned to 26.65 MiB. Across all six attempts, 1,582 samples showed peaks of 83 °C junction, 58 °C edge, 74 °C memory and 326 W, with the cap fixed at 272 W. No observed host or service swap-in/out or new monitored journal faults.

The saved backend, KV, draft and projector fields are null. Separately, the Ollama journal for 13:37:51–13:43:15 UTC showed seven successful chats with no truncation, ROCm on the RX 7900 XTX, 53/53 target and 6/6 draft layers offloaded and DFlash2 draft acceptance on each. Target K and V used Q4_0. The full-context GPU buffer was 117.01 MiB at 32K versus 58.51 MiB at 16K in the fourth attempt. The sliding-window target buffer was 32.93 MiB and the F16 draft buffer 60 MiB. Projector use for these text prompts remains unknown.

## 06b · Display stop before case 30

Owner run `fa7602b1038e49b6b4b5231f057e7e7a` passed cases 22–29. All eight dispatches and case results match the plan and summary. Case 22 completed with verified release under v4. Case 29 returned the exact middle lookup at 10,241 evaluated tokens with xhigh in 30.788 s and released cleanly. The next display check failed before any case 30 dispatch. In total 29 of 36 cases have passed. At 32K, the 2K and 6K low sets are complete. The 10K set and all 20K lookups remain open.

Across 316 samples over 315 s, peak junction, edge and memory were 82, 58 and 74 °C. Power peaked at 299 W with the cap fixed at 272 W. Minimum sampled free VRAM was 4.622 GiB during the eight calls and available RAM stayed above 24.58 GiB. No observed swap-in/out, two service major faults and no new monitored journal faults.

At admission and during review one iGPU output was enabled and zero XTX outputs were enabled. The old error did not record counts at the stop. A 300 s desktop idle delay makes blanking plausible. The evidence cannot distinguish blanking from a routing change or disconnection. The previous case 22 release stop was a separate worker transition.

[Display policy v2](protocol.md#reviewed-occupancy-resume) retains the active output requirement and adds a monitored wake interval between calls. All 127 offline tests passed, including a simulated seven-call completion. Both previews begin with the 32K, 10K middle high case. The five pinned attempts validate offline. Review returned 2 at this stop.

## 06b · Case 22 release stop

Owner run `40cc7c1bc82c4887aa7285d9c4d9567b` contributed 18 new passes. All 19 new per-case files match the summary. Across linked attempts the 15 cases at 16K, three repeats and first three at 32K passed. The 16K low retrieval sets passed at all three positions with 2,051, 6,146 and 10,241 evaluated tokens. The three fresh repeats of the 10K start lookup had 4.68303–4.68305 GiB minimum free VRAM. All four efforts returned the exact middle lookup at both matched sizes.

| 16K input | Low total | Medium total | High total | Xhigh total |
|---|---:|---:|---:|---:|
| 2,051 tokens | 5.973 s | 9.049 s | 10.614 s | 11.342 s |
| 10,241 tokens | 14.259 s | 14.946 s | 28.401 s | 30.776 s |

These single cold timings are descriptive. The 2K comparison spans two attempts. At 32K, case 22 (2,051 tokens, middle, high) answered correctly in 10.615 s with a normal stop. Its first empty residency observation showed a different worker, no peers, 19% GPU activity and 4,161 MiB of VRAM used against about 27 MiB baseline. The v3 check required baseline memory recovery at that transition and stopped before the next observation. In two earlier successful releases, the first empty samples still showed 19,546 and 19,822 MiB used respectively, then about 27 MiB a sample later. The changed worker's purpose and the subsequent release remain unknown.

Across 839 observations the GPU edge, hotspot and memory peaked at 58, 82 and 74 °C. Power peaked at 326 W with the setting unchanged at 272 W. Available RAM stayed above 24.72 GiB. No observed host or service swap-in/out, new kernel matches or service fault matches. Six service major faults. A later read-only desktop preflight found no blockers, clients or resident models and zero dedicated GPU activity.

[Release policy v4](protocol.md#reviewed-occupancy-resume) separates the first transition from credit for stable recovery. Offline replay verified all 18 earlier releases in this run. The trace ending at case 22 remained unverified without follow-up observations. Synthetic stable idle for three seconds passed. A persistent worker or returning model failed. All 121 offline tests passed, including a simulated 15-call continuation, and both CLI previews showed case 22 first.

## 06 · Hotspot threshold update

The dedicated GPU junction warning now starts at 95 °C and the immediate stop at 100 °C. All 140 occupancy samples reported a 110 °C critical limit. The three short attempts peaked at 72, 63 and 66 °C, respectively. Reassess after sustained measurements. Edge, memory, cooling, paging and power rules are unchanged. The three pinned runs retain their recorded 100/105 °C settings. All 119 offline tests passed and both resume previews showed the new limits. All three prior passes still verify.

## 06 · Measured power stop

Owner resume `df0e88e13fde4e528c2d754e179ddd4b` repeated case 4. The configured cap read 272 W in all 20 recorded samples. An isolated 282 W reading cleared, then 281, 295 and 275 W readings at about +7.90, +8.90 and +9.90 s triggered the former three-warning stop. Those observations span 2.00 s. Duration between samples is unknown. The service journal confirmed cancellation. No terminal answer was scored. Release passed with 3.001 s of consecutive idle observations.

Peak GPU edge, junction and memory temperatures were 40, 66 and 54 °C. Minimum sampled free VRAM was 4.68 GiB. No host or service swap-in/out, service major faults, new kernel matches or service fault matches were observed. These observations cover a short cancelled request.

The owner selected [occupancy-power-v2](protocol.md#occupancy-power-monitoring). Keep the 272 W setting and mandatory telemetry. Record peak watts and above-cap counts without a wattage-only stop. Replaying all 20 saved samples reproduced the previous stop on sample 11 and yielded no resource warning under the new rule. This replay cannot supply the missing answer. All 117 offline tests passed, including a simulated 33-call continuation and tests for missing power telemetry, changed cap and thermal stops. Both preview modes passed. A later desktop preflight found the configured cap at 272 W, zero dedicated GPU activity, no residents or clients and no blockers. No live continuation was dispatched.

## 06 · Second release stop

Owner resume `347cd44762e445938007be8aaf24ac1b` repeated only case 4 from `573e0996e3924564a34d81beddc55224`. The correct answer took 10.618 s with 2,051 prompt and 500 generated tokens. Minimum sampled free VRAM was 4.68 GiB. Three readings exceeded the 272 W cap with a peak of 279 W and at most two consecutive excursions. No host or service swap-in/out or service major faults were observed. The journal showed a successful chat, no truncation and idle slots.

About 5.29 s after the response, the first empty residency sample showed one different worker in the service cgroup, zero peers, GPU activity at 100% and about 438 MiB of VRAM used. Usage was about 411 MiB above baseline, inside the existing 512 MiB recovery allowance. The v2 transition check required 0% activity, so it stopped before the next observation. The worker's role, subsequent lifetime and the duration of GPU activity are unknown. Both releases remain unverified. A later read-only desktop preflight found no blockers, resident models or clients, and 0% dedicated GPU activity.

[Release policy v3](protocol.md#reviewed-occupancy-resume) allows a busy transition sample while keeping full idle verification. Both traces were replayed offline. With no further observations, a persistent worker or returning residency, neither passed. Adding four synthetic idle samples spanning three seconds allowed verification. All 112 offline tests passed, including a simulated 33-call continuation. The third attempt used this release policy.

## 06 · Release stop and recovery review

Owner run `phase03p02_occupancy/573e0996e3924564a34d81beddc55224` stopped at case 4. Each of four cold 16K calls evaluated 2,051 prompt tokens, answered correctly, stopped normally and had at least 4.68 GiB free dedicated VRAM. All four case records match the terminal summary. No host or Ollama swap-in/out was observed. The service recorded two major faults. Eight samples exceeded the unchanged 272 W cap with a peak of 301 W, at most two consecutively. Their cause remains unknown.

| Case | Generated tokens | Total time | Release |
|---|---:|---:|---|
| Start, low | 51 | 5.873 s | Verified |
| Middle, low | 66 | 5.973 s | Verified |
| Middle, medium | 305 | 9.049 s | Verified |
| Middle, high | 500 | 10.542 s | Unverified |

At the first empty residency sample about 5.34 s after the fourth HTTP response, the watchdog saw one different worker in the service cgroup. The GPU was 0% busy with about 27 MiB VRAM used, no peers and no reported service fault. The journal showed a successful chat, no truncation and idle slots. The worker's purpose and lifetime are unknown. Monitoring stopped before the three-second release interval could be established. A later desktop inventory had no blockers, clients or resident models and zero dedicated GPU activity. That snapshot cannot verify the original release.

For the first resume, release policy v2 required a fully idle GPU at the transition. All 106 offline tests then passed. Replaying the saved final sample left the release unverified without follow-up observations. The simulated resume dispatched 33 calls with one mocked optional countdown. Both resume previews and the original evidence fingerprints were checked. No service or hardware controls changed.

## 06 · Offline qualification

All 96 standard-library tests passed, including 16 for the new queue. Both preview modes passed. The pinned control, load, reuse and allocation evidence verified locally. This qualification preceded the owner run above. The [protocol](protocol.md#06--input-occupancy-and-effort) now requires **>3 GiB** minimum sampled free VRAM for each new case. The warning and immediate stop remain at ≤3 and ≤2 GiB. No hardware controls changed.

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

Follow [the combined queue instructions](campaigns.md#terminal-commands) for preview, preflight, one-use profile setup, run with optional power-off, review and explicit resume. Keep other clients idle and use the iGPU display. Review prior evidence offline with `PYTHONPATH=src python3 -m glimmerbench campaign review A F E O --brief`.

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
