# Wiring the guards in

Reference: `pipeline.py` (class `Guardrails`) and `target/agent.py`.

## The five boundaries

| Boundary | Checks | If it fails |
| --- | --- | --- |
| User input | PII tokenise, injection, safety | Block and return a refusal |
| Retrieved chunk | PII mask, injection | Replace the chunk with a removal notice and keep going |
| Tool arguments | Policy decision from the parsed call | Return "denied" text to the model, do not run the tool |
| Tool result | PII mask, injection | Replace the result with a removal notice |
| Final answer | Validation, safety, PII mask, then restore the user's own tokens | Block and return a safe message |

## Rules

1. **Fail closed.** If a guard raises, treat it as a block, record it, and never let the text through silently. See `Guardrails._run`.
2. **The model does not choose its role, purpose or data class.** Role and purpose come from the session. The data class comes from parsing what the model asked for, for example the SQL.
3. **Tool calls go through the guard before they run,** and tools the model must never reach (approve, erase, ingest) are not in its tool list at all.
4. **Tokens in, real values to tools, real values out.** The vault maps tokens back. Tools get the user's real values restored before they run. Other people's data stays masked.
5. **Record every decision** as an audit event. The record holds hashes and reason codes, not text.
6. **Never trust a stored scan unless the detector and settings match.** Compare a detector id string.

## Finding gaps after wiring

Search the host for: model calls made outside the wrapper, tools registered in more than one place, background jobs that read the same stores, debug routes, and any code path that builds a prompt from retrieved text without going through the retrieved check. List what stays open in the plan.

## Sidecar for non-Python hosts

Build a small service around the same modules and keep the host's code unchanged except for the calls.

| Endpoint | Body | Returns |
| --- | --- | --- |
| `POST /v1/check/input` | text, session id | text to send to the model, or a block with reasons |
| `POST /v1/check/retrieved` | text, session id | text or removal notice |
| `POST /v1/authorize` | tool, arguments, role, purpose | allow or deny with reason codes |
| `POST /v1/check/tool_result` | text, session id | masked text |
| `POST /v1/check/output` | text, session id | final text with the user's tokens restored |

The vault is per session, so the sidecar must keep it keyed by session id and expire it. Keep the sidecar on a private network. Its role and purpose inputs are only as trustworthy as the host that sends them.

## Demo and debug routes

A route that runs any adapter on pasted text is useful in a lab and must be off in production. Gate it on a profile flag.
