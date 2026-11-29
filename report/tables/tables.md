# Study tables (generated from run data)

## Main comparison

| | A baseline | B explicit | C checked | B-short |
|---|---|---|---|---|
| Runs | 36 | 36 | 36 | 36 |
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) | 34 / 36 (94%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | **23 / 36 (64%)** | **15 / 36 (42%)** | **24 / 36 (67%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | 18 / 36 (50%) | 10 / 36 (28%) |
| Produced no frames at all | 9 / 36 (25%) | 29 / 36 (81%) | 7 / 36 (19%) | 7 / 36 (19%) |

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
| B-short | 11 | 26 | 7 | 11 |

## Cost per condition

| Condition | Model calls (mean) | Model seconds (mean) | Wall seconds (mean) |
|---|---|---|---|
| A baseline | 1.5 | 82 | 88 |
| B explicit | 2.5 | 283 | 288 |
| C checked | 3.4 | 203 | 215 |
| B-short | 1.8 | 99 | 105 |

## Per task: satisfied / runs

| Task | A baseline | B explicit | C checked | B-short |
|---|---|---|---|---|
| task01 | 1 / 3 | 0 / 3 | 3 / 3 | 2 / 3 |
| task02 | 0 / 3 | 0 / 3 | 2 / 3 | 1 / 3 |
| task03 | 0 / 3 | 0 / 3 | 0 / 3 | 1 / 3 |
| task04 | 2 / 3 | 0 / 3 | 1 / 3 | 0 / 3 |
| task05 | 1 / 3 | 0 / 3 | 2 / 3 | 2 / 3 |
| task06 | 1 / 3 | 0 / 3 | 2 / 3 | 0 / 3 |
| task07 | 0 / 3 | 0 / 3 | 0 / 3 | 1 / 3 |
| task08 | 0 / 3 | 0 / 3 | 2 / 3 | 0 / 3 |
| task09 | 1 / 3 | 0 / 3 | 2 / 3 | 1 / 3 |
| task10 | 0 / 3 | 0 / 3 | 2 / 3 | 1 / 3 |
| task11 | 0 / 3 | 0 / 3 | 1 / 3 | 1 / 3 |
| task12 | 3 / 3 | 0 / 3 | 1 / 3 | 0 / 3 |


## Condition B: context regurgitation, and the B-short control (all n=3)

Prompts differ only in the requirements block: A and C byte-identical at 695 B, B-short 903 B, B 1279 B.
Same system prompt, retrieval library, model and ParaView version.

| | A baseline | B explicit | B-short | C checked |
|---|---|---|---|---|
| Prompt size (bytes) | 695 | 1279 | 903 | 695 |
| Mean generated script (bytes) | 1889 | **3730** | 1825 | 2166 |
| Largest generated script (bytes) | 3945 | **16628** | 2847 | 5452 |
| Scripts echoing snippet-library examples | 0 | **10** | **0** | 0 |
| Error logs with SyntaxError | 0 | 7 | **0** | 6 |
| Screenshots produced | 134 | **4** | **134** | 141 |
| Executed without error | 97% | **64%** | **94%** | 92% |
| Satisfied every requirement | 25% | **0%** | 28% | 50% |

B-short carries the same requirements as B, compressed to one line, and at equal sample size it is
indistinguishable from the baseline on every axis: 10/36 satisfied against 9/36, exactly 134 screenshots
in both, and a failed-check profile of 11/26/7/11 against the baseline's 14/27/10/12. No library leakage,
no compile failures, script size back to baseline.

**Reading.** The requirements are not what harms the model; the bulk of the prompt is. Past some length
`llama3.3:70b` reproduces its context instead of writing code for the task. Condition B therefore
measures an effect of prompt length, not a property of stating requirements — and condition C obtains
the benefit without paying that cost, because it attaches the requirements to the verdict rather than
to the prompt.
