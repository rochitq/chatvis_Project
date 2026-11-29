"""Reference ParaView scripts for the tasks, with optional injected faults.

    python reference_script.py <task_dir> <out.py> [fault]

Faults (each should be detected by check_run.py):
  skip_last_time   export one frame fewer
  wrong_time       replace the last requested time by the previous index (e.g. 4 -> 3 style off-by-one)
  by_position      take time steps by position in the file instead of by time value
  wrong_variable   colour by the other quantity
  drift_range      let the colour range rescale per frame although a fixed range was requested
  wrong_size       save 400 x 200 images
"""
import json
import os
import sys

TEMPLATE = '''from paraview.simple import *
reader = OpenDataFile("{data}")
{quantity_block}
sl = Slice(Input={src})
sl.SliceType = "Plane"
sl.SliceType.Origin = {origin}
sl.SliceType.Normal = {normal}
view = CreateView("RenderView")
view.ViewSize = {size}
disp = Show(sl, view)
ColorBy(disp, ("POINTS", "{array}"))
disp.SetScalarBarVisibility(view, True)
view.CameraPosition = [4, 0, 30]
view.CameraFocalPoint = [4, 0, 3]
view.CameraViewUp = [0, 1, 0]
lut = GetColorTransferFunction("{array}")
{range_setup}
scene = GetAnimationScene()
scene.UpdateAnimationUsingDataTimeSteps()
times = {times}
files = {files}
for t, fname in zip(times, files):
    scene.AnimationTime = t
    view.ViewTime = t
{range_loop}
    view.ResetCamera()
    Render(view)
    SaveScreenshot(fname, view, ImageResolution={size})
print("times", times)
print("files", files)
'''


def make_script(spec, fault=None):
    q = spec["quantity"]
    times = list(spec["times"])
    files = list(spec["files"])
    size = list(spec["image_size"])
    if fault == "wrong_variable":
        q = "vorticity_magnitude" if q == "velocity_magnitude" else "velocity_magnitude"
    if q == "velocity_magnitude":
        block = 'calc = Calculator(Input=reader, Function="mag(velocity)", ResultArrayName="speed")'
        src, array = "calc", "speed"
    else:
        block = ('grad = Gradient(Input=reader)\ngrad.ScalarArray = ["POINTS", "velocity"]\ngrad.ComputeVorticity = 1\n'
                 'calc = Calculator(Input=grad, Function="mag(Vorticity)", ResultArrayName="vort")')
        src, array = "calc", "vort"
    if fault == "skip_last_time":
        times, files = times[:-1], files[:-1]
    if fault == "wrong_time":
        times[-1] = times[-1] - 1 if times[-1] - 1 not in times else times[-1] + 1
    if fault == "by_position":
        # time-step positions 0..n-1 in the 14-step file, mistaken for time values
        all_t = [0, 1, 2, 3, 4, 25, 45, 46, 47, 48, 49, 50, 75, 100]
        times = [all_t[i] for i in range(len(times))] if spec["time_set"] != "early" else [all_t[i] for i in (0, 1, 2, 3, 5)]
    if fault == "wrong_size":
        size = [s // 2 for s in size]
    fixed = spec["color_policy"] == "fixed"
    lo, hi = (spec["color_range"] if fixed else (0, 1))
    if fixed and fault != "drift_range":
        range_setup = "lut.AutomaticRescaleRangeMode = 'Never'\nlut.RescaleTransferFunction(%g, %g)" % (lo, hi)
        range_loop = ""
    elif fixed:  # fault: automatic rescaling per frame although a fixed range was requested
        range_setup = "lut.AutomaticRescaleRangeMode = 'Grow and update on \\'Apply\\''"
        range_loop = "    disp.RescaleTransferFunctionToDataRange(False, True)"
    else:
        range_setup = "lut.AutomaticRescaleRangeMode = 'Grow and update on \\'Apply\\''"
        range_loop = "    disp.RescaleTransferFunctionToDataRange(False, True)"
    return TEMPLATE.format(data=spec["data_file"], quantity_block=block, src=src, array=array,
                           origin=list(spec["slice_origin"]), normal=list(spec["slice_normal"]), size=size,
                           range_setup=range_setup, times=times, files=files, range_loop=range_loop)


if __name__ == "__main__":
    spec = json.load(open(os.path.join(sys.argv[1], "spec.json")))
    open(sys.argv[2], "w").write(make_script(spec, sys.argv[3] if len(sys.argv) > 3 else None))
