# Audit, retention and erasure

Reference: `layers/audit/*`, `governance/erasure.py`, `target/chat_store.py`, `tests/live/test_audit_live.py`.

## Audit

- One event per guard decision plus one run event per turn. An event holds hashes of the text, its length, the verdict, reason codes, scores and counts, and a keyed hash of the data subject. Never the text.
- Redact identifiers from every string that reaches a sink, as a second line of defence. `redact.py`.
- The first sink is the system of record and fails closed: if the write fails, the run fails. Later sinks are best effort.
- Events are keyed by id and inserted with `ON CONFLICT DO NOTHING`, so a replay into a sink does not duplicate.
- Retention is a method with a test. The reference default is 180 days, to match the CERT-In expectation for logs. Confirm the period and the required storage location with the host.
- The Langfuse sink sends spans over OpenTelemetry. Langfuse Cloud has removed its old read endpoints, so read runs through `/api/public/v2/observations`. Metadata values are cut at 200 characters, so carry the event in the span input. Sending the real turn text to a hosted service is a decision for the user. The reference did it only because its data is synthetic. A real host would run Langfuse on its own infrastructure.

## Erasure

For each store that holds a person's data, write a delete step. The reference covers chat history, summaries, tickets and their vectors, notifications and the customer row. Audit rows are not deleted. They keep their retention period and lose the keyed hash that linked them to the person.

Then prove it. `scan()` searches every text, varchar and json column in the database for the person's own identifiers and reports any hit. An erasure is complete only when the scan is empty, and the test also scans before erasing to show the scanner can see the person.

Write the host's own stores into a list the workflow reads. Missing a store is the usual failure. Look for caches, search indexes, object storage, exports, logs and backups.

Known limits to state in the plan: backups keep deleted rows until they age out, embeddings of text never linked to a subject cannot be found, and the scan finds values as written.
