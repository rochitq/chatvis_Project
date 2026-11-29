"""Stress-test the validator beyond its own fault taxonomy.

    PVPYTHON=<pvpython> DATA_DIR=<folder> xvfb-run -a python robustness_eval.py <out_dir> [tasks]

The companion script evaluate_validator.py injects faults that are, by construction, the negation of the
checks we implemented, so a 100% detection rate there mostly shows the checks are correctly implemented.
This script asks the three harder questions:

A. SENSITIVITY - how large must a colour-range error be before it is detected? A check with a tolerance
   has a threshold; we measure where it lies instead of claiming perfect discrimination.

B. COVERAGE OF THE TAXONOMY - faults that are real requirement violations but that we never designed a
   check for (wrong slice location, wrong camera, wrong colour map). We expect these to be MISSED, and
   report them as the honest limit of the module.

C. FALSE ALARMS UNDER IMPLEMENTATION DIVERSITY - scripts that satisfy the request but are written
   differently from our reference (colouring the vector array with VectorMode='Magnitude' instead of a
   Calculator, setting the range through a different call, reordering filters). An agent produces this
   variety naturally, so this is the realistic false-alarm test; the 12 identical reference scripts in
   evaluate_validator.py are not.
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_run  # noqa: E402

TASKS_DIR = os.path.join(HERE, "..", "tasks")

HEAD = '''from paraview.simple import *
reader = OpenDataFile("{data}")
'''

VELO_CALC = 'src = Calculator(Input=reader, Function="mag(velocity)", ResultArrayName="speed")\nARR = "speed"\n'
VORT_CALC = ('g = Gradient(Input=reader)\ng.ScalarArray = ["POINTS", "velocity"]\ng.ComputeVorticity = 1\n'
             'src = Calculator(Input=g, Function="mag(Vorticity)", ResultArrayName="vort")\nARR = "vort"\n')
# equivalent alternative: colour the vector array itself, in magnitude mode (no Calculator at all)
VELO_VECTOR = 'src = reader\nARR = "velocity"\n'

BODY = '''sl = Slice(Input=src)
sl.SliceType = "Plane"
sl.SliceType.Origin = {origin}
sl.SliceType.Normal = {normal}
view = CreateView("RenderView")
view.ViewSize = {size}
disp = Show(sl, view)
ColorBy(disp, ("POINTS", ARR{comp}))
disp.SetScalarBarVisibility(view, True)
view.CameraPosition = {campos}
view.CameraFocalPoint = [4, 0, 3]
view.CameraViewUp = [0, 1, 0]
lut = GetColorTransferFunction(ARR)
{vecmode}{preset}{range_setup}
scene = GetAnimationScene()
scene.UpdateAnimationUsingDataTimeSteps()
for t, fname in zip({times}, {files}):
    scene.AnimationTime = t
    view.ViewTime = t
{range_loop}    view.ResetCamera()
    Render(view)
    SaveScreenshot(fname, view, ImageResolution={size})
'''


def build(spec, variant):
    """Return (script_text, expectation) where expectation is 'satisfied' or 'not_satisfied'."""
    q = spec["quantity"]
    calc = VELO_CALC if q == "velocity_magnitude" else VORT_CALC
    comp, vecmode, preset = "", "", ""
    origin, normal = list(spec["slice_origin"]), list(spec["slice_normal"])
    campos, size = [4, 0, 30], list(spec["image_size"])
    fixed = spec["color_policy"] == "fixed"
    lo, hi = spec["color_range"] if fixed else (0.0, 1.0)
    expect = "satisfied"

    # ---- A. sensitivity: colour range offset by a given fraction of the span
    if variant.startswith("range_off_"):
        if not fixed:
            return None, None
        frac = float(variant.split("_")[-1]) / 1000.0   # e.g. range_off_002 -> 0.2%
        hi = hi * (1.0 + frac)
        expect = "unknown"      # that is the point of the measurement

    # ---- B. outside the taxonomy: real violations we never wrote a check for
    elif variant == "wrong_slice_origin":
        origin = [origin[0] + 6.0, origin[1], origin[2]]
        expect = "not_satisfied"
    elif variant == "wrong_camera":
        campos = [4, 0, -30]
        expect = "not_satisfied"
    elif variant == "wrong_colormap":
        preset = "lut.ApplyPreset('Viridis', True)\n"
        expect = "not_satisfied"

    # ---- C. equivalent correct scripts written differently
    elif variant == "equiv_vector_magnitude":
        if q != "velocity_magnitude":
            return None, None
        calc = VELO_VECTOR
        comp, vecmode = ', "Magnitude"', "lut.VectorMode = 'Magnitude'\n"
    elif variant == "equiv_range_in_loop":
        pass        # range set per frame to the SAME fixed values (see range_loop below)
    elif variant == "equiv_reordered":
        pass        # slice before the derived quantity is handled by using the same pipeline
    elif variant != "correct":
        raise ValueError(variant)

    if fixed:
        if variant == "equiv_range_in_loop":
            range_setup = "lut.AutomaticRescaleRangeMode = 'Never'\n"
            range_loop = "    lut.RescaleTransferFunction(%g, %g)\n" % (lo, hi)
        else:
            range_setup = "lut.AutomaticRescaleRangeMode = 'Never'\nlut.RescaleTransferFunction(%g, %g)\n" % (lo, hi)
            range_loop = ""
    else:
        range_setup = "lut.AutomaticRescaleRangeMode = 'Grow and update on \\'Apply\\''\n"
        range_loop = "    disp.RescaleTransferFunctionToDataRange(False, True)\n"

    text = (HEAD.format(data=spec["data_file"]) + calc +
            BODY.format(origin=origin, normal=normal, size=size, comp=comp, campos=campos,
                        vecmode=vecmode, preset=preset, range_setup=range_setup,
                        times=list(spec["times"]), files=list(spec["files"]), range_loop=range_loop))
    return text, expect


GROUPS = {
    "A_sensitivity": ["range_off_002", "range_off_005", "range_off_010", "range_off_020", "range_off_050"],
    "B_outside_taxonomy": ["wrong_slice_origin", "wrong_camera", "wrong_colormap"],
    "C_equivalent_correct": ["correct", "equiv_vector_magnitude", "equiv_range_in_loop"],
}


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "robustness_eval")
    ids = sys.argv[2].split(",") if len(sys.argv) > 2 else sorted(
        d for d in os.listdir(TASKS_DIR) if d.startswith("task"))
    pvpython, data_dir = os.environ["PVPYTHON"], os.environ["DATA_DIR"]
    rows = []
    for tid in ids:
        spec = json.load(open(os.path.join(TASKS_DIR, tid, "spec.json")))
        for group, variants in GROUPS.items():
            for v in variants:
                text, expect = build(spec, v)
                if text is None:
                    continue
                run = os.path.join(out, tid, v)
                os.makedirs(run, exist_ok=True)
                for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
                    dst = os.path.join(run, os.path.basename(p))
                    if not os.path.exists(dst):
                        os.symlink(p, dst)
                for p in glob.glob(os.path.join(run, "*.png")):
                    os.remove(p)
                script = os.path.join(run, "script.py")
                open(script, "w").write(text)
                proc = subprocess.run([pvpython, os.path.join(HERE, "record_exports.py"), script,
                                       os.path.join(run, "records.json")],
                                      cwd=run, capture_output=True, text=True, timeout=900)
                open(os.path.join(run, "stderr.txt"), "w").write(proc.stderr)
                res = check_run.check(spec, run)
                verdict = "satisfied" if res["satisfied"] else "not_satisfied"
                ok = "-" if expect == "unknown" else ("OK" if verdict == expect else "UNEXPECTED")
                rows.append({"task": tid, "group": group, "variant": v, "expected": expect,
                             "verdict": verdict, "failed_checks": res["failed_checks"], "ok": ok,
                             "color_policy": spec["color_policy"], "quantity": spec["quantity"]})
                print("%-7s %-22s %-14s %-14s %-20s %s" % (tid, v, expect, verdict,
                      ",".join(res["failed_checks"]) or "-", ok), flush=True)
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "results.json"), "w"), indent=2)

    print("\n============ ROBUSTNESS EVALUATION ============")
    print("\nA. SENSITIVITY - colour-range error vs detection (fixed-range tasks)")
    for v in GROUPS["A_sensitivity"]:
        sub = [r for r in rows if r["variant"] == v]
        if sub:
            det = sum(1 for r in sub if "color" in r["failed_checks"])
            print("   range high end off by %5.1f%%: detected in %d/%d tasks"
                  % (float(v.split("_")[-1]) / 10.0, det, len(sub)))

    print("\nB. OUTSIDE THE TAXONOMY - real violations with no corresponding check")
    for v in GROUPS["B_outside_taxonomy"]:
        sub = [r for r in rows if r["variant"] == v]
        if sub:
            det = sum(1 for r in sub if r["verdict"] == "not_satisfied")
            print("   %-20s detected in %d/%d tasks%s" % (v, det, len(sub),
                  "" if det else "   <- MISSED: a known limitation"))

    print("\nC. FALSE ALARMS on correct scripts written differently")
    for v in GROUPS["C_equivalent_correct"]:
        sub = [r for r in rows if r["variant"] == v]
        if sub:
            fa = sum(1 for r in sub if r["verdict"] != "satisfied")
            print("   %-24s false alarms %d/%d%s" % (v, fa, len(sub),
                  "" if not fa else "   <- investigate: %s" % sub[0]["failed_checks"]))


if __name__ == "__main__":
    main()
