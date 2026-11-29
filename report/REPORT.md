# Validation and Repair of Time-Series Visualizations in ChatVis

**Rochit Chandrakar and Urvashi Bansal**

## Problem statement

ChatVis translates a natural-language request into a ParaView Python script and repairs that script
whenever it raises an execution error. The repair loop is therefore driven entirely by crashes. A script
can execute cleanly and still fail the user's request: it may export fewer frames than the number of time
steps asked for, colour the frames by a different variable than the one named, or let the colour range
rescale between frames so that one colour denotes different physical values in different images, which
makes the frames impossible to compare over time. Such a run produces no error message, so ChatVis has
nothing to react to and reports success. We add a validation and repair module that checks the stated
*requirements* of a time-series request — temporal coverage and colour consistency — and, when a check
fails, reports the specific failure back to the agent so that it can revise and rerun the script. We
treat the existence of these failures as a hypothesis to be tested rather than assumed, and we measure
the module against an explicit prompt-engineering control so that any benefit cannot be attributed to
clearer wording alone.

## References to related work

1. T. Peterka, S. Mahadevan, et al., "ChatVis: Large Language Model Agent for Generating Scientific
   Visualizations," arXiv:2507.23096, 2025. https://arxiv.org/abs/2507.23096
2. ChatVis agent and benchmark source code. https://github.com/tpeterka/ChatVis
3. S. Camarri, M.-V. Salvetti, M. Buffoni and A. Iollo, "Simulation of the three-dimensional flow around
   a square cylinder between parallel walls at moderate Reynolds numbers," XVII Congresso di Meccanica
   Teorica ed Applicata, Firenze, 11–15 September 2005.
4. T. Weinkauf, "3D Flow Around a Confined Square Cylinder" (uniformly resampled dataset).
   https://www.csc.kth.se/~weinkauf/notes/squarecylinder.html
5. K. Ai, H. Miao, K. Tang, N. Gorski, J. Sun, G. Liu, H. I. Ingólfsson, D. Lenz, H. Guo, H. Yu,
   T. Leburu, M. Molash, B. Wang, T. Peterka, C. Wang and S. Liu, "SciVisAgentBench: A Benchmark for
   Evaluating Scientific Data Analysis and Visualization Agents," arXiv:2603.29139, 2026 (IEEE VIS 2026).
   https://scivisagentbench.github.io/
6. J. Ahrens, B. Geveci and C. Law, "ParaView: An End-User Tool for Large Data Visualization,"
   The Visualization Handbook, Elsevier, 2005.

**Positioning against related work.** Our proposal noted that an originality claim requires comparison
with contemporary scientific-visualization agent research, so we situate the module against
SciVisAgentBench [5], the closest such work — it shares an author with ChatVis and uses ChatVis itself as
one of its five task suites. The two efforts are complementary rather than overlapping, and differ in
three ways that matter here.

*What is examined.* SciVisAgentBench is outcome-based and treats the agent as a black box: a multimodal
model judges the final rendered image against a ground-truth image and expert rubrics, supported by image
metrics (PSNR, SSIM, LPIPS), code checkers and case-specific evaluators. We do not compare images at all.
We instrument ParaView at the moment each screenshot is written and record what was actually on screen —
the animation time, the coloured array, the colour-map range, the data range of that array and the
resolution — then compare those observations against the request. This catches failures an image
comparison is poorly suited to, such as a colour range that drifts between frames, and it attributes a
failure to a specific requirement rather than to a similarity score.

*What happens to the verdict.* SciVisAgentBench verifies outputs after the fact and does not return its
findings to the agent; the paper also states that process-based evaluation is not yet realised there. In
our work the verdict is the input to a repair loop: a failed check is converted into a specific
instruction and sent back to the agent, which is the contribution we set out to test.

*Temporal coverage.* Time-varying data is a small part of that benchmark — on the order of seven of its
roughly one hundred cases — and its evaluators are generic rather than temporal. Our 12 specifications
are entirely temporal and are designed so that the sparse-step tasks fail for a script that selects time
steps by position instead of by value.

We therefore do not claim to have built a broader or better benchmark. The claim is narrower and testable:
requirement-level validation of time-series outputs, obtained by runtime instrumentation rather than image
comparison, and used to drive repair rather than only to score.

## Work completed

- Reproduced the published ChatVis baseline on the `time-varying` benchmark case; three of its four
  reported statistics match the reference exactly.
- Made the agent cross-platform (Windows `pvpython` path, `shutil.move` in place of `mv`, UTF-8 file
  decoding), documenting four setup defects that prevented the published code from running on Windows.
- Built a data pipeline for the Vortex Street dataset: ParaView provides no AmiraMesh reader, so we wrote
  a converter producing VTK ImageData plus a `.pvd` time series, using the 14 time steps the tasks require.
- Specified the 12 tasks as a 3x2x2 design (time selection x displayed quantity x colour policy) with a
  constant slice, camera, image size and file-naming convention, and computed the fixed colour ranges from
  the data with a reference script before finalising the prompts.
- Implemented an **export recorder** that wraps ParaView's screenshot calls and records, for every saved
  image, the animation time, the coloured array, the colour-map range, the actual data range and the image
  resolution, while executing the generated script unmodified.
- Implemented a **deterministic validator** checking temporal coverage, displayed quantity, colour policy
  and image size. The displayed quantity is identified by comparing the data range against a reference
  computed from the data, not by trusting array names.
- Implemented the **validation and repair loop** (condition C): a failed check is converted into a specific,
  actionable message naming the requirement, the observation and the fix, limited to three attempts.
- Built a fault injector producing six classes of deliberately faulty scripts, and an evaluation harness
  that scores the validator against known ground truth without using a language model, together with a
  robustness evaluation that measures the detection threshold, probes faults outside the fault taxonomy,
  and tests for false alarms on correct scripts written in different styles.
- Diagnosed and repaired a gap in the agent's retrieval library that prevented it from reading the
  dataset at all (below), and corrected four defects in our own measurement apparatus.
- Built the three-condition experiment harness — baseline, explicit prompt, and baseline plus our module —
  which runs the 12 tasks with repeats under one model and dataset and records, per run, requirement
  satisfaction, error repairs, validation repairs, false alarms, runtime and model calls. Every run also
  writes a per-run provenance record (`records.json` with the observed time, array, colour range, data
  range and resolution of every exported image, and `check.json` with the verdict of every check).
- Ran the full study to completion at three repeats — 12 tasks x 3 repeats x 3 conditions = **108 runs**
  on `llama3.3:70b` — and generated every table and figure in this report directly from the per-run JSON
  rather than transcribing numbers by hand, so the reported values and the stored evidence cannot drift
  apart.
- Built a **human-audit package**: a stratified sample of completed runs, each rendered as a contact
  sheet of its exported frames beside the requirement in plain words, so that a person can judge
  satisfaction independently of the validator and give precision and recall on genuine agent output.

## Results and evaluation

**Validator accuracy (78 runs, no language model involved).** Correct and deliberately faulty scripts were
executed through the recorder and judged by the validator, with ground truth known by construction.

| Metric | Result |
|---|---|
| False-alarm rate (12 correct scripts) | 0.0% (0 of 12) |
| Detection rate (66 faulty scripts) | 100% (66 of 66) |
| Failure attributed to the correct check | 100% (66 of 66) |

Detection by fault class: missing final frame 12/12; wrong time value 12/12; time steps selected by
position rather than by value 12/12; wrong displayed variable 12/12; colour range drifting when a fixed
range was requested 6/6 (this fault applies only to the six fixed-range tasks); wrong image size 12/12.
Critically, the six automatic-range tasks act as controls: a changing colour range there is permitted and
was never reported as a failure, which is the source of the zero false-alarm rate.

**Robustness of the validator.** A detection rate of 100% against faults that are, by construction, the
negation of the checks we wrote shows only that the checks are implemented correctly. We therefore ran a
second evaluation designed to find the module's limits.

*Sensitivity.* The fixed colour range was offset by a growing fraction of its span. Errors of 1% or more
were detected in every fixed-range task; errors of 0.2% and 0.5% were detected in only half of them. The
colour check has a tolerance, and therefore a threshold, which we report rather than claim perfect
discrimination.

*Faults outside the taxonomy.* Three real violations of the request for which we deliberately wrote no
check — a displaced slice plane, a reversed camera direction and a substituted colour map — were **not
detected in any task**. These are the honest limits of the module: it validates temporal coverage,
displayed quantity, colour policy and image size, and it does not validate geometry or colour-map choice.

*False alarms.* Correct scripts written differently from our reference — colouring the vector array with
`VectorMode='Magnitude'` instead of a Calculator, and setting the fixed range inside the frame loop
rather than before it — produced **no false alarms**. This is the meaningful false-alarm test, because
an agent produces this variety naturally.

**Feedback-generator coverage (66 runs, no language model involved).** The validator produces a verdict;
the repair loop needs an *instruction*. We therefore check the generator itself: for every injected fault
across all 12 tasks, the faulty script is executed, the validator judges it, and the resulting message is
tested for the four properties the module claims to provide — it names the requirement, states what the
run actually did, gives a concrete fix (a ParaView call or value to change), and restates the original
request.

| Fault class | Messages with all four properties |
|---|---|
| `skip_last_time` | 12 / 12 |
| `wrong_time` | 12 / 12 |
| `by_position` | 12 / 12 |
| `wrong_variable` | 12 / 12 |
| `drift_range` | 6 / 6 (fixed-range tasks only) |
| `wrong_size` | 12 / 12 |
| **Total** | **66 / 66** |

This score is perfect because it is an implementation-correctness check — the deterministic equivalent of
a unit test — and a perfect score is the expected outcome rather than a finding. It establishes only that
the generator covers every fault class it is supposed to cover and never emits a verdict without an
accompanying instruction. It says nothing about whether a model can act on those messages; that is
measured separately, with a language model, and the result there is markedly worse. We report the two
apart deliberately, because conflating them would credit the module for the model's behaviour.

The restatement property is included because its absence was a real defect. An earlier version named only
the failed check, and the model, having to guess the rest of the task, rewrote the script — dropping the
derived quantity, altering the slice normal and inventing new time values and file names — while fixing
the one failure it had been shown. A run that failed a single check came back failing all four.

**A gap in the agent's retrieval library.** Our first full study run produced almost nothing: of 65 runs,
4 executed without error and none satisfied its requirements. Rather than attribute this to model
capability we tallied the error signatures, and found 66 occurrences of
`NameError: name 'XMLPVDReader' is not defined`. No such class exists in ParaView. Inspecting the
agent's snippet library showed why: of its 124 operations, **none opens a data file or a time series** —
it provides readers for XMLPolyData, Exodus, LegacyVTK and IOSS, and the string `PVDReader` does not
appear anywhere. Asked to read a `.pvd` series, retrieval returns `XMLPolyDataReader` as the nearest
neighbour and the model extrapolates a plausible but non-existent name.

This is a general property worth stating: when a retrieval library lacks the required operation,
retrieval does not abstain — it supplies a confident wrong neighbour. The agent's error-repair loop
cannot recover, because `name 'X' is not defined` does not reveal the correct name; the loop exhausted
all five attempts in most runs. ChatVis's existing mechanism therefore fails even on the error class it
was built to handle. We added five generic ParaView operations to the library — opening a file or
series, vorticity via the Gradient filter, vector magnitude, setting the animation time and saving a
screenshot, and pinning a colour range. These name no dataset, time value, colour range, image size or
file name used in any task, and the same library serves all three conditions.

**Does ChatVis already detect and repair these failures?** This was the question put to us in the
feedback on our proposal, and it determines whether the module is needed at all. It is answered
experimentally, not assumed. ChatVis's repair loop is triggered only by text written to standard error:
it extracts error messages from the failed run and re-prompts with them. A run that exits with status 0
produces no such text, so the loop does not execute, regardless of whether the output satisfies the
request. We observed this directly in our own runs, including the blank-image case below, where the agent
completed, reported success, and left five incorrect images on disk. ChatVis therefore does not detect
requirement failures in cleanly executing scripts, and the Plan B described in our feedback response —
building the checks as a deterministic validator in their own right, scored by detection rate and
false-alarm rate on faulty and correct scripts — was not needed as a substitute, although it is exactly
the evaluation reported above and is independent of any language model.

**A silent failure observed in practice.** One generated script called
`XMLPolyDataReader(FileName=['Vortex.pvd'])` — the wrong reader class and the wrong capitalisation.
ParaView constructs reader proxies lazily, so no exception was raised: the script exited successfully,
wrote the five requested screenshots at the requested resolution with the requested file names, and the
images were blank. ChatVis has nothing to react to and would report success. Our validator rejected the
run because the array being coloured carried no data at any frame. This is a concrete instance of the
failure mode that motivates the project.

**Agent comparison (12 tasks x 3 repeats = 108 runs, three conditions).** Each task was run three times
under each of three conditions with an identical model (`llama3.3:70b`), identical retrieval library and
identical ParaView version. **A** `baseline` is ChatVis as published. **B** `explicit` adds the
requirements to the prompt as instructions, testing whether prompting alone suffices. **C** `checked`
uses our validation and repair module, with a prompt byte-identical to A — so any difference between A
and C is attributable to the module alone and not to wording. The three conditions ran sequentially
against a single resident model instance, so no condition was advantaged by contention.

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | **23 / 36 (64%)** | **15 / 36 (42%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | **18 / 36 (50%)** |
| Produced no frames at all | 9 / 36 | 29 / 36 | 7 / 36 |

The central observation is row two. In the published system, **26 of 36 runs exited with status 0,
reported success, and produced output that did not satisfy the request** — precisely the failures no
existing mechanism detects. At three repeats this is a rate, not an anecdote: 72% of runs under an
unmodified, capable agent silently failed.

Condition C decomposes as: **9 runs satisfied every requirement on the first generation, and 9 further
runs were repaired into compliance by the validation loop.** The module is therefore responsible for the
difference between 9 and 18 — it exactly doubles the compliance rate, from 25% to 50%. Pairing runs by task and repeat, condition C satisfied **13 runs that A failed** and **failed 4 that A satisfied** (exact McNemar test on the 17 discordant pairs, two-sided *p* = 0.049). The gain is therefore real but not overwhelming, and the four regressions are the failure mode the keep-best guard limits without eliminating. The remaining 18
failures are the honest measure of its ceiling: detection does not guarantee that the model can act on
the instruction.

The per-check breakdown shows the module reducing every failure class rather than trading one for
another, which is what distinguishes repair from reshuffling:

| Condition | coverage | variable | color | size |
|---|---|---|---|---|
| A `baseline` | 14 | 27 | 10 | 12 |
| B `explicit` | 36 | 36 | 18 | 36 |
| C `checked` | 9 | 18 | 6 | 9 |

Condition C's profile is condition A's, uniformly reduced by roughly a third in each class.

**The cost of the module.** Validation and repair are not free, and we report the price rather than only
the benefit:

| Condition | Model calls (mean) | Model seconds (mean) | Wall seconds (mean) |
|---|---|---|---|
| A `baseline` | 1.5 | 82 | 88 |
| B `explicit` | 2.5 | 283 | 288 |
| C `checked` | 3.4 | 203 | 215 |

Condition C costs roughly 2.3x the model calls and 2.5x the model time of the baseline, in exchange for
doubling the rate of runs that satisfy the request. Whether that trade is worthwhile depends on the cost
of an undetected wrong visualization, which in a scientific setting is typically far higher than the cost
of a second model call.

**Condition B is the informative negative result.** Adding the requirements to the prompt **did not
improve compliance at all** (0 of 36) and actively degraded execution (23 of 36 ran, against 35 of 36 for
the unmodified prompt). Because a result of exactly zero invites the suspicion that the apparatus was
broken, we verified the prompts directly: A and C are byte-identical at 695 bytes, B is 1279 bytes, and
the sole difference is the appended requirements block. Same system prompt, same retrieval, same model,
same ParaView version.

The mechanism is context regurgitation. The elaborated prompt pushes the model into reproducing material
from its own context rather than writing code for the task:

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Mean generated script size (bytes) | 1889 | **3730** | 2166 |
| Largest generated script (bytes) | 3945 | **16628** | 5452 |
| Scripts reproducing snippet-library examples | **0** | **10** | **0** |
| Screenshots produced across the condition | 134 | **4** | 141 |

The leaked material is identifiable because the library's own example paths appear verbatim in generated
code — `SaveScreenshot('/Users/tpeterka/Desktop/velocity_visualization.png', ...)` — in ten of B's
scripts and in none of A's or C's. The copied examples arrive nested inside function bodies, so
`from paraview.simple import *` lands at non-module level and the script fails to compile before a single
frame is rendered. This is why 23 runs are recorded as executing "without error" yet fail coverage,
variable and size on all 36 runs: the recorder observed no frames at all in 29 of them.

We note for accuracy that `SyntaxError` is not unique to condition B — it appears in 7 of B's error logs
and 6 of C's, against none in A. What distinguishes B is that it has no route out: condition C
encounters comparable syntax failures, repairs them, and still produces 141 images, while B produces 4.

This matters for the argument: it shows the gain in C is not something a better prompt would have
delivered, which is the obvious objection to the whole approach. Stating requirements more loudly does
not make a model satisfy them; past a certain prompt length it makes the model copy its context instead.

**Separating the requirements from the prompt bulk (the B-short control).** "Stating the requirements
made the model worse" admits two readings: that requirements are harmful, or that *this much additional
prompt* is. The two make opposite recommendations to anyone building on this work, so we ran the
distinguishing experiment. Condition **B-short** `explicit_short` carries exactly the same requirements
as B, compressed from six lines to one — 903 bytes, between the baseline's 695 and B's 1279 — and is
otherwise identical in model, retrieval library, ParaView version and harness.

| | A `baseline` | B `explicit` | B-short | C `checked` |
|---|---|---|---|---|
| Prompt size (bytes) | 695 | 1279 | 903 | 695 |
| Mean generated script (bytes) | 1889 | **3730** | 1825 | 2166 |
| Largest generated script (bytes) | 3945 | **16628** | 2847 | 5452 |
| Scripts reproducing snippet-library examples | 0 | **10** | **0** | 0 |
| Error logs containing `SyntaxError` | 0 | 7 | **0** | 6 |
| Screenshots produced across the condition | 134 | **4** | **134** | 141 |
| Executed without error | 97% | **64%** | **94%** | 92% |
| Satisfied every requirement | 25% | **0%** | 28% | 50% |

B-short is run at the same three repeats as the other conditions, and at equal sample size it is
indistinguishable from the baseline on every axis we measure: 10 of 36 runs satisfied against the
baseline's 9, exactly 134 screenshots produced in both, mean script size 1825 bytes against 1889, and a
failed-check profile of 11/26/7/11 against the baseline's 14/27/10/12. The snippet-library leakage
disappears completely, not a single script fails to compile, and execution recovers from 64% to 94%.
The pathology that destroyed condition B is simply absent when the same information is delivered in one
line instead of six.

The conclusion is therefore narrower and more useful than "requirements do not help". The requirements
themselves are innocent; **the bulk of the prompt is what triggers the regurgitation**. Past some length
this model begins reproducing material from its context rather than writing code for the task, and the
elaborated prompt of condition B crosses that threshold while the compressed one does not. Reported
plainly: condition B measures an effect of prompt length in `llama3.3:70b`, not a property of stating
requirements.

This does not weaken the argument for condition C — it sharpens it. C attaches the same requirements to
the *verdict* rather than to the prompt, and so obtains the benefit without paying any prompt-length
cost at all: C's prompt is byte-identical to the baseline's.

**Sample size.** All four conditions are three repeats of twelve tasks. B-short began as a single-repeat
diagnostic probe and was extended to the full three repeats once the main study had finished, so the
comparison above is like for like. We do not claim B-short improves on the baseline — 10 of 36 against
9 of 36 is noise. The claim is the opposite and stronger: it is *the same* as the baseline, which is
precisely what identifies prompt length rather than the requirements as the cause of B's collapse.

**Per-task results.** Compliance is not uniform across tasks, and reporting the aggregate alone would
hide that:

| Task | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| task01 | 1 / 3 | 0 / 3 | 3 / 3 |
| task02 | 0 / 3 | 0 / 3 | 2 / 3 |
| task03 | 0 / 3 | 0 / 3 | 0 / 3 |
| task04 | 2 / 3 | 0 / 3 | 1 / 3 |
| task05 | 1 / 3 | 0 / 3 | 2 / 3 |
| task06 | 1 / 3 | 0 / 3 | 2 / 3 |
| task07 | 0 / 3 | 0 / 3 | 0 / 3 |
| task08 | 0 / 3 | 0 / 3 | 2 / 3 |
| task09 | 1 / 3 | 0 / 3 | 2 / 3 |
| task10 | 0 / 3 | 0 / 3 | 2 / 3 |
| task11 | 0 / 3 | 0 / 3 | 1 / 3 |
| task12 | 3 / 3 | 0 / 3 | 1 / 3 |

Condition C equals or exceeds the baseline on nine of twelve tasks and is worse on one (task12, 3/3 to
1/3) — a reminder that a repair can displace a previously correct element, which is the failure mode the
keep-best guard exists to limit and does not entirely eliminate. Two tasks (task03, task07) were never
satisfied under any condition; both require vorticity via the Gradient filter together with a fixed
colour range, the hardest combination in the set.

Figure `figures/fig_task02_A_vs_C.png` shows the effect directly. On task02 — velocity magnitude with
the colour range free to rescale per frame — the baseline writes five correctly named, correctly sized
images of an essentially empty slice and reports success, failing the *variable* check because the
coloured scalar's data range does not match the reference. Condition C, from a byte-identical prompt, is
failed on the same check, repaired once, and produces the vortex street. The two rows differ only in
whether the run was checked.
**Model capability is a precondition for measuring the effect at all.** We ran the study first with
`qwen2.5-coder:32b`. With that model the agent rarely produced a script that executed: across 65 runs,
4 executed without error and none satisfied its requirements, and over a later two-task comparison under
the matched ParaView version, none of three runs executed cleanly. The failures were crashes, which
ChatVis's existing error loop already owns, so the validation module had almost nothing to act on and the
hypothesis could not be tested. We therefore repeated the study with `llama3.3:70b`, under which the
agent generates runnable ParaView code on the first attempt in most runs.

This is itself a result worth stating: **the failure mode an agent exhibits depends on the capability of
its model.** A weak model fails loudly, by crashing, and is well served by ChatVis as published. A
stronger model fails quietly, by producing a script that runs and does the wrong thing — and that is the
regime in which requirement checking matters. Reporting a silent-failure rate without naming the model
would be meaningless.

**Human audit of real runs.** Every number above is produced by our own validator, so the validator's
agreement with a human reader is itself a quantity that has to be measured. The injected-fault evaluation
cannot supply it: there the faults are by construction the negation of the checks, so perfect detection
is guaranteed by the design rather than earned. We therefore drew a stratified sample of completed runs —
balanced between verdicts of satisfied and not satisfied — and rendered each as a contact sheet of its
exported frames beside the requirement stated in plain words. Two readers judged from the images and the
request alone whether the run met it; the validator's verdict is recorded separately so that every
disagreement can be inspected rather than averaged away. The comparison gives precision and recall on
genuine agent output.

One observation from constructing the sample is itself a result: of the runs drawn from condition B,
**none produced a single image to audit**. A human cannot adjudicate output that does not exist, and the
audit is consequently an evaluation of conditions A and C, which is where the question of validator
accuracy actually arises.

**Audit results.** Two readers judged 25 sampled runs independently.

| | Reader 1 | Reader 2 |
|---|---|---|
| Runs judged / abstained (`cannot_tell`) | 25 / 5 | 25 / 2 |
| Runs scored | 20 | 23 |
| Raw agreement with the validator | 19 / 20 (95%) | 21 / 23 (91%) |
| Validator precision | 88% | 90% |
| Validator recall | 100% | 90% |

The two readers agreed with each other on **20 of the 20 runs both scored (100%)**, so the disagreements
below are disagreements with the *validator*, not between readers.

Only two runs were judged differently from the validator, and rather than average them away we
adjudicated each against the recorded run data. They point in opposite directions, and both are
informative.

**The validator passed a run that both readers failed.** On one condition-C run the recorder observed
five frames at the requested times, the array `velocity_magnitude`, the colour map pinned to the required
0–1.62, non-zero data ranges and correct image sizes — so every check passes. The images show only
background and a colour bar: the slice is not within the camera frustum. This is precisely the blind spot
reported above — the module validates temporal coverage, quantity, colour policy and size, and does not
validate geometry or camera. The injected-fault evaluation could never have surfaced this, because the
faults there are by construction the negation of the checks. **This is the clearest argument for running
the human audit at all.**

**The validator failed a run that a reader passed — and the validator was right.** On another condition-C
run the array is named `vorticity_magnitude`, the colour map is correctly pinned to 0–9.29 and the legend
reads "Vorticity Magnitude", so the output looks correct to an experienced reader. The per-frame data
ranges do not match the reference: 8.80 observed against 9.29 expected at the first time value, and 8.53
against 7.80 at the second — inconsistent in direction, which indicates a different computation rather
than a different field. The generated script confirms the cause: it applies the Gradient filter to the
slice rather than to the volume, taking the gradient of the already-2D field and losing the out-of-plane
derivative terms. The displayed quantity is therefore not the vorticity magnitude of the 3D velocity
field. The second reader abstained on this run for exactly the right reason, noting that the quantity
could not be confirmed from the image.

This second case is the project's own thesis applied to its own evaluation: a script that runs cleanly,
labels itself correctly, looks right to a human, and still does not satisfy the request. The eye passed
it; the numeric check caught it. It is also the strongest available evidence that identifying the
displayed quantity *numerically*, rather than by trusting array names, was the right design decision.

**After adjudication the validator is wrong on 1 of the 25 audited runs (96% correct)**, and its single
error lies inside a blind spot we had already measured and reported rather than being an unknown defect.

Two consequences, recorded rather than smoothed over. First, condition C's 18 of 36 contains that one
false pass, so by human-adjudicated judgement it is **17 of 36**; the comparison with the baseline's 9 is
materially unchanged. Second, 7 of the 50 reader-judgements were `cannot_tell`, four of them some form of
"cannot distinguish vorticity from velocity at this size" — a limitation of the 150-pixel contact sheets
used for the audit rather than of the validator, and one that would be fixed by rendering the sheets
larger.

**Limitations.** The study uses a local open-weight model rather than the GPT-class model ChatVis was
built around, because the free API tier available to us permits only 20 requests per day against a
requirement of more than one hundred. The silent-failure rate we report is therefore specific to the
model used and is not a property of ChatVis alone.

Three further limits are worth stating plainly. The study covers one dataset and one family of
visualization tasks, so the compliance rates should not be read as general to ParaView scripting. The
twelve tasks share a slice, a camera and an image size by design, which isolates the temporal and
colour requirements but means the agent is never asked to get geometry right. And the repair loop is
capped at three attempts: a higher cap would likely raise condition C's rate, so the 50% we report is a
property of the budget as much as of the method.

## Discussion

**Most difficult feature.** Determining what a generated script *actually displayed*. The script is
arbitrary code, so the only reliable evidence is the state of ParaView at the moment each image is saved.
We wrap the screenshot calls and inspect the visible representation, but the displayed quantity cannot be
taken from the array's name, since different pipelines legitimately produce arrays with the same name. We
therefore identify it numerically, by comparing the coloured scalar's data range at that time against a
reference range computed from the data. An early version of the recorder also misread ParaView's string
properties, which are returned with surrounding quotes, and consequently inspected a vector component
instead of its magnitude — reporting correct scripts as wrong. This is why we validated the validator
against injected faults before trusting any agent result.

**Most exciting feature.** The repair message. The validator produces a verdict, but a verdict is not
actionable; telling a model that "the output is wrong" yields little. The feedback module converts each
failed check into a statement of the requirement, the observed behaviour and the concrete correction —
for example, that time values 0, 1, 2, 3 were used where 0, 1, 2, 3, 4 were required, and that time steps
must be selected by time value rather than by position because the converted series is not consecutive.
Turning a measurement into an instruction the agent can act on is the substance of the contribution.

## Responsibilities of individual team members

**Rochit Chandrakar** — task design and the 12 specifications; reference colour ranges; validator
checks and tolerances; repair feedback messages; fault injector and the validator-accuracy
evaluation; results analysis; report; audit reader 1.

**Urvashi Bansal** — ChatVis reproduction and cross-platform fixes; compute environment and model
serving; dataset acquisition and AmiraMesh conversion; export recorder; the repair loop and its
keep-best guard; robustness and feedback-coverage evaluations; experiment execution; presentation;
audit reader 2.
