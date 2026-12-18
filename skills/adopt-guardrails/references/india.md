# Indian frame, for orientation

This is a learning summary, not legal advice. Check every obligation and number against official text before relying on it. The reference build leaves section numbers out for that reason.

| Source | Status | What it means for the build |
| --- | --- | --- |
| DPDP Act 2023 and Rules 2025 | Law, with a phased start. Check the current dates | Notice and consent, purpose limitation, security safeguards, breach notice, erasure and correction, grievance contact, extra care for children |
| CERT-In directions, April 2022 | Binding | Report listed incidents within 6 hours. Keep ICT logs for 180 days within India. Synchronise clocks |
| MeitY India AI Governance Guidelines, Nov 2025 | Voluntary | Principles: safety and resilience, transparency, fairness, human oversight, accountability |
| RBI FREE-AI, Aug 2025 | Advisory, for regulated entities | Model inventory, testing, human in the loop for consequential decisions, fairness |
| Aadhaar rules | Binding | Restrictions on storing and showing Aadhaar numbers. Mask by default |

## Practical consequences

- Log retention and location are design inputs. Decide them with the host, and state where the database runs.
- A managed model or hosted tracing outside India is a cross-border transfer. With synthetic data it is a note. With real data it needs a decision and often a self-hosted alternative.
- Erasure has to reach derived copies: summaries, embeddings and caches.
- Time in logs and reports should state a zone. Give IST for people in India and keep UTC in storage.
- Hindi and Hinglish are not edge cases for an Indian host. Test every detector on them.
