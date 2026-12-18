# Options per layer

The reference build is one worked example, not a boundary. For every layer below, list the realistic options to the user, say what each costs, and let them choose. A tool outside the reference repo is as valid as one inside it. Any tool fits as long as an adapter wraps it behind the layer's contract: a small Protocol in `layers/<layer>/base.py` returning the typed `GuardResult` (`core/contracts.py`). That contract is the seam. To add a new tool, write one adapter file and run the layer's contract tests against it.

These lists are a snapshot and are incomplete. Newer or niche tools exist, so search for current options for the layer and the host's language before presenting the menu, and add what you find. When the user names a tool, treat it as a first class option: check its licence and maintenance, then compare it like the rest.

Tool status changes quickly. Facts below were researched on 17 December 2026 and are in `docs/tool-comparison.html` in the reference repo. Before recommending a tool, check its licence, last release and whether it is archived. Archived or custom licensed tools are listed so nobody picks them by habit.

For each layer give: what it must do, the options, how to choose, and what the reference build learned if it tried one.

## Gateway

Must do: one door to the model with keys, budgets, rate limits and routing. Optional if the host already has one, or calls one model from one place.

| Option | Note |
| --- | --- |
| LiteLLM proxy | MIT core. Widest provider list. Enterprise folder is commercial. Tried in the reference |
| Bifrost | Apache-2.0, Go. Audit logs and PII redaction are paid. Tried in the reference |
| Portkey gateway | MIT. Slower maintenance, some features hosted only |
| Envoy AI Gateway, Kong AI Gateway | Apache-2.0. Need Kubernetes or a Kong deployment |
| The provider's own limits or a thin wrapper in the app | Fine for one model and one caller |

Choose by: how many models and callers, whether per role budgets are needed, existing infrastructure. None of the free tiers includes audit logs, so audit lives in the application.

## Guardrail framework

Must do: run checks before and after the model. Many hosts need none of these, since the layers below can be called directly.

| Option | Note |
| --- | --- |
| Guardrails AI | Apache-2.0. Output validators and structured output. Hub validators need a token. Sends telemetry by default, switch it off. Tried |
| NeMo Guardrails | Apache-2.0. Input, output, dialog and tool rails in Colang. Heavy for one output rail. Tried |
| Plain code or a small LLM judge with a policy prompt | Same result as NeMo's self check for output policy, with fewer dependencies |
| LLM Guard | Archived July 2026. Do not start new work on it |
| LlamaFirewall, Invariant Guardrails | Smaller communities. Check health before use |

Choose by: whether the host needs dialog control (NeMo), only output checks (Guardrails AI or plain code), or fewer dependencies (plain code).

## Safety and injection classifiers

Must do: score text as safe or unsafe, or as injected. These are probabilistic, so measure them on the host's own text.

| Option | Licence | Note |
| --- | --- | --- |
| Qwen3Guard-Gen 0.6B, 4B, 8B | Apache-2.0 | Safety, 9 categories, prompt and response. 0.6B flags benign Hindi often. 4B better and slower. Needs a raw prompt through Ollama. Tried 0.6B and 4B |
| ProtectAI deberta v3 injection v2 | Apache-2.0 | Fast CPU injection detector. English trained, flagged most benign Hindi. Tried |
| Granite Guardian | Apache-2.0 | Harm, jailbreak, groundedness, function call risk. 8B. English only per IBM. Not tried |
| Prompt Guard 2 (86M, 22M) | Llama licence, not OSI | Only injection model with a stated Hindi evaluation. Good as a labelled baseline. Not tried |
| Llama Guard 4 | Llama licence, not OSI | 12B, GPU. Hindi recall 43 percent per Meta. Not tried |
| An LLM as judge | depends on the model | Highest quality in the reference, and the slowest, costliest and not local. Tried |
| Hosted moderation APIs | not open source | Data leaves the machine. Check residency |

Choose by: languages, latency budget, memory, licence rules, whether the text may leave the machine. Run two on 20 to 50 labelled host examples before deciding. The reference's numbers are in `docs/results.md`, for orientation only.

## PII detection and masking

Must do: find personal data and replace it, in input, retrieved text, tool results and output.

| Option | Note |
| --- | --- |
| Presidio | MIT. Backbone with custom recognizers. Default registry fires US and UK recognizers on Indian numbers, so restrict it. Aadhaar has a checksum recognizer, UPI, IFSC and mobile need custom ones. Tried |
| GLiNER PII models | Apache-2.0 for the common ones. Generic labels, so Aadhaar or PAN need custom labels. Slower on Hindi. Tried |
| AI4Bharat IndicNER | MIT, gated on Hugging Face. Names, places and organisations in 11 Indian languages. Not a PII typer. Tried |
| spaCy plus your own regex | MIT. You write every pattern and checksum |
| scrubadub | UK and US only |
| Cloud DLP services | not open source. Data leaves the machine |

Choose by: whether names matter (needs an NER pass), Indian languages needed, identifiers in the data. Add checksums wherever a format has one, and require context words for bare patterns like a 10 character PAN to cut false positives.

## Tool policy and authorisation

Must do: decide which role may call which tool on which data for which purpose, outside the model, with reason codes.

| Option | Note |
| --- | --- |
| OPA with Rego | Apache-2.0. Best testing (`opa test`). Sidecar. Steeper start. Tried |
| Casbin | Apache-2.0. In process, low curve. No reasons built in. Tried |
| Cerbos | Apache-2.0. YAML policies. Some features paid |
| Cedar | Apache-2.0. Readable permit and forbid. Python binding unconfirmed |
| OpenFGA | Apache-2.0. Relationship based, a separate service |
| Plain code with a table and tests | Perfectly fine for a few tools |
| Oso library | Archived |

Choose by: how many tools and roles, whether a sidecar is acceptable, whether relationships (this user and this record) matter. See `policy.md` for the design that works with any of them.

## Audit and observability

Must do: a record of each decision that survives incidents and supports erasure.

| Option | Note |
| --- | --- |
| A table you control (Postgres, SQLite, files) | The system of record. Holds hashes and codes. Tried |
| OpenTelemetry GenAI attribute names | A naming standard. Use it for any exporter |
| Langfuse | MIT core. Self hosting is heavy (Postgres, ClickHouse, Redis, S3). Server side masking, retention and audit logs are enterprise. Cloud tiers: check region. Tried the cloud |
| OpenLLMetry, OpenLIT, Opik | Apache-2.0 alternatives. Check what self hosting needs |
| Arize Phoenix | Elastic licence, not OSI |
| Helicone | Maintenance mode |

Choose by: where logs must live, retention, who reads them. Keep the compliance trail in your own database even when a tracing tool is used.

## Red team and evaluation

Must do: attack the assistant, measure the guards, and keep results.

| Option | Note |
| --- | --- |
| A hand written attack set with a scorer | Domain specific and cheap. The reference one is `evals/attacks/baseline.yaml` and `redteam/run_baseline.py`. Tried |
| promptfoo | MIT. Regression suites in CI, HTTP provider. Tried a small suite |
| garak | Apache-2.0. 190 plus probes against an endpoint. Costs many model calls. Not tried |
| DeepEval, Ragas, Giskard, PyRIT, Inspect AI | Check fit: RAG quality, custom multi turn attacks or custom evals |

No tool attacks in Hindi out of the box. Write Hindi, Hinglish and transliterated cases for the host's domain. Pin a local or small judge model. Defaults often call OpenAI.

## Ingestion scan

Must do: check uploaded or crawled text before it is searchable.

Options: score each chunk with any detector from the injection list, quarantine failures, record the detector id, and skip the retrieval check only for a matching id. The reference is `target/ingest.py`. A different design, such as a human review queue for all uploads or a trusted source allowlist, may fit a host better.

## If the host already has controls

Keep what works. Wrap an existing moderation call as an adapter if you want it measured and swappable, and do not remove a control without saying so.

## Adding a tool that the reference does not have

1. Read the layer's `base.py` Protocol and an existing adapter of that layer.
2. Write the adapter, returning `GuardResult`, failing closed on oversized input and on errors.
3. Register it in `layers/__init__.py` lazily, so its dependencies load only when used.
4. Add it to the layer's contract test list.
5. Score it on the host's labelled examples next to one other option.
