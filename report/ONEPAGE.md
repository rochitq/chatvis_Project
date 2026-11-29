# Validation and Repair of Time-Series Visualizations in ChatVis

*Prepared by Rochit Chandrakar and Urvashi Bansal*

We reproduced ChatVis and extended it with automatic requirement checks for visualizations over time,
then tested whether feedback from those checks corrects outputs that run successfully but do not meet the
user's request. Across 108 runs, 72% of baseline runs exited cleanly, reported success and failed the
request; the module doubled the share satisfying every requirement, from 25% to 50%.

### Problem statement

ChatVis turns a natural-language request into a ParaView Python script and re-prompts the model whenever
that script raises an execution error, so its repair loop is driven entirely by crashes [1, 2]. A script
can exit cleanly and still fail the request: export fewer frames than the time steps asked for, colour
the frames by the wrong variable, or let the colour range rescale between frames so that the same colour
denotes different physical values in different images. Such a run writes nothing to standard error, so
ChatVis has nothing to react to and reports success. We add a validation and repair module that observes
what a generated script actually displayed, checks it against the stated *requirements* of a time-series
request — temporal coverage, displayed quantity, colour policy and image size — and converts a failed
check into a specific instruction sent back to the agent for revision. We treat the existence of these
silent failures as a hypothesis to be tested rather than assumed, and we measure the module against an
explicit prompt-engineering control so that any benefit cannot be attributed to clearer wording alone.
SciVisAgentBench [5], the closest contemporary work, scores final images against ground truth and does
not return its verdict to the agent; we instrument the run instead, and use the verdict to drive repair.

### Work completed

- Reproduced the published ChatVis baseline on the `time-varying` benchmark case (3 of 4 reported statistics match exactly) and made the agent cross-platform, fixing four setup defects that prevented it running on Windows.
- Built the data pipeline for the Vortex Street dataset [3, 4]: ParaView [6] has no AmiraMesh reader, so we wrote a converter producing VTK ImageData plus a `.pvd` series for the 14 time steps the tasks need.
- Specified 12 tasks as a 3x2x2 design (time selection x displayed quantity x colour policy) with constant slice, camera, image size and file naming, and computed the fixed colour ranges from the data with a reference script.
- Implemented the **export recorder** — it runs the generated script unmodified and records, per saved image, the animation time, coloured array, colour-map range, actual data range and resolution.
- Implemented the **deterministic validator** (coverage, variable, colour, size). The displayed quantity is identified numerically from its data range, not by trusting array names.
- Implemented the **feedback generator and repair loop** (condition C): a failed check becomes a message naming the requirement, the observation, the concrete fix and the restated request, capped at three attempts, keeping the best state so a repair cannot regress a run.
- Built a fault injector (6 fault classes) and three model-free evaluation harnesses: validator accuracy, robustness (sensitivity threshold, out-of-taxonomy faults, false alarms on alternative correct styles), and feedback-message coverage.
- Diagnosed a gap in the agent's retrieval library — none of its 124 operations opens a data file or time series — and added five generic ParaView operations shared identically by all conditions.
- Ran the full three-condition study: 12 tasks x 3 repeats x 3 conditions = **108 runs** on `llama3.3:70b`, plus a 36-run `B-short` control at the same three repeats; all tables and figures are generated from the per-run JSON rather than transcribed.
- Built and completed a **human audit**: 25 stratified runs rendered as contact sheets and judged by two readers independently of the validator.

### Results and evaluation

Main comparison, under an identical model, retrieval library and ParaView version. **A** is ChatVis as
published, **B** adds the requirements to the prompt, and **C** adds our module with a prompt
byte-identical to A, so any A–C difference is attributable to the module and not to wording.

| | A `baseline` | B `explicit` | C `checked` |
|---|---|---|---|
| Executed without error | 35 / 36 (97%) | 23 / 36 (64%) | 33 / 36 (92%) |
| **Ran cleanly yet failed a requirement** | **26 / 36 (72%)** | 23 / 36 (64%) | **15 / 36 (42%)** |
| Satisfied every requirement | 9 / 36 (25%) | 0 / 36 (0%) | **18 / 36 (50%)** |
| Model calls / model seconds (mean) | 1.5 / 82 | 2.5 / 283 | 3.4 / 203 |

**72% of baseline runs exited with status 0, reported success and did not satisfy the request** — the
failures no existing mechanism detects. Condition C decomposes as 9 runs correct on first generation and
**9 further runs repaired into compliance**, so the module exactly doubles the compliance rate, at
roughly 2.3x the model calls. Failed checks fall in every class rather than trading one for another
(A: coverage 14, variable 27, colour 10, size 12 → C: 9, 18, 6, 9). **Validator accuracy** (78 model-free
runs): 100% detection of injected faults, 0% false alarms, correct check attributed 66/66; feedback
messages carried all four required properties in 66/66 cases. **Robustness**: colour errors of 1% of
range or more are always detected, 0.2–0.5% only half the time; three faults outside the taxonomy
(displaced slice, reversed camera, substituted colour map) are never detected — the module's honest blind
spots; alternative correct implementations produce no false alarms. **Human audit**: two readers, 100%
agreement with each other, 95% and 91% with the validator; after adjudicating both disagreements the
validator is correct on **24 of 25 runs**, its single error falling inside the geometry blind spot already
reported, and C's 18/36 becomes 17/36. One disagreement is the project's thesis applied to its own
evaluation: a run a reader passed was correctly failed by the validator because the Gradient filter had
been applied to the slice rather than the volume — it looked right and was wrong. **Condition B is an
informative negative**: stating requirements in the prompt improved nothing and degraded execution,
because the longer prompt pushed the model into reproducing snippet-library examples verbatim (10
scripts, against 0 in A and C). The `B-short` control carries the same requirements in one line and, at
equal sample size, is indistinguishable from the baseline (10/36 satisfied against 9/36, 134 screenshots
in both), so the finding is that *prompt bulk*, not the requirements, triggers regurgitation — which sharpens the case for C, since C attaches requirements to the verdict and pays no
prompt-length cost. **Limitations**: one dataset and one task family; a local open-weight model rather
than a GPT-class one, forced by a 20-request-per-day free API quota; and a three-attempt repair budget,
so 50% reflects the budget as much as the method.

![Task 02 under conditions A and C, five exported frames per row. The baseline row is empty apart from a colour bar; the checked row shows the vortex street.](figures/fig_task02_A_vs_C.png)

**The silent failure, and the repair.** Task 02 — velocity magnitude, colour range free to rescale per
frame — five exported frames per row. *Top* — condition A exits with status 0 and writes five correctly
named, correctly sized images of an empty slice; ChatVis reports success, and the run is caught only by
the `variable` check, because the coloured scalar's data range does not match the reference. *Bottom* —
condition C, from a byte-identical prompt, is failed on the same check, repaired once, and produces the
vortex street.

### Discussion

**Most difficult feature.** Determining what a generated script *actually displayed*. The script is
arbitrary code, so the only reliable evidence is ParaView's state at the instant each image is written.
We wrap the screenshot calls and inspect the visible representation, but the quantity cannot be read from
the array's name, since different pipelines legitimately produce identically named arrays; we identify it
numerically by comparing the coloured scalar's data range against a reference computed from the data. An
early recorder misread ParaView's quoted string properties and inspected a vector component instead of
its magnitude, reporting correct scripts as wrong — so we validated the validator against injected faults
before trusting any agent result.

**Most exciting feature.** The repair message. A verdict is not actionable; telling a model "the output
is wrong" achieves little. The generator converts each failed check into the requirement, the observed
behaviour and the concrete correction — that time values 0, 1, 2, 3 were used where 0, 1, 2, 3, 4 were
required, and that steps must be selected by time value rather than by position because the converted
series is not consecutive. Turning a measurement into an instruction the agent can act on is the
substance of the contribution, and it is what the nine repaired runs are made of.

### Responsibilities of individual team members

**Rochit Chandrakar** — task design and the 12 specifications; reference colour-range computation;
validator checks and tolerances; fault injector and the evaluation harnesses; results analysis; report
and presentation; audit reader 1.

**Urvashi Bansal** — ChatVis reproduction and cross-platform fixes; compute environment (headless
ParaView, job scheduling across two clusters, model serving); dataset acquisition and the AmiraMesh
conversion pipeline; export recorder; experiment execution; audit reader 2.

### References

[1] T. Peterka, S. Mahadevan et al., "ChatVis: Large Language Model Agent for Generating Scientific Visualizations," arXiv:2507.23096, 2025. arxiv.org/abs/2507.23096

[2] ChatVis agent and benchmark code: github.com/tpeterka/ChatVis

[3] S. Camarri, M.-V. Salvetti, M. Buffoni and A. Iollo, "Simulation of the three-dimensional flow around a square cylinder between parallel walls at moderate Reynolds numbers," XVII Congresso di Meccanica Teorica ed Applicata, Firenze, 2005.

[4] T. Weinkauf, "3D Flow Around a Confined Square Cylinder" (uniformly resampled dataset): csc.kth.se/~weinkauf/notes/squarecylinder.html

[5] K. Ai, H. Miao, K. Tang et al., "SciVisAgentBench: A Benchmark for Evaluating Scientific Data Analysis and Visualization Agents," arXiv:2603.29139, IEEE VIS 2026. scivisagentbench.github.io/

[6] J. Ahrens, B. Geveci and C. Law, "ParaView: An End-User Tool for Large Data Visualization," The Visualization Handbook, Elsevier, 2005.
