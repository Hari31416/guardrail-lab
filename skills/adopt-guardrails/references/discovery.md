# Discovery

Read the host code first. These are the facts the rest of the work depends on, and how to find each one.

| Fact | How to find it | Why it matters |
| --- | --- | --- |
| Language and framework | Manifest files, entry points | Python hosts take the modules directly. Others need a sidecar |
| Every model call | Search for SDK imports and base URLs: openai, anthropic, litellm, langchain, httpx calls to /chat/completions | Each is a place where input and output checks belong |
| Where the model call goes | Base URL and provider | A remote model means data leaves the machine. Note the region |
| Retrieval | Vector stores, search calls, file readers, web fetches | Retrieved text is untrusted input. Note whether users can upload documents |
| Tools the model can call | Tool or function definitions, agent configs, MCP servers | List what each can read, write, send or spend. Irreversible tools need approval |
| Data stores | Database models, migrations, object storage, caches, chat history tables, log sinks | These are the erasure targets and the policy data classes |
| Personal data | Column names and example payloads. Look for names, phone, email, Aadhaar, PAN, account numbers, addresses | Decides the PII layer and the data catalog |
| Users and roles | Auth code, middleware, session objects | Policy needs a trusted role and purpose. Note if none exists |
| Languages of users | Prompts, UI strings, sample data | Detectors are weaker in Hindi and Hinglish. Test them on the host's languages |
| Sector | Ask if unclear | Banking adds RBI FREE-AI, health and others add their own rules |
| Existing controls | Search for moderation calls, redaction, allowlists, rate limits, audit tables | Keep them. Do not duplicate or remove without saying so |
| Real or synthetic data | Ask | Real data changes residency, consent and breach duties from advice into requirements |

## Questions to ask only if the code does not answer them

1. Will real personal data ever enter the system, or only synthetic data?
2. Is a self-hosted model available, or does everything go to a remote API?
3. Who must approve irreversible actions, and how is that person identified?
4. How long must logs be kept, and where may they be stored?
5. Which Indian languages must work?

## Output

`GUARDRAILS-PLAN.md` in the host root, with sections: what the system does, model calls, retrieval, tools, data stores, users and roles, existing controls, assumptions, open questions, and later the layers chosen with a one line reason each.
