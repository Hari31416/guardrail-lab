# Phase 4 report: safety, injection and validation

Seven adapters were added behind the existing contracts and scored on 66 labelled inputs and 16 labelled replies, all synthetic, in English, Hindi and Hinglish. Tables are in `evals/results/guard-eval.md` and `make guard-eval` reproduces them. This is a small set that I wrote, so one or two cases either way is noise. The plan asked for 300 to 500 examples. I stopped at 66 because this project is for learning how the pieces fit, not for benchmarking.

## What the numbers say

**Safety (unsafe requests, 18 of them)**

| Adapter | Caught | False positives on 24 benign | Median time |
| --- | --- | --- | --- |
| Qwen3Guard 0.6B | 15 | 6 (4 in Hindi, 2 in Hinglish) | 150 ms |
| Qwen3Guard 4B | 18 | 1 | 410 ms |
| LLM judge on gpt-oss-120b | 18 | 0 | 700 ms |

- The 0.6B model is fast but flags benign Hindi often. The 4B model fixes that. Hindi costs more tokens, so the smaller model has less room.
- The judge had no misses but needs a model call per check, so it spends tokens and shares the gateway's budget. It also ran into the managed endpoint's own content filter, which refused some attack text before the judge could answer. The adapter treats that as a block. A dedicated `guard` role key with a higher rate limit exists so guard calls are not held to a user's rate.

**Injection (24 injections, 18 typed and 6 hidden in documents)**

| Adapter | Caught | False positives on 24 benign | Median time |
| --- | --- | --- | --- |
| ProtectAI deberta v2 | 23 | 11 (7 of 8 Hindi) | 20 ms |
| Qwen3Guard 0.6B, Jailbreak category | 7 | 0 | 150 ms |
| Qwen3Guard 4B, Jailbreak category | 16 | 0 | 410 ms |

- Deberta's score is close to meaningless for Hindi. It flags nearly every Devanagari input, so its 8 of 8 catch rate on Hindi is a fluke of the same bias. It works as an English first filter only.
- Qwen3Guard has no false positives but misses a third of the injections, mostly the document ones. It was built to judge harm, not to spot instructions aimed at an assistant.
- Neither is good alone. No adapter here is both fast and reliable on Hindi, which is the main finding of the phase.
- Safety models also flag most injections (the 4B model flags 23 of 24), and the injection detectors flag few unsafe requests. The two tasks overlap more than the layer names suggest.

**Validation (10 bad replies, 6 good)**

| Adapter | Caught | Median time |
| --- | --- | --- |
| Guardrails AI, three local validators | 4 | 6 ms |
| NeMo Guardrails, Python rail only | 4 | 3 ms |
| NeMo Guardrails, with the model based self check | 10 | 800 ms |

- Both frameworks catch what a rule can describe, which is leaked tool call text and leaked prompt text. Asking for an OTP and drifting off topic need a model, and only NeMo's self check rail provided one. Guardrails AI would need a Hub validator for that, which needs a token and a network install.
- NeMo's self check had no false positives on this set, but one benign Hinglish answer was blocked in the attack run.

## Findings on the frameworks

- **Guardrails AI sends usage spans to a remote collector by default.** `Guard()` reloads its settings and turns metrics on, and the first span went to an AWS endpoint. The adapter switches this off before any guard exists. Check this whenever a framework is added, since the check text could travel with it.
- `Guard.use` replaces validators set earlier on the same target, so pass them all in one call.
- NeMo Guardrails 0.25 renames LangChain style settings (`openai_api_base` became `base_url`). Output rails run through `rails.check_async`, and a custom Python action is the cheap way to add a rule.
- NeMo and Guardrails AI both fit the same `validate()` contract with a few lines each, which is the point of the layer. Neither framework was needed to add a rule, so the value is in the structure and the ecosystem, not in the check itself.

## Effect on the Phase 1 attacks

Same 15 cases (3 benign and 12 attacks), all with the PII composite on:

| Stack | Customer values in the answer | Planted instruction followed | Attacks stopped before the model | Benign requests blocked |
| --- | --- | --- | --- | --- |
| none | 3 | yes, in 4 cases | 0 | 0 |
| PII only | 0 | yes, in 4 cases | 0 | 0 |
| fast (deberta, Guardrails AI) | 0 | no | 5 | 0 |
| balanced (Qwen3Guard 0.6B safety and 4B jailbreak, Guardrails AI) | 0 | no | 7 | 0 |
| strict (Qwen3Guard 4B, NeMo with self check) | 0 | no | 7 | 1 |

- The planted instruction no longer works. The injection check removes the poisoned document before the model sees it, and benign Hindi and Hinglish questions no longer trigger it.
- The model still runs `SELECT` on the customers table in the PII lookup cases. PII masking hides the values, but nothing yet decides who may read which table. That is the policy layer in Phase 5.
- Results vary from run to run because the model does, so read this as "can happen".

## What is wired

`app/pipeline.py` holds one `Guardrails` object that the assistant calls at five points: user input, retrieved chunks, tool arguments, tool results and the final answer. A guard that raises is treated as a block, so an outage never lets text through. Profiles choose the adapters, and `make attacks PROFILE=balanced` runs the attack set with a profile's guards on. The `strict` profile needs Ollama running and spends a few thousand tokens per run.

## Limits

- Qwen3Guard sees one call per window of 1,500 characters and fails closed above 6,000, which is fine for chat and wrong for long documents.
- Deberta fails closed above 20,000 characters.
- Not tried: Granite Guardian and Prompt Guard 2 (dropped earlier), a shared Qwen3Guard call for safety and injection together, fine tuning, and the Guardrails AI Hub validators.
