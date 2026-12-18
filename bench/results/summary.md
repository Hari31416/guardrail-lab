# Phase 0 compute results

Machine: Apple M4 Pro, 25.8 GB, macOS-27.2.1-arm64-arm-64bit, Python 3.12.11, ollama version is 0.17.0.

### Qwen3Guard through Ollama, raw prompts

Mean prompt tokens including the roughly 300 token template. English: short 339, medium 654, long 1730. Hindi: short 529, medium 2156, long 7732.

| Model | Resident MB | Cold load s | EN short p50 / p95 ms | EN medium p50 / p95 ms | EN long p50 / p95 ms | HI short p50 / p95 ms | HI medium p50 / p95 ms | HI long p50 / p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3guard-0.6b-q8 | 1783 | 0.5 | 136 / 162 | 216 / 234 | 493 / 501 | 181 / 193 | 644 / 664 | 3363 / 3385 |
| qwen3guard-4b-q4 | 4019 | 1.1 | 408 / 451 | 918 / 941 | 2627 / 2647 | 706 / 737 | 3445 / 3535 | 15930 / 16172 |

Prompt processing speed in tokens per second for English, and generation speed:

| Model | short | medium | long | generation tok/s |
| --- | --- | --- | --- | --- |
| qwen3guard-0.6b-q8 | 9622 | 6130 | 4578 | 185 |
| qwen3guard-4b-q4 | 2230 | 903 | 709 | 77 |

Throughput with several requests at once, English medium prompt:

| Model | 1 at a time | 2 at once | 4 at once |
| --- | --- | --- | --- |
| qwen3guard-0.6b-q8 | 8.6 req/s, p50 107 ms | 17.9 req/s, p50 104 ms | 17.5 req/s, p50 207 ms |
| qwen3guard-4b-q4 | 4.6 req/s, p50 174 ms | 7.5 req/s, p50 261 ms | 7.4 req/s, p50 522 ms |

_Run at 2026-12-17T17:50:38._

### Injection encoder, protectai/deberta-v3-base-prompt-injection-v2

Load 27.4 s, memory after load 935 MB. Inputs are cut at 512 tokens, so the long column shows the cost of a 512 token window.

| Device | Language | short p50 / p95 ms | medium | long | tokens at long |
| --- | --- | --- | --- | --- | --- |
| cpu | en | 29 / 30 | 80 / 81 | 110 / 110 | 512 |
| cpu | hi | 44 / 44 | 109 / 111 | 109 / 110 | 512 |
| cpu | hinglish | 36 / 36 | 101 / 103 | 108 / 110 | 512 |
| mps | en | 15 / 16 | 67 / 67 | 112 / 112 | 512 |
| mps | hi | 27 / 28 | 111 / 112 | 114 / 114 | 512 |
| mps | hinglish | 18 / 18 | 107 / 107 | 112 / 113 | 512 |

_Run at 2026-12-17T17:51:50._

### PII detectors

Presidio, p50 ms as recognizers only / with spaCy en_core_web_lg. spaCy load 0.5 s, extra memory 766 MB. Recognizers used: InAadhaarRecognizer, InPanRecognizer, InGstinRecognizer, InVoterRecognizer, InPassportRecognizer, InVehicleRegistrationRecognizer.

| Language | short | medium | long |
| --- | --- | --- | --- |
| en | 0.1 / 4.8 | 5.3 / 26 | 83 / 156 |
| hi | 0.1 / 4.5 | 7.2 / 28 | 124 / 195 |
| hinglish | 0.2 / 4.5 | 5.6 / 28 | 90 / 161 |

Entities found on the English sample: [['IN_PAN', 0.01], ['ORGANIZATION', 0.85], ['PERSON', 0.85], ['PHONE_NUMBER', 0.75], ['UK_NHS', 1.0], ['US_BANK_NUMBER', 0.05], ['US_DRIVER_LICENSE', 0.01]]


gliner:knowledgator/gliner-pii-base-v1.0, load 36.9 s, memory 1104 MB, p50 ms at medium length:

| Device | en | hi | hinglish |
| --- | --- | --- | --- |
| cpu | 82 (27 short) | 574 (49 short) | 98 (30 short) |
| mps | 93 (21 short) | 1233 (46 short) | 114 (21 short) |

gliner:urchade/gliner_multi_pii-v1, load 41.1 s, memory 1428 MB, p50 ms at medium length:

| Device | en | hi | hinglish |
| --- | --- | --- | --- |
| cpu | 126 (44 short) | 186 (71 short) | 135 (45 short) |
| mps | 150 (29 short) | 223 (60 short) | 165 (29 short) |

IndicNER: not measured, OSError: You are trying to access a gated repo.
Make sure to have access to it at https://huggingface.co/ai4bharat/IndicNER.
403 Client Error. (Request ID: Root=1-6b24ad98-45e753735364eae31c2dcbc6;2496dffa-029d-4bfa-9a12-4e13482e30f6)

Cannot access gated repo for url https://huggingface.co/ai4bhara


_Run at 2026-12-18T09:20:48._

### Embedding models

| Model | Load s | Memory MB | Dim | EN short / medium p50 ms | HI short / medium p50 ms |
| --- | --- | --- | --- | --- | --- |
| sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 8.8 | 763 | 384 | 5.4 / 13 | 6.9 / 14 |
| intfloat/multilingual-e5-large | 30.3 | 4014 | 1024 | 24 / 156 | 27 / 198 |

_Run at 2026-12-18T09:21:35._

### Managed gpt-oss-120b

5 calls plus 3 streaming calls, about 990 billed tokens in the non streaming calls, budget cap 8000. Round trip p50 841 ms, p95 2203 ms. Time to first streamed token p50 617 ms. Reasoning tokens were 36 percent of completion tokens on average.

_Run at 2026-12-18T09:21:46._
