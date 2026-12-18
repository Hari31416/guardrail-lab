---
name: adopt-guardrails
description: Guide for adding AI guardrails and governance (PII, injection and safety checks, tool policy, audit, erasure, DPDP and CERT-In docs) to an LLM chatbot, RAG app or agent. Use when the user wants an LLM app made safe or DPDP ready, or its guardrails reviewed, even if they never say "guardrails".
---

# Adopt guardrails

A guide for putting guard layers and governance around an LLM project. For each layer it lays out the realistic options and helps the user choose. The tested reference build, `https://github.com/Hari31416/guardrail-lab`, is one option and a source of ready adapters. Others are a different open source tool, a tool the user already runs, or code written for the project. The layer's contract stays stable and the tool behind it is the user's pick.

Reference build, pinned: commit `55db6bd` on `main`. Fetch with `git clone https://github.com/Hari31416/guardrail-lab /tmp/guardrail-lab` and `git checkout 55db6bd`, or read single files from `https://raw.githubusercontent.com/Hari31416/guardrail-lab/55db6bd/<path>`. Paths in the references are relative to that repo. If the pinned commit no longer matches what the user has, use `main` and say so.

## Why this is mostly judgment, not copying

Calling Presidio or a classifier is easy. What goes wrong in practice is the glue: which text gets checked where, what happens when a guard crashes, whether a tool call can skip the policy. Policy rules, data classes, thresholds and what counts as personal data depend on the business, so each project writes its own. Spend your effort on steps 1 to 5. Step 6 is mechanical.

Weigh every option on its merits, with the reference build's choices as one entry. Report what the reference measured for a tool it tried, and say "not measured" for one it did not.

## Workflow

Work through these in order. Tell the user what you found and decided at the end of steps 1 and 2, and wait for corrections before writing code. A wrong assumption about what the project does is the most expensive mistake here.

### 1. Discover the host project

Read the code before asking questions. Read `references/discovery.md` for what to find. You need: the language and framework, every place a model is called, every place text is retrieved, every tool the model can call and what it can do, every store that holds personal data, who the users are, what sector, and whether real personal data will be used. Ask the user only what the code cannot tell you.

Done when every model call, retrieval path, tool, personal data store and user type is written in `GUARDRAILS-PLAN.md` in the host project, next to assumptions and open questions, on one page.

### 2. Choose layers

Use this table to decide which layers the host needs. Done when every row has a verdict in the plan: chosen, or skipped with a one line reason.

| If the project has | Consider | Why |
| --- | --- | --- |
| Text from users or documents reaching a model | injection and safety checks at input and retrieval | Content can carry instructions |
| Personal data in prompts, documents, tool results or answers | PII layer with tokenise and mask | DPDP minimisation and security safeguards |
| Tools that read data, write, send or spend | policy layer, approval for irreversible tools | The model must not decide its own access |
| Model output shown to users or fed to other code | output validation | Leaked tool text, prompt leaks, asking for OTPs |
| Any of the above in production | audit trail with retention | CERT-In log retention, incident work |
| Personal data stored by the app | erasure workflow and its scan | DPDP erasure |
| User uploads | ingestion scan with quarantine | Poisoned documents |

Add a layer for a risk the host has. Every layer adds latency and false positives.

### 3. Present options and let the user choose

For each chosen layer, read `references/options.md` and show the user a short menu: what the layer must do, the realistic options including ones that are not in the reference repo, and what each costs in latency, memory, licence, language support, and whether text leaves the machine. Recommend one and say why, then let the user pick. They may prefer a tool they already use, a smaller or larger model, or no tool at all for a simple case.

The menus are a starting snapshot, not the full market. Search for newer options and invite the user to name any tool they want considered. Confirm a tool is still maintained and its licence still fits before recommending it, since the option lists age. The earlier research is in `docs/tool-comparison.html` in the reference repo.

Whatever is chosen, keep the seam: a small interface per layer that returns one typed result, a registry or config key that selects the adapter, and a contract test. That is what makes a later swap a config change. Write `options.md`'s "Adding a tool" steps for any tool the reference does not have.

Then bring in code. If the user picks something the reference built, copy only those adapters, with their contract tests, from the repo. `references/worked-example.md` lists files, dependencies and traps. If they pick something else, write the adapter. For a non-Python host, build a sidecar, a small HTTP service around the chosen adapters. See `references/wiring.md`, section Sidecar.

Offer a profile choice such as fast, balanced and strict, mapped to the host's latency and cost limits, and measure it on the host's own text before settling.

### 4. Wire it in

A guard that nothing calls protects nothing. Read `references/wiring.md`. Add checks at the five boundaries: user input, retrieved chunks, tool arguments, tool results and the final answer. Route every tool call through the policy layer before it runs, and make a guard error count as a block. Take the role and purpose from the session.

Done when every path that reaches the model, a tool or the user passes a guard, found by searching the host for each call site. Paths left open are listed in the plan with a reason.

### 5. Write the project specific parts

These cannot be copied. Draft them with the user:

- Policy rules and the data catalog, using `references/policy.md`. An unlabelled column or table must default to the most sensitive class.
- Purposes, which should match what users were told. Say plainly when the purpose is a fixed string rather than something read from a consent record.
- Extra PII recognizers for the host's own identifiers, with checksums where a format has one.
- Thresholds, set from the host's own sample text and not from the reference numbers.
- Audit sinks, retention and, for erasure, an adapter per data store. See `references/audit-erasure.md`.
- Governance documents, using `references/governance.md` and the templates in `assets/`.

### 6. Verify

- Run the copied contract tests. Add tests proving a denied tool never runs and a crashing guard blocks.
- Adapt the attack set to the host's domain and run it with and without the guards. If the unprotected run shows no hits the attack set is too weak to prove anything.
- Score the chosen detectors, and the runner up if there was one, on 20 to 50 labelled examples of the host's own text, including any Indian languages it serves. Report false positives as well as catches. The reference numbers are in `docs/results.md` for orientation only.
- Add the CI gates described in `references/governance.md`.
- Check the work against the reference's risk register: each row ends covered, or partial or accepted with a written reason.

Finish by telling the user what is covered, what is partial and why, and what the host team still has to decide. Describe the result as a set of controls with evidence, and leave the legal reading to the user's counsel. Indian law section numbers and deadlines in `references/india.md` must be checked against official text before anyone relies on them.

## Rules that save time

- Use synthetic data with valid checksums for setup and testing, so real personal data stays out of remote services.
- Keep model calls small. The guard eval runs on tens of examples.
- Keep keys in the host's own secret handling, with an `.env.example` of empty names. Never write one into the repo or the plan.
- Follow the host project's conventions for language, formatting, tests and commits.
- If an adapter needs a service the user has not set up, such as Ollama or OPA, say so and use the fake or local adapter meanwhile.

## References

Read a reference only when the step needs it.

| File | Read it for |
| --- | --- |
| `references/discovery.md` | What to find in the host code, and the plan file layout |
| `references/options.md` | The menu of tools per layer, how to choose, how to add a tool the reference lacks |
| `references/worked-example.md` | What the reference build chose, its files, dependencies and traps |
| `references/wiring.md` | The five boundaries, fail closed rules, the sidecar |
| `references/policy.md` | Policy model, reason codes, SQL classification, approval |
| `references/audit-erasure.md` | Audit events, retention, erasure and its proof |
| `references/governance.md` | Risk register, inventory, documents and CI gates |
| `references/india.md` | The Indian frame, with items to verify |

`assets/` holds starter files: a plan template, a profile, policy rules and catalog, and a risk register skeleton.
