# Validation and Repair of Time-Series Visualizations in ChatVis

*Prepared by Rochit Chandrakar and Urvashi Bansal*

ChatVis repairs a generated ParaView script only when that script crashes. We built a module that records
what each exported frame actually showed, checks it against the request, and feeds specific failures back
to the agent. Across 108 runs, 72% of baseline runs reported success while failing the request; our
module doubled the share that satisfied it, from 25% to 50% (47% after the human audit adjudicated one false pass).

## Problem statement

ChatVis turns a request into a ParaView Python script and re-prompts the model whenever that script
raises an error [1, 2], so its repair loop reacts only to crashes. But a script can run cleanly and still
fail the request — exporting fewer frames than asked for, colouring by the wrong variable, or letting the
colour range rescale so that one colour means different values in different frames. Nothing reaches
standard error, so ChatVis reports success.

We add a module that checks the stated *requirements* of a time-series request — temporal coverage,
displayed quantity, colour policy and image size — and turns a failed check into a specific instruction
for the agent. We test whether such silent failures occur rather than assuming it, and compare against an
explicit-prompt control so that no gain can be credited to wording alone. SciVisAgentBench [5], the
closest related work, scores final images and never returns its verdict to the agent; we instrument the
run instead, and use the verdict to drive repair.

## Work completed

- Reproduced the published baseline on the `time-varying` case (3 of 4 statistics match exactly) and fixed four defects that stopped the agent running on Windows.
- Built the data pipeline: ParaView [6] has no AmiraMesh reader, so we wrote a converter producing `.vti` files plus a `.pvd` series for the 14 time steps the tasks use [3, 4].
- Specified 12 tasks as a 3x2x2 design (time selection x quantity x colour policy), with a constant slice, camera and image size, and colour ranges computed from the data.
- **Export recorder** — runs the generated script unmodified and logs, for every saved image, the time, coloured array, colour-map range, data range and resolution.
- **Deterministic validator** — checks coverage, variable, colour and size. The displayed quantity is identified from its data range, not from array names.
- **Feedback generator and repair loop** (condition C) — each failed check becomes a message giving the requirement, the observation, the fix and the restated request; three attempts, best state kept, so a repair cannot make a run worse.
- Built a fault injector (6 fault classes) and three model-free harnesses: validator accuracy, robustness, and feedback-message coverage.
- Found that none of the agent's 124 retrieval operations opens a data file or time series, and added five generic ParaView operations used identically by all conditions.
- Ran the full study — 12 tasks x 3 repeats x 3 conditions = **108 runs** on `llama3.3:70b`, plus a 12-run `B-short` control — with every table and figure generated from the run data.
- Ran a **human audit**: 25 runs judged from contact sheets by two readers, independently of the validator.

## Results and evaluation

Same model, retrieval library and ParaView version throughout. **A** is ChatVis as published, **B** adds
the requirements to the prompt, and **C** adds our module with a prompt byte-identical to A — so any A–C
difference is the module, not the wording.

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | 23 / 36 (64%) | **15 / 36 (42%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | **18 / 36 (50%)** |
| Model calls / seconds (mean) | 1.5 / 82 | 2.5 / 283 | 3.4 / 203 |

**The silent failures are real.** 26 of 36 baseline runs exited with status 0, reported success, and did
not satisfy the request — exactly the failures no existing mechanism detects.

**What the module adds.** Of condition C's 18 successes, 9 were correct on the first generation and
**9 were repaired into compliance**, so the module doubles the rate at roughly 2.3x the model calls. Pairing runs by task and repeat, C satisfied 13 that A failed and failed 4 that A satisfied (exact McNemar, two-sided *p* = 0.049) — a real margin, but not an overwhelming one. Those 4 regressions are the failure mode the keep-best guard limits without removing, most visibly task12 (A 3/3, C 1/3).
Failures drop in every class rather than moving between them (A: coverage 14, variable 27, colour 10,
size 12 → C: 9, 18, 6, 9).

![Task 02 under conditions A and C, five exported frames per row. The baseline row is empty apart from a 0-1 colour bar; the checked row shows the vortex street with the colour map pinned to 0-1.62.](figures/fig_task02_A_vs_C.png)

**The silent failure, and the repair.** Task 02, five frames per row. *Top* — condition A exits cleanly
and writes five correctly named, correctly sized images of an empty slice legended 0–1. *Bottom* —
condition C, same prompt, fails the `variable` check, repairs once, and produces the vortex street at
0–1.62.

**Validator accuracy** (78 runs, no model involved). 100% detection of injected faults, no false alarms,
and the failure attributed to the right check in 66 of 66 cases; every repair message carried all four
properties it claims (66/66).

**Robustness, and the blind spots.** Colour errors of 1% of range or more are always caught; 0.2–0.5%
errors only half the time. A displaced slice, a reversed camera and a substituted colour map are *never*
caught — we check neither geometry nor colour-map choice. Correct scripts written in other legitimate
styles raise no false alarms.

**Human audit.** The two readers agreed with each other on every run both scored, and with the validator
on 95% and 91%. After adjudication the validator is right on **24 of 25** runs, so C's 18/36 becomes
17/36. One run a reader passed was correctly failed: the Gradient filter had been applied to the slice,
not the volume — it looked right and was wrong.

**Asking for it in the prompt does not work.** Condition B satisfied 0 of 36 and executed worse than the
baseline: the longer prompt pushed the model into copying snippet-library examples verbatim (10 scripts;
none in A or C). The `B-short` control states the same requirements in one line and behaves like the
baseline, so the cause is prompt *bulk*, not the requirements. C attaches them to the verdict instead, at
no prompt cost.

**Limitations.** One dataset and one task family; a local open-weight model, since a 20-request-per-day
free quota ruled out a GPT-class one; and a three-attempt budget, so the 50% reflects that budget as much
as the method.

## Discussion

**Most difficult feature.** Determining what a script *actually displayed*. The script is arbitrary code,
so the only reliable evidence is ParaView's state at the instant each image is written. The quantity
cannot be read from the array's name, since different pipelines produce identically named arrays, so we
identify it numerically from its data range. An early recorder inspected a vector component instead of
its magnitude and reported correct scripts as wrong — which is why we validated the validator before
trusting any agent result.

**Most exciting feature.** The repair message. A verdict is not actionable; telling a model "the output
is wrong" achieves little. Each failed check becomes the requirement, the observed behaviour and the
concrete correction — that times 0, 1, 2, 3 were used where 0, 1, 2, 3, 4 were required, and that steps
must be chosen by time value, not position. Turning a measurement into an instruction the agent can act
on is the substance of the contribution.

## Responsibilities of individual team members

**Rochit Chandrakar** — task design and the 12 specifications; reference colour ranges; validator
checks and tolerances; repair feedback messages; fault injector and the validator-accuracy
evaluation; results analysis; report; audit reader 1.

**Urvashi Bansal** — ChatVis reproduction and cross-platform fixes; compute environment and model
serving; dataset acquisition and AmiraMesh conversion; export recorder; the repair loop and its
keep-best guard; robustness and feedback-coverage evaluations; experiment execution; presentation;
audit reader 2.

## References

[1] T. Peterka, S. Mahadevan et al., "ChatVis: Large Language Model Agent for Generating Scientific Visualizations," arXiv:2507.23096, 2025. arxiv.org/abs/2507.23096

[2] ChatVis agent and benchmark code: github.com/tpeterka/ChatVis

[3] S. Camarri, M.-V. Salvetti, M. Buffoni and A. Iollo, "Simulation of the three-dimensional flow around a square cylinder between parallel walls at moderate Reynolds numbers," XVII Congresso di Meccanica Teorica ed Applicata, Firenze, 2005.

[4] T. Weinkauf, "3D Flow Around a Confined Square Cylinder" (uniformly resampled dataset): csc.kth.se/~weinkauf/notes/squarecylinder.html

[5] K. Ai, H. Miao, K. Tang et al., "SciVisAgentBench: A Benchmark for Evaluating Scientific Data Analysis and Visualization Agents," arXiv:2603.29139, IEEE VIS 2026. scivisagentbench.github.io/

[6] J. Ahrens, B. Geveci and C. Law, "ParaView: An End-User Tool for Large Data Visualization," The Visualization Handbook, Elsevier, 2005.
