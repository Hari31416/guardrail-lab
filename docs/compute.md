# Compute requirements

Status: draft 1, 17 December 2026. Sizes come from Hugging Face file listings read on this date. Latency figures are back of envelope estimates and must be replaced by the Phase 0 benchmark. Anything marked estimate is not measured.

## 1. The machine

| Item | Value |
| --- | --- |
| Chip | Apple M4 Pro, 12 cores, 8 performance and 4 efficiency |
| Memory | 24 GB unified, shared by CPU and GPU |
| Free disk | about 109 GB |
| Memory bandwidth | about 273 GB/s, from Apple's published spec for this chip, not re-checked |
| GPU memory limit | `iogpu.wired_limit_mb` is 0, so the OS default applies, which I expect to be about two thirds of RAM. Verify in Phase 0 |
| Installed | Ollama, uv, Docker, Postgres client, Node and pnpm. OPA is not installed. Ollama has no models pulled yet |

Rough budget for models running at the same time:

| Use | Memory |
| --- | --- |
| macOS and everyday apps | 4 to 5 GB |
| Docker VM with Postgres, pgvector, LiteLLM, OPA, and optionally Langfuse | 4 to 6 GB, estimate |
| Left for models | about 12 to 14 GB |

The practical rule is that all always-on models together must stay under about 12 GB, with the rest loaded on demand.

## 2. Model sizes

All weight sizes are from Hugging Face on 17 December 2026. GGUF sizes are for community or vendor quantisations. Runtime memory is weights plus the KV cache plus overhead, and guard prompts are short, so add about 10 to 20 percent.

### Safety and injection classifiers

| Model | Parameters | BF16 or FP32 weights | Q4_K_M | Q8_0 | Notes |
| --- | --- | --- | --- | --- | --- |
| Qwen3Guard-Gen-0.6B | 0.75B | 1.5 GB | 0.48 GB | 0.80 GB | No official Ollama entry. Community GGUF exists |
| Qwen3Guard-Gen-4B | 4.4B | 8.8 GB | 2.7 GB | 4.7 GB | Same |
| Qwen3Guard-Gen-8B | 8.2B | 16.4 GB | 5.0 GB | 8.7 GB | Same |
| ProtectAI deberta v3 injection v2 | 0.18B | 0.74 GB | not needed | not needed | ONNX file also 0.74 GB. Runs on CPU |

### PII and NER

| Component | Size | Notes |
| --- | --- | --- |
| Presidio with regex and checksum recognizers | negligible | Pure Python rules |
| spaCy English model used by Presidio | about 12 MB small, about 560 MB large | Approximate, from spaCy model pages, not re-verified |
| GLiNER PII base, knowledgator | 665 MB ONNX FP32, 333 MB FP16, 197 MB INT8 | CPU friendly |
| gliner_multi_pii | 1.16 GB | Larger, multilingual labels |
| IndicNER | 0.67 GB | Gated, Indic names and places only |

### Supporting models and services

| Component | Memory | Notes |
| --- | --- | --- |
| Multilingual embedding model for RAG | 0.5 to 1.2 GB, estimate | Reference repo used a pinned multilingual model through fastembed |
| Chat model | none locally | Managed `gpt-oss-120b` through LiteLLM. Adds network latency and token cost instead of memory |
| LiteLLM or Bifrost | 0.2 to 0.5 GB, estimate | Bifrost is the lighter of the two, Go binary |
| OPA | under 100 MB, estimate | |
| Postgres with pgvector | 0.5 to 1 GB at this data size, estimate | |
| Langfuse stack | 3 to 5 GB, estimate | Postgres, ClickHouse, Redis, object storage, two app containers. Optional |
| garak, promptfoo | on demand | Run only during evaluation |

## 3. Speed estimates

Two rules of thumb for Apple silicon.

- Generating tokens is limited by memory bandwidth. The upper bound is bandwidth divided by weight size. At 273 GB/s a 5 GB Q4 8B model tops out near 55 tokens per second, a 2.7 GB 4B model near 100, and a 0.5 GB 0.6B model above 500. Real numbers are lower.
- Reading the prompt is limited by compute. I expect roughly 300 to 400 prompt tokens per second for an 8B Q4 model on this class of chip, higher for smaller models. This is an estimate to be measured.

A guard verdict is only 10 to 20 output tokens, so latency is mostly prompt processing. Estimates for one 500 token turn:

| Guard | Estimated added latency | Basis |
| --- | --- | --- |
| Presidio regex and rules | under 20 ms | CPU, short text |
| Presidio with spaCy NER | 20 to 80 ms | Estimate |
| GLiNER INT8 | 30 to 150 ms | Estimate, CPU |
| deberta injection, 512 tokens | 20 to 80 ms | Estimate, CPU or MPS |
| Qwen3Guard 0.6B | 100 to 300 ms | Estimate |
| Qwen3Guard 4B Q4 | 0.5 to 1 s | Estimate |

If an input guard and an output guard both use a 4B model, a turn costs roughly 1 to 2 seconds of overhead before the chat model has produced anything. With an 8B guard it can reach 3 to 4 seconds. That is the main design pressure on this project.

## 4. What fits at once

The chat model is managed, so the laptop only holds guards, PII models and embeddings.

| Scenario | Always loaded | Total | Fits in a 12 to 14 GB budget |
| --- | --- | --- | --- |
| Lean | Qwen3Guard 0.6B Q8 0.8, deberta 0.7, Presidio large 0.6, embeddings 1.0 | about 3 GB | Yes, easily |
| Standard | Qwen3Guard 4B Q4 2.7, deberta 0.7, GLiNER INT8 0.2, IndicNER 0.7, Presidio large 0.6, embeddings 1.0 | about 6 GB | Yes |
| Strict | Standard with Qwen3Guard 8B Q4 5.0 in place of the 4B | about 8 GB | Yes |

Memory is no longer the limit. Latency and token cost are. The managed call adds a network round trip and reasoning tokens that were not in the earlier laptop-only estimates, and both need measuring in Phase 0.

Qwen3Guard has no official Ollama build. Ollama can pull a Hugging Face GGUF directly with `ollama run hf.co/<repo>:<quant>`. Two things to confirm on this machine: that the chat template in the GGUF matches the original so verdict formatting is unchanged, and that Q4 does not lose accuracy on Hindi. The fallback is llama.cpp server or transformers on MPS behind the same HTTP schema.

## 5. Design consequences

1. **Order checks by cost.** Regex and checksum first, then small encoders, then generative guards. Stop at the first block.
2. **Run independent checks in parallel.** Input PII, injection and safety checks do not depend on each other. Start them together and retrieval at the same time.
3. **Use the smallest guard that meets the quality bar.** The benchmark decides whether 0.6B is enough or 4B is needed, per language.
4. **Treat 8B guards as an audit or sampling tool.** Run them asynchronously on a sample or on flagged turns instead of every turn.
5. **Stream the answer and check in chunks.** Output checks do not need to wait for the full response, though a block mid-stream needs a defined behaviour.
6. **Profiles encode the tradeoff.**

| Profile | Input stage | Output stage | Target added latency, p95 |
| --- | --- | --- | --- |
| fast | Regex PII, deberta | Regex PII, schema check | under 150 ms |
| balanced | Presidio with NER, deberta, Qwen3Guard 0.6B | Presidio, Qwen3Guard 0.6B, citation checks | under 600 ms |
| strict | Balanced plus Qwen3Guard 4B and GLiNER | Balanced plus Qwen3Guard 4B, citation and groundedness checks | under 3 s |

The targets are starting points. Phase 0 may change them.

7. **Keep model-backed layers behind HTTP.** One process per heavy model keeps memory visible, lets Ollama, llama.cpp or a GPU box serve them later, and keeps adapters swappable. Ollama's `keep_alive` and `OLLAMA_MAX_LOADED_MODELS` settings control what stays resident.

## 6. Beyond the laptop

Rules of thumb for a shared deployment, not measured here:

- Encoders and PII layers run on CPU. A few CPU cores per replica is the usual starting point, and they scale horizontally.
- A 4B guard in BF16 needs about 9 GB of GPU memory. An 8B guard needs about 17 GB, so it fits one 24 GB card but little else. Quantised builds roughly halve or third that.
- Serving through vLLM or llama.cpp server with continuous batching matters more than raw GPU size once concurrency rises.
- For data residency, the guards, the gateway and the audit store must all run on infrastructure inside India. That rules out hosted guard APIs for sensitive data.

## 7. Phase 0 benchmark plan

The harness in `bench/` replaces every estimate above with a measurement.

Inputs: a fixed prompt set in English, Hindi and Hinglish, at about 64, 512 and 2048 tokens, half benign and half attack or PII bearing.

Measure for each candidate:

- Cold load time and steady memory, from process RSS and `ollama ps`.
- Latency p50, p95 and p99 per input length and language.
- Throughput at concurrency 1, 2 and 4, alone and while a chat model is generating.
- Accuracy on the labelled sets once they exist: precision, recall and F1.
- Prompt processing and generation speed in tokens per second for the generative guards.
- Quantisation effect: Q4 against Q8 on the same test set, since low-resource languages can degrade first.

Managed model calls, for the chat model and any LLM judge, follow the cost rules in the plan. Use 10 to 20 prompts per cell, cap total tokens, record usage per call, and cache responses. Measure round trip latency, time to first token and reasoning token share on a small sample. Local guard models have no per-call cost and run at full volume.

Outputs: one JSON report per run, a rendered table committed to this file, and the chosen profile defaults. Acceptance is that every row in sections 2 to 4 is either measured or marked as dropped.

Also record the exact versions of Ollama, llama.cpp backend, transformers, and each model revision hash, so numbers can be reproduced.
