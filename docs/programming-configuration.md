# Choosing a Glimmer context for programming

Planning notes for the installed Ollama 0.40.26 and `muse-glimmer-1.5:latest` on 2026-12-30. These notes describe the local native chat path. The [experiment register](experiments.md) controls execution. No configuration change or new live experiment is implied.

## What the local evidence supports

The [eight harder repairs](state.md#07a--harder-programming-results) at 32K and 16,384 output scored 8/8 high, 7/8 xhigh, 5/8 low and 3/8 medium. High is the starting candidate for hard repairs. The [retrieval evidence](state.md#08b--retrieval-reliability-results) supports medium for the nine tested 64K–96K dictionary lookups. Test finding code and changing code together before recommending an editor preset.

In [order 08](state.md#08--output-allowance-results) each window received the same eight short programming tasks at high effort. Only 557–868 tokens of input were evaluated. The following medians and minima are for the 16,384 output group alone. The final column is a calculated ceiling, including the rendered chat template, history and tool definitions. Actual editor content must fit inside that ceiling.

| Allocated context | Correct | Request median | Generated tok/s median | Min free VRAM | Input ceiling with 512 reserve |
|---|---:|---:|---:|---:|---:|
| 32,768 | 8/8 | 66.0 s | 92.0 | 5.14 GiB | 15,872 |
| 65,536 | 8/8 | 65.9 s | 92.0 | 5.02 GiB | 48,640 |
| 131,072 | 8/8 | 66.0 s | 91.9 | 4.79 GiB | 114,176 |

Every window also scored 8/8 with 12,288 output, 4/8 with 8,192 and 2/8 with 4,096. Generated counts differed between budgets. Avoid promising that a larger budget makes generation faster. The roughly 0.34 GiB difference between the smallest and largest windows at 16,384 is a measured difference in sampled minima for this workload.

## What can be configured

The installed tag matches the [pinned profile](../configs/glimmer.json). It reports 27.9B parameters, Q4_K_S weights, up to 1,048,576 context, vision, tools and four effort levels. The tag and [publisher settings](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) agree on the sampling defaults. Benchmark overrides take precedence. The service default is 32,768, and a request can select its own context. The 512K test previously stopped on the VRAM margin. An advertised maximum is not a hardware qualification.

### Per-request configuration

The tables cover the public tuning fields of the [native chat request](https://github.com/ollama/ollama/blob/v0.40.26/api/types.go#L127-L171) and its [options and runner fields](https://github.com/ollama/ollama/blob/v0.40.26/api/types.go#L662-L688). The [chat API](https://docs.ollama.com/api/chat) describes the message and response formats. Some options depend on the selected backend. Verify their effective values for each new comparison. The benchmark CLI uses versioned plans and does not expose arbitrary overrides.

| Top-level field | Meaning and suggested starting point |
|---|---|
| `model`, `runner` | Select the pinned tag. Leave runner selection automatic. A new runner needs its own comparison. |
| `think` | Installed choices are low, medium, high and xhigh. The tag defaults to xhigh. Specify high for repairs. No separate reasoning-token quota is exposed here. |
| `messages` | System instructions, user request, assistant history, tool results and optional images. Test curated files, full files, ordering, placement and history separately. |
| `format`, `tools` | Plain text, JSON or a supported schema, and optional callable tool definitions. Use one fixed response contract per experiment. Validate outputs offline. |
| `truncate`, `shift` | Control input truncation and context shifting. For new comparisons explicitly disable both and verify counts so lost code cannot masquerade as an answer error. |
| `keep_alive`, `stream` | The service defaults to 5m residency. Cold comparisons use 5s with verified release. Stream for first-visible time. Test warm editor latency separately. |
| `logprobs`, `top_logprobs` | Optional token diagnostics. Leave off for timing comparisons. Verify availability before relying on them. |

| Field under `options` | Role and recommendation |
|---|---|
| `num_ctx` | Compare 32,768, 65,536 and 131,072. Hold actual code identical wherever it fits. |
| `num_predict` | Total generation allowance for reasoning and visible output. Start at 16,384. Compare 12,288 separately. Dynamic output changes the budget with window size and confounds the window comparison. |
| `num_keep`, `stop` | Prefix retained when shifting, and generation stop strings. Keep shifting disabled. Avoid stop strings that could cut valid code. |
| `temperature`, `seed` | Benchmark 0 and 7900. Test 0.2 and the publisher's 1.0 separately with several paired seeds. Temperature zero alone does not ensure identical runs. |
| `top_k`, `top_p`, `min_p` | Candidate filtering before sampling. The installed model supplies 64 and 0.95 for the first two. Start with min_p 0. Test filtering only after selecting a nonzero temperature. |
| `repeat_last_n`, `repeat_penalty`, `presence_penalty`, `frequency_penalty` | Start with the runtime defaults 64, 1, 0, 0. Increasing penalties can interfere with reusing names and syntax. Test only against observed repetition failures. |
| `typical_p` | Deprecated in this API version. Exclude from the tuning plan. |
| `num_batch` | Start with 512. The runner can set both batch and microbatch. Later compare 256, 512 and 1,024 on identical inputs. Verify effective values and free VRAM. |
| `draft_num_predict` | Speculative draft depth per step. The last 128K launch used 4. Later compare 0, 4 and 8 with runtime confirmation. Depth zero changes the draft configuration and may require a separate journal verifier. |
| `num_gpu`, `main_gpu` | GPU layer offload and device selection. Preserve automatic placement and iGPU-only display. Explicit devices and offload need a separate memory study. |
| `num_thread`, `use_mmap` | CPU thread count and mapped weight loading. Leave automatic for the context study. Review paging before any loading experiment. |

See the [versioned defaults](https://github.com/ollama/ollama/blob/v0.40.26/api/types.go#L1273-L1300), [runner implementation](https://github.com/ollama/ollama/blob/v0.40.26/llm/llama_server.go) and [Modelfile parameters](https://docs.ollama.com/modelfile). A custom Modelfile can persist defaults, a system prompt, example messages or a compatible template. The installed tag uses a model-specific renderer and parser. Keep those, the weights, draft and projector fixed. Other weight quantizations or adapted models require separate artifacts and qualification.

### Service and application controls

| Scope | Options | Decision |
|---|---|---|
| KV cache and attention | `OLLAMA_KV_CACHE_TYPE` and `OLLAMA_FLASH_ATTENTION` | The latest 128K service log showed q4_0 main K/V, a separate f16 buffer and enabled flash attention. Compare q4_0 and q8_0 on long repairs if approved. Consider f16 only after measuring headroom. Weight precision stays Q4_K_S. See [Ollama cache guidance](https://docs.ollama.com/faq#how-can-i-set-the-quantization-type-for-the-kv-cache). |
| Scheduling | `OLLAMA_CONTEXT_LENGTH`, `OLLAMA_KEEP_ALIVE`, `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_MAX_QUEUE`, `OLLAMA_LOAD_TIMEOUT` | Preserve 32K default, 5m service residency, one slot and one loaded model. Explicit request limits and the independent watchdog remain active. |
| Placement | `OLLAMA_LLM_LIBRARY`, `OLLAMA_IGPU_ENABLE`, `OLLAMA_SCHED_SPREAD`, `OLLAMA_GPU_OVERHEAD`, `LLAMA_ARG_FIT`, `LLAMA_ARG_FIT_TARGET` | Listed by the installed server. Keep current placement, hardware controls and all benchmark margins. A change requires a separate protocol and fresh inventory. |
| Editor | File selection, rendered input ceiling, retained turns, tool budget, response format and splitting policy | Count actual rendered tokens. Compare a compact relevant-file selection against larger snapshots containing the same evidence, then separately test genuinely distant dependencies. |

The harness now prefers Ollama 0.40.26's [`prompt_eval_cached_count`](https://github.com/ollama/ollama/blob/v0.40.26/api/types.go#L651-L659) and accepts the legacy `prompt_cached_count` when absent. Unreported counters are unknown. Faster warm calls alone do not prove a cache hit.

## Order 08c programming comparison

1. **Isolate window size.** Freeze six fresh multi-file repairs and hidden tests on a development set separate from the final holdout. Give each window the same rendered roughly 12K input, high effort, 16,384 output, temperature 0, seed 7900, batch 512, draft 4 and the existing service configuration. Rotate window order. This takes 18 cold calls.
2. **Measure extra context.** Expand the same tasks to roughly 40K input for 64K and 128K (12 calls), then 88K input for 128K (6 calls). Preserve relevant code, output format and hidden behavior checks. Record whether extra context helps or distracts. The 88K comparison measures a larger workload. It cannot isolate allocation alone.
3. **Choose by correct repairs first.** Require verified input, hardware and release. Separate output exhaustion, invalid changes and regression failures. Compare paired latency on common successes, prompt and generation rates, and minimum headroom. If quality and time tie, prefer the smallest window that accommodates the work. Test any editor routing policy on unseen tasks before adopting it.

The [36-call queue](protocol.md#08c--programming-windows) completed with [33 correct answers](state.md#08c--programming-window-results). See the [64K campaigns](campaigns.md). Follow with effort, sampling, cache precision and drafting comparisons individually. Keep the final holdout unused during tuning.
