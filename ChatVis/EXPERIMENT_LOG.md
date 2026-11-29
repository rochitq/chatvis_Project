# Experimental record — Validation and Repair of Time-Series Visualizations in ChatVis

Rochit Chandrakar and Urvashi Bansal. Local record, git-ignored.
Covers every configuration tried, why it was tried, what it produced, and what was concluded.
Last updated: 29 Nov 2026 (study complete, B-short probe run, human audit adjudicated).

---

## 1. Object of study

ChatVis generates a ParaView Python script from a natural-language request and re-prompts the model
whenever the script raises an execution error. The repair loop is therefore driven entirely by text on
standard error. Our hypothesis: a script can exit cleanly and still fail the request, in which case
ChatVis has nothing to react to and reports success.

Verified in source rather than assumed — `ChatVis_agent/run_one.py`:

```
218:  errors = extract_error_messages(result.stderr)
229:  while errors and attempts < 5:
```

A clean exit produces no stderr text, so the loop never executes. This is the gap the project targets.

---

## 2. Hardware and software configurations

| Component | Configuration | Notes |
|---|---|---|
| Server 1 (`10.192.12.28`) | Slurm, ParaView, dataset | executes and validates |
| Server 2 (`10.64.18.69`, compute node `.70`) | PBS, 8 x RTX A6000 48 GB | serves the model |
| Link | SSH tunnel, Ollama bound to localhost | model never exposed |
| ParaView | **5.13.3** (final) and 6.2.0 | see §5 |
| Embedding | all-MiniLM-L6-v2 + FAISS over `operations.json` | ChatVis's own retrieval |

Both servers were briefly unreachable on 29 Nov (campus network); no data lost.

---

## 3. Models tried

| # | Model | Size | Outcome | Why rejected / kept |
|---|---|---|---|---|
| 1 | `gemini-2.5-flash` | API | HTTP 404 | retired for new API users |
| 2 | `gemini-3.8-flash`, `3.7-flash` | API | HTTP 503 | persistently overloaded |
| 3 | `gemini-3.5-flash` | API | worked, then HTTP 429 | **free tier = 20 requests/day**; study needs >100 |
| 4 | `qwen2.5-coder:7b` | 4.7 GB | 0.49 tok/s | NVIDIA driver 535 < 550 required → Vulkan fallback |
| 5 | `qwen2.5-coder:7b`, Ollama v0.9.6 | 4.7 GB | 8.3 tok/s on CPU | hallucinated ParaView API (`PVGeo.read`) |
| 6 | `qwen2.5-coder:14b` | 9 GB | better API use | still invented names (`CreateColorTransferFunction`) |
| 7 | `qwen2.5-coder:32b` | 19 GB | fast on A6000 | **see §6** — could not produce runnable scripts |
| 8 | `llama3.3:70b` (Q4_K_M) | 42 GB | **15.3 tok/s, kept** | passed the gate tests, §8 |

**Download note.** Server 2's general internet runs at ~6 KB/s, but Ollama's CDN reaches ~51 MB/s, which
is why a 42 GB model was a ~15 minute download rather than a day.

### 3.1 Serving configurations for the 70B model

| Config | GPUs | Context | `size_vram` | Speed | Verdict |
|---|---|---|---|---|---|
| 2 instances | 6, 7 | 16384 | ~33 GB of 50 GB | **2.29 tok/s** | two 42 GB models competed for the same free cards; ~18 GB each spilled to system RAM |
| 2 instances | 6, 7 | 8192 | ~33 GB | still slow | context was not the cause |
| 2 instances, UUID-pinned | 6, 7 | 8192 | ~33 GB | still slow | pinning did not prevent the contention |
| **1 instance** | all free | 8192 | **50 GB of 50 GB** | **15.3 tok/s** | **adopted** |

**Conclusion.** Sharding a model across GPUs is not slow; layers resident on the CPU are. One instance
has enough free VRAM to load completely. The cost is that conditions run sequentially
(`OLLAMA_NUM_PARALLEL=1`), which was accepted rather than risk re-introducing the offload.

---

## 4. The dataset

Vortex Street, 102 time steps of AmiraMesh (519 MB). **ParaView has no AmiraMesh reader.** We wrote
`tools/am_to_vti.py`, converting the **14 time steps the tasks require** to VTK ImageData plus a
`vortex.pvd` series (209 MB).

*First conversion produced all-`NaN`* — we had assumed the binary block sat at the end of the file; it
begins immediately after the `@1` marker. Fixed and verified by rendering a visible vortex street.

**Consequence used as a fault class:** the series' 14 time values are **not consecutive**, so a script
selecting time steps by *position* silently produces the wrong frames.

---

## 5. ParaView version

ChatVis's `ChatVis_agent/README.md` targets **ParaView-5.13**. We had built against **6.2.0**.

Errors traced to that mismatch: `MergeMethod`, `SurfaceWithEdgesRepresentation`, `Slice.RegistrationName`.
The first two appear in ChatVis's *own* snippet library, which is how the mismatch was noticed.

| Check | 6.2.0 | 5.13.3 |
|---|---|---|
| Robustness suite reproduces | yes | **yes, identically** |
| Sensitivity threshold | 1.0% | 1.0% |
| Blind spots | 3 | 3 |
| False alarms | 0/30 | 0/30 |

**Conclusion.** The measurement apparatus is version-independent, so results from either version are
comparable. 5.13.3 adopted for the study as the published setup. *However*, moving to 5.13 did **not**
improve agent success (§6.3) — the version mismatch was real but was not the dominant cause of failure.

---

## 6. The 32B model: three fixes and a negative result

### 6.1 A gap in ChatVis's retrieval library

First full study: of 65 runs, **4 executed without error, 0 satisfied**. Error signatures:

| Error | Count |
|---|---|
| `NameError: name 'Vorticity' is not defined` | 96 |
| `NameError: name 'XMLPVDReader' is not defined` | 66 |
| `Could not create a representation object for proxy Calculator` | 31 |

`XMLPVDReader` does not exist. Inspecting the library: of its **124 operations, none opens a data file or
a time series**. It ships readers for XMLPolyData, Exodus, LegacyVTK and IOSS; `PVDReader` appears
nowhere. Retrieval returns `XMLPolyDataReader` as the nearest neighbour and the model extrapolates.

**General point:** when a retrieval library lacks the required operation, retrieval does not abstain — it
supplies a confident wrong neighbour, and a crash-driven repair loop cannot recover because
`name 'X' is not defined` never reveals the correct name.

**Action:** added 5 generic operations (open a file/series, vorticity via Gradient, vector magnitude,
set animation time and save a screenshot, pin a colour range). They name no dataset, time value, colour
range, image size or file name from any task, and the same library serves all three conditions.
Runs preserved as `runs/study_lib_as_published`.

### 6.2 Apparatus defects found before trusting any result

| # | Defect | Effect | Fix |
|---|---|---|---|
| 1 | `data_range` absent when the pipeline is empty | a blank-image run failed `variable` for want of evidence | added an `empty_data` diagnosis naming the file and `OpenDataFile` |
| 2 | reference range looked up by *requested* time | a coverage failure also failed `variable` — double counting | look up by the frame's observed time |
| 3 | three conditions each built the FAISS index concurrently | a script generated at 19:05:18 against an index finished at 19:09:29 | build the index once, serially, before any condition |
| 4 | `_plain()` stripped quotes from both ends | `Grow and update on 'Apply'` mangled | strip only a matching pair |

### 6.3 Results with the 32B model

| Test | ParaView 6.2 | ParaView 5.13 |
|---|---|---|
| Real agent runs, clean execution | 1 of 6 | **0 of 3** |
| Controlled validation-repair | 0 of 4 | 0 of 4 |
| Runs satisfying all requirements | 0 | 0 |

Failure modes, with the library fixed and the version matched:

| Observed | Interpretation |
|---|---|
| reads `vertex.pvd` / `velocity.pvd` when the prompt says `vortex.pvd` | cannot follow a stated file name |
| `Slice.Origin`, `Gradient.ScalarArrayName`, `Gradient.Scalars` | invents ParaView properties |
| fixes the colour range but rewrites times, names and slice normal | cannot make a minimal edit |

**Conclusion.** With `qwen2.5-coder:32b` the dominant failure is crashing, which ChatVis's existing loop
already owns. The hypothesis could not be tested; this motivated the move to a 70B model.

---

## 7. Two design flaws found in our own module

Found by `test_condition_c.py`, which injects a script that **runs cleanly but violates one requirement**
and drives the full repair path — deliberately independent of whether the agent produces a clean script
by luck.

**Flaw 1 — the feedback did not restate the request.** A run failing only `color` came back failing
`coverage, variable, color, size`. Told only which check failed, the model rewrote the script against a
task it had to guess: it dropped the Calculator, changed the slice normal, invented new time values and
file names, and did not fix the range it had been shown.
*Fix:* the feedback restates the original request and says to change only what is needed.

**Flaw 2 — a bad repair could be kept.** The loop accepted whatever the last attempt produced, so
condition C could score worse than the baseline it started from.
*Fix:* `quality()` orders run states; the best is snapshotted and restored, and any attempt that does not
improve is discarded. Condition C can no longer regress.

**Flaw 3 — a crashing repair was thrown away wholesale.** A corrected script with one mistyped property
discarded a repair that had already fixed the requirement.
*Fix:* a corrected script is handed to the agent's own error-repair loop (up to 2 attempts) before being
judged, so the module is measured on whether its feedback was actionable rather than on the model's API
accuracy.

*Also, in our own test code:* three fault names were passed to a builder that does not recognise them,
raising `ValueError` that a `grep` filter swallowed — so one test silently covered only a single fault
class. Fixed by dispatching between both fault builders.

---

## 8. Results

### 8.1 Validator accuracy — fault injection (78 runs, no model)

| Metric | Result |
|---|---|
| False alarms (12 correct scripts) | 0.0% |
| Detection (66 faulty scripts) | 100% |
| Attributed to the correct check | 100% |

Reported as **instrument verification only**. Every injected fault is by construction the negation of a
check we wrote, so a perfect score is the expected outcome, not a finding.

### 8.2 Robustness — the harder evaluation (no model)

*A. Sensitivity.* Colour range offset by a growing fraction:

| Offset | Detected |
|---|---|
| 0.2% | 3/6 |
| 0.5% | 3/6 |
| 1.0% | 6/6 |
| 2.0% | 6/6 |
| 5.0% | 6/6 |

*B. Outside the taxonomy* — real violations with no corresponding check:

| Fault | Detected |
|---|---|
| wrong slice origin | **0/12 — missed** |
| wrong camera | **0/12 — missed** |
| wrong colour map | **0/12 — missed** |

*C. False alarms under implementation diversity:* `correct` 0/12, `equiv_vector_magnitude` 0/6,
`equiv_range_in_loop` 0/12 — **0 of 30**.

*Note:* `wrong_colormap` initially appeared "detected 12/12". Inspection showed the script had **crashed**
— `'Viridis (matplotlib)'` does not exist — so the validator was detecting a crash, not a colour map.
**Rule adopted: never report a detection without checking the reason for it.**

### 8.3 Feedback-generator coverage (66 runs, no model)

Every detected fault must yield a message naming the requirement, the observation, a concrete fix, and
restating the request.

| Fault class | Complete messages |
|---|---|
| `skip_last_time` | 12/12 |
| `wrong_time` | 12/12 |
| `by_position` | 12/12 |
| `wrong_variable` | 12/12 |
| `drift_range` | 6/6 |
| `wrong_size` | 12/12 |
| **Total** | **66/66** |

An implementation-correctness check — the deterministic equivalent of a unit test. A perfect score is
expected and is **not** evidence that a model can act on the messages.

### 8.4 Gate tests — 32B versus 70B

| Test | `qwen2.5-coder:32b` | `llama3.3:70b` |
|---|---|---|
| Controlled repair, colour range | 0/4 | **2/2 repaired** |
| Agent run executing cleanly | rare (1/6, then 0/3) | **observed** |
| Condition C firing on a real run | never | **fired** |

**The decisive observation.** `baseline/task01` under the 70B:

```
attempt 0: rc=0 errors=0
DONE ran=True satisfied=False failed=['variable', 'color']
```

A script that ran cleanly on the first attempt and still failed two requirements — the silent failure the
project is about, observed in a real agent run rather than an injected fault.

**Condition C on the same task** (identical prompt to baseline; only the repair loop differs):

| Stage | Failed checks |
|---|---|
| Before repair | `coverage, variable, color` (3) |
| After repair 1 | `variable, color` (2) — coverage fixed, `kept=True` |
| Repairs 2, 3 | no improvement, **discarded** |

The mechanism works end to end. **But baseline on the same task also finished at 2 failed checks**, so at
n=1 condition C ends level, not ahead. This is why the design calls for 12 tasks x 3 repeats.

*Unexpected:* `explicit/task01` finished with **4** failed checks against baseline's 2 — the explicit
prompt made the output worse. If it holds across the study, it shows prompt engineering is not a free
substitute for checking, which is exactly what the control condition exists to test.

*Also observed:* `task07` (vorticity) failed all 5 repairs on a plain Python `SyntaxError`
(`Show(calc, view=None, 'GeometryRepresentation')`). ChatVis's loop received the exact traceback and
still could not fix it.

### 8.5 Two failure modes of the published repair loop, observed during the study

**(a) The error-repair loop has a fixed point.** `explicit/task01` produced a script with
`from paraview.simple import *` inside a function body:

```
SyntaxError: import * only allowed at module level
```

Attempts 1 and 2 are **byte-identical** (md5 `dc383196...`) and fail with the same message. Given the
exact error text, the loop regenerates the exact same code. Those attempts carry no information, and the
loop cannot escape. Together with §6.1 (`name 'X' is not defined` never revealing the right name), this
shows the crash-driven loop failing on the error class it was built for.

**(b) The explicit prompt causes runaway generation.** Adding the "Requirements to check" block makes the
model emit far longer scripts:

| Condition | Generated script | Time per model call |
|---|---|---|
| `baseline` | 1,898 B | 45-58 s |
| `explicit` | 9,155 B then 14,078 B | ~270 s |

A 7x larger script at ~15 tok/s costs ~4.5 minutes per attempt, so a task that exhausts its six attempts
costs ~27 minutes. This is genuine behaviour of the explicit condition and was **not** mitigated (for
example by capping generation length), because doing so would alter the control condition mid-experiment
and flatter the comparison our own module is measured against.

Consequence for the design: the three conditions have very different costs per task
(`baseline` ~22 min per 12 tasks, `explicit` ~5.4 h projected), which is why the number of repeats was
decided from measured pace rather than fixed in advance.

### 8.6 Main study — complete

12 tasks x 3 conditions x 3 repeats = 108 runs, `llama3.3:70b`, ParaView 5.13.3, snap5.
Repeats are the outer loop so an interruption still leaves a balanced set.
Started 28 Nov 21:31, finished 29 Nov 03:17, unattended.

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | **23 / 36 (64%)** | **15 / 36 (42%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | **18 / 36 (50%)** |
| Produced no frames at all | 9 / 36 | 29 / 36 | 7 / 36 |

**Condition C decomposition:** 9 satisfied on first generation, 9 repaired into compliance by the
validation loop, 18 still failing. The module is responsible for the difference between 9 and 18.

**Failed checks by class** — C is A's profile uniformly reduced, which is what distinguishes repair
from reshuffling:

| Condition | coverage | variable | colour | size |
|---|---|---|---|---|
| A `baseline` | 14 | 27 | 10 | 12 |
| B `explicit` | 36 | 36 | 18 | 36 |
| C `checked` | 9 | 18 | 6 | 9 |

**Cost of the module:**

| Condition | Model calls (mean) | Model seconds (mean) | Wall seconds (mean) |
|---|---|---|---|
| A `baseline` | 1.5 | 82 | 88 |
| B `explicit` | 2.5 | 283 | 288 |
| C `checked` | 3.4 | 203 | 215 |

Roughly 2.3x the calls for 2x the compliance.

### 8.7 Why condition B collapsed — verified, not assumed

0/36 across three checks is the signature of a broken harness, so the apparatus was audited before the
number was accepted. Prompts: A and C byte-identical at 695 B; B differs *only* by the appended
requirements block at 1279 B. Same system prompt, retrieval library, model and ParaView.

The cause is **context regurgitation**: the longer prompt pushes the model into reproducing its own
snippet library instead of writing code. Ten of B's scripts contain the library's example paths verbatim
(`SaveScreenshot('/Users/tpeterka/Desktop/...')`), against none in A or C. The copied examples arrive
nested inside function bodies, so `from paraview.simple import *` lands at non-module level and the
script never compiles.

Recorded for accuracy: `SyntaxError` is **not** unique to B (B 7 error logs, C 6, A 0). C meets
comparable syntax failures, repairs them, and still produces 141 images against B's 4. B's signature is
the *combination* of bloat, verbatim leakage and absent output — not the syntax error alone.

### 8.8 B-short — separating the requirements from the prompt bulk (n=3)

"Requirements make the model worse" admits two readings — requirements are harmful, or *this much extra
prompt* is — and they give opposite advice to anyone building on this. Condition `explicit_short` carries
the same requirements compressed to one line (903 B, between A's 695 and B's 1279), everything else
identical. Code in `snap6`; `snap5` left untouched because the main study ran from it.

| | A `baseline` | B `explicit` | B-short | C `checked` |
|---|---|---|---|---|
| Prompt size (bytes) | 695 | 1279 | 903 | 695 |
| Mean generated script (bytes) | 1889 | 3730 | **1825** | 2166 |
| Largest generated script (bytes) | 3945 | 16628 | **2847** | 5452 |
| Scripts copying the snippet library | 0 | 10 | **0** | 0 |
| Error logs with `SyntaxError` | 0 | 7 | **0** | 6 |
| Screenshots produced | 134 | 4 | **134** | 141 |
| Executed without error | 97% | 64% | **94%** | 92% |
| Satisfied every requirement | 25% | 0% | 28% | 50% |
| Failed checks (cov/var/col/size) | 14/27/10/12 | 36/36/18/36 | **11/26/7/11** | 9/18/6/9 |

At equal sample size B-short is **indistinguishable from the baseline on every axis**: 10/36 satisfied
against 9/36, exactly 134 screenshots in both, mean script size 1825 against 1889, failed-check profile
11/26/7/11 against 14/27/10/12. Every symptom of B is absent.

**The finding is therefore about prompt length, not about stating requirements.** This strengthens the
case for C rather than weakening it: C attaches the requirements to the *verdict* instead of the prompt,
so it pays no prompt-length cost — its prompt is byte-identical to the baseline's.

We do not claim B-short beats the baseline; 10/36 against 9/36 is noise. The claim is stronger and
simpler: it is *the same* as the baseline, which is what isolates prompt bulk as the cause of B.

Runs: Slurm 2973 (repeat 1, 12 runs, 26 min) and Slurm 2974 (repeats 2-3, 24 runs, ~42 min), both
against the 70B server under PBS 3660.

### 8.9 Human audit — the evaluation that cannot be gamed

Every number above comes from our own validator, so its agreement with a human reader is itself a
quantity to be measured. The injected-fault test cannot supply it: there the faults are by construction
the negation of the checks, so perfect detection is guaranteed by design rather than earned.

25 runs sampled stratified across satisfied/unsatisfied verdicts (`pilot/build_audit.py`), each rendered
as a contact sheet beside the requirement in plain words. Two readers judged independently from the
images and the request alone, with `cannot_tell` available and excluded from the scoring rather than
folded into either verdict.

| | Rochit | Urvashi |
|---|---|---|
| Judged / abstained | 25 / 5 | 25 / 2 |
| Scored | 20 | 23 |
| Raw agreement with validator | 19/20 (95%) | 21/23 (91%) |
| Validator precision | 88% | 90% |
| Validator recall | 100% | 90% |

**Inter-reviewer agreement: 20 of 20 (100%)** on the runs both scored.

Only five of the 25 sampled runs carried a contact sheet from condition B: the rest rendered nothing at
all. A human cannot adjudicate output that does not exist, so the audit is effectively over A and C,
which is where the accuracy question arises.

**The two disagreements, adjudicated against the run data.** Both were investigated rather than averaged
away, and they point in opposite directions:

1. **`checked/task01_r2` — both readers say fail, validator says pass. The readers are right.**
   The recorder observed 5 frames, array `velocity_magnitude`, LUT pinned to 0–1.62, non-zero data
   ranges (0–1.61, 0–1.50, 0–1.44) and correct sizes, so every check passes. The images show only
   background and a colour bar: the slice is not in frame. This is exactly the blind spot measured in
   §8.2B — geometry and camera are not validated — now confirmed **on genuine agent output**, which the
   injected-fault test could never do. A real false pass.

2. **`checked/task03_r3` — Urvashi says pass, validator says fail. The validator is right.**
   The array is named `vorticity_magnitude`, the LUT is correctly pinned to 0–9.29 and the colour bar
   reads "Vorticity Magnitude", so it looks correct. The per-frame data ranges do not match the
   reference: 8.80 observed against 9.29 expected at t=0, and 8.53 against 7.80 at t=1 — inconsistent in
   direction, which indicates a different computation rather than a different field. The generated
   script confirms it: `Gradient(Input=slice1)` **slices first and takes the gradient on the 2D slice**,
   losing the out-of-plane derivatives, where the reference computes the gradient on the 3D volume and
   slices afterwards. The displayed field is not the vorticity magnitude of the 3D velocity field.
   Rochit abstained on this run for precisely the right reason — the quantity cannot be confirmed by eye.

**Conclusion.** After adjudication the validator is wrong on **1 of 25 audited runs (96% correct)**, and
its single error falls inside the blind spot already documented rather than being an unknown defect.
Disagreement 2 is the project's own thesis turned on its authors: a script that runs cleanly, labels
itself correctly, looks right to an experienced reader, and still does not satisfy the request. The
human eye passed it; the numeric check caught it.

**Consequences recorded honestly.** Condition C's 18/36 contains one false pass, so by human-adjudicated
judgement it is 17/36. And 7 of 50 reader-judgements were `cannot_tell`, four of them some form of
"cannot distinguish vorticity from velocity at this size" — a limitation of the 150-pixel contact sheets,
not of the validator, and fixable by regenerating the sheets larger.

---

## 9. Experimental design

**Tasks.** 12 specifications, 3 x 2 x 2: time selection (early 0-4 / middle 45-49 / sparse 0,25,50,75,100)
x displayed quantity (velocity / vorticity magnitude) x colour policy (fixed / automatic).
Verified: 6 fixed and 6 automatic, 6 velocity and 6 vorticity, 12 distinct file-name sets, all 800x400,
constant slice and camera. Fixed colour ranges computed from the data by a reference script **before the
prompts were finalised** — all 6 verified against the data with 0 mismatches.

### 9.1 The twelve tasks in full

Generated from `ChatVis_timeseries/tasks/taskNN/spec.json` — the same files the validator reads,
so this table cannot drift from what was actually checked.

| Task | Time set | Time values | Quantity | Colour policy | Fixed range | Size |
|---|---|---|---|---|---|---|
| `task01` | early | 0, 1, 2, 3, 4 | velocity magnitude | fixed | 0 - 1.62 | 800x400 |
| `task02` | early | 0, 1, 2, 3, 4 | velocity magnitude | automatic | n/a (auto) | 800x400 |
| `task03` | early | 0, 1, 2, 3, 4 | vorticity magnitude | fixed | 0 - 9.29 | 800x400 |
| `task04` | early | 0, 1, 2, 3, 4 | vorticity magnitude | automatic | n/a (auto) | 800x400 |
| `task05` | middle | 45, 46, 47, 48, 49 | velocity magnitude | fixed | 0 - 1.4 | 800x400 |
| `task06` | middle | 45, 46, 47, 48, 49 | velocity magnitude | automatic | n/a (auto) | 800x400 |
| `task07` | middle | 45, 46, 47, 48, 49 | vorticity magnitude | fixed | 0 - 7.25 | 800x400 |
| `task08` | middle | 45, 46, 47, 48, 49 | vorticity magnitude | automatic | n/a (auto) | 800x400 |
| `task09` | sparse | 0, 25, 50, 75, 100 | velocity magnitude | fixed | 0 - 1.62 | 800x400 |
| `task10` | sparse | 0, 25, 50, 75, 100 | velocity magnitude | automatic | n/a (auto) | 800x400 |
| `task11` | sparse | 0, 25, 50, 75, 100 | vorticity magnitude | fixed | 0 - 9.29 | 800x400 |
| `task12` | sparse | 0, 25, 50, 75, 100 | vorticity magnitude | automatic | n/a (auto) | 800x400 |

All twelve share a slice at origin (4, 0, 3) with normal (0, 0, 1), a +Z camera, an 800x400
image and the naming convention `taskNN-tTTT.png`. The time values in `vortex.pvd` are the
original time-step indices and are **not** consecutive, so a script that selects steps by
position rather than by value produces the wrong times on the sparse tasks.

**The requirement each run is judged against:**

- **`task01`** — show velocity magnitude on the slice at time values 0, 1, 2, 3, 4, one 800x400 image each, named `task01-t000.png`, `task01-t001.png`, `task01-t002.png`, `task01-t003.png`, `task01-t004.png`; one fixed colour range 0 to 1.62 shared by every frame.
- **`task02`** — show velocity magnitude on the slice at time values 0, 1, 2, 3, 4, one 800x400 image each, named `task02-t000.png`, `task02-t001.png`, `task02-t002.png`, `task02-t003.png`, `task02-t004.png`; colour range may rescale per frame (permitted, and never flagged).
- **`task03`** — show vorticity magnitude on the slice at time values 0, 1, 2, 3, 4, one 800x400 image each, named `task03-t000.png`, `task03-t001.png`, `task03-t002.png`, `task03-t003.png`, `task03-t004.png`; one fixed colour range 0 to 9.29 shared by every frame.
- **`task04`** — show vorticity magnitude on the slice at time values 0, 1, 2, 3, 4, one 800x400 image each, named `task04-t000.png`, `task04-t001.png`, `task04-t002.png`, `task04-t003.png`, `task04-t004.png`; colour range may rescale per frame (permitted, and never flagged).
- **`task05`** — show velocity magnitude on the slice at time values 45, 46, 47, 48, 49, one 800x400 image each, named `task05-t045.png`, `task05-t046.png`, `task05-t047.png`, `task05-t048.png`, `task05-t049.png`; one fixed colour range 0 to 1.4 shared by every frame.
- **`task06`** — show velocity magnitude on the slice at time values 45, 46, 47, 48, 49, one 800x400 image each, named `task06-t045.png`, `task06-t046.png`, `task06-t047.png`, `task06-t048.png`, `task06-t049.png`; colour range may rescale per frame (permitted, and never flagged).
- **`task07`** — show vorticity magnitude on the slice at time values 45, 46, 47, 48, 49, one 800x400 image each, named `task07-t045.png`, `task07-t046.png`, `task07-t047.png`, `task07-t048.png`, `task07-t049.png`; one fixed colour range 0 to 7.25 shared by every frame.
- **`task08`** — show vorticity magnitude on the slice at time values 45, 46, 47, 48, 49, one 800x400 image each, named `task08-t045.png`, `task08-t046.png`, `task08-t047.png`, `task08-t048.png`, `task08-t049.png`; colour range may rescale per frame (permitted, and never flagged).
- **`task09`** — show velocity magnitude on the slice at time values 0, 25, 50, 75, 100, one 800x400 image each, named `task09-t000.png`, `task09-t025.png`, `task09-t050.png`, `task09-t075.png`, `task09-t100.png`; one fixed colour range 0 to 1.62 shared by every frame.
- **`task10`** — show velocity magnitude on the slice at time values 0, 25, 50, 75, 100, one 800x400 image each, named `task10-t000.png`, `task10-t025.png`, `task10-t050.png`, `task10-t075.png`, `task10-t100.png`; colour range may rescale per frame (permitted, and never flagged).
- **`task11`** — show vorticity magnitude on the slice at time values 0, 25, 50, 75, 100, one 800x400 image each, named `task11-t000.png`, `task11-t025.png`, `task11-t050.png`, `task11-t075.png`, `task11-t100.png`; one fixed colour range 0 to 9.29 shared by every frame.
- **`task12`** — show vorticity magnitude on the slice at time values 0, 25, 50, 75, 100, one 800x400 image each, named `task12-t000.png`, `task12-t025.png`, `task12-t050.png`, `task12-t075.png`, `task12-t100.png`; colour range may rescale per frame (permitted, and never flagged).

**Design balance.** 6 fixed-range and 6 automatic-range; 6 velocity and 6 vorticity; 12 distinct file-name sets.
The automatic-range tasks are the controls for the colour check: a drifting range is legitimate
there and must never be reported as a failure. That is where the zero false-alarm rate comes from.

**Conditions.**

| Condition | Prompt | Repair loop |
|---|---|---|
| A `baseline` | `full_prompt.txt` | error repair only (ChatVis as published) |
| B `explicit` | `explicit_prompt.txt` (adds a requirements block) | error repair only |
| C `checked` | **identical to A** | error repair + validation repair (ours) |
| B-short `explicit_short` | `explicit_short_prompt.txt` (same requirements, one line) | error repair only |

A and C use byte-identical prompts, so any gain from C cannot be attributed to wording. B isolates
prompt engineering separately.

**Controls.** The 6 automatic-range tasks are controls: a changing colour range is permitted there and
must never be flagged. The sparse-step tasks test that time steps are selected by *value*, not position.

**Metrics.** Requirement satisfaction, runs executing without error, runs executing cleanly yet failing a
requirement, validation repairs that converted a failing run into a satisfying one, false alarms, model
calls, runtime. Each run also writes a provenance record (`records.json`, `check.json`).

---

## 10. What the validator does and does not check

**Checks:** temporal coverage (time values, order, file names, files present); displayed quantity
(by comparing the coloured scalar's **data range** against a reference computed from the data, never by
trusting array names); colour policy (fixed range respected in every frame); image size (from the PNG
header, independent of what the script claims).

**Does not check:** slice geometry, camera direction, colour-map identity — measured and reported as
blind spots in §8.2B rather than left unstated.

---

## 11. Methodological rules adopted

1. Compare against **stated requirements**, never against reference outputs — reference numbers carry
   their own quirks (the benchmark's variance differs from ours for a documented reason).
2. **Never trust the apparatus** until tested against known ground truth.
3. **Never report a detection without checking the reason for it** (the `wrong_colormap` crash).
4. **Validate on one task before launching a fleet of runs.**
5. **Never edit code while a job is reading it** — frozen snapshots `snap3`, `snap4`, `snap5`.
6. **Match the published environment** before concluding anything about the method.
7. A perfect score is a reason for suspicion, not satisfaction — report what it does and does not show.

---

## 12. Honest deviations from the proposal

1. **Model.** Not the GPT-class model ChatVis uses, but a local open-weight model, forced by the free
   API quota of 20 requests/day against a requirement of more than one hundred. Model capability
   materially affects the result: with a weaker model, failures are dominated by crashes, which the
   existing loop already handles.
2. **Library.** Five generic operations added to ChatVis's snippet library because the published library
   cannot open a time series at all. Applied identically to all three conditions.
3. **ParaView.** 5.13.3 as the published setup, after initially using 6.2.0.
