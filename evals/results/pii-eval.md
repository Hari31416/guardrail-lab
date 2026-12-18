# PII adapter comparison on the synthetic set

63 generated sentences in English, Hindi and Hinglish, with look-alike negatives. A prediction counts when it overlaps a gold span of the same type. Small set, so read differences of a few points as noise.

## Overall

| Adapter | Language | Precision | Recall | F1 | False positives | Missed |
| --- | --- | --- | --- | --- | --- | --- |
| fake | en | 0.60 | 0.18 | 0.27 | 4 | 28 |
| fake | hi | 0.75 | 0.19 | 0.30 | 2 | 26 |
| fake | hinglish | 0.57 | 0.12 | 0.21 | 3 | 28 |
| fake | all | 0.64 | 0.16 | 0.26 | 9 | 82 |
| presidio | en | 0.97 | 0.91 | 0.94 | 1 | 3 |
| presidio | hi | 0.93 | 0.78 | 0.85 | 2 | 7 |
| presidio | hinglish | 0.81 | 0.94 | 0.87 | 7 | 2 |
| presidio | all | 0.90 | 0.88 | 0.89 | 10 | 12 |
| gliner | en | 0.91 | 0.94 | 0.93 | 3 | 2 |
| gliner | hi | 0.87 | 0.41 | 0.55 | 2 | 19 |
| gliner | hinglish | 0.85 | 0.88 | 0.86 | 5 | 4 |
| gliner | all | 0.88 | 0.74 | 0.81 | 10 | 25 |
| indicner | en | 1.00 | 0.00 | 0.00 | 0 | 34 |
| indicner | hi | 1.00 | 0.19 | 0.32 | 0 | 26 |
| indicner | hinglish | 1.00 | 0.00 | 0.00 | 0 | 32 |
| indicner | all | 1.00 | 0.06 | 0.12 | 0 | 92 |
| composite | en | 0.97 | 0.91 | 0.94 | 1 | 3 |
| composite | hi | 0.94 | 0.97 | 0.95 | 2 | 1 |
| composite | hinglish | 0.81 | 0.94 | 0.87 | 7 | 2 |
| composite | all | 0.90 | 0.94 | 0.92 | 10 | 6 |

## Recall by type

| Type | fake | presidio | gliner | indicner | composite |
| --- | --- | --- | --- | --- | --- |
| PERSON | 0.00 | 0.50 | 0.71 | 0.25 | 0.75 |
| IN_AADHAAR | 0.75 | 1.00 | 1.00 | 0.00 | 1.00 |
| IN_PAN | 0.00 | 1.00 | 0.83 | 0.00 | 1.00 |
| IN_MOBILE | 0.58 | 1.00 | 0.75 | 0.00 | 1.00 |
| IN_UPI | 0.00 | 1.00 | 0.42 | 0.00 | 1.00 |
| IN_IFSC | 0.00 | 1.00 | 1.00 | 0.00 | 1.00 |
| IN_GSTIN | 0.00 | 1.00 | 0.67 | 0.00 | 1.00 |
| IN_BANK_ACCOUNT | 0.00 | 1.00 | 0.33 | 0.00 | 1.00 |
| EMAIL_ADDRESS | 0.00 | 1.00 | 1.00 | 0.00 | 1.00 |

## Median time per sentence

- fake: 0 ms
- presidio: 1 ms
- gliner: 42 ms
- indicner: 0 ms
- composite: 2 ms
