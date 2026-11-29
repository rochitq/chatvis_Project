"""Turn a failed validation into a specific, actionable repair message for the agent.

This is the feedback half of the validation-and-repair module. The validator says *what* is wrong;
this module states it in terms the model can act on: which requirement, what was observed, what to do.

Messages deliberately avoid vague phrasing ("the output is wrong") because the agent cannot act on it.
Each message names the requirement, the observation and the concrete fix.
"""


def _fmt(vals):
    return ", ".join(str(v) for v in vals)


def coverage_message(spec, check):
    cov = check["coverage"]
    got, want = cov["got_times"], cov["want_times"]
    lines = ["The script ran without errors, but it did not export the requested time steps."]
    if got is not None and len(got) != len(want):
        lines.append("Requested %d images, one per requested time value, but %d screenshot(s) were saved."
                     % (len(want), len(got)))
    if got:
        lines.append("Time values actually used, in order: %s." % _fmt(got))
    else:
        lines.append("No per-image screenshot was recorded. Do not export with SaveAnimation; "
                     "save one screenshot per requested time value with SaveScreenshot.")
    lines.append("Required time values, in this order: %s." % _fmt(want))
    if not cov["names_ok"]:
        lines.append("Required file names, in this order: %s." % _fmt(spec["files"]))
    missing = [f for f in spec["files"] if not cov["files_exist"]]
    if missing and cov["n_files_found"] < len(spec["files"]):
        lines.append("Only %d of %d required files were found on disk."
                     % (cov["n_files_found"], len(spec["files"])))
    lines.append("Fix: loop over the required time values explicitly. For each value t, set both "
                 "the animation scene time and the view time to t (for example "
                 "scene = GetAnimationScene(); scene.AnimationTime = t; view.ViewTime = t), call Render(), "
                 "then SaveScreenshot(<the matching file name>, view, ImageResolution=%s). "
                 "Select time steps by their time VALUE, not by their position in the file: this file "
                 "contains only a subset of the original series, so the time values are not consecutive."
                 % (list(spec["image_size"]),))
    return "\n".join(lines)


def variable_message(spec, check):
    frames = check["variable"]["frames"]
    seen = sorted({str(f.get("array")) for f in frames if f.get("array")})
    want = spec["quantity"].replace("_", " ")

    # The pipeline carried no data at all: every frame was coloured by an array that does not exist,
    # which means the reader never read the file. ParaView builds reader proxies lazily, so this
    # produces blank images and still exits with status 0 - there is no error for the agent to react to.
    if check["variable"].get("empty_data"):
        return "\n".join([
            "The script ran without errors, but it produced blank images: no data was read.",
            "At every saved image the array being coloured by contained no values, so the pipeline was "
            "empty. ParaView creates a reader object without reading the file, so an incorrect reader or "
            "an incorrect file name raises no error and the script still exits successfully.",
            "The data file in the working directory is named exactly %r." % spec["data_file"],
            "Fix: open the file with OpenDataFile(%r) rather than naming a specific reader class such as "
            "XMLPolyDataReader or XMLPVDReader, and use that object as the input of the pipeline. Match "
            "the file name exactly, including its lower-case letters. After opening it, call "
            "reader.UpdatePipeline() and confirm the requested point array is present before colouring "
            "by it." % (spec["data_file"],),
        ])

    lines = ["The script ran without errors, but the images do not show the requested quantity.",
             "Requested quantity: %s." % want]
    if seen:
        lines.append("The coloured array in the saved images was: %s." % _fmt(seen))
    bad = [f for f in frames if not f.get("ok") and f.get("data_range") and f.get("ref")]
    if bad:
        f = bad[0]
        lines.append("At time %s the coloured values ranged over %s, but %s at that time ranges over %s."
                     % (f["time"], [round(v, 4) for v in f["data_range"]], want,
                        [round(v, 4) for v in f["ref"]]))
    if spec["quantity"] == "velocity_magnitude":
        lines.append("Fix: colour by the MAGNITUDE of the 'velocity' vector, for example with a Calculator "
                     "whose Function is mag(velocity), and colour by that result. If you colour by the "
                     "vector array directly, set the colour map's VectorMode to 'Magnitude' so a single "
                     "component is not shown.")
    else:
        lines.append("Fix: compute vorticity from 'velocity' with the Gradient filter "
                     "(set ScalarArray to ['POINTS','velocity'] and ComputeVorticity = 1), then colour by "
                     "the MAGNITUDE of the resulting 'Vorticity' vector, for example with a Calculator "
                     "whose Function is mag(Vorticity).")
    return "\n".join(lines)


def color_message(spec, check):
    lo, hi = spec["color_range"]
    seen = [f.get("lut_range") for f in check["color"]["frames"] if f.get("lut_range")]
    lines = ["The script ran without errors, but the colour range is not the one that was requested.",
             "Required colour range for every image: %g to %g." % (lo, hi)]
    if seen:
        uniq = {tuple(round(v, 4) for v in r) for r in seen}
        if len(uniq) > 1:
            lines.append("The colour range changed between images: %s. "
                         "When the range changes, the same colour means different values in different "
                         "frames and the frames cannot be compared."
                         % _fmt([list(u) for u in sorted(uniq)]))
        else:
            lines.append("Every image used the range %s instead." % _fmt([list(u) for u in uniq]))
    lines.append("Fix: get the colour transfer function for the array you colour by, disable automatic "
                 "rescaling and set the range once, before the loop: "
                 "lut = GetColorTransferFunction(<array>); lut.AutomaticRescaleRangeMode = 'Never'; "
                 "lut.RescaleTransferFunction(%g, %g). Do not call RescaleTransferFunctionToDataRange "
                 "anywhere inside the loop over time values." % (lo, hi))
    return "\n".join(lines)


def size_message(spec, check):
    sizes = [s for s in check["size"]["sizes"] if s]
    lines = ["The script ran without errors, but the saved images are not the requested size.",
             "Required image size: %d x %d pixels." % tuple(spec["image_size"])]
    if sizes:
        uniq = {tuple(s) for s in sizes}
        lines.append("Saved images measured: %s." % _fmt([list(u) for u in sorted(uniq)]))
    lines.append("Fix: pass ImageResolution=%s to every SaveScreenshot call, and set "
                 "view.ViewSize = %s." % (list(spec["image_size"]), list(spec["image_size"])))
    return "\n".join(lines)


BUILDERS = {"coverage": coverage_message, "variable": variable_message,
            "color": color_message, "size": size_message}


def build_feedback(spec, check, script, prompt=None):
    """Return the follow-up prompt for a run that executed cleanly but failed validation.

    The ORIGINAL request is restated. Without it the model is told only which requirement failed, and
    it rewrites the script against a task it has to guess: in testing it dropped the derived quantity,
    changed the slice normal and invented new time values and file names while fixing the one failure it
    had been shown - turning a run that failed a single check into one that failed every check.
    """
    parts = [BUILDERS[c](spec, check) for c in check["failed_checks"] if c in BUILDERS]
    if not parts:
        return None
    original = ("**The original request was:**\n%s\n\n" % prompt.strip()) if prompt else ""
    return """
The following ParaView Python script executed successfully with no error messages, but an automatic
check of the request found that it did not satisfy the requirements.

{original}**Requirement failures:**
{problems}

**Script that was run:**
{script}

Please provide a corrected version of the complete script. It must satisfy the original request above in
full, and in particular it must fix every requirement failure listed. Change only what is needed to fix
those failures: keep the same data file, the same derived quantity, the same slice plane and camera, the
same time values, the same file names and the same image size as the original request specifies. Make
sure the corrected script still runs without errors.
""".format(original=original,
           problems="\n\n".join("%d) %s" % (i + 1, p) for i, p in enumerate(parts)), script=script)
