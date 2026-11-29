"""Summarize pilot runs.

    python summarize.py <runs_dir>        # runs_dir contains baseline/ and/or explicit/ with taskNN/result.json
"""
import json
import os
import sys


def main(root):
    rows = []
    for cond in ("baseline", "explicit", "checked"):
        d = os.path.join(root, cond)
        if not os.path.isdir(d):
            continue
        for tid in sorted(os.listdir(d)):
            p = os.path.join(d, tid, "result.json")
            if os.path.exists(p):
                rows.append(json.load(open(p)))
    rows.sort(key=lambda r: (r["condition"], r["task"], r.get("repeat", 1)))
    print("%-9s %-7s %-3s %-4s %-7s %-6s %-9s %-24s %-5s %-7s" % (
        "cond", "task", "rep", "ran", "errfix", "valfix", "satisfied", "failed checks", "calls", "secs"))
    for r in rows:
        print("%-9s %-7s %-3s %-4s %-7s %-6s %-9s %-24s %-5s %-7s" % (
            r["condition"], r["task"], r.get("repeat", 1), "yes" if r["ran_without_errors"] else "NO",
            r["n_repairs"], r.get("n_validation_repairs", 0),
            "yes" if r["satisfied"] else "NO", ",".join(r["failed_checks"]) or "-",
            r["llm_calls"], r["wall_seconds"]))
    print()
    for cond in ("baseline", "explicit", "checked"):
        rs = [r for r in rows if r["condition"] == cond]
        if not rs:
            continue
        ran = [r for r in rs if r["ran_without_errors"]]
        silent = [r for r in ran if not r["satisfied"]]  # ran without errors but missed a requirement
        print("%s: %d runs | %d ran without errors | %d satisfied all checks | %d ran cleanly but failed a requirement"
              % (cond, len(rs), len(ran), sum(r["satisfied"] for r in rs), len(silent)))
        before = [r for r in rs if r.get("check_before_repair")]
        if cond == "checked" and before:
            sb = sum(1 for r in before if r["check_before_repair"]["satisfied"])
            fixed = sum(1 for r in rs if not r.get("check_before_repair", {}).get("satisfied", True) and r["satisfied"])
            print("   satisfied BEFORE validation repair: %d ; repaired into satisfied by our loop: %d" % (sb, fixed))
        by = {}
        for r in rs:
            for c in r["failed_checks"]:
                by[c] = by.get(c, 0) + 1
        print("   failed checks:", by or "none")


if __name__ == "__main__":
    main(sys.argv[1])
