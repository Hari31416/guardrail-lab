# Compute requirements

Status: Phase 0 complete, 18 December 2026. Numbers marked measured come from one small pass on the machine below. The project exists to build layers and learn how they fit together, so this is a sizing guide, not a benchmark study. Full tables are in [bench/results/summary.md](../bench/results/summary.md).

## 1. The machine

| Item | Value |
| --- | --- |
| Chip and memory | Apple M4 Pro, 12 cores, 24 GB unified memory |
| Free disk | about 100 GB |
| Docker VM | 8 GB, running Postgres with pgvector and OPA |
| Budget for models | about 12 to 14 GB, after macOS and Docker |

The chat model is the managed `gpt-oss-120b`, so no local memory goes to it. Only guards, PII models and embeddings run locally.

## 2. Measured results

### Findings that change the design

1. **Ollama breaks Qwen3Guard's chat template.** Ollama converts the GGUF's Jinja template to a Go template and gets it wrong. It drops prompt moderation and never inserts the user text, so every input got the same verdict. The fix is to build the prompt ourselves and send it in raw mode. `backend/app/layers/safety/qwen3guard_prompt.py` does this, and a test checks it against the model's original template for English, Hindi and empty input. With raw prompts the model gave correct verdicts on a small English, Hindi and Hinglish sample, including a jailbreak labelled `Jailbreak`.
2. **Hindi costs about three times the tokens of English.** A 2,000 character text is 654 prompt tokens in English and 2,156 in Hindi. An 8,000 character text is 1,730 against 7,732. Guard latency follows tokens, so Hindi is the expensive case.
3. **A 4B guard is too slow for long Hindi.** Qwen3Guard 4B takes about 16 s for 8,000 characters of Hindi, against 2.6 s for English. Long inputs need chunking or truncation, or the 0.6B model.
4. **Parallel requests stop helping at two.** Ollama served about 2x the throughput at two concurrent requests and no more at four, which only queued.
5. **Presidio needs care with synthetic data.** The default registry loads US and UK recognizers that fire on Indian numbers, for example the 12 digit test number matched `UK_NHS` at 1.0. The Indian recognizers also did not flag the made-up Aadhaar `2345 6789 0123`, which is correct, because it fails the Verhoeff checksum. Synthetic data must carry valid checksums, and the recognizer set should be restricted to Indian and generic ones.
6. **IndicNER is gated.** Loading it returned 403. The Hugging Face account needs to accept the model's terms first.

### Qwen3Guard through Ollama, raw prompts

| Model | Memory resident | Cold load | EN short, p50 | EN medium, p50 | HI short, p50 | HI medium, p50 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.6B Q8_0 | 1.8 GB | 0.5 s | 136 ms | 216 ms | 181 ms | 644 ms |
| 4B Q4_K_M | 4.0 GB | 1.1 s | 408 ms | 918 ms | 706 ms | 3.4 s |

Short is 250 characters, medium 2,000. Resident memory is larger than the file size because the context window is set to 8,192 tokens. Generation runs at about 185 tokens per second for 0.6B and 77 for 4B, and a verdict is only about 10 to 15 tokens.

The 8B model was dropped from scope. Anyone who needs it can pull `hf.co/mradermacher/Qwen3Guard-Gen-8B-GGUF:Q4_K_M`, about 5 GB, and set it as a profile option.

### Other local components

| Component | Memory | Time, p50 | Notes |
| --- | --- | --- | --- |
| deberta v3 injection v2 | 0.9 GB | 30 to 110 ms on CPU | Input cut at 512 tokens. The Apple GPU gave no real gain, so CPU is fine |
| Presidio recognizers only | negligible | 0.1 ms short, 5 to 7 ms medium | Pure regex and checksum |
| Presidio with spaCy `en_core_web_lg` | +0.77 GB | 5 ms short, 26 ms medium | NER is English only |
| GLiNER knowledgator PII base | 1.1 GB | 27 ms EN short, 82 ms EN medium, 574 ms HI medium | Slow on Hindi |
| GLiNER multi PII | 1.4 GB | 44 ms EN short, 186 ms HI medium | Faster on Hindi than the base model |
| Embeddings, multilingual MiniLM L12 | 0.76 GB | 5 to 14 ms | 384 dimensions |
| Embeddings, multilingual e5 large | 4.0 GB | 24 to 198 ms | 1024 dimensions, heavy |

### Managed gpt-oss-120b

Five calls plus three streaming calls used about 1,000 tokens. Round trip p50 was 0.84 s and p95 2.2 s. Time to first streamed token was about 0.6 s. Reasoning tokens were 36 percent of completion tokens even at low effort, so `max_tokens` must leave room for them.

## 3. What fits at once

| Scenario | Always loaded | Total | Fits |
| --- | --- | --- | --- |
| Lean | Qwen3Guard 0.6B 1.8, deberta 0.9, Presidio and spaCy 0.8, MiniLM embeddings 0.8 | about 4 GB | Yes |
| Standard | Lean with Qwen3Guard 4B 4.0 in place of 0.6B, plus one GLiNER model 1.1 | about 8 GB | Yes |

Memory is not a constraint. Latency on Hindi and the cost of managed model calls are.

## 4. Design consequences

1. **Order checks by cost.** Regex and checksums first, then encoders, then generative guards. Stop at the first block.
2. **Run independent checks in parallel,** and start retrieval at the same time.
3. **Use the smallest guard that does the job.** Start with 0.6B and move to 4B only where a test set shows it matters.
4. **Bound the input.** Truncate or window long text before a generative guard. Hindi needs a smaller window than English for the same latency.
5. **Keep model-backed layers behind HTTP,** so Ollama, llama.cpp or a GPU box can serve them without adapter changes.
6. **Profiles encode the tradeoff.**

| Profile | Input stage | Output stage |
| --- | --- | --- |
| fast | Regex PII, deberta | Regex PII, schema check |
| balanced | Presidio with NER, deberta, Qwen3Guard 0.6B | Presidio, Qwen3Guard 0.6B, citation checks |
| strict | Balanced with Qwen3Guard 4B and a GLiNER pass | Balanced with Qwen3Guard 4B, groundedness checks |

Typical English turn in the balanced profile, with checks in parallel, adds roughly 200 to 300 ms. Hindi long text is the case to watch.

## 5. Beyond the laptop

Rules of thumb for a shared deployment, not measured here:

- Encoders and PII layers run on CPU and scale horizontally.
- A 4B guard in BF16 needs about 9 GB of GPU memory, and a quantised build roughly a third of that.
- Serving through vLLM or llama.cpp server with batching matters more than GPU size once concurrency rises.
- For data residency the guards, the gateway and the audit store must run on infrastructure in India, so hosted guard APIs are out for sensitive data.

## 6. Measurement policy

Benchmarking is not a goal of this project. The `bench/` folder holds one script per component, and `make bench` reruns them. Use `--quick` and run only when a design choice depends on a number. Calls to the managed model stay small, capped by a token budget, and cached. Accuracy is measured later, on the layer test sets, not here.
