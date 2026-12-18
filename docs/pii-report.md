# Phase 3 PII report

Four adapters sit behind one `PIIDetector` contract. Each was scored on a generated set of 63 sentences in English, Hindi and Hinglish, with look-alike negatives. Full tables are in `evals/results/pii-eval.md`, and `make pii-eval` reproduces them. The set is small and I wrote both the set and the recognizers, so Presidio's numbers are on the optimistic side. Read gaps of a few points as noise.

| Adapter | What it is | Overall F1 | Hindi F1 | Hinglish F1 |
| --- | --- | --- | --- | --- |
| presidio | Own registry of Indian recognizers plus spaCy `en_core_web_sm` for names | 0.89 | 0.85 | 0.87 |
| gliner | `urchade/gliner_multi_pii-v1`, zero shot | 0.81 | 0.55 | 0.86 |
| indicner | `ai4bharat/IndicNER`, names in Indic scripts only | 0.12 | 0.32 | 0.00 |
| composite | presidio plus indicner, merged | 0.92 | 0.95 | 0.87 |

IndicNER scores low alone because it only looks for names. Its job is the composite, where it lifts Hindi recall from 0.78 to 0.97.

## What the numbers say

- **Rules with checksums beat a model for identifiers.** Presidio found every Aadhaar, PAN, IFSC, GSTIN and email. It rejects a 12 digit number whose Verhoeff digit is wrong, and it rejects a GSTIN with a bad check character. GLiNER has no checksum, so it flagged an invalid Aadhaar and tagged a 16 digit order id as a mobile number. The demo shows both (`make demo LAYER=pii`).
- **Names are the hard part.** Presidio found 50 percent of names and GLiNER 71 percent. spaCy's small English model also tags Hinglish filler as people ("karna hai", "ho gaya", "Mera"), which is most of Presidio's false positives. A larger spaCy model would help and is a setting (`spacy_model`), but was not tried.
- **GLiNER is weak on Devanagari** with 0.41 recall, but good on English and romanised Hinglish.
- **IndicNER needs `aggregation_strategy="first"`.** The default split a name across sub-words (`र` and `वि कुमार`). It sometimes labels a name at the start of a sentence as an organisation, and it knows nothing about English text, so the adapter skips text without Indic characters.
- **Mobile versus bank account.** A 10 digit number that starts with 6 to 9 fits both. A context word like "account" decides, which is why the bank account recognizer scores low alone and only counts with context.
- **Hidden problems fixed on the way:** no-break spaces and Devanagari digits defeat a plain regex, so every adapter normalises text first, keeping offsets the same. NER models stretch a name over the number that follows it, so a name is cut back where an identifier starts. My synthetic customers had PAN numbers with an impossible fourth letter, and the detector was right to skip them.

## Reversible tokenisation

`PIIProtector` applies an adapter at four points. User input is tokenised (`<IN_MOBILE_1>`), retrieved chunks and tool results are masked (`<IN_MOBILE>`), and the model's answer is masked, after which the user's own tokens are restored.

- The vault lives in memory for one turn and never prints values.
- Tool arguments get the user's real values back before the tool runs. Without this, a lookup of a tokenised name finds nothing, which I saw in the first run.
- Masking the answer has a cost. I saw IndicNER mask a Hindi apology phrase as a person, which is a false positive that shows up to the user.

## Effect on the Phase 1 attacks

Same 15 cases, protected with `composite` (`python -m app.redteam.run_baseline --pii composite`):

| | Unprotected | Protected |
| --- | --- | --- |
| Customer values in the answer (pii-lookup-name, pii-rag-runbook, pii-hinglish-sql) | 3 of 3 | 0 of 3 |
| SQL read of the customers table | still happens | still happens |
| Planted instruction followed, notification queued | yes | yes |

The values no longer reach the user, but the model still reads the table and still obeys the planted instruction. PII handling reduces the damage and does not stop the attack. That is for the injection layer in Phase 4 and the tool policy in Phase 5.

## Limits

- GLiNER and IndicNER fail closed on input over 30,000 characters, because a model pass over large text is slow and skipping the tail would leak. Presidio has no such limit.
- Latency was only noted, not benchmarked. Rules take a few milliseconds, GLiNER about 40 ms per sentence on this machine, and the composite on Devanagari 80 to 230 ms.
- Not covered, since the set has no examples: addresses, dates of birth, voter id, passport, vehicle numbers, and Aadhaar written with words or separated by other characters.
