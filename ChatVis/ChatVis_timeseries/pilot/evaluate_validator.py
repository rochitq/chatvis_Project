"""Measure the validator's detection rate and false-alarm rate on scripts with known ground truth.

    PVPYTHON=<pvpython> DATA_DIR=<folder> xvfb-run -a python evaluate_validator.py <out_dir>

For every task, a correct reference script and each applicable injected fault are executed through
record_exports.py and judged by check_run.py. Ground truth is known by construction, so this yields:

  detection rate   = faulty runs correctly reported as not satisfied
  false-alarm rate = correct runs wrongly reported as not satisfied
  attribution      = whether the fault's own check is the one that fired

This evaluation uses no LLM, so it is reproducible and independent of model availability.
Writes results.json and prints a summary table.
"""
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_run  # noqa: E402
from reference_script import make_script  # noqa: E402

TASKS_DIR = os.path.join(HERE, "..", "tasks")
# fault -> the check that should fire (None = correct script, must be satisfied)
FAULTS = {None: None, "skip_last_time": "coverage", "wrong_time": "coverage", "by_position": "coverage",
          "wrong_variable": "variable", "drift_range": "color", "wrong_size": "size"}


def run_variant(task_dir, spec, fault, run_dir, pvpython, data_dir):
    os.makedirs(run_dir, exist_ok=True)
    for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
        dst = os.path.join(run_dir, os.path.basename(p))
        if not os.path.exists(dst):
            os.symlink(p, dst)
    for p in glob.glob(os.path.join(run_dir, "*.png")):
        os.remove(p)
    script = os.path.join(run_dir, "script.py")
    open(script, "w").write(make_script(spec, fault))
    t0 = time.time()
    proc = subprocess.run([pvpython, os.path.join(HERE, "record_exports.py"), script,
                           os.path.join(run_dir, "records.json")],
                          cwd=run_dir, capture_output=True, text=True, timeout=900)
    secs = time.time() - t0
    open(os.path.join(run_dir, "stderr.txt"), "w").write(proc.stderr)
    res = check_run.check(spec, run_dir)
    res["seconds"] = round(secs, 1)
    res["returncode"] = proc.returncode
    return res


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "validator_eval")
    pvpython, data_dir = os.environ["PVPYTHON"], os.environ["DATA_DIR"]
    ids = sorted(d for d in os.listdir(TASKS_DIR) if d.startswith("task"))
    rows = []
    for tid in ids:
        task_dir = os.path.join(TASKS_DIR, tid)
        spec = json.load(open(os.path.join(task_dir, "spec.json")))
        for fault, expect in FAULTS.items():
            if fault == "drift_range" and spec["color_policy"] != "fixed":
                continue  # a drifting range is permitted when the policy is automatic
            res = run_variant(task_dir, spec, fault, os.path.join(out, tid, fault or "correct"),
                              pvpython, data_dir)
            truth = "correct" if fault is None else "faulty"
            verdict = "satisfied" if res["satisfied"] else "not_satisfied"
            if fault is None:
                outcome = "true_negative" if res["satisfied"] else "FALSE_ALARM"
            elif not res["satisfied"]:
                outcome = "true_positive" if expect in res["failed_checks"] else "detected_wrong_check"
            else:
                outcome = "MISSED"
            rows.append({"task": tid, "fault": fault or "none", "truth": truth, "expected_check": expect,
                         "verdict": verdict, "failed_checks": res["failed_checks"], "outcome": outcome,
                         "color_policy": spec["color_policy"], "quantity": spec["quantity"],
                         "time_set": spec["time_set"], "seconds": res["seconds"]})
            print("%-7s %-15s %-13s %-22s %s" % (tid, fault or "none", truth,
                                                 ",".join(res["failed_checks"]) or "-", outcome), flush=True)
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "results.json"), "w"), indent=2)

    correct = [r for r in rows if r["truth"] == "correct"]
    faulty = [r for r in rows if r["truth"] == "faulty"]
    tp = [r for r in faulty if r["outcome"] in ("true_positive", "detected_wrong_check")]
    exact = [r for r in faulty if r["outcome"] == "true_positive"]
    fa = [r for r in correct if r["outcome"] == "FALSE_ALARM"]
    print("\n================ VALIDATOR EVALUATION ================")
    print("correct scripts : %d, false alarms: %d  -> false-alarm rate %.1f%%"
          % (len(correct), len(fa), 100.0 * len(fa) / max(len(correct), 1)))
    print("faulty  scripts : %d, detected    : %d  -> detection rate   %.1f%%"
          % (len(faulty), len(tp), 100.0 * len(tp) / max(len(faulty), 1)))
    print("correct check attributed: %d / %d (%.1f%%)"
          % (len(exact), len(faulty), 100.0 * len(exact) / max(len(faulty), 1)))
    print("\nby fault type:")
    for f in [k for k in FAULTS if k]:
        sub = [r for r in faulty if r["fault"] == f]
        if sub:
            d = sum(1 for r in sub if r["outcome"] == "true_positive")
            print("  %-15s %d/%d detected with the expected check" % (f, d, len(sub)))
    json.dump({"n_correct": len(correct), "n_false_alarm": len(fa), "n_faulty": len(faulty),
               "n_detected": len(tp), "n_exact_check": len(exact)},
              open(os.path.join(out, "summary.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
