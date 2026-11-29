"""Compute reference colour ranges for the fixed-range tasks. Run with pvpython:

    pvpython compute_ranges.py <path/to/vortex.pvd> <out ranges.json>

For each (time set, quantity) the range is taken over the slice that the tasks display,
across all requested time values, then rounded outward to 3 significant figures.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tasks import TIME_SETS, QUANTITIES, SLICE_ORIGIN, SLICE_NORMAL  # noqa: E402

from paraview.simple import (OpenDataFile, Calculator, Gradient, Slice)  # noqa: E402


def round_out(lo, hi, sig=3):
    def digits(x):
        return sig - 1 - int(math.floor(math.log10(abs(x)))) if x != 0 else sig
    d = max(digits(hi), 0)
    f = 10 ** d
    return math.floor(lo * f) / f, math.ceil(hi * f) / f


def main(pvd, out):
    reader = OpenDataFile(pvd)
    speed = Calculator(Input=reader, Function="mag(velocity)", ResultArrayName="speed")
    grad = Gradient(Input=reader)
    grad.ScalarArray = ["POINTS", "velocity"]
    grad.ComputeVorticity = 1
    vort = Calculator(Input=grad, Function="mag(Vorticity)", ResultArrayName="vort")
    sources = {
        "velocity_magnitude": (Slice(Input=speed), "speed"),
        "vorticity_magnitude": (Slice(Input=vort), "vort"),
    }
    for sl, _ in sources.values():
        sl.SliceType = "Plane"
        sl.SliceType.Origin = list(SLICE_ORIGIN)
        sl.SliceType.Normal = list(SLICE_NORMAL)

    result = {}
    for set_name, times in TIME_SETS.items():
        for q in QUANTITIES:
            sl, arr = sources[q]
            lo, hi = float("inf"), float("-inf")
            for t in times:
                sl.UpdatePipeline(float(t))
                a, b = sl.PointData[arr].GetRange(0)
                lo, hi = min(lo, a), max(hi, b)
            rlo, rhi = round_out(lo, hi)
            result["%s/%s" % (set_name, q)] = {"raw": [lo, hi], "range": [rlo, rhi]}
            print(set_name, q, "raw", (lo, hi), "range", (rlo, rhi))
    # per-time ranges of the displayed slice, used to verify which quantity a script really showed
    all_times = sorted({t for ts in TIME_SETS.values() for t in ts})
    per_time = {}
    for q in QUANTITIES:
        sl, arr = sources[q]
        per_time[q] = {}
        for t in all_times:
            sl.UpdatePipeline(float(t))
            per_time[q][str(t)] = list(sl.PointData[arr].GetRange(0))
    result["per_time"] = per_time
    with open(out, "w") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
