"""End-to-end test of the validation-and-repair loop, without waiting for the agent to produce a clean
run by chance.

    PVPYTHON=... DATA_DIR=... LLM_* set   python test_condition_c.py <task_id> <variant> <out_dir>

A script that RUNS CLEANLY but violates one requirement is built by the fault injector, executed through
the recorder, checked, converted into feedback, sent to the model, and re-checked. This exercises exactly
the path condition "checked" takes, so the contribution can be verified independently of how often the
agent happens to generate a runnable script.
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_run          # noqa: E402
import repair_feedback    # noqa: E402
import robustness_eval    # noqa: E402
import evaluate_validator  # noqa: E402
from reference_script import make_script  # noqa: E402


def build_faulty(spec, variant):
    """Return the text of a script that runs cleanly but violates one requirement.

    Two fault builders exist: reference_script.make_script covers the taxonomy the validator was designed
    against (skip_last_time, wrong_time, by_position, wrong_variable, drift_range, wrong_size), and
    robustness_eval.build covers the sensitivity and out-of-taxonomy variants. Dispatch on the name so a
    fault from either set can be used here.
    """
    if variant is not None and variant in evaluate_validator.FAULTS:
        if variant == "drift_range" and spec["color_policy"] != "fixed":
            return None
        return make_script(spec, variant)
    text, _ = robustness_eval.build(spec, variant)
    return text

TASKS_DIR = os.path.join(HERE, "..", "tasks")


def execute(pvpython, script_text, run_dir, tag):
    path = os.path.join(run_dir, "%s.py" % tag)
    with open(path, "w", encoding="utf-8") as f:
        f.write(script_text)
    for p in glob.glob(os.path.join(run_dir, "*.png")):
        os.remove(p)
    proc = subprocess.run([pvpython, os.path.join(HERE, "record_exports.py"), path,
                           os.path.join(run_dir, "records.json")],
                          cwd=run_dir, capture_output=True, text=True, timeout=900)
    with open(os.path.join(run_dir, "%s_stderr.txt" % tag), "w", encoding="utf-8") as f:
        f.write(proc.stderr)
    return proc


def main():
    task_id = sys.argv[1] if len(sys.argv) > 1 else "task01"
    variant = sys.argv[2] if len(sys.argv) > 2 else "range_off_050"
    out = os.path.abspath(sys.argv[3] if len(sys.argv) > 3 else "cond_c_test")

    spec = json.load(open(os.path.join(TASKS_DIR, task_id, "spec.json")))
    pvpython, data_dir = os.environ["PVPYTHON"], os.environ["DATA_DIR"]
    run_dir = os.path.join(out, task_id, variant)
    os.makedirs(run_dir, exist_ok=True)
    for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
        dst = os.path.join(run_dir, os.path.basename(p))
        if not os.path.exists(dst):
            os.symlink(p, dst)

    text = build_faulty(spec, variant)
    if text is None:
        print("variant %s does not apply to %s" % (variant, task_id))
        return 2

    proc = execute(pvpython, text, run_dir, "faulty")
    check = check_run.check(spec, run_dir)
    print("STEP 1  faulty script: returncode=%d  satisfied=%s  failed=%s"
          % (proc.returncode, check["satisfied"], check["failed_checks"]))
    if proc.returncode != 0:
        print("  the injected script crashed; this test needs a cleanly running script")
        return 2
    if check["satisfied"]:
        print("  the injected fault was not detected; nothing for the repair loop to act on")
        return 2

    prompt = open(os.path.join(TASKS_DIR, task_id, "full_prompt.txt"), encoding="utf-8").read()
    feedback = repair_feedback.build_feedback(spec, check, text, prompt)
    print("\nSTEP 2  feedback sent to the model:\n%s\n" % ("-" * 70))
    print(feedback[:1200])
    print("-" * 70)

    agent_dir = os.path.abspath(os.path.join(HERE, "..", "..", "ChatVis_agent"))
    os.chdir(agent_dir)
    sys.path.insert(0, agent_dir)
    sys.argv = ["x"]
    import run_one as cv                                    # noqa: E402

    reply = cv.llm.chat(cv.system_prompt, feedback)
    path = cv.extract_python_code(reply, "%s-condctest" % task_id)
    if not path:
        print("\nSTEP 3  the model returned no python code block")
        return 1
    repaired = open(path, encoding="utf-8").read()

    proc2 = execute(pvpython, repaired, run_dir, "repaired")
    errors = cv.extract_error_messages(proc2.stderr)
    print("\nSTEP 3  repaired script: returncode=%d errors=%d" % (proc2.returncode, len(errors)))

    # the corrected script may itself contain an execution error; give it to the agent's error loop
    for n in range(1, 3):
        if not errors:
            break
        followup = ("I tried running the following Python script and encountered an error.\n\n"
                    "**Error Message:**\n%s\n\n**Original Script:**\n%s\n\n"
                    "Can you help me fix the issue and provide a corrected version of the script?\n"
                    "Please make sure the new script runs correctly without errors, and that it still\n"
                    "satisfies every requirement of the original request." % (errors, reply))
        reply = cv.llm.chat(cv.system_prompt, followup)
        p = cv.extract_python_code(reply, "%s-condctest-e%d" % (task_id, n))
        if not p:
            break
        proc2 = execute(pvpython, open(p, encoding="utf-8").read(), run_dir, "repaired")
        errors = cv.extract_error_messages(proc2.stderr)
        print("STEP 3  error-fix %d: returncode=%d errors=%d" % (n, proc2.returncode, len(errors)))

    check2 = check_run.check(spec, run_dir)
    print("STEP 3  final: returncode=%d  satisfied=%s  failed=%s"
          % (proc2.returncode, check2["satisfied"], check2["failed_checks"]))

    print("\n================ RESULT ================")
    print("before repair: satisfied=%s failed=%s" % (check["satisfied"], check["failed_checks"]))
    print("after  repair: satisfied=%s failed=%s" % (check2["satisfied"], check2["failed_checks"]))
    print("VERDICT:", "REPAIRED" if check2["satisfied"] else "NOT REPAIRED")
    json.dump({"task": task_id, "variant": variant,
               "before": check["failed_checks"], "after": check2["failed_checks"],
               "repaired": check2["satisfied"]},
              open(os.path.join(run_dir, "cond_c_result.json"), "w"), indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
