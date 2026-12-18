# Consent record template

One record per person and purpose. Store it in its own table, not inside the chat history.

| Field | Example | Note |
| --- | --- | --- |
| Subject reference | keyed hash, same function as audit rows | never the raw id in logs |
| Purpose | support, grievance | must match a purpose in `config/policy/rules.yaml` |
| Data categories | name, mobile, balance | from the catalog classes |
| Notice version | `notice-2026-12` | links to the exact text shown |
| Language of notice | en, hi | notice must be in a language the person understands |
| Given at | timestamp in IST and UTC | |
| Method | tick box, voice, branch form | |
| Withdrawn at | empty until withdrawn | withdrawal triggers the erasure workflow |
| Recorded by | system or staff id | |

Rules:

- Consent is requested for a specific purpose. A purpose with no record is denied by policy once the purpose value comes from this table. Today it is a fixed string in the session, which is a known gap.
- Withdrawing consent is as easy as giving it.
- This template does not cover children. See the disclosure for the adult only statement.
