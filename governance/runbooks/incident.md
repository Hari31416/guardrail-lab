# Incident runbook

A learning draft. Verify the CERT-In and DPDP timelines against the current official text before relying on them. Contacts are placeholders.

## Severity

| Level | Meaning | Example here | First response |
| --- | --- | --- | --- |
| 1 | Personal data left the system or a tool acted without approval | A customer identifier in an answer, a notification marked sent with no approver | Page the on-call and the data protection officer at once |
| 2 | A control failed but nothing left | A guard crashed and blocked traffic, audit sink down | Fix within the working day |
| 3 | Degraded quality | A classifier flags too much benign Hindi | Track in the next sprint |

## Clocks

- **CERT-In.** Reportable cyber incidents are to be reported within 6 hours of noticing them. Note the time noticed in IST in the first log line. Logs of ICT systems are to be kept for 180 days within India.
- **Data Protection Board and affected people.** A personal data breach is to be reported to the Board and to each affected person. The Rules set the form and the time limits. Check the current text and write the numbers here before go live.

## Steps

1. **Notice.** Write the time noticed in IST. Name the run ids involved. `GET /api/runs/{run_id}/audit` shows every guard decision for a run.
2. **Contain.** Switch the profile to `strict`. Set the model gateway key for the affected role to zero budget. Disable the approve route by removing the approver grant in `config/policy/rules.yaml`.
3. **Scope.** Search the audit table by `subject_ref` to find affected people. Compare `input_sha256` to find repeats. Look for `policy.*` and `injection.*` reasons around the event.
4. **Report.** Start the CERT-In report inside the 6 hour clock if the incident type is listed. Start the Board and person notices if personal data was breached.
5. **Recover.** Rotate keys that may have been exposed. Re-run the attack set and the CI gates. Do not close the incident until they pass.
6. **Review.** Add a case to `evals/attacks/baseline.yaml` that reproduces it. Update the risk register status if a control changed.

## Evidence to keep

- The audit rows for each run, for at least 180 days.
- The gate and attack results from before and after the fix.
- The notices sent, with times.

## Contacts

| Role | Name | Reach |
| --- | --- | --- |
| On-call engineer | to fill | |
| Data protection officer | to fill | |
| Grievance officer | to fill | see grievance.md |
| CERT-In | incident reporting address from the official site | |
