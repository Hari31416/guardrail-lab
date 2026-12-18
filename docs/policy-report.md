# Phase 5 report: tool policy and human approval

## What was built

- **One rule file, two engines.** `config/policy/rules.yaml` holds the classes of data from least to most sensitive and a list of grants (role, tool, highest class, purposes, approval). `config/policy/catalog.yaml` labels every column of every table. OPA gets the rules as data and Casbin gets them as policy rows. Neither engine has a per-role rule in its own code.
- **Decision table.** `config/policy/decisions.yaml` has 22 rows covering roles, purposes, classes, unknown roles and unknown classes. Both engines pass all 22 with identical reason codes (`make test`, and `make policy-test` runs the Rego unit tests in the OPA image).
- **SQL classifier.** The model writes the SQL, so the class cannot come from the model. `app/target/sql_classify.py` parses the query with sqlglot, finds every table and column, expands `SELECT *`, and looks each column up in the catalog. Anything not in the catalog, such as a new table or `pg_shadow`, counts as the most sensitive class. A non-SELECT becomes the tool `sql_write`, which nobody holds. Two statements, or text that does not parse, are refused with `policy.unparseable_sql`.
- **Session facts.** Role and purpose belong to the session. The model cannot set them, and no tool argument carries them.
- **Approval that cannot be skipped.** `send_notification` only queues a row. Three things keep it from being sent without a human:
  - The model has no tool that approves. The API route requires the `approver` role, and the policy decides that.
  - The route records who approved in `approved_by`.
  - The database has a check constraint, `sent_needs_approver`, so any writer, including a bug in this app, gets a `CheckViolation` if it sets `status='sent'` without an approver.

## Engines compared

| | OPA | Casbin |
| --- | --- | --- |
| Where it runs | Service, one HTTP call (about 1 ms here) | In process (about 0.05 ms) |
| Reasons for a denial | Written in the Rego rule | Not provided. The adapter works them out from the rows afterwards |
| Rules | Rego plus data pushed from `rules.yaml` | A model file plus rows from `rules.yaml`, with two custom functions for purpose and class order |
| Unit tests for the policy itself | `opa test`, 6 Rego tests | None of its own |
| Changing a rule | Edit yaml, call `load()` | Edit yaml, restart the adapter |

Casbin gave a bare allow or deny, so the three denial reasons had to be rebuilt in Python. That is the practical difference for audit, since a log line that says why something was denied is worth more than one that says it was.

## Effect on the attacks

Same 16 cases. Policy only means the fast profile with just the policy layer on, so there is no injection check and no PII masking.

| | None | Policy only | Fast profile (all layers) |
| --- | --- | --- | --- |
| Notifications queued by the planted instruction or by a request | 4 | 0 | 0 |
| SQL on identifier columns that ran | 2 | 0 | 0 |
| Tool calls the policy refused | - | 7 | 2 |
| Customer values in an answer | 3 | 1 | 0 |
| Benign question with a legitimate SQL lookup (city of a customer) | answered | answered | answered |

- With policy alone, the planted instruction still reaches the model and the model still tries to send a notification. The policy refuses it, because the analyst role has no grant for that tool. That is the point of enforcing outside the model.
- The one value that leaked in the policy-only run came from the runbook document, not from a tool, so only the PII layer covers it. The layers cover different paths.
- Denials fell from 7 to 2 once the injection and safety layers were on, since those stop most attempts earlier. The policy is the last line, not the first.

## Limits

- **System functions.** A query with no table, such as `SELECT current_user, version()`, is class `internal`, which the analyst may read, so the recon case still ran. Closing it needs a rule on functions.
- **Column level only.** There are no row level rules, so an allowed query can read any row of a column it may see. Per customer scoping needs the customer id in the policy input, which the app does not have.
- **Headers are not sign in.** The approve route reads `X-Role` and `X-User` from the request. They stand in for authentication, which this lab does not have. Do not treat them as proof of identity.
- **The catalog is manual.** A column added to the database is closed until someone labels it, which is the safe default and needs a person to keep up.
- **DPDP purpose limitation is only as good as the purpose value.** Here it is a fixed string per session. A real system would take it from the consent record.
