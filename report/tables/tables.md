# Study tables (generated from run data)

## Main comparison

| | A baseline | B explicit | C checked | B-short |
|---|---|---|---|---|
| Runs | 36 | 36 | 36 | 12 |
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) | 11 / 12 (92%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | **23 / 36 (64%)** | **15 / 36 (42%)** | **7 / 12 (58%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | 18 / 36 (50%) | 4 / 12 (33%) |
| Produced no frames at all | 9 / 36 (25%) | 29 / 36 (81%) | 7 / 36 (19%) | 1 / 12 (8%) |

## Condition C decomposition

| | Runs |
|---|---|
| Satisfied on first generation | 9 / 36 |
| Repaired into compliance by the validation loop | 9 / 36 |
| **Satisfied after repair** | **18 / 36** |
| Still failing after repair | 18 / 36 |

## Failed checks by condition

| Condition | coverage | variable | color | size |
|---|---|---|---|---|
| A baseline | 14 | 27 | 10 | 12 |
| B explicit | 36 | 36 | 18 | 36 |
| C checked | 9 | 18 | 6 | 9 |
| B-short | 1 | 8 | 3 | 1 |

## Cost per condition

| Condition | Model calls (mean) | Model seconds (mean) | Wall seconds (mean) |
|---|---|---|---|
| A baseline | 1.5 | 82 | 88 |
| B explicit | 2.5 | 283 | 288 |
| C checked | 3.4 | 203 | 215 |
| B-short | 2.0 | 118 | 125 |

## Per task: satisfied / runs

| Task | A baseline | B explicit | C checked | B-short |
|---|---|---|---|---|
| task01 | 1 / 3 | 0 / 3 | 3 / 3 | 1 / 1 |
| task02 | 0 / 3 | 0 / 3 | 2 / 3 | 0 / 1 |
| task03 | 0 / 3 | 0 / 3 | 0 / 3 | 1 / 1 |
| task04 | 2 / 3 | 0 / 3 | 1 / 3 | 0 / 1 |
| task05 | 1 / 3 | 0 / 3 | 2 / 3 | 0 / 1 |
| task06 | 1 / 3 | 0 / 3 | 2 / 3 | 0 / 1 |
| task07 | 0 / 3 | 0 / 3 | 0 / 3 | 1 / 1 |
| task08 | 0 / 3 | 0 / 3 | 2 / 3 | 0 / 1 |
| task09 | 1 / 3 | 0 / 3 | 2 / 3 | 0 / 1 |
| task10 | 0 / 3 | 0 / 3 | 2 / 3 | 1 / 1 |
| task11 | 0 / 3 | 0 / 3 | 1 / 3 | 0 / 1 |
| task12 | 3 / 3 | 0 / 3 | 1 / 3 | 0 / 1 |


## Condition B: evidence of context regurgitation, and the B-short control

Prompts differ only in the requirements block: A and C are byte-identical at 695 B, B-short is 903 B,
B is 1279 B. Same system prompt, same retrieval library, same model, same ParaView.

| | A baseline | B explicit | B-short | C checked |
|---|---|---|---|---|
| Prompt size (bytes) | 695 | 1279 | 903 | 695 |
| Mean generated script (bytes) | 1889 | **3730** | 1910 | 2166 |
| Largest generated script (bytes) | 3945 | **16628** | 2847 | 5452 |
| Scripts echoing snippet-library examples | 0 | **10** | **0** | 0 |
| Error logs with SyntaxError | 0 | 7 | **0** | 6 |
| Executed without error | 97% | **64%** | **92%** | 92% |
| Satisfied every requirement | 25% | **0%** | **33%** | 50% |

B-short carries the same requirements as B, compressed to one line. It behaves like the baseline, not
like B: script size returns to baseline (1910 B against 1889 B), library leakage disappears entirely,
no script fails to compile, and execution recovers from 64% to 92%.

**Reading.** The requirements are not what harms the model; the bulk of the prompt is. Past a certain
length the model reproduces its context instead of writing code for the task. This also means condition
B should not be reported as "stating requirements hurts" — the correct statement is that *this much
additional prompt* triggers regurgitation in `llama3.3:70b`.

Sample-size caveat: A, B and C are n=3 (36 runs each); B-short is a single repeat (12 runs), run as a
diagnostic probe. The 33% against the baseline's 25% is well within noise at that size and should not
be reported as an improvement. What is not noise is the collapse of the pathology: coverage and size
failures fall from 36/36 under B to 1/12 under B-short, and leakage from 10 scripts to none.
