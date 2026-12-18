# Audit, observability and erasure

Phase 6 adds the record of what the system did and the way to remove a person from it. Both sit behind the same swap rules as the other layers.

## What was built

| Piece | Where | Job |
| --- | --- | --- |
| `AuditTrail` | `layers/audit/trail.py` | Builds one event per guard decision plus a closing run event, redacts them, and writes to every sink. |
| Postgres sink | `layers/audit/postgres.py` | The system of record. Also holds retention and subject unlinking. |
| Langfuse sink | `layers/audit/langfuse.py` | A second adapter over OpenTelemetry. One trace per run, one span per event, with the run's real text on the run span. |
| Redaction | `layers/audit/redact.py` | Strips Aadhaar, PAN, mobile, email and UPI patterns from any string that reaches a sink. |
| Erasure | `governance/erasure.py` | Deletes a person from every store, then searches the whole database to prove it. |

An event in Postgres holds a hash of the turn's user text, its length, the verdict, reason codes, counts and a keyed hash of the subject. It never holds the text. Redaction is a second line of defence for a stray value in `extra`.

## Design choices

- **The first sink is the system of record and it fails closed.** If the Postgres write fails, the run raises and the answer is not returned. Later sinks are best effort and only log a warning. An action with no audit row is worse than an error.
- **Replay is idempotent.** Events are keyed by `event_id` and inserted with `ON CONFLICT DO NOTHING`, so replaying a run into a sink twice changes nothing.
- **Langfuse is read through the v2 observations API.** The older traces and observations endpoints now return 410 on Langfuse Cloud. The event travels as the span input, because metadata values are cut at 200 characters.
- **GenAI attributes** (`gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.*`) are set on the run span. Guard decisions carry `guardrail.*` attributes.
- **The audit link to a person is a keyed hash.** `HMAC(salt, subject id)`. Erasure clears it, so the rows stay for retention but no longer point at anyone.

## Erasure

`erase(subject_id)` removes the person from:

| Store | How |
| --- | --- |
| Chat history | rows deleted by subject |
| Derived summaries | rows deleted by subject |
| Tickets in `docs` and their vectors in `chunks` | both deleted |
| Notifications | deleted by customer |
| Customer record | deleted |
| Audit events | `subject_ref` set to null, events kept |

Audit events are kept on purpose. CERT-In directions ask for logs to be held for 180 days, and these events contain hashes and codes, not the person's data. The retention default is 180 days and `purge_expired` enforces the upper end.

After deleting, `scan` searches every text, varchar and json column in the public schema for the person's name, Aadhaar, PAN, mobile and UPI. It returns the table and column of any hit. The report is `ok` only when the scan is empty. The test also runs the scan before erasing, so it proves the person was present in all six stores and the scanner can see them.

The API route is `POST /api/subjects/{id}/erase`. It needs the `dpo` role under the policy layer, with purpose `compliance`. The headers are not real sign in, same as the approve route.

## Checks

- 12 offline tests cover redaction, fan out, fail closed on the primary sink, best effort on others, and the assistant's trail.
- 7 live tests cover the Postgres round trip, idempotent replay, replay into memory matching Postgres, retention, Langfuse matching Postgres for one run, erasure across every store, and the 403 for a role without the grant.
- The decision table gained 3 rows for erasure and still passes on OPA and Casbin.
- A real chat turn on the fast profile wrote 11 events, from input checks to the run event with model, tokens and latency.

## Limits

- **Residency.** The Postgres sink is as India resident as the database host. The lab runs it locally.
- **Langfuse gets the real text.** The run span carries the user text, the answer and the tool steps, because a trace without them is not much use for learning. The lab data is synthetic and the managed project is on the US cloud. In a real deployment Langfuse runs on premises, in an Indian region, and `send_content: false` turns the text off. Postgres, the system of record, still holds only hashes and codes.
- **Embeddings.** Vectors of a deleted ticket are deleted with it. Vectors of text that was never linked to a subject cannot be found by this workflow.
- **The scan is string search.** It finds values as written. A value stored in a changed form, such as a number split by spaces in a way the scan does not try, would be missed. The scan tries the common spaced and unspaced Aadhaar forms.
- **Langfuse erasure.** Nothing identifying is sent, so there is nothing to delete there. If a deployment sends more, it needs the Langfuse delete API in the workflow.
- **Backups.** Deleted rows survive in database backups until those age out. The workflow does not touch them.
- **Subject id.** The caller supplies it. There is no sign in to confirm it is the right person.
