# Pilot design

## Question
Does ChatVis produce scripts that run without errors but miss a requested time-series requirement,
and does its existing error-repair loop notice? This decides whether the validation and repair module
adds anything, or whether the fallback plan applies.

## Conditions (same model, data and tasks)
1. **Baseline:** ChatVis with `full_prompt.txt`.
2. **Explicit prompt:** ChatVis with `explicit_prompt.txt`.
3. **With checks:** ChatVis plus the validator and a repair loop limited to 3 attempts (built after the pilot, if needed).

The pilot runs conditions 1 and 2 only: 12 tasks, one run each (24 runs).

## What is recorded per run
- Generated script, stdout and stderr, exit status, wall time, number of LLM calls.
- An **export record** written while the script runs: for every `SaveScreenshot`/animation export, the file name,
  the animation/view time, the displayed array and component, and the colour-map range in effect.
- The files on disk.

## Checks (deterministic, from the export record and files)
| Check | Passes when |
|---|---|
| Temporal coverage | The set and order of exported times equal `spec.times`, and the files named in `spec.files` exist. |
| Variable | The displayed array matches `spec.quantity`. |
| Colour policy, fixed | Every frame's colour range equals `spec.color_range`. |
| Colour policy, automatic | No colour check applies; a changing range is not an error. |
| Image size | Each file has the size in `spec.image_size`. |

A run **satisfies** a task if all checks pass. A run **needs repair** if it ran without errors but fails a check.

## Outcomes the pilot can show
- **Misses exist and ChatVis does not catch them:** the extension has a measurable target; build the validator and repair loop.
- **ChatVis already satisfies the requirements:** use the fallback plan (deterministic validation and provenance report, or a temporal analysis task).
- **Misses are rare:** use deliberately faulty scripts to evaluate the validator, and report the base rate honestly.

## Known risks
- The file has only 14 time steps; a script that picks steps by position instead of by time value will use wrong times. This is a valid failure mode, not a data bug.
- Free-tier LLM latency and overload: record the model name and date; retry on 429/503.
- One run per task is too few for rates; the pilot only decides direction. The main study repeats each task 3 times.

## Outcome

The pilot's first outcome held: misses exist and ChatVis does not catch them. The main study was run at
three repeats (12 tasks x 3 repeats x 3 conditions = 108 runs) on `llama3.3:70b`; 26 of 36 baseline runs
executed cleanly and failed a stated requirement, and the validation and repair loop doubled the share of
runs satisfying every requirement from 9/36 to 18/36. See the report for the full tables.
