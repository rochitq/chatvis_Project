"""Build a human-audit package from completed runs.

    python build_audit.py <runs_root> <out_dir> [n_per_condition]

For a stratified sample of runs it writes, per run:
  - a contact sheet (the exported frames side by side, downscaled) so a person can see what was produced
  - the requirement in plain words, what the recorder observed, and the validator's verdict

A person then judges independently whether the run satisfied the request. Comparing those judgements with
the validator's verdicts gives precision and recall on REAL agent output, which the injected-fault test
cannot provide: there the faults are by construction the negation of the checks.

The validator's verdict is included deliberately but the reviewer is asked to judge from the images and
the request first; `audit.json` records both so disagreements can be inspected.
"""
import glob
import json
import os
import random
import sys

from PIL import Image

THUMB_H = 150


def plain_requirement(spec):
    q = "velocity magnitude" if spec["quantity"] == "velocity_magnitude" else "vorticity magnitude"
    col = ("one fixed colour range %g to %g shared by every frame" % tuple(spec["color_range"])
           if spec["color_policy"] == "fixed" else "colour range may rescale per frame (allowed)")
    return ("Show %s on a slice, at time values %s, one %dx%d image each, named %s; %s."
            % (q, ", ".join(str(t) for t in spec["times"]), spec["image_size"][0], spec["image_size"][1],
               ", ".join(spec["files"]), col))


def observed(records, spec):
    frames = records.get("frames", [])
    if not frames:
        return {"n_frames": 0, "times": [], "arrays": [], "lut_ranges": [], "note": "no per-frame export recorded"}
    return {
        "n_frames": len(frames),
        "times": [f.get("view_time") for f in frames],
        "arrays": sorted({str(f.get("color_array")) for f in frames if f.get("color_array")}),
        "lut_ranges": [[round(v, 4) for v in (f.get("lut_range") or [])] for f in frames],
        "data_ranges": [[round(v, 4) for v in (f.get("data_range") or [])] for f in frames],
    }


def contact_sheet(run_dir, files, out_png):
    imgs = []
    for f in files:
        p = os.path.join(run_dir, f)
        if os.path.exists(p):
            im = Image.open(p).convert("RGB")
            w = max(1, int(im.width * THUMB_H / im.height))
            imgs.append(im.resize((w, THUMB_H)))
    if not imgs:
        return False
    sheet = Image.new("RGB", (sum(i.width + 4 for i in imgs), THUMB_H), (255, 255, 255))
    x = 0
    for im in imgs:
        sheet.paste(im, (x, 0))
        x += im.width + 4
    sheet.save(out_png, "JPEG", quality=72)
    return True


def main():
    root, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    n_per = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    os.makedirs(out, exist_ok=True)
    tasks_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tasks")
    random.seed(0)
    entries = []
    for cond in ("baseline", "explicit", "checked"):
        d = os.path.join(root, cond)
        if not os.path.isdir(d):
            continue
        runs = [r for r in sorted(os.listdir(d)) if os.path.exists(os.path.join(d, r, "check.json"))]
        # stratify: keep a mix of satisfied and not-satisfied verdicts
        sat, uns = [], []
        for r in runs:
            c = json.load(open(os.path.join(d, r, "check.json")))
            (sat if c["satisfied"] else uns).append(r)
        pick = (random.sample(uns, min(len(uns), (n_per + 1) // 2)) +
                random.sample(sat, min(len(sat), n_per // 2)))
        for r in pick:
            run_dir = os.path.join(d, r)
            tid = r.split("_r")[0]
            spec = json.load(open(os.path.join(tasks_dir, tid, "spec.json")))
            check = json.load(open(os.path.join(run_dir, "check.json")))
            recs = json.load(open(os.path.join(run_dir, "records.json"))) if os.path.exists(
                os.path.join(run_dir, "records.json")) else {}
            res = json.load(open(os.path.join(run_dir, "result.json"))) if os.path.exists(
                os.path.join(run_dir, "result.json")) else {}
            sheet = "%s_%s.jpg" % (cond, r)
            has_img = contact_sheet(run_dir, spec["files"], os.path.join(out, sheet))
            entries.append({
                "id": "%s/%s" % (cond, r), "condition": cond, "task": tid, "repeat": res.get("repeat", 1),
                "requirement": plain_requirement(spec),
                "expected_times": spec["times"], "expected_files": spec["files"],
                "quantity": spec["quantity"], "color_policy": spec["color_policy"],
                "color_range": spec.get("color_range"),
                "observed": observed(recs, spec),
                "validator_satisfied": check["satisfied"], "validator_failed": check["failed_checks"],
                "ran_without_errors": res.get("ran_without_errors"),
                "n_error_repairs": res.get("n_repairs"), "n_validation_repairs": res.get("n_validation_repairs", 0),
                "sheet": sheet if has_img else None,
            })
    json.dump(entries, open(os.path.join(out, "audit.json"), "w"), indent=2)
    print("wrote %d audit entries to %s" % (len(entries), out))
    for e in entries:
        print("  %-28s validator=%s %s" % (e["id"], e["validator_satisfied"], e["validator_failed"] or ""))


if __name__ == "__main__":
    main()
