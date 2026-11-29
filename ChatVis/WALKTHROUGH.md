# ChatVis project walkthrough

Local notes, git-ignored. Team: Rochit Chandrakar, Urvashi Bansal.
Rule: no AI tool names or attribution anywhere in the repository.
Updated: 2026-11-28

**Deadlines:** report PDF 29 Nov 20:00 · presentations 30 Nov / 1 Dec · final submission 1 Dec 23:59

---

## The idea in one paragraph

ChatVis turns a natural-language request into a ParaView Python script using retrieval over a snippet
library, a long system prompt, and an **error-repair loop** that re-prompts whenever the script crashes.
Our observation: the repair loop only reacts to *crashes*. A script can run perfectly and still not do
what was asked — fewer frames than requested, the wrong variable on screen, or a colour scale that
changes between frames so the same colour means different speeds. We add a **validation and repair
module** that checks the *requirements* of a time-series request and feeds a specific failure back to the
agent. Whether ChatVis actually makes these mistakes is something we test, not assume.

---

## The flow, step by step

### 1. Fork and reproduce
Forked `tpeterka/ChatVis`, ran the published `time-varying` benchmark case.

**Found:** it works on Linux but not on Windows — the agent calls `mv`, builds `pvpython` paths with
`/`, and reads UTF-8 files with the Windows default codec (crashes on `operations.json`).
**Did:** fixed all three, cross-platform. Baseline then reproduced identically on laptop and server.

**Found:** three of four printed statistics matched the benchmark reference exactly; the variance did
not (0.370 vs 0.144). Both scripts use the same algorithm — the reference fetches `GetActiveSource()`
(by then the temporal interpolator), ours fetches the reader.
**Chose:** compare against **stated requirements**, never against reference outputs. Reference numbers
can carry their own quirks.

**Found (the key one):** that run had zero errors, so the repair loop never fired — even though an
output was questionable. This is exactly the gap the project targets.

### 2. Get the data
Vortex Street: 102 time steps, 519 MB archive of AmiraMesh files.

**Found:** ParaView has **no AmiraMesh reader** — `OpenDataFile` simply fails.
**Did:** wrote `tools/am_to_vti.py`; extracted only the **14 time steps the tasks need** (209 MB) and
converted to `.vti` + a `vortex.pvd` series.
**Found:** first conversion produced all-`NaN` — we had assumed the binary block sat at the end of the
file. It actually begins right after the `@1` marker. Fixed; verified by rendering a visible vortex street.

**Consequence worth noting:** the series has 14 steps whose time values are *not consecutive*. A script
that picks steps by **position** instead of by **time value** silently produces wrong frames. That became
one of our injected faults.

### 3. Build the measurement apparatus
You cannot check a requirement you did not observe, so we instrument the run itself.

- `record_exports.py` wraps `SaveScreenshot`/`SaveAnimation`, runs the generated script **unmodified**,
  and logs per image: time, coloured array, colour-map range, **actual data range**, resolution.
- `check_run.py` compares that against the task's `spec.json`.

**Design decision:** the validator does **not** trust array names — two pipelines can both be called
`speed`. It identifies the displayed quantity by comparing the **data range at that time** against a
reference computed from the data. So "coloured by vorticity when velocity was asked" is caught by numbers.

**Found:** the recorder initially reported correct scripts as wrong. ParaView returns string properties
*with quotes* (`"'Magnitude'"`), so our `== "Magnitude"` test failed and we read vector component 0
instead of the magnitude. Fixed; the first batch of results was discarded.
**Lesson applied:** never trust the apparatus until it is tested against known ground truth.

### 4. Validate the validator (no LLM involved)
`reference_script.py` generates a correct script plus 6 injectable faults; `evaluate_validator.py` runs
all of them across all 12 tasks and scores the verdicts against known truth.

**Result — 78 runs:** 100% detection, 0% false alarms, correct check attributed 66/66. See Results below.
**Why this matters:** it is the "deliberately faulty scripts" evaluation the proposal promised, and it is
independent of model availability — a result we cannot lose.

### 5. Choosing a model — the hard part
| Tried | Outcome |
|---|---|
| `gemini-2.5-flash` (agent default) | 404, retired for new users |
| `gemini-3.8 / 3.7-flash` | 503 overloaded |
| `gemini-3.5-flash` | worked, then 429 |
| **Root cause** | Gemini free tier = **20 requests/day**. Study needs 100+. Dead end. |
| `qwen2.5-coder:7b`, current Ollama | NVIDIA driver 535 too old (needs 550+) → Vulkan fallback → **0.49 tok/s** |
| `qwen2.5-coder:7b`, Ollama v0.9.6 | CPU, 8.3 tok/s — but the model **hallucinates ParaView API** (`PVGeo.read`) |
| `qwen2.5-coder:14b` | Much better API use, still invents names (`CreateColorTransferFunction`) |
| **Server 2: A6000, driver 550.67** | **CUDA works.** 32B model fits on one 48 GB GPU |

**Chose:** split the work — **server 2 generates** (GPU, fast), **server 1 executes and validates**
(ParaView + data already there), joined by an SSH tunnel with Ollama bound to localhost only.

**Why model strength matters scientifically:** our contribution only fires when a script runs *cleanly*
but misses a requirement. If the model mostly crashes, ChatVis's existing error loop handles it and we
measure nothing. A capable model is a precondition for testing the hypothesis at all.

### 6. The contribution: condition C
`repair_feedback.py` turns a failed check into an actionable message — naming the requirement, the
observation, and the concrete fix (e.g. "time values used: 0,1,2,3; required: 0,1,2,3,4; select by time
value, not position"). Limit of 3 validation repairs, per the proposal.

**Design decision:** condition C uses the **same prompt as the baseline**. Only the repair loop differs,
so any improvement cannot be attributed to better wording. Condition B (explicit prompt) isolates that
separately.

---

### 7. Challenging our own result — the most important methodological step

The first fault-injection run returned **100% detection, 0% false alarms**. That looks good and is
almost worthless: every injected fault was, by construction, the exact negation of a check we had
written, and all 12 "correct" scripts came from one template. It verifies the checks are **implemented
correctly** — a unit test of the instrument — and shows nothing about sensitivity or realism.

**Chose:** demote fault injection to one line of instrument verification and build a harder evaluation
asking three questions a reviewer would ask.

**A. Where is the detection threshold?** Offset the fixed colour range by 0.2 / 0.5 / 1 / 2 / 5 %.

| Range error | Detected |
|---|---|
| 0.2% | 3/6 tasks |
| 0.5% | 3/6 tasks |
| 1.0% | 6/6 |
| 2.0% | 6/6 |
| 5.0% | 6/6 |

A check with a tolerance has a threshold; we measure it instead of claiming perfect discrimination.

**B. What do we miss?** Faults that violate the request but have no corresponding check:

| Fault | Detected |
|---|---|
| wrong slice location | **0/12 — missed** |
| wrong camera direction | **0/12 — missed** |

Honest blind spots: we never wrote geometry checks. Reporting them is what makes the rest credible.

**C. False alarms under implementation diversity.** Correct scripts written *differently* — colouring the
vector array with `VectorMode='Magnitude'` instead of a Calculator (which is how the real ChatVis output
actually did it), and setting the fixed range inside the loop rather than before it: **0 false alarms**.
This zero means something; the earlier one did not.

**Found, and nearly reported as a result:** `wrong_colormap` showed "detected 12/12". Inspecting *why*
revealed the script had **crashed** — `'Viridis (matplotlib)'` does not exist in ParaView 6.2, so zero
images were produced and every check failed. The validator was detecting a crash, not a colour-map
change. Fixed the preset name and re-ran.
**Rule adopted:** never report a detection without checking the reason for it.

---

### 8. Why nothing ran — the snippet library has a hole

The first full study (65 runs) came back almost empty: **4 runs executed without error, 0 satisfied**.
Condition C never fired once, because our loop only engages on scripts that *run*.

Rather than conclude "the model is weak", we tallied the actual error signatures:

| Error | Count |
|---|---|
| `NameError: name 'Vorticity' is not defined` | 96 |
| `NameError: name 'XMLPVDReader' is not defined` | 66 |
| `Could not create a representation object for proxy Calculator` | 31 |

`XMLPVDReader` does not exist in ParaView. So we looked at what retrieval was feeding the model.

**Found:** ChatVis's `operations.json` has **124 entries and not one opens a data file series.** It ships
readers for XMLPolyData, Exodus, LegacyVTK and IOSS; there is no `.pvd` or `.vti` entry and the string
`PVDReader` appears nowhere. Asked to "read the time series in vortex.pvd", retrieval returns
`XMLPolyDataReader` as the nearest neighbour and the model extrapolates to `XMLPVDReader`.

**This is a finding, not an accident.** When a retrieval library lacks an operation, retrieval does not
abstain — it supplies a confident wrong neighbour. And a *crash-driven* repair loop cannot recover,
because `name 'X' is not defined` never reveals the right name. ChatVis's own loop fails on the very
error class it was designed for. We banked all 65 runs as `runs/study_lib_as_published` — that is the
evidence for this result.

**Chose:** add 5 **generic** ParaView operations to the library (open a file/series, vorticity via
Gradient, vector magnitude, set animation time + screenshot, pin a fixed colour range). They name no
dataset, time value, colour range, image size or file name from any task, and the *same* library serves
all three conditions, so A vs B vs C stays a fair comparison.

### 9. Reviewing everything before spending more GPU hours

A two-task smoke test was run before relaunching. It produced one clean run that failed only `variable`,
and inspecting *why* (the rule from step 7) found four separate defects:

**a. A silent failure we would have mis-reported.** The script was
`XMLPolyDataReader(FileName=['Vortex.pvd'])` — wrong reader *and* wrong capitalisation. ParaView builds
reader proxies lazily, so **no error was raised**: the script exited 0, wrote 5 PNGs of an empty scene,
and ChatVis would report success. Our validator caught it only because the coloured array carried no
data. This is the sharpest example yet of the failure mode the project targets.

**b. The feedback message was useless for that case.** It reported the array name (correct) and advised
colouring by `mag(velocity)` — which the script already did. It never said *no data was read*. The model
would have regenerated the same broken script. Added an `empty_data` diagnosis that names the file and
points at `OpenDataFile`.

**c. Double-counted failures.** `check_run` looked the reference range up by the *requested* time rather
than the frame's actual time, so a coverage failure also failed `variable`. Now keyed on the observed
time, so each fault is attributed to one check.

**d. A race on the retrieval index.** The three conditions start concurrently and each builds the FAISS
index if absent — three processes writing one file. A script was generated at 19:05:18 against an index
not finished until 19:09:29. The launcher now builds the index once, serially, before any condition
starts.

Also fixed `_plain()`, which stripped quotes from both ends and mangled
`Grow and update on 'Apply'`.

**Rule reinforced:** every "result" gets its cause inspected before it is believed.

### 10. Testing our own contribution directly — and finding it could do harm

Condition C had still never fired in a real run, so rather than wait for the agent to produce a clean
script by luck we built `test_condition_c.py`: inject a script that **runs cleanly but violates one
requirement**, check it, build the feedback, send it to the model, re-run, re-check. This exercises the
contribution's exact path and does not depend on the agent's luck.

**Found, and it was serious:** a run failing only `color` came back failing `coverage, variable, color,
size`. The feedback named the failed check but **never restated the original request**, so the model
rewrote the script against a task it had to guess — dropping the Calculator, changing the slice normal,
inventing new time values and file names, and not even fixing the range it had been shown.

**Did:** (a) the feedback now restates the original request and says to change only what is needed;
(b) the loop keeps the **best** state and discards any repair that regresses, so condition C can never
score worse than the baseline it started from. Retested: times, file names and the colour range are now
all restored correctly.

**Why this matters for the report:** without this, our own contribution would have been measured as
harmful — and the measurement would have been correct.

### 11. The real reason nothing ran: we were on the wrong ParaView

Even with the library fixed, the controlled repair test scored **0/4**, every attempt crashing on
`ViewPosition`, `MergeMethod`, `SurfaceWithEdgesRepresentation`, `SetScalarBarVisibility`.

**Found:** ChatVis's own `ChatVis_agent/README.md` targets **ParaView-5.13**. We had built against
**6.2.0**. Every one of those names is 5.x API that 6.x removed or moved — and they appear in ChatVis's
*own* snippet library (`MergeMethod`, `'Surface With Edges'`), which is how we first noticed. The model's
training data is overwhelmingly ParaView 5.x as well.

So the dominant failure was **our deviation from the published setup**, not model weakness. Installed
ParaView 5.13.3 beside 6.2.

**Verified before trusting it:** the whole robustness suite was re-run under 5.13 and reproduces the 6.2
numbers exactly — same 1.0% detection threshold, same three blind spots, same zero false alarms. The
measurement apparatus is version-independent, so results from either version are comparable.

**Lesson:** match the published environment before concluding anything about the method. We spent hours
measuring a version mismatch and nearly reported it as a property of the agent.

### 12. Narrowing it down to the model

With the library fixed, ParaView matched to the published setup, the feedback restating the request, and
crashing repairs handed back to the error loop, the controlled repair test still scored **0/4**, and real
agent runs produced **0 of 3** clean scripts.

The failures stopped being environmental and became plainly about the model:

| Observed | What it means |
|---|---|
| reads `vertex.pvd` / `velocity.pvd` when the prompt says `vortex.pvd` | cannot follow a stated file name |
| `Slice.Origin`, `Gradient.ScalarArrayName`, `Gradient.Scalars` | invents ParaView properties |
| fixes the colour range but rewrites the times, names and slice normal | cannot make a minimal edit |

Two of four repairs did fix the target check (`task05` went from `['color']` to `['variable']`), so the
feedback is actionable — the model simply cannot apply it without breaking something else.

**Chose:** one last lever, bounded in time. Ollama's CDN runs at ~50 MB/s from server 2 even though its
general internet is 6 KB/s, so a 70B model is a ~15 minute download rather than hours. Pulling
`llama3.3:70b` and re-running *exactly* the two tests the 32B model failed. Served on two otherwise idle
GPUs with the context reduced to 16k, because 42 GB of weights on a 48 GB card leaves little room for the
KV cache.

**Decision rule fixed in advance:** if 70B clears both tests, run the full 108-run study overnight. If it
does not, stop swapping models and write the report on what is already solid. The deliverables that do
not depend on this: the robustness evaluation, the retrieval-library gap, the captured silent failure,
and the validator design flaws we found and fixed.

---

### 13. Condition B does not merely fail to help — it collapses

B scoring **0/36** is the kind of number that normally means a broken harness, so we checked before
believing it. The prompts were diffed: A and C are byte-identical at 695 bytes, B is 1279 bytes, and the
*only* difference is the appended `Requirements to check:` block — the intended manipulation. Same system
prompt, same retrieval, same model, same ParaView.

The apparatus is sound. The model is what breaks, and it breaks in a specific way:

| Observed in B | Count |
|---|---|
| scripts echoing snippet-library examples verbatim (`SaveScreenshot('/Users/tpeterka/Desktop/...')`) | 10 |
| same leakage in A or C | 0 |
| PNGs produced across the whole condition | 4 (vs 134 in A, 141 in C) |

The copied examples arrive nested inside functions, so `from paraview.simple import *` lands at
non-module level and the script dies at compile time with `SyntaxError: import * only allowed at module
level` — before a single render. This is why B shows 23 runs "without errors" yet fails coverage,
variable and size on all 36: the recorder saw no frames at all.

**Reading:** lengthening the prompt with the checks pushes this model into reproducing its context
instead of writing a script for the task. Checking *after* generation and feeding back a specific repair
works; stating the same requirements up front actively harms. Report B with this mechanism attached —
a bare "0%" invites the reader to assume we broke our own apparatus.

---

### 14. Closing out the study (29 Nov)

**State on arrival.** Slurm queue on server 1 empty; `runs/study70b` holding 36 task directories in each
of the three conditions. The 108-run study had completed unattended at 03:17. Two Ollama servers were
still running on server 2 (`3653` ollama3, 15h42m elapsed; `3659` ollama70, 12h52m) with no job left to
serve, so both were stopped and the shared GPUs released.

**Verifying the result before believing it.** Condition B scoring exactly 0/36 across three checks is the
signature of a broken harness, so the apparatus was audited before the number was written down:

| Check | Finding |
|---|---|
| prompt diff A vs C | byte-identical, 695 B |
| prompt diff A vs B | differs only by the appended requirements block, 1279 B |
| system prompt, retrieval, model, ParaView | identical across conditions |
| snippet-library leakage (`tpeterka` example paths) | B 10 scripts, A 0, C 0 |
| screenshots produced | A 134, B 4, C 141 |
| runs recording no frames | A 9/36, B 29/36, C 7/36 |

The apparatus is sound and B's collapse is model behaviour. Written up as step 13.

**One claim walked back.** The `SyntaxError` from `import *` nested inside a copied function body is real
in B (7 error logs) but is *not* exclusive to it — C has 6 and A none. C meets comparable syntax failures,
repairs them, and still yields 141 images. B's signature is therefore the *combination* of script bloat,
verbatim library leakage and near-total absence of output, not the syntax error alone. The report states
it that way; an overstated mechanism is the kind of thing a reviewer finds and then distrusts the rest.

**Human-audit package.** `build_audit.py` run over `runs/study70b` at 10 per condition, producing 25
stratified entries (satisfied and unsatisfied mixed) in `runs/audit70b`, mirrored locally to
`vis_project/audit70b/`. Only 19 carry a contact sheet: the five sampled B runs rendered nothing at all,
so there is no image to judge. The audit is therefore effectively over A and C, which is where the
precision/recall question actually lives — B's failure needs no human adjudication.

**Report tables and figures, generated from run data rather than transcribed.** `make_tables.py` reads
only the JSON each run already wrote (`check.json`, `result.json`, `records.json`) and emits
`report/tables/tables.md` plus `per_run.csv` with all 108 runs — main comparison, condition-C
decomposition, failed checks by class, per-task breakdown and the cost table. `make_figure.py` builds the
two-row A-versus-C comparison. `figures/fig_task02_A_vs_C.png` is the one to put in the report: the
baseline writes five correctly named, correctly sized images of an empty slice legended 0 to 1 and
reports success, while C after one repair produces the vortex street at the required 0 to 1.62.

**Cost, now that it can be measured.** Condition C averages 3.4 model calls and 203 model-seconds per
run against the baseline's 1.5 and 82 — roughly 2.3x the calls for 2x the compliance. Reported in the
paper rather than left out; it is the first thing a reviewer will ask after seeing the benefit.

**The B-short probe.** The claim "stating requirements makes the model worse" is weaker than it looks: it
could mean requirements are harmful, or merely that *this much extra prompt* is. The distinguishing
experiment is cheap. A fourth condition `explicit_short` carries the same requirements compressed to a
single line — 903 B, between the baseline's 695 and B's 1279 — and is otherwise identical. Code lives in
`snap6` (copied from the frozen `snap5`, which the study ran from and which stays untouched);
`make_prompts.py` gained `explicit_short_lines()` and `run_task.py` a fourth `--cond` value. Launched as
Slurm job 2973 against a freshly resubmitted 70B server (PBS 3660, walltime cut from 16h to 4h since only
about an hour is needed on a shared machine).

If B-short recovers toward the baseline, the finding is that prompt *bulk* triggers context regurgitation
and the explicit requirements themselves are innocent. If it collapses like B, the finding is that
stating requirements is itself harmful to this model. Either way the report says something sharper than
"B did badly".

**Result: it recovers, completely.** 12 runs, finished in 26 minutes.

| | A baseline | B explicit | B-short | C checked |
|---|---|---|---|---|
| Prompt size (bytes) | 695 | 1279 | 903 | 695 |
| Mean generated script (bytes) | 1889 | 3730 | **1910** | 2166 |
| Largest generated script (bytes) | 3945 | 16628 | **2847** | 5452 |
| Scripts copying the snippet library | 0 | 10 | **0** | 0 |
| Error logs with SyntaxError | 0 | 7 | **0** | 6 |
| Executed without error | 97% | 64% | **92%** | 92% |
| Satisfied every requirement | 25% | 0% | 33% | 50% |

Same requirements, one line instead of six, and every symptom of B disappears: script size back to the
baseline's, zero leakage, zero compile failures, execution from 64% back to 92%.

**So the finding is not "requirements hurt" — it is that prompt bulk triggers regurgitation in
`llama3.3:70b`.** Condition B crosses a length threshold the compressed version does not. This sharpens
the case for C rather than weakening it: C attaches the requirements to the *verdict* instead of the
prompt, so it gets the benefit at zero prompt-length cost — its prompt is byte-identical to the baseline.

**Stated honestly in the report:** B-short is one repeat (12 runs) against n=3 (36 runs) elsewhere. Its
33% against the baseline's 25% is inside the noise at that size and is **not** claimed as an improvement.
What is outside the noise is the pathology vanishing: coverage and size failures from 36/36 under B to
1/12 under B-short, leakage from ten scripts to none.

A note for anyone re-running this: `summarize.py` iterates a hard-coded condition list and prints an
empty table for `explicit_short`. Use `make_tables.py runs/study70b runs/report_tables
runs/bshort70b:explicit_short`, which takes extra condition trees as arguments.

---

## Results so far

**Robustness evaluation (no LLM):** the tables in step 7 — a measured sensitivity threshold, two
documented blind spots, zero false alarms across three legitimate implementation styles.

**Instrument verification (fault injection, 78 runs):** 66/66 target faults detected by the expected
check, 0/12 false alarms. Reported as a sanity check on the implementation, not as a finding.

**Baseline reproduction:** 3 of 4 statistics match the published reference exactly; variance differs for
the reason given in step 1. Script generated on the first attempt, zero repairs.

**Main study (A vs B vs C, 12 tasks × 3 repeats = 108 runs):** complete, finished 29 Nov 03:17 on
`llama3.3:70b`. All 36 runs present in every condition.

| Condition | Runs | Ran without errors | Satisfied all checks |
|---|---|---|---|
| A — baseline | 36 | 35 | **9** (25%) |
| B — requirements stated in the prompt | 36 | 23 | **0** (0%) |
| C — validator + repair loop | 36 | 33 | **18** (50%) |

**C doubles the baseline, and the repair loop is responsible for exactly half of it:** 9 of C's 18
successes were already clean on the first pass, the other 9 were repaired into satisfaction by our loop.
This is the headline result and the contribution the proposal promised.

Failed checks by condition — A: variable 27, coverage 14, size 12, colour 10. C: variable 18, coverage 9,
size 9, colour 6 — the same profile as A, uniformly reduced, which is what a repair loop should look like
if it is fixing rather than reshuffling.

**Human audit — the evaluation that cannot be gamed:** package built and waiting on two readers. 25
stratified entries from `runs/study70b`, 19 of them with contact sheets, mirrored locally to
`vis_project/audit70b/`. Two people judge from the images and the request whether each run satisfied it;
comparing with the validator's verdicts gives precision and recall on genuine agent output. The five
sampled condition-B runs produced no images at all, so the audit is effectively over A and C — which is
where the accuracy question actually lives. Tooling: `pilot/build_audit.py`.

**Deliverables generated from the run data, not transcribed:** `report/tables/tables.md` and
`per_run.csv` (all 108 runs), and `report/figures/fig_task02_A_vs_C.png`. The report's results section
and the slide deck have both been rewritten onto n=3.

**Human audit — result.** Two readers, 25 runs, judged independently from the contact sheets and the
requirement alone. **Inter-reviewer agreement 20/20 (100%)** on the runs both scored; agreement with the
validator 95% and 91%. Both disagreements were adjudicated against the run data rather than averaged:

1. `checked/task01_r2` — validator passed it, both readers failed it, and **the readers are right**: all
   checks pass but the slice is outside the camera frustum. A real false pass, landing exactly in the
   geometry blind spot we had already measured. The injected-fault test could never have found this.
2. `checked/task03_r3` — a reader passed it, validator failed it, and **the validator is right**: the
   script applies the Gradient filter to the slice instead of the volume, so the out-of-plane derivative
   terms are missing and the field is not the 3D vorticity magnitude. It looks correct, is labelled
   correctly, and is wrong. Our own thesis, turned on our own evaluation.

After adjudication the validator is wrong on 1 of 25 (96%), and C's 18/36 becomes 17/36 by
human-adjudicated judgement. Also recorded: 7 of 50 judgements were `cannot_tell`, four of them
"cannot distinguish the quantity at this size" — a limit of the 150-pixel contact sheets, not of the
validator.

---

## Alignment with the proposal

Delivered: reproducible baseline · temporal-coverage check · colour-consistency check · feedback to the
agent · 3-attempt repair limit · Vortex Street subset · the 12 specifications · fixed ranges from a
reference script · constant slice/camera/size/naming · faulty-script detection test · all five metrics
instrumented.

**Two honest deviations for the report:**
1. **Model.** Not GPT-4o as ChatVis uses, but a local open model — forced by Gemini's 20/day free quota,
   not by preference.
2. **Repeats.** Restored to 3 once GPU compute became available, and all three completed: the study is
   reported at n=3 (108 runs), not n=1.

---

## Status

- [x] Fork, portability fixes, baseline reproduced (two machines)
- [x] Dataset subset, converter, reference colour ranges
- [x] 12 tasks × 2 prompt styles + specs
- [x] Export recorder, validator, fault injector
- [x] **Validator evaluation: 100% detection, 0% false alarms**
- [x] Condition C (validator → repair loop) implemented
- [x] Server 2 GPU path + three per-GPU model instances, one per condition
- [x] Study v1 (65 runs) — banked as the "library as published" result
- [x] Snippet-library gap found and closed; four apparatus defects fixed
- [x] **Main study 108 runs complete (29 Nov 03:17): A 9/36 · B 0/36 · C 18/36, half of C from repair**
- [x] Condition B's collapse diagnosed as model behaviour, not apparatus (step 13)
- [x] Model servers on server 2 stopped; shared GPUs released
- [x] Human-audit package built (25 entries, 19 with images) — `vis_project/audit70b/`
- [x] Report tables + figures generated from run data — `report/tables/`, `report/figures/`
- [x] Report results section rewritten on n=3 (108 runs)
- [x] **Human audit complete — 100% inter-reviewer agreement; validator correct on 24/25 after adjudication**
- [x] Audit results written into report + experiment log
- [x] All 12 task specifications and requirements recorded in `EXPERIMENT_LOG.md` §9.1
- [x] Report rendered to print-ready `report/REPORT.html` (export to PDF from the browser)
- [x] **B-short extended to n=3 (36 runs): indistinguishable from the baseline, confirming prompt bulk as B's cause**
- [x] Fixed a factual error: task02 has an automatic colour range, so no "required 0-1.62" applies to it
- [x] Author responsibilities aligned with the one-page report
- [x] **B-short probe (12 runs): prompt *bulk*, not the requirements, caused B's collapse** — folded into report + slides
- [x] Slide deck moved to n=3; new `prompt-length` slide carries the B-short control
- [ ] Report PDF (due 29 Nov ~23:00) · slide deck (before the talk)

---

## Commands

```bash
ssh -l rochitc 10.192.12.28                  # server 1 (ParaView, validation)
ssh -l urvashib 10.64.18.69                  # server 2 (GPU model); compute node = 10.64.18.70
sbatch ~/chatvis_work/slurm/study_gpu.sh 3   # the study (Slurm)
squeue -j <id> -h -o %T                      # reliable state (names truncate to 8 chars)
qstat -a                                     # server 2 (PBS)
python3 snap5/ChatVis_timeseries/pilot/summarize.py ~/chatvis_work/runs/study70b   # study summary
python3 make_tables.py runs/study70b runs/report_tables      # report tables + per_run.csv
venv/bin/python make_figure.py runs/study70b task02 fig.png  # A-vs-C comparison figure
venv/bin/python snap5/ChatVis_timeseries/pilot/build_audit.py runs/study70b runs/audit70b 10
sbatch slurm/bshort.sh 1                     # B-short probe (snap6, cond explicit_short)
qsub -l walltime=04:00:00 ~/cv/serve70b.pbs  # server 2: restart the 70B model server
```

## Cautions
- Never commit `.env` or keys. Change the server password shared in chat.
- Do not edit code on a server while a job reads it — use a frozen `snapN/` snapshot.
- Shared machines: schedule via Slurm/PBS, leave GPUs for others, stop model servers when done.
- Do not push or open PRs without asking.
