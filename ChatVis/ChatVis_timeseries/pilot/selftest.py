"""Check the recorder and checker with scripts whose outcome is known.

    PVPYTHON=<path to pvpython> DATA_DIR=<folder> xvfb-run -a python selftest.py [task01,task03,...] [outdir]

The correct script must be reported as satisfied; every injected fault must be reported as not satisfied
(for the fault's relevant check). Prints a table and exits with status 1 if anything is unexpected.
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_run  # noqa: E402
from reference_script import make_script  # noqa: E402

TASKS_DIR = os.path.join(HERE, "..", "tasks")
# fault -> check expected to fail (None = the run must be satisfied)
FAULTS = {None: None, "skip_last_time": "coverage", "wrong_time": "coverage", "by_position": "coverage",
          "wrong_variable": "variable", "drift_range": "color", "wrong_size": "size"}


def main():
    ids = sys.argv[1].split(",") if len(sys.argv) > 1 else ["task01", "task03", "task09", "task10"]
    out = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.abspath("selftest_out")
    pvpython, data_dir = os.environ["PVPYTHON"], os.environ["DATA_DIR"]
    bad, rows = 0, []
    for tid in ids:
        spec = json.load(open(os.path.join(TASKS_DIR, tid, "spec.json")))
        for fault, expect in FAULTS.items():
            if fault == "drift_range" and spec["color_policy"] != "fixed":
                continue  # fault only applies to fixed-range tasks
            if fault == "by_position" and spec["time_set"] == "early":
                pass  # early times 0-4 are positions 0-4: by_position is built to differ for this set
            run = os.path.join(out, tid, fault or "correct")
            os.makedirs(run, exist_ok=True)
            for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
                dst = os.path.join(run, os.path.basename(p))
                if not os.path.exists(dst):
                    os.symlink(p, dst)
            for p in glob.glob(os.path.join(run, "*.png")):
                os.remove(p)
            script = os.path.join(run, "script.py")
            open(script, "w").write(make_script(spec, fault))
            subprocess.run([pvpython, os.path.join(HERE, "record_exports.py"), script, os.path.join(run, "records.json")],
                           cwd=run, capture_output=True, text=True, timeout=600)
            res = check_run.check(spec, run)
            if fault is None:
                ok = res["satisfied"]
            else:
                ok = (not res["satisfied"]) and (expect in res["failed_checks"])
            bad += 0 if ok else 1
            rows.append((tid, fault or "correct", "satisfied" if res["satisfied"] else "failed:" + ",".join(res["failed_checks"]),
                         "OK" if ok else "UNEXPECTED"))
            print("%-7s %-15s %-32s %s" % rows[-1], flush=True)
    print("unexpected:", bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
