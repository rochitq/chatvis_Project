# Validation and Repair of Time-Series Visualizations in ChatVis

Course project — Rochit Chandrakar, Urvashi Bansal.

ChatVis is an LLM agent that generates ParaView Python scripts. Its repair loop is triggered by text on
standard error, so it can only react to scripts that *crash*. This project asks what happens to scripts
that run cleanly and still fail the request, and adds a module that detects and repairs those failures.

## The result

12 tasks x 3 repeats x 3 conditions = 108 runs on `llama3.3:70b`.

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Executed without error | 35 / 36 | 23 / 36 | 33 / 36 |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | **23 / 36** | **15 / 36 (42%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 | **18 / 36 (50%)** |

72% of baseline runs exited with status 0, reported success, and produced output that did not satisfy the
request. The validation and repair module doubles the share of compliant runs, from 25% to 50% — half of
condition C's successes come from repair rather than first generation.

## Layout

| Path | Contents |
|---|---|
| `ChatVis/ChatVis_timeseries/` | The contribution: task specifications, export recorder, validator, feedback generator, repair loop, evaluation harnesses. |
| `ChatVis/` | Fork of [tpeterka/ChatVis](https://github.com/tpeterka/ChatVis) with cross-platform fixes and the added snippet-library operations. |
| `ChatVis/WALKTHROUGH.md` | The running project log: what was tried, what failed, and why each decision was made. |
| `report/REPORT.md` | The report. `report/tables/` and `report/figures/` are generated from the run data. |
| `slides_deck/` | Presentation. |
| `audit70b/` | Human-audit package: contact sheets and requirements for a stratified sample of runs. |
| `runs/` | Baseline reproduction artefacts. |

## Reproducing

See `ChatVis/ChatVis_timeseries/README.md` for the module layout and `PILOT.md` for the study design.
The Vortex Street dataset is not stored here; `ChatVis/ChatVis_timeseries/README.md` gives the download
and conversion steps.

The `.env` holding API keys is intentionally not committed.
