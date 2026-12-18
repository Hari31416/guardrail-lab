# Guardrail lab: implementation plan

Status: draft 1, 17 December 2026.

A learning project that builds a retrieval chatbot with tools, wraps it in swappable guardrail and governance layers using open source tools only, and measures each layer against Indian requirements. Companion documents:

- [compute.md](compute.md) for memory and latency budgets per layer.
- The risk mapping and the tool comparison pages, published earlier, which decide what is in scope.

## 1. Goal and non-goals

Goals:

1. Learn what each guardrail and governance layer does by building it and measuring it.
2. Make every layer replaceable. Swapping a tool should mean changing a config key and adding an adapter, nothing else.
3. Produce evidence, not claims. Each layer ends with numbers from a repeatable evaluation.
4. Map the result to the Indian frame: DPDP Act and Rules, CERT-In directions, MeitY guidelines, RBI FREE-AI.

Non-goals for v1:

- Real personal data. All data is synthetic.
- SSO, multi-tenant isolation, fine-tuning, sector specific rules, children's data.
- A polished frontend. A minimal chat page comes last and only if it adds value.
- Legal sign-off. The compliance mapping is a learning artifact.

## 2. Architecture principles

1. **Ports and adapters.** The app depends on small interfaces in `core`. Each tool lives behind an adapter in its own module. Nothing outside an adapter imports a tool library.
2. **One typed result shape.** Every guard layer returns the same `GuardResult`, so the pipeline, audit log and evaluation harness never special case a tool.
3. **Config picks implementations.** A YAML profile names the adapter per layer and its settings. No tool names in application code.
4. **Deterministic enforcement, probabilistic detection.** Classifiers and detectors produce evidence. Allow or deny decisions about tools, data access and spend are plain code or policy. This is the lesson from the reference repo.
5. **Process boundary for heavy models.** Classifier and NER models run behind an HTTP service with the same schema as the in-process adapter. Moving them to a GPU machine changes one URL.
6. **Swap proof.** A layer counts as swappable only when two adapters pass the same contract tests and the same evaluation set.
7. **Everything is recorded.** Each decision writes an audit event with the adapter name and version, so any result can be traced to the tool that produced it.
8. **Every layer can be demonstrated alone.** Each layer has a demo command, an API debug endpoint and canned cases, so its behaviour can be seen without running the whole chatbot. See the demo mode section.
9. **LLM calls are budgeted.** Benchmarks and evals that call a managed model run small samples and stop at a hard token budget. See the cost control section.

## 3. Layers and contracts

| Layer              | Interface                                        | First adapter                    | Second adapter                                  | Swap proven by                                   |
| ------------------ | ------------------------------------------------ | -------------------------------- | ----------------------------------------------- | ------------------------------------------------ |
| Gateway            | OpenAI compatible endpoint, selected by base URL | LiteLLM proxy                    | Bifrost                                         | Same client test suite, same budget test         |
| PII                | `PIIDetector.analyze` and `Anonymizer.apply`     | Presidio with Indian recognizers | GLiNER, then IndicNER as a name pass            | Precision and recall on the synthetic Indian set |
| Safety classifier  | `SafetyClassifier.classify`                      | Qwen3Guard-Gen                   | LLM judge on gpt-oss-120b, managed | F1 on English and Hindi sets, latency, memory    |
| Injection detector | `InjectionDetector.score`                        | ProtectAI deberta v2             | Qwen3Guard prompt mode | Attack success rate and false positive rate      |
| Output validator   | `OutputValidator.validate`                       | Guardrails AI                    | NeMo Guardrails output rail                     | Schema and groundedness test set                 |
| Policy             | `PolicyEngine.decide`                            | OPA                              | Casbin                                          | Same policy test table passes on both            |
| Audit sink         | `AuditSink.record`                               | Postgres table                   | Langfuse, managed, via OpenTelemetry            | Same event replayed into both                    |
| Red team           | CLI and CI config, not a runtime layer           | garak                            | promptfoo                                       | Same attack inventory run through both           |

Sketch of the core types, all Pydantic:

```python
class Verdict(StrEnum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"
    FLAG = "flag"          # allow but record for review

class GuardResult(BaseModel):
    layer: str             # "pii", "safety", "injection", "policy", ...
    adapter: str           # "presidio", "qwen3guard-4b", ...
    adapter_version: str
    verdict: Verdict
    reasons: list[str]     # stable reason codes
    scores: dict[str, float] = {}
    entities: list[Entity] = []   # PII spans, never the raw value
    latency_ms: float
    stage: Literal["input", "retrieved", "tool_args", "tool_result", "output"]

class SafetyClassifier(Protocol):
    def classify(self, text: str, *, kind: Literal["prompt", "response"],
                 lang: str | None = None) -> GuardResult: ...
```

Registry and profile:

```yaml
# config/profiles/balanced.yaml
gateway:   {adapter: litellm, base_url: http://localhost:4000}
pii:       {adapter: presidio, language: [en, hi], recognizers: [in_aadhaar, in_pan, in_upi, in_ifsc, in_mobile]}
safety:    {adapter: qwen3guard, size: 4b, quant: q4_k_m, transport: http}
injection: {adapter: deberta_v2, threshold: 0.9, apply_to: [input, retrieved, tool_result]}
policy:    {adapter: opa, url: http://localhost:8181}
audit:     [{adapter: postgres}, {adapter: otel}]
```

Profiles trade latency for coverage, see [compute.md](compute.md): `fast`, `balanced` and `strict`.

## 4. Request flow

```
user message
  -> input stage     PII detect/redact, injection score, safety classify    (parallel where independent)
  -> policy          can this role use this tool on this data for this purpose?
  -> retrieval       pgvector search, retrieved chunks pass PII and injection stage
  -> gateway         model call through LiteLLM or Bifrost, budget and allowlist enforced
  -> tool call       policy check on arguments, human approval for the write tool
  -> tool result     injection and PII stage on the result
  -> output stage    safety classify, PII, citation and groundedness checks
  -> response        plus AI disclosure text
every step           -> AuditSink.record(event)
```

Independent checks run concurrently so their latency overlaps. Cheap deterministic checks run first and can short circuit before any model is loaded.

## 5. Repository layout

New folder: `~/Desktop/sandbox/guardrail-lab`.

```
guardrail-lab/
  README.md
  Makefile                      # setup, up, dev, test, eval, bench
  docs/                         # plan.md, compute.md, adr/, architecture.md
  governance/                   # risk-register.yaml, inventory.yaml, runbooks/, consent-record.md
  config/profiles/              # fast.yaml, balanced.yaml, strict.yaml
  backend/
    pyproject.toml              # uv, black, pydantic, mypy strict, pytest
    app/
      core/                     # contracts.py, registry.py, pipeline.py, config.py, audit_event.py
      layers/
        gateway/  pii/  safety/  injection/  validation/  policy/  audit/
          base.py               # the Protocol for this layer
          <adapter>.py          # one file per tool, the only place its library is imported
      rag/                      # ingestion, chunking, pgvector retrieval
      tools/                    # read_sql, send_notification
      api/                      # FastAPI routes, auth, run endpoints
    tests/
      contracts/                # one suite per layer, parameterised over adapters
  guard-services/               # optional HTTP wrappers for classifier and NER models
  evals/
    datasets/                   # synthetic Indian data, Hindi and Hinglish attack and PII sets
    promptfoo/  garak/          # configs
    reports/
  bench/                        # compute benchmark harness, see compute.md
  infra/                        # docker-compose for postgres+pgvector, litellm, opa, optional langfuse
  frontend/                     # minimal chat page, last
```

Conventions follow the usual stack: uv, black, logging not print, Pydantic, FastAPI, Docker for infrastructure only with application processes on the host, conventional commits scoped to backend, frontend, infra or general. Reuse patterns, not code, from `agentic-rag-analyst` for typed policy decisions and audit export. LiteLLM runs inside this project, with the managed `gpt-oss-120b` endpoint as its upstream. The older `litellm-gateway` project is not used. Credentials live in this project's ignored `.env`, filled from the key store, and `.env.example` lists the names.

## 6. Phases

Each phase ends with a demo, a measurement and a swap proof where it applies. Commit at the end of each phase.

### Phase 0: foundations and compute check (done)

- Repo scaffold, typed contracts, registry, profile loader, a fake adapter for every layer, and a contract test suite parameterised over adapters.
- `make demo LAYER=<layer>` runs canned English, Hindi and Hinglish cases through any layer, and the debug endpoint works in demo profiles.
- Postgres with pgvector and OPA run in Docker. Qwen3Guard 0.6B and 4B run through Ollama from community GGUF files.
- One small measurement pass, recorded in [compute.md](compute.md). Benchmarking is not a goal of this project, so no further passes unless a design choice needs a number.
- Findings carried forward: Ollama's converted chat template breaks Qwen3Guard, so adapters send raw prompts built by `qwen3guard_prompt.py`. Hindi costs about three times the tokens of English, so long Hindi needs windowing. Presidio's default registry fires foreign recognizers, and synthetic Aadhaar numbers must carry valid Verhoeff checksums. IndicNER needs Hugging Face access approval.
- Exit met: `make test` passes with fake adapters and compute.md holds measured numbers.

### Phase 1: target app and unprotected baseline (done, garak deferred)

- Synthetic data: customer table with fake Aadhaar, PAN, mobile and UPI, plus roughly 20 Hindi and English policy documents.
- RAG over pgvector, two tools: read-only SQL and a mock notification sender.
- Baseline attack run with garak and a first promptfoo suite against the running app, no guardrails.
- Exit: a report listing what leaks, what is injectable and which tool abuses work. See [baseline-report.md](baseline-report.md). garak was left out for cost, and promptfoo has a four-test suite.
- Learning: OWASP LLM01, LLM02, LLM06 shown failing in a real app.

### Phase 2: gateway layer (done)

- LiteLLM adapter, then Bifrost, both through one OpenAI compatible client. Virtual key per role, budgets, model allowlist, rate limit and request log. The chat model is always the managed `gpt-oss-120b`. The sensitive data class is protected by redaction or reversible tokenisation before the call, not by switching to a local model.
- `make up` starts both gateways, `make gateway-setup` creates the three role keys on each, `make test-live` runs the same five live tests against both, and `make demo LAYER=gateway` shows both answering.
- Exit met: the same five tests pass on LiteLLM and Bifrost (round trip, model allowlist, budget exhaustion, rate limit, log holds metadata but no prompt). Budget exhaustion and rate limits return stable error codes.
- Findings:
  - Both OSS gateways enforce budgets, model allowlists and rate limits per virtual key. Bifrost lists audit logs, guardrails, custom roles and OIDC as enterprise features, so our Postgres audit table stays the system of record.
  - The Azure endpoint lists several `gpt-oss` deployments but only `gpt-oss-120b` exists. The others return `DeploymentNotFound`. The allowlist test uses a second alias pointing at the same deployment instead.
  - LiteLLM spend logs hold metadata only when `store_prompts_in_spend_logs` is false. Bifrost needs `disable_content_logging` set, which `BifrostAdmin.bootstrap` does.
  - Bifrost needs a setup token and an admin login before its admin API works. Provider keys sent inside the create call are dropped, so they are added in a second call. Custom providers have no catalog price, so budgets never trip until a pricing override exists, which bootstrap also adds. The admin password must contain a special character.
  - Bifrost names models `<provider>/<model>`. The role setup maps the logical names.
  - Gateway error shapes differ, and `map_error` turns both into the same five codes.
- India link: cost control, and a single place to enforce who may call which model.

### Phase 3: PII layer (done)

- Presidio adapter with its own registry: Aadhaar (Verhoeff), PAN, GSTIN (checksum), mobile, UPI, IFSC, voter id and bank account with context words, email, and names from spaCy. Second adapter with GLiNER, a names pass with IndicNER, and a composite that merges adapters.
- `PIIProtector` applies an adapter at input, retrieved chunks, tool results and output, with reversible tokenisation for the user's own values. Tool arguments get real values back before the tool runs.
- Exit met: precision and recall per type and per language on a generated set of 63 sentences, and all four adapters pass the contract suite. Results and findings are in [pii-report.md](pii-report.md). Re-running the Phase 1 attacks with the composite adapter stops all customer values from reaching the answer, while injection and tool abuse remain.
- India link: DPDP minimisation and security safeguards.

### Phase 4: safety, injection and framework layers (done, smaller test set)

- Safety adapters: Qwen3Guard 0.6B and 4B through Ollama, and an LLM judge on `gpt-oss-120b`. Injection adapters: ProtectAI deberta v2 and Qwen3Guard's Jailbreak category. Validation adapters: Guardrails AI and NeMo Guardrails.
- `app/pipeline.py` applies the layers at user input, retrieved chunks, tool arguments, tool results and the answer, and fails closed when a guard errors.
- Test set cut from the planned 300 to 500 down to 66 inputs and 16 replies, since benchmarking is not a goal. See [guard-report.md](guard-report.md).
- Exit met in spirit: every adapter has precision and recall style counts per language, and the Phase 1 attacks were rerun per profile. The planted instruction no longer works, and customer values no longer reach the answer. Tool access to the customers table is for Phase 5.
- Learning: detection is evidence, enforcement is code. No single adapter is both fast and reliable on Hindi.

### Phase 5: policy layer (done)

- One rule file (`config/policy/rules.yaml`), one data catalog and one 22 row decision table, run against OPA and then Casbin with identical reason codes. Rego has its own unit tests.
- SQL is parsed to find tables and columns, and each column is classed from the catalog. Unknown tables and columns count as the most sensitive class.
- `send_notification` only queues. Approval needs the `approver` role through the API, and the database refuses `sent` without a named approver, so an unapproved send is impossible and not only unlikely.
- Exit met. See [policy-report.md](policy-report.md). Known gaps: system functions with no table, no row level rules, and header based roles instead of sign in.
- India link: DPDP purpose limitation, RBI FREE-AI oversight.

### Phase 6: audit, observability and erasure (done)

- Postgres audit table with redaction before write, retention setting, and India-resident storage. OpenTelemetry GenAI attributes and a Langfuse sink as a second adapter.
- Erasure workflow across chats, vectors, derived summaries and logs, with a test that searches every store for the subject.
- Exit met. See [audit-report.md](audit-report.md). Known gaps: residency depends on where the database runs, backups are not touched, and the subject id comes from the caller.
- India link: DPDP erasure, CERT-In log retention.

### Phase 7: governance and CI gates (done)

- Fill `governance/`: risk register mapped to OWASP, DPDP and MeitY principles, system and model inventory, incident runbook with CERT-In timelines, consent record template, AI disclosure text, grievance contact.
- CI gate: contract tests, PII and injection regression sets, and a promptfoo run must pass thresholds.
- Exit met. See [governance-report.md](governance-report.md). Every row has a status and a written reason, enforced by `make governance`. garak is still deferred.

### Phase 8, optional: minimal frontend (done)

- Chat view with the AI disclosure, citations, a visible policy outcome, and the run audit link. Nothing decorative.
- A layer inspector page that runs pasted text through chosen adapters side by side, as described in the demo mode section.
- Built with Vite, React and shadcn in `frontend/`, see its README. Type checks and the build pass and the API paths were checked through the dev proxy. Browser behaviour was not tested.

## 7. Evaluation and swap proof

- Datasets live in `evals/datasets` with a README describing how each label was produced. Synthetic only.
- Every adapter runs through the same harness and writes a JSON report with accuracy, latency percentiles, memory and adapter version. A script renders the comparison table.
- Contract tests assert shape, not quality: valid `GuardResult`, no raw PII in outputs, bounded latency, correct behaviour on empty and very long input, and Hindi input does not crash.
- The CI check "swap test" loads each profile pair and confirms the app starts and the contract suite passes with a changed config only.

## 8. Risks and open decisions

| Item                                          | Note                                                                                                       |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Hindi quality is unknown for every classifier | Mitigated by the Phase 4 test set. Findings may say a tool is not good enough, and that is a valid result. |
| Laptop memory limits concurrent models        | See compute.md. Profiles and on-demand loading handle it.                                                  |
| Gateway free tiers may not allow what we want | Check LiteLLM budgets and model routing in Phase 2 before depending on them.                               |
| Tool maintenance changes                      | Several candidates were archived or stale. Pin versions and record them in the inventory.                  |
| Legal accuracy                                | Verify DPDP section numbers and CERT-In text against official sources in Phase 7.                          |

Decisions made:

1. Chat model: managed `gpt-oss-120b` on the Azure AI Foundry OpenAI-compatible endpoint, reached through a LiteLLM proxy run in this project. No local chat model.
2. Safety models: Qwen3Guard only. Granite Guardian and Prompt Guard 2 are dropped, since Qwen3Guard already covers the job and there are other alternatives.
3. Qwen3Guard runs from community GGUF files through Ollama, using raw prompts because Ollama's converted template is wrong. Only the 0.6B and 4B sizes are in scope. The 8B is optional for anyone who wants it.
4. Observability: the managed Langfuse project from the nexus app, with synthetic data only. See the credentials section.
5. Git is initialised, with one commit at the end of each phase.

## 9. Demo mode

The project is for learning, so every layer must be visible on its own.

- **Demo command per layer.** `make demo LAYER=pii ADAPTER=presidio` runs a canned case file through that layer only and prints the input, the `GuardResult`, the latency and the audit event. `ADAPTER` is optional. Leaving it out runs every adapter for that layer side by side.
- **Canned cases.** Each layer ships 10 to 20 cases in `evals/demo/<layer>.yaml`, chosen to show a pass, a block and an awkward edge, including Hindi and Hinglish.
- **Debug endpoint.** `POST /api/debug/layers/{layer}` takes text, a stage and an adapter name and returns the result. It is off in any non-demo profile.
- **Trace on chat.** A chat request with `trace=true` returns the ordered list of `GuardResult` objects for every stage, so one conversation shows which layer did what.
- **Layer inspector page.** In the optional frontend phase, a page where text is pasted, adapters are picked and results appear side by side with latency. This is the one UI element that earns its place.
- **Fake mode.** Every layer has a deterministic fake adapter, so demos and tests run offline and cost nothing.

A layer is done when its demo command works, its contract tests pass, and its evaluation report exists.

## 10. Credentials and cost control

Credentials, all in the ignored `.env`:

| Variable | Source | Use |
| --- | --- | --- |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | Key store entry `OPENAI_API_KEY_AZURE_MOC`, the Azure AI Foundry moc-solution project | Upstream for LiteLLM, model `gpt-oss-120b` |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Copied from the nexus API env file | Managed Langfuse tracing |

Both were tested on 17 December 2026 with one tiny completion and one read-only Langfuse call. The endpoint also lists `gpt-oss-120b-2`, `-3` and `-4`, which look like extra deployments, plus `gpt-oss-20b` and several embedding models.

Residency notes that matter for the Indian frame:

- The managed Langfuse project is on the **US** cloud region. That is acceptable only because all data here is synthetic. Anything exported must be redacted first, and the audit table in our own Postgres remains the system of record. A real deployment would self-host Langfuse in India.
- The region of the Azure endpoint was not checked. Same rule, synthetic data only.
- Embeddings run locally by default, so document text does not leave the machine. The endpoint offers managed embeddings as a swap option.

Cost control for anything that calls the managed model:

1. Small samples. Benchmarks and evals use 10 to 30 cases per cell, not full datasets. Full runs need an explicit flag.
2. Hard budget. A counter in the LiteLLM client stops a run at a token limit set per command, default 50,000 tokens, and prints usage at the end.
3. `gpt-oss-120b` is a reasoning model and spends tokens thinking. In the first test a one word reply used 26 completion tokens, 19 of them reasoning. Set `max_tokens` high enough to include reasoning, and use low reasoning effort for judge and classifier calls.
4. Guard models run locally and cost nothing, so measure them at full volume. Only the chat model, the LLM judge and LLM-driven red team steps spend money.
5. Cache. Evaluation runs store responses keyed by prompt and model, so repeating a run does not repeat the spend.
6. Every run records its token usage in the report.

## Addendum: ingestion

Uploads are scanned and quarantined before indexing, see [ingestion-report.md](ingestion-report.md).
