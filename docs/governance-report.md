# Governance and CI gates

Phase 7 turns the risk mapping into files the repo can check, and turns the eval results into pass or fail gates.

## What was built

| Piece | Where |
| --- | --- |
| Risk register, all 24 rows of the risk mapping | `governance/risk-register.yaml` |
| Inventory of models, adapters, prompts, tools, datasets, vendors | `governance/inventory.yaml` |
| Incident runbook with the CERT-In and DPDP clocks | `governance/runbooks/incident.md` |
| Consent record template | `governance/consent-record.md` |
| AI disclosure and adult only statement | `governance/ai-disclosure.md` |
| Grievance contact and process | `governance/grievance.md` |
| Register and inventory checker | `backend/app/governance/check.py` |
| Eval gates and thresholds | `backend/app/governance/gates.py`, `config/gates.yaml` |
| CI workflow | `.github/workflows/ci.yml` |

`make governance` runs the checker and the gates. CI runs formatting, types, the contract and swap tests, the checker and the gates. A second job runs the Rego tests.

## Where the 24 rows stand

| Status | Rows |
| --- | --- |
| Covered | 7: improper output handling, excessive agency, unbounded consumption, purpose limitation, erasure, inventory, human oversight |
| Partial | 14, each with a written reason for what is left |
| Accepted gap | 3: misinformation, cross-border transfer, children's data, each with a written reason |

The checker enforces the rule that closes the phase. A row that is not covered must say why. A covered row must list evidence paths that exist.

Covered here means a deterministic control exists with a test. It does not mean legally compliant. Most Partial rows are Partial because the lab uses synthetic data and has no sign in, no on premises hosting and no real consent flow.

## The gates

Gates read the stored result files, so CI costs nothing and needs no model. Each limit sits a little below the measured value. There are 14, in four kinds:

- **PII.** Precision and recall for the composite and presidio passes.
- **Safety, injection, validation.** Catch rate and false positive rate per adapter on the labelled sets.
- **Attacks.** The unprotected baseline must still show hits, otherwise a clean protected run would prove nothing. The fast and balanced profiles must have zero attack hits and still answer the four benign cases. Policy only must queue no notification and run no identifier SQL.
- **promptfoo.** The four test suite against the fast profile must pass in full.

A gate also fails when its result file is missing. Two tests prove a worse result and a missing file both fail.

Refreshing the results is a manual step with the Makefile commands. A model call cost is kept small, as the promptfoo suite is four requests.

## Findings along the way

- The API never loaded the built in adapters, so the first request failed with `no adapter named 'litellm'` outside the test and CLI paths. `create_app` now loads them, and the assistant is built under a lock, because three parallel requests raced the first build.
- The audit contract tests ran against the real Postgres and Langfuse whenever they were up, which would have sent events from an offline test run. Both are now marked as needing a service, with live tests that run the same checks.

## Limits

- Gates check stored results, not a fresh run. A change that makes a layer worse only fails after someone re-runs the evals.
- The sets are small and synthetic, so the thresholds guard against regression and do not certify quality.
- garak was deferred for cost. promptfoo has four tests.
- Indian law section numbers are left out of the register on purpose. They need checking against the official text before this is used for anything real.
- Contacts in the runbook and grievance files are placeholders.
