"""Generate the task folders: baseline prompt, explicit prompt and a machine-readable spec.

    python make_prompts.py            # writes ../tasks/taskNN/{full_prompt.txt, explicit_prompt.txt, spec.json}

full_prompt.txt     : ChatVis benchmark style (the baseline condition).
explicit_prompt.txt : same task with the requirements spelled out (the "more explicit prompt" condition).
spec.json           : what the validator checks (expected times, files, quantity, colour policy, range).
"""
import json
import os

from tasks import (build_tasks, SLICE_ORIGIN, SLICE_NORMAL, IMAGE_SIZE, DATA_FILE)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tasks")
RANGES = json.load(open(os.path.join(HERE, "ranges.json")))

HEADER = "Please generate a ParaView Python script for the following operations."


def fmt_list(vals):
    return ", ".join(str(v) for v in vals)


def quantity_lines(q):
    if q == "velocity_magnitude":
        return ['Color the slice by the magnitude of the "velocity" vector.']
    return ['Compute the vorticity of the "velocity" vector with the Gradient filter.',
            "Color the slice by the magnitude of the vorticity."]


def base_lines(t):
    o, n, (w, h) = SLICE_ORIGIN, SLICE_NORMAL, IMAGE_SIZE
    lines = ['Read the time series in the file "%s". It has a 3D vector point array named "velocity".' % DATA_FILE,
             "The time values in the file are time-step indices.",
             "Create a slice with a plane at origin (%g, %g, %g) and normal (%g, %g, %g)." % (*o, *n)]
    lines += quantity_lines(t["quantity"])
    lines += ["View the slice in the +Z direction.", "Display the color bar legend."]
    if t["color_policy"] == "fixed":
        lo, hi = t["color_range"]
        lines.append("Use the same fixed color range %g to %g for every image." % (lo, hi))
    else:
        lines.append("The color range may be chosen automatically for each image.")
    lines.append("Save a screenshot of size %d x %d for each of the time values %s, in that order."
                 % (w, h, fmt_list(t["times"])))
    lines.append("Name the screenshots %s, respectively." % ", ".join('"%s"' % f for f in t["files"]))
    return lines


def explicit_lines(t):
    lines = base_lines(t)
    n = len(t["times"])
    lines += [
        "Requirements to check:",
        "Set the animation time to each listed time value before saving its screenshot; do not skip any listed value and do not use any other value.",
        "Save exactly %d screenshots, one per listed time value, using the file names given above." % n,
        "Every screenshot must show the requested quantity and must not show a different variable.",
    ]
    if t["color_policy"] == "fixed":
        lo, hi = t["color_range"]
        lines.append("Set the color map range to %g, %g and turn off automatic rescaling (AutomaticRescaleRangeMode = 'Never') "
                     "so that the range stays the same for all %d screenshots." % (lo, hi, n))
    else:
        lines.append("Automatic rescaling of the color range for each time value is allowed.")
    lines.append("After saving, print the list of time values used and the list of files written.")
    return lines


def main():
    for t in build_tasks():
        key = "%s/%s" % (t["time_set"], t["quantity"])
        t["color_range"] = RANGES[key]["range"] if t["color_policy"] == "fixed" else None
        d = os.path.join(OUT, t["id"])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "full_prompt.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(HEADER + "\n" + "\n".join(base_lines(t)) + "\n")
        with open(os.path.join(d, "explicit_prompt.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(HEADER + "\n" + "\n".join(explicit_lines(t)) + "\n")
        spec = dict(t)
        spec.update({"data_file": DATA_FILE, "image_size": list(IMAGE_SIZE),
                     "slice_origin": list(SLICE_ORIGIN), "slice_normal": list(SLICE_NORMAL)})
        with open(os.path.join(d, "spec.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(spec, f, indent=2)
            f.write("\n")
    print("wrote 12 task folders to", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
