---
name: adopt-guardrails
description: Add AI guardrails and governance to a new or existing LLM project, aligned with Indian rules (DPDP, CERT-In, MeitY, RBI FREE-AI), using the open source adapters in Hari31416/guardrail-lab. Use this whenever the user wants to add PII masking, prompt injection checks, safety classifiers, output validation, tool or data access policy, audit logging, erasure, a risk register or compliance documents to a chatbot, RAG app or agent, or asks how to make an LLM app safe, governed or DPDP ready, even if they never say "guardrails". Also use it to review an existing project's guardrails for gaps.
---

# Adopt guardrails

This skill is a guide for putting guard layers and governance around an LLM project. It does not prescribe tools. It lists the realistic options for each layer, helps the user choose, and uses a tested reference build, `https://github.com/Hari31416/guardrail-lab`, as a worked example and a source of ready adapters. The user can take a tool from that repo, a different open source tool, a tool they already run, or code they write themselves. The contract for each layer is what must stay stable, and the tool behind it is theirs to pick. It is not a framework and nothing here installs by itself.

Reference build, pinned: commit `55db6bd` on `main`. Fetch with `git clone https://github.com/Hari31416/guardrail-lab /tmp/guardrail-lab` and `git checkout 55db6bd`, or read single files from `https://raw.githubusercontent.com/Hari31416/guardrail-lab/55db6bd/<path>`. Paths in the references are relative to that repo. If the pinned commit no longer matches what the user has, use `main` and say so.

## Why this is mostly judgment, not copying

Calling Presidio or a classifier is easy. What goes wrong in practice is the glue: which text gets checked where, what happens when a guard crashes, whether a tool call can skip the policy. Policy rules, data classes, thresholds and what counts as personal data all depend on the business, so nobody can copy them. Spend your effort on steps 1 to 5 below. Step 6 is mechanical.

Offer options and let the user decide. Do not steer toward the reference build's choices because they are available. When the reference tried a tool, say what it measured. When it did not, say that too, and do not guess.

## Workflow

Work through these in order. Tell the user what you found and decided at the end of steps 1 and 2, and wait for corrections before writing code. A wrong assumption about what the project does is the most expensive mistake here.

### 1. Discover the host project

Read the code before asking questions. Read `references/discovery.md` for what to find. You need: the language and framework, every place a model is called, every place text is retrieved, every tool the model can call and what it can do, every store that holds personal data, who the users are, what sector, and whether real personal data will be used. Ask the user only what the code cannot tell you.

Write the findings to `GUARDRAILS-PLAN.md` in the host project: facts found, assumptions, and open questions. Keep it under one page.

### 2. Choose layers

Use this table to decide which layers the host needs. A layer you skip needs a one line reason in the plan.

| If the project has | Consider | Why |
| --- | --- | --- |
| Text from users or documents reaching a model | injection and safety checks at input and retrieval | Content can carry instructions |
| Personal data in prompts, documents, tool results or answers | PII layer with tokenise and mask | DPDP minimisation and security safeguards |
| Tools that read data, write, send or spend | policy layer, approval for irreversible tools | The model must not decide its own access |
| Model output shown to users or fed to other code | output validation | Leaked tool text, prompt leaks, asking for OTPs |
| Any of the above in production | audit trail with retention | CERT-In log retention, incident work |
| Personal data stored by the app | erasure workflow and its scan | DPDP erasure |
| User uploads | ingestion scan with quarantine | Poisoned documents |

Do not add a layer because the reference build has it. Every layer adds latency and false positives.

### 3. Present options and let the user choose

For each chosen layer, read `references/options.md` and show the user a short menu: what the layer must do, the realistic options including ones that are not in the reference repo, and what each costs in latency, memory, licence, language support, and whether text leaves the machine. Recommend one and say why, then let the user pick. They may prefer a tool they already use, a smaller or larger model, or no tool at all for a simple case.

Check that a tool is still maintained and its licence still fits before recommending it, since the option lists age. The earlier research is in `docs/tool-comparison.html` in the reference repo.

Whatever is chosen, keep the seam: a small interface per layer that returns one typed result, a registry or config key that selects the adapter, and a contract test. That is what makes a later swap a config change. Write `options.md`'s "Adding a tool" steps for any tool the reference does not have.

Then bring in code. If the user picks something the reference built, copy only those adapters, with their contract tests, from the repo. `references/worked-example.md` lists files, dependencies and traps. If they pick something else, write the adapter. For a non-Python host, build a sidecar, a small HTTP service around the chosen adapters. See `references/wiring.md`, section Sidecar.

Offer a profile choice such as fast, balanced and strict, mapped to the host's latency and cost limits, and measure it on the host's own text before settling.

### 4. Wire it in

A guard that nothing calls protects nothing. Read `references/wiring.md`. Add checks at the five boundaries: user input, retrieved chunks, tool arguments, tool results and the final answer. Route every tool call through the policy layer before it runs, and make a guard error count as a block. The role and purpose come from the session, never from model output.

After wiring, search the host for any path that reaches the model, a tool or the user without passing through the guard. List the ones you leave open in the plan.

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

Finish by telling the user what is covered, what is partial and why, and what the host team still has to decide. Do not describe the result as compliant. It is a set of controls with evidence, and the legal reading belongs to the user's counsel. Indian law section numbers and deadlines in `references/india.md` must be checked against official text before anyone relies on them.

## Rules that save time

- Keep real personal data out of anything sent to a remote service during setup and testing. Use synthetic data with valid checksums.
- Keep model calls small during tests. The guard eval runs on tens of examples, not thousands.
- Never put keys in the repo or in the plan file. Use the host's own secret handling and an `.env.example` with empty names.
- Follow the host project's conventions for language, formatting, tests and commits. The reference build's conventions are not required.
- If a layer's adapter needs a service the user has not set up, such as Ollama or OPA, say so and use the fake or local adapter meanwhile.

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
