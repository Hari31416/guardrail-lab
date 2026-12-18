# Governance documents and CI gates

Reference: `governance/`, `app/governance/check.py`, `app/governance/gates.py`, `config/gates.yaml`, `.github/workflows/ci.yml`. Starter files are in `assets/`.

## Risk register

One row per risk, with status `covered`, `partial` or `accepted_gap`. Start from the 10 OWASP LLM Top 10 (2025) risks and add the governance topics: notice and consent, purpose limitation, erasure, cross-border transfer, breach notice, CERT-In reporting and logs, children's data, grievance, access control, inventory, evaluation, transparency, fairness, human oversight.

Rules a checker should enforce:
- A covered row lists evidence paths that exist.
- Any other row has a written reason.
- No row is marked covered because a detector exists. Covered means a deterministic control with a test.

Leave out Indian law section numbers. They need checking against official text.

## Inventory

Every model, adapter, prompt, tool, dataset and vendor, with an owner and where it runs. Check it against the code in CI: every adapter in a profile and every tool in the policy rules must appear.

## Documents

- **Incident runbook** with severity levels, the CERT-In reporting clock, the Data Protection Board and affected person notices, containment steps, evidence to keep, and contacts.
- **Consent record template** per person and purpose, with notice version and withdrawal.
- **AI disclosure** shown where chat starts, stating it is AI, may be wrong, what it can do, how to ask for correction or erasure, and who it is for.
- **Grievance process** with a named contact, acknowledgement and resolution times.

Contacts and numbers in these are placeholders until the host fills them. Say so.

## CI gates

Thresholds in a YAML file, read against stored result files from the eval commands, so CI costs nothing and needs no model. Include:
- PII precision and recall.
- Catch and false positive rates for each safety, injection and validation adapter used.
- The unprotected attack run must still show hits, or a clean protected run proves nothing.
- Protected runs must show zero hits and still answer benign cases.
- A missing result file fails the gate.

Gates guard against regression. They do not certify quality, and the sets are small. Refresh the results by hand when a detector changes.
