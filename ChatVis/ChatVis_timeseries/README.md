# ChatVis_timeseries

Time-series requirement checking and repair for ChatVis: tasks, prompts, a runtime export recorder, a
deterministic validator, a feedback generator and a repair loop, plus the harness that runs the
three-condition study and the evaluations that test the instrument itself.

## Layout

| Path | Purpose |
|---|---|
| `tools/am_to_vti.py` | Converts the extracted Vortex Street AmiraMesh files to `.vti` plus a `vortex.pvd` time series (run with `pvpython`). |
| `pilot/tasks.py` | The 12 task specifications (3 time selections x 2 quantities x 2 colour policies). |
| `pilot/compute_ranges.py` | Reference script that computes the fixed colour ranges from the data (`ranges.json`). |
| `pilot/make_prompts.py` | Generates `tasks/taskNN/` from the specification. |
| `pilot/record_exports.py` | Export recorder: runs a generated script unmodified and records, per saved image, the animation time, coloured array, colour-map range, data range and resolution. |
| `pilot/check_run.py` | Deterministic validator: temporal coverage, displayed quantity, colour policy, image size. |
| `pilot/repair_feedback.py` | Turns a failed check into an actionable message (requirement, observation, concrete fix, restated request). |
| `pilot/run_task.py` | Runs one task under one condition, including the error-repair and validation-repair loops. |
| `pilot/summarize.py` | Per-run table and per-condition totals for a study tree. |
| `pilot/evaluate_validator.py` | Scores the validator against injected faults with ground truth known by construction. |
| `pilot/robustness_eval.py` | Sensitivity threshold, faults outside the taxonomy, false alarms on alternative correct styles. |
| `pilot/test_feedback_coverage.py` | Checks every generated repair message for the four properties it claims. |
| `pilot/test_condition_c.py` | Tests the repair loop directly, including that it does not degrade an already-correct run. |
| `pilot/build_audit.py` | Builds the human-audit package: contact sheets plus the requirement in plain words. |
| `tasks/taskNN/` | `full_prompt.txt` (baseline), `explicit_prompt.txt`, `explicit_short_prompt.txt`, `spec.json` (what is checked). |
| `PILOT.md` | Pilot design and success criteria. |

## Conditions

| Condition | Prompt | Module |
|---|---|---|
| A `baseline` | `full_prompt.txt` | ChatVis as published |
| B `explicit` | `explicit_prompt.txt` | requirements stated in the prompt |
| B-short `explicit_short` | `explicit_short_prompt.txt` | same requirements compressed to one line |
| C `checked` | `full_prompt.txt` (byte-identical to A) | validator + repair loop |

A and C share a prompt exactly, so any difference between them is attributable to the module and not to
wording.

## Data

3D flow around a confined square cylinder (T. Weinkauf, https://www.csc.kth.se/~weinkauf/notes/squarecylinder.html),
192 x 64 x 48 grid, 102 time steps. Only the 14 time steps used by the tasks are converted
(indices 0-4, 25, 45-49, 50, 75, 100). Time values in `vortex.pvd` are the original time-step indices,
so the file contains 14 time steps whose values are not consecutive.
The data is not stored in the repository.

Rebuild the data:
1. Download and unpack `SquareCylinder.7z` from the page above.
2. Put the 14 listed `flow_tXXXX.am` files and an `index_map.txt` (`<index> <filename>` per line) in one folder.
3. `pvpython tools/am_to_vti.py <folder>`

## Tasks

Regenerate after changing `pilot/tasks.py` or `pilot/ranges.json`: `python pilot/make_prompts.py`.
All tasks share one slice (origin 4, 0, 3; normal 0, 0, 1), camera (+Z), image size (800 x 400) and naming (`taskNN-tTTT.png`).
