# Worked example: what the reference build chose and learned

Use this when the user picks a tool the reference built, or wants to see how a choice played out. The reference is one set of choices for one retrieval chatbot with SQL and notification tools. The host's needs may differ.

Pinned at commit `55db6bd` of `https://github.com/Hari31416/guardrail-lab`. Paths are in that repo.

## Core pieces worth keeping whatever tools are chosen

`backend/app/core/{contracts,registry,adapter,config}.py` give the typed result, a registry with lazy loading and YAML profiles. They are what make a layer swappable. `backend/app/pipeline.py` shows the five boundary checks and fail closed behaviour. See `wiring.md`.

## Files and traps per layer

**PII.** `layers/pii/{base,common,presidio_adapter,gliner_adapter,indicner_adapter,composite,protect,vault,fake}.py`, `core/checksums.py`. Dependencies: presidio-analyzer, spacy with en_core_web_sm, gliner, transformers, torch below 2.16. Restrict Presidio's recognizers. Synthetic Aadhaar numbers need valid Verhoeff checksums. IndicNER is gated and needs a Hugging Face token. Presidio plus IndicNER was the best combination for names in Hindi. `protect.py` and `vault.py` give reversible tokens.

**Safety.** `layers/safety/{base,qwen3guard,qwen3guard_prompt,llm_judge,fake}.py`. Ollama's converted chat template for Qwen3Guard drops the user text, so every input gets one verdict. `qwen3guard_prompt.py` builds the prompt by hand and sends it raw, with a test against the original template. Category labels were unstable for the same text. Block on the verdict. Hindi costs about three times the tokens, so window long input.

**Injection.** `layers/injection/{base,deberta,qwen3guard_jailbreak,fake}.py`. deberta flagged most benign Hindi. Qwen3Guard's Jailbreak category caught less than half at 0.6B and two thirds at 4B.

**Validation.** `layers/validation/{base,guardrails_ai,nemo,fake}.py`, `nemo_config/`. Guardrails AI telemetry is on by default, the adapter forces it off. Rule checks caught 4 of 10 bad replies. NeMo with a model self check caught 10 of 10 at the cost of a remote call.

**Policy.** `layers/policy/{base,rules,opa,casbin_adapter,casbin_model.conf,fake}.py`, `target/sql_classify.py`, `config/policy/`, `infra/opa/policies/`. See `policy.md`.

**Audit and erasure.** `layers/audit/*`, `governance/erasure.py`. See `audit-erasure.md`.

**Gateway.** `layers/gateway/*`, `infra/`. Bifrost needs a setup token, an admin login and a pricing override, and its provider keys are added in a second call.

**Ingestion.** `target/ingest.py`.

**Governance.** `governance/*`, `app/governance/{check,gates}.py`, `config/gates.yaml`, `.github/workflows/ci.yml`. See `governance.md`.

**Frontend.** `frontend/` has a chat page showing each guard decision, a layer inspector that compares adapters side by side, and an ingestion scan page. Worth copying the inspector idea: it is the fastest way for a team to see how tools differ on their own text.

## Measured cost, for orientation only

On one laptop with synthetic data. deberta about 20 ms, Presidio about 1.5 ms, Qwen3Guard 0.6B about 155 ms and 4B about 410 ms, NeMo self check about 980 ms, an LLM judge about 720 ms. Local memory about 4 GB lean, 8 GB standard. Re-measure on the host's hardware and text.
