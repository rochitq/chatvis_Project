"""Check that the feedback generator produces an actionable message for every fault class.

    PVPYTHON=<pvpython> DATA_DIR=<folder> xvfb-run -a python test_feedback_coverage.py <out_dir>

No language model is involved. For each injected fault the script is executed through the recorder, the
validator judges it, and the resulting feedback message is checked for the three properties the module
claims to provide:

  names the requirement   - states what was required
  names the observation   - states what the run actually did
  gives a concrete fix    - names the ParaView call or value to change

This is an implementation-correctness check of the feedback generator, not a measure of whether an agent
can act on the message; that is measured separately by the repair experiment.
"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_run           # noqa: E402
import repair_feedback     # noqa: E402
import evaluate_validator  # noqa: E402
from reference_script import make_script  # noqa: E402

TASKS_DIR = os.path.join(HERE, "..", "tasks")

# a required-phrase set per check, all of which must appear for the message to count as actionable
REQUIRED = {
    "coverage": {"requirement": [r"[Rr]equired time values"],
                 "observation": [r"actually used|No per-image screenshot|screenshot\(s\) were saved"],
                 "fix": [r"SaveScreenshot", r"time VALUE|time value, not position|by their time VALUE"]},
    "variable": {"requirement": [r"Requested quantity|blank images"],
                 "observation": [r"coloured array|ranged over|contained no values"],
                 "fix": [r"Calculator|Gradient|OpenDataFile|VectorMode"]},
    "color": {"requirement": [r"Required colour range"],
              "observation": [r"changed between images|used the range"],
              "fix": [r"RescaleTransferFunction", r"AutomaticRescaleRangeMode"]},
    "size": {"requirement": [r"Required image size"],
             "observation": [r"Saved images measured"],
             "fix": [r"ImageResolution", r"ViewSize"]},
}


def run_variant(spec, variant, pvpython, data_dir, out):
    if variant == "drift_range" and spec["color_policy"] != "fixed":
        return None       # a drifting range is permitted when the task asks for an automatic range
    text = make_script(spec, variant)
    run = os.path.join(out, spec["id"], variant)
    os.makedirs(run, exist_ok=True)
    for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
        dst = os.path.join(run, os.path.basename(p))
        if not os.path.exists(dst):
            os.symlink(p, dst)
    for p in glob.glob(os.path.join(run, "*.png")):
        os.remove(p)
    script = os.path.join(run, "script.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(text)
    subprocess.run([pvpython, os.path.join(HERE, "record_exports.py"), script,
                    os.path.join(run, "records.json")],
                   cwd=run, capture_output=True, text=True, timeout=900)
    return check_run.check(spec, run), text


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "feedback_coverage")
    pvpython, data_dir = os.environ["PVPYTHON"], os.environ["DATA_DIR"]
    ids = sorted(d for d in os.listdir(TASKS_DIR) if d.startswith("task"))
    prompt_name = "full_prompt.txt"

    rows = []
    for tid in ids:
        spec = json.load(open(os.path.join(TASKS_DIR, tid, "spec.json")))
        prompt = open(os.path.join(TASKS_DIR, tid, prompt_name), encoding="utf-8").read()
        for variant in [f for f in evaluate_validator.FAULTS if f is not None]:
            res = run_variant(spec, variant, pvpython, data_dir, out)
            if res is None:
                continue
            check, text = res
            if check["satisfied"]:
                rows.append({"task": tid, "variant": variant, "status": "NOT_DETECTED"})
                print("%-7s %-26s NOT DETECTED" % (tid, variant), flush=True)
                continue
            msg = repair_feedback.build_feedback(spec, check, text, prompt)
            parts = {}
            for c in check["failed_checks"]:
                if c not in REQUIRED:
                    continue
                for prop, pats in REQUIRED[c].items():
                    ok = all(re.search(p, msg) for p in pats)
                    parts["%s.%s" % (c, prop)] = ok
            actionable = bool(parts) and all(parts.values())
            # the message must also restate the original request, which is what stops the model
            # rewriting the script against a task it has to guess
            restates = "original request" in msg.lower()
            rows.append({"task": tid, "variant": variant, "failed": check["failed_checks"],
                         "parts": parts, "restates_request": restates,
                         "status": "OK" if actionable and restates else "INCOMPLETE"})
            print("%-7s %-26s %-28s restates=%s %s"
                  % (tid, variant, ",".join(check["failed_checks"]), restates,
                     "OK" if actionable and restates else "INCOMPLETE: %s" %
                     [k for k, v in parts.items() if not v]), flush=True)

    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "results.json"), "w"), indent=2)

    print("\n========= FEEDBACK GENERATOR COVERAGE =========")
    judged = [r for r in rows if r["status"] != "NOT_DETECTED"]
    ok = [r for r in judged if r["status"] == "OK"]
    print("detected faults judged: %d" % len(judged))
    print("messages naming the requirement, the observation and a concrete fix,")
    print("and restating the original request:  %d/%d" % (len(ok), len(judged)))
    by = {}
    for r in judged:
        key = r["variant"]
        by.setdefault(key, [0, 0])
        by[key][1] += 1
        if r["status"] == "OK":
            by[key][0] += 1
    print("\nby fault class:")
    for k in sorted(by):
        print("   %-26s %d/%d" % (k, by[k][0], by[k][1]))
    missed = [r for r in rows if r["status"] == "NOT_DETECTED"]
    if missed:
        print("\nnot detected (no message to generate): %d" % len(missed))


if __name__ == "__main__":
    main()
