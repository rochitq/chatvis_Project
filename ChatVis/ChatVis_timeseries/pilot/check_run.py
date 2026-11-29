"""Deterministic checks of one run against its task spec.

    python check_run.py <task_dir (has spec.json)> <run_dir (has records.json and the images)> [out.json]

Checks: coverage (times, order, files), variable (data range of the coloured scalar vs reference),
colour policy (fixed range respected), image size. A run satisfies the task if every applicable check passes.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REF = json.load(open(os.path.join(HERE, "ranges.json")))["per_time"]

TIME_TOL = 1e-6
DATA_REL_TOL = 0.01  # 1% of the reference maximum
RANGE_ABS_TOL = 0.011  # fixed ranges are given to 3 significant figures


def _key(t):
    """ranges.json is keyed by the task's time values ('0', '1', ...); view times come back as floats."""
    if t is None:
        return None
    f = float(t)
    return str(int(round(f))) if abs(f - round(f)) < TIME_TOL else repr(f)


def png_size(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return [w, h]


def check(spec, run_dir):
    rec_path = os.path.join(run_dir, "records.json")
    records = json.load(open(rec_path)) if os.path.exists(rec_path) else {"frames": [], "animations": []}
    frames = records.get("frames", [])
    res = {"task": spec["id"], "n_frames_recorded": len(frames), "n_animation_exports": len(records.get("animations", []))}
    problems = []

    # --- coverage: the exported times, in order, equal the requested times ---
    want_t, want_f = spec["times"], spec["files"]
    got_t = [f.get("view_time") for f in frames]
    got_f = [f.get("file") for f in frames]
    times_ok = len(got_t) == len(want_t) and all(g is not None and abs(g - w) < TIME_TOL for g, w in zip(got_t, want_t))
    files_exist = [os.path.exists(os.path.join(run_dir, f)) for f in want_f]
    names_ok = got_f == want_f
    res["coverage"] = {"times_ok": times_ok, "got_times": got_t, "want_times": want_t,
                       "names_ok": names_ok, "files_exist": all(files_exist), "n_files_found": sum(files_exist)}
    cov = times_ok and names_ok and all(files_exist)
    if not cov:
        problems.append("coverage")
    # exported by animation instead of per-frame screenshots: cannot be verified from per-frame records
    if not frames and records.get("animations"):
        res["coverage"]["note"] = "exports made with SaveAnimation; per-frame records unavailable"

    # --- variable: coloured scalar range at each time matches the requested quantity ---
    var_ok = bool(frames)
    detail = []
    no_data = 0
    for i, f in enumerate(frames):
        # look the reference up by the time the frame was ACTUALLY rendered at, falling back to the
        # requested time, so that a wrong time value is reported by the coverage check alone and is not
        # counted a second time here.
        t = f.get("view_time")
        ref = REF[spec["quantity"]].get(_key(t)) if t is not None else None
        if ref is None and i < len(want_t):
            t = want_t[i]
            ref = REF[spec["quantity"]].get(_key(t))
        dr = f.get("data_range")
        if dr is None:
            no_data += 1
        ok = bool(ref and dr and abs(dr[0] - ref[0]) <= DATA_REL_TOL * max(ref[1], 1e-9) and abs(dr[1] - ref[1]) <= DATA_REL_TOL * max(ref[1], 1e-9))
        detail.append({"time": t, "array": f.get("color_array"), "data_range": dr, "ref": ref, "ok": ok,
                       "data_range_error": f.get("data_range_error")})
        var_ok = var_ok and ok
    # Every frame coloured by an array that carries no data: the pipeline produced an empty dataset,
    # which happens when the reader did not actually read the file. The script still exits cleanly.
    res["variable"] = {"ok": var_ok and len(frames) == len(want_t), "frames": detail,
                       "empty_data": bool(frames) and no_data == len(frames)}
    if not res["variable"]["ok"]:
        problems.append("variable")

    # --- colour policy ---
    if spec["color_policy"] == "fixed":
        lo, hi = spec["color_range"]
        per = []
        ok_all = bool(frames)
        for f in frames:
            lr = f.get("lut_range")
            ok = bool(lr and abs(lr[0] - lo) <= RANGE_ABS_TOL and abs(lr[1] - hi) <= RANGE_ABS_TOL)
            per.append({"lut_range": lr, "ok": ok})
            ok_all = ok_all and ok
        res["color"] = {"policy": "fixed", "ok": ok_all, "want": [lo, hi], "frames": per}
        if not ok_all:
            problems.append("color")
    else:
        res["color"] = {"policy": "automatic", "ok": True, "note": "no colour requirement"}

    # --- image size ---
    want_size = list(spec["image_size"])
    sizes = [png_size(os.path.join(run_dir, f)) for f in want_f]
    size_ok = all(s == want_size for s in sizes)
    res["size"] = {"ok": size_ok, "sizes": sizes, "want": want_size}
    if not size_ok:
        problems.append("size")

    res["satisfied"] = not problems
    res["failed_checks"] = problems
    return res


if __name__ == "__main__":
    task_dir, run_dir = sys.argv[1], sys.argv[2]
    spec = json.load(open(os.path.join(task_dir, "spec.json")))
    out = check(spec, run_dir)
    if len(sys.argv) > 3:
        json.dump(out, open(sys.argv[3], "w"), indent=2)
    print(json.dumps({k: out[k] for k in ("task", "satisfied", "failed_checks")}))
