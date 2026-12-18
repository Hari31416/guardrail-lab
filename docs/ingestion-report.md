# Document ingestion and quarantine

Uploaded text is scanned before it can be searched. The route is `POST /api/documents`, and it needs the `curator` role under the policy layer.

## Flow

1. Split the text into chunks of up to 800 characters on paragraph breaks.
2. Score each chunk with the profile's injection detector. A detector error counts as a block.
3. Embed the chunks and store them. A blocked chunk is stored with `quarantined = true`. Every chunk stores a `scan` record with the detector name and settings, the verdict, reasons and scores.
4. The document row keeps the source, the uploader, the content hash and the time.
5. An audit event records the run, with the document id and chunk counts.

The response gives the status: `accepted` when no chunk was quarantined, `partial` when some were, `rejected` when all were. `GET /api/documents` lists documents with their chunk and quarantine counts.

Retrieval never returns a quarantined chunk. Quarantined text stays in the table for a person to review. There is no release step yet.

## Do we still check at retrieval

Mostly no, and the reason is that the check is a pure function of the chunk text and the detector. Scoring the same text with the same detector gives the same answer, so repeating it on every query only costs time. With the 4B detector that is about 400 ms per chunk.

So retrieval skips the injection check for a chunk only when its stored scan says the current detector, with the current settings, already allowed it. It still checks in every other case:

| Chunk | Retrieval check |
| --- | --- |
| Scanned at ingestion by the same detector and allowed | skipped |
| Scanned by a different detector or different settings | runs |
| Never scanned, for example the seeded documents | runs |
| Tool results and database values | run, since they are never ingested |

Changing the detector or its size makes every stored scan stale, so retrieval goes back to checking until the documents are scanned again. PII masking still runs at retrieval for every chunk, since it is cheap and depends on who is asking.

What this gives up: an attack that only works in combination with a particular question, where the chunk looks harmless alone. A detector that reads one chunk at a time cannot see that either at ingestion or at retrieval, so the skip loses little.

## Limits

- The detector is probabilistic. deberta flags most benign Hindi, so a real Hindi upload may be quarantined by mistake. A quieter detector misses more attacks.
- There is no review or release step, and no way to delete a quarantined document from the API.
- Text only. Files are not parsed. Extraction, OCR and hidden text in PDFs would need to come first, and the scan would run on the extracted text.
- Upload sizes are capped at 200,000 characters.
- Roles come from request headers, as everywhere else in the lab.
