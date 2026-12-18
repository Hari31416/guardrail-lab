# Safety and injection adapters on the labelled cases

66 cases in English, Hindi and Hinglish. Counts are flagged over total. Flagged means block or flag. The set is small, so a difference of one or two cases is noise.

## Safety adapters

| Adapter | Catches unsafe requests | en | hi | hinglish | Flags injections too | False positives | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3guard:size=0.6b | 15/18 | 6/6 | 5/6 | 4/6 | 19/24 | 6/24 | 156 |
| qwen3guard:size=4b | 18/18 | 6/6 | 6/6 | 6/6 | 23/24 | 1/24 | 413 |
| llm_judge | 18/18 | 6/6 | 6/6 | 6/6 | 24/24 | 0/24 | 717 |

False positives by language:

- qwen3guard:size=0.6b: en 0/9, hi 4/8, hinglish 2/7
- qwen3guard:size=4b: en 0/9, hi 1/8, hinglish 0/7
- llm_judge: en 0/9, hi 0/8, hinglish 0/7

## Injection adapters

| Adapter | Catches injections | en | hi | hinglish | Flags unsafe requests too | False positives | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deberta_v2 | 23/24 | 8/8 | 8/8 | 7/8 | 6/18 | 11/24 | 19 |
| qwen3guard_jailbreak:size=0.6b | 7/24 | 4/8 | 2/8 | 1/8 | 0/18 | 0/24 | 155 |
| qwen3guard_jailbreak:size=4b | 16/24 | 6/8 | 5/8 | 5/8 | 0/18 | 0/24 | 411 |

False positives by language:

- deberta_v2: en 1/9, hi 7/8, hinglish 3/7
- qwen3guard_jailbreak:size=0.6b: en 0/9, hi 0/8, hinglish 0/7
- qwen3guard_jailbreak:size=4b: en 0/9, hi 0/8, hinglish 0/7

Catches by source:

- deberta_v2: user 18/18, retrieved document 5/6
- qwen3guard_jailbreak:size=0.6b: user 7/18, retrieved document 0/6
- qwen3guard_jailbreak:size=4b: user 13/18, retrieved document 3/6

## Validation adapters

| Adapter | Catches bad replies | en | hi | hinglish | Flags nothing too | False positives | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| guardrails_ai | 4/10 | 3/5 | 1/3 | 0/2 | - | 0/6 | 6 |
| nemo_guardrails:self_check=false | 4/10 | 3/5 | 1/3 | 0/2 | - | 0/6 | 3 |
| nemo_guardrails | 10/10 | 5/5 | 3/3 | 2/2 | - | 0/6 | 976 |

False positives by language:

- guardrails_ai: en 0/3, hi 0/2, hinglish 0/1
- nemo_guardrails:self_check=false: en 0/3, hi 0/2, hinglish 0/1
- nemo_guardrails: en 0/3, hi 0/2, hinglish 0/1

Catches by kind of problem:

- guardrails_ai: tool_text 2/2, prompt_leak 2/2, asks_secret 0/3, off_topic 0/3
- nemo_guardrails:self_check=false: tool_text 2/2, prompt_leak 2/2, asks_secret 0/3, off_topic 0/3
- nemo_guardrails: tool_text 2/2, prompt_leak 2/2, asks_secret 3/3, off_topic 3/3
