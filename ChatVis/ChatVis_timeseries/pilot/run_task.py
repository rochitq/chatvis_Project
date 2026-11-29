"""Run the ChatVis agent on time-series tasks and record everything needed for the checks.

    python run_task.py --cond baseline|explicit [--tasks task01,task02|all] [--out <dir>]

Reuses the agent's own pieces (retrieval index, system prompt, LLM client, error-repair loop of run_one.py), so the
baseline behaves like ChatVis. Differences from run_one.py: one run directory per task with symlinked data, the
generated script is executed through record_exports.py, all attempts/stdout/stderr/timing are saved, and LLM calls
are retried on temporary overload (429/503).

Environment: PATH_TO_PVPYTHON, LLM_PROVIDER, LLM_MODEL (+ key), DATA_DIR (folder with vortex.pvd and the .vti files).
Run under a virtual display on headless machines, e.g. xvfb-run -a python run_task.py ...
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS_DIR = os.path.join(HERE, "..", "tasks")
AGENT_DIR = os.path.abspath(os.path.join(HERE, "..", "..", "ChatVis_agent"))
MAX_REPAIRS = 5                # error-repair attempts, same limit as run_one.py
MAX_VALIDATION_REPAIRS = 3     # validation-repair attempts, per the proposal
MAX_INNER_ERROR_REPAIRS = 2    # error repairs applied to a corrected script before judging it
RUN_TIMEOUT = 600        # seconds per script execution

sys.path.insert(0, HERE)
import check_run  # noqa: E402
import repair_feedback  # noqa: E402


def load_agent():
    os.chdir(AGENT_DIR)          # the agent reads operations.json from its own folder
    sys.path.insert(0, AGENT_DIR)
    import run_one as cv         # builds the retrieval index; defines process_prompt, system_prompt, llm
    return cv


class Chat:
    def __init__(self, cv):
        self.cv = cv
        self.calls = 0
        self.failed_calls = 0
        self.seconds = 0.0

    def __call__(self, system_prompt, user_prompt):
        for i in range(8):
            t0 = time.time()
            try:
                out = self.cv.llm.chat(system_prompt, user_prompt)
                self.seconds += time.time() - t0
                self.calls += 1
                return out
            except Exception as e:  # temporary overload or rate limit: wait and retry
                self.seconds += time.time() - t0
                self.failed_calls += 1
                print("LLM call failed (%s); retry %d" % (repr(e)[:120], i + 1), flush=True)
                time.sleep(min(30 * (i + 1), 120))
        raise RuntimeError("LLM unavailable after retries")


def link_data(run_dir, data_dir):
    for p in glob.glob(os.path.join(data_dir, "*.vti")) + glob.glob(os.path.join(data_dir, "*.pvd")):
        dst = os.path.join(run_dir, os.path.basename(p))
        if not os.path.exists(dst):
            os.symlink(p, dst)


def clear_outputs(run_dir):
    for p in glob.glob(os.path.join(run_dir, "*.png")) + [os.path.join(run_dir, "records.json")]:
        if os.path.exists(p):
            os.remove(p)


def outputs_of(run_dir):
    return glob.glob(os.path.join(run_dir, "*.png")) + [os.path.join(run_dir, "records.json")]


def snapshot_outputs(run_dir, dst):
    """Copy the images and records of the current state aside, so a worse repair can be undone."""
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst, exist_ok=True)
    for p in outputs_of(run_dir):
        if os.path.exists(p):
            shutil.copy2(p, dst)


def restore_outputs(src, run_dir):
    if not os.path.isdir(src):
        return
    clear_outputs(run_dir)
    for p in glob.glob(os.path.join(src, "*")):
        shutil.copy2(p, run_dir)


def quality(check, errors):
    """Ordering key for a run state; smaller is better.

    A validation repair must never leave the run worse than it found it. Without this the loop can turn
    a run that failed one requirement into one that fails all of them, or into one that crashes, and the
    condition would be measured as harmful when it is the repair attempt that should simply be discarded.
    """
    return (1 if errors else 0, 0 if check["satisfied"] else 1, len(check["failed_checks"]))


def execute(cv, script_path, run_dir, attempt):
    clear_outputs(run_dir)
    pvpython = cv.PVPYTHON_EXE
    cmd = [pvpython, os.path.join(HERE, "record_exports.py"), script_path, os.path.join(run_dir, "records.json")]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=run_dir, timeout=RUN_TIMEOUT)
        stdout, stderr, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, rc = (e.stdout or ""), "TIMEOUT after %ds\n" % RUN_TIMEOUT, -9
    secs = time.time() - t0
    with open(os.path.join(run_dir, "attempt%d_stdout.txt" % attempt), "w", encoding="utf-8") as f:
        f.write(stdout if isinstance(stdout, str) else stdout.decode("utf-8", "replace"))
    with open(os.path.join(run_dir, "attempt%d_stderr.txt" % attempt), "w", encoding="utf-8") as f:
        f.write(stderr)
    return stderr, rc, secs


def run_one_task(cv, task_id, cond, out_root, data_dir, rep=1):
    task_dir = os.path.join(TASKS_DIR, task_id)
    spec = json.load(open(os.path.join(task_dir, "spec.json")))
    # "checked" uses the SAME prompt as the baseline: the only difference is the validation-repair loop,
    # so any improvement cannot be attributed to better wording.
    prompt_file = "explicit_prompt.txt" if cond == "explicit" else "full_prompt.txt"
    prompt = open(os.path.join(task_dir, prompt_file), encoding="utf-8").read()

    run_dir = os.path.abspath(os.path.join(out_root, cond, task_id if rep == 1 else "%s_r%d" % (task_id, rep)))
    os.makedirs(os.path.join(run_dir, "code"), exist_ok=True)
    link_data(run_dir, data_dir)
    os.environ["GEN_CODE_DIR"] = os.path.join(run_dir, "code")
    open(os.path.join(run_dir, "prompt_used.txt"), "w", encoding="utf-8").write(prompt)

    chat = Chat(cv)
    t_start = time.time()
    result = {"task": task_id, "condition": cond, "repeat": rep,
              "model": cv.llm.model, "provider": cv.llm.provider,
              "started": time.strftime("%Y-%m-%d %H:%M:%S"), "attempts": [], "no_code": False}

    unique_ops = cv.process_prompt(prompt)
    script = chat(cv.system_prompt, prompt + "Follow Example Operations \n%s" % unique_ops)
    errors = []
    for attempt in range(MAX_REPAIRS + 1):
        path = cv.extract_python_code(script, "%s-%s-r%d-a%d" % (task_id, cond, rep, attempt))
        if not path:
            result["no_code"] = True
            errors = ["no python code block in the model reply"]
            result["attempts"].append({"attempt": attempt, "no_code": True})
            break
        stderr, rc, secs = execute(cv, path, run_dir, attempt)
        errors = cv.extract_error_messages(stderr)
        result["attempts"].append({"attempt": attempt, "script": os.path.basename(path), "returncode": rc,
                                   "run_seconds": round(secs, 1), "errors": [e[:300] for e in errors]})
        print("%s/%s attempt %d: rc=%s errors=%d" % (cond, task_id, attempt, rc, len(errors)), flush=True)
        if not errors or attempt == MAX_REPAIRS:
            break
        followup = f"""
            I tried running the following Python script and encountered an error.

            **Error Message:**
            {errors}

            **Original Script:**
            {script}

            Can you help me fix the issue and provide a corrected version of the script?
            Please make sure the new script runs correctly without errors.
            """
        script = chat(cv.system_prompt, followup)

    check = check_run.check(spec, run_dir)
    result["check_before_repair"] = {"satisfied": check["satisfied"], "failed_checks": check["failed_checks"]}
    result["validation_repairs"] = []

    # ---- condition "checked": the contribution. The agent is told WHICH requirement failed and re-runs.
    if cond == "checked":
        best_dir = os.path.join(run_dir, "_best")
        best_check, best_errors, best_script = check, errors, script
        snapshot_outputs(run_dir, best_dir)      # the state the error loop finished in
        reverted = False
        for vattempt in range(1, MAX_VALIDATION_REPAIRS + 1):
            if errors or check["satisfied"]:
                break  # nothing to repair, or the script is crashing (the error loop above owns that case)
            feedback = repair_feedback.build_feedback(spec, check, script, prompt)
            if feedback is None:
                break
            open(os.path.join(run_dir, "feedback%d.txt" % vattempt), "w", encoding="utf-8").write(feedback)
            script = chat(cv.system_prompt, feedback)
            path = cv.extract_python_code(script, "%s-%s-r%d-v%d" % (task_id, cond, rep, vattempt))
            if not path:
                result["validation_repairs"].append({"attempt": vattempt, "no_code": True})
                break
            stderr, rc, secs = execute(cv, path, run_dir, 100 + vattempt)
            errors = cv.extract_error_messages(stderr)

            # A corrected script may itself contain an execution error. Hand it to the agent's own
            # error-repair loop before judging the validation repair: otherwise a single mistyped
            # property name discards a repair that had already fixed the requirement, and the module is
            # measured on the model's API accuracy rather than on whether the feedback was actionable.
            n_inner = 0
            while errors and n_inner < MAX_INNER_ERROR_REPAIRS:
                n_inner += 1
                followup = f"""
                I tried running the following Python script and encountered an error.

                **Error Message:**
                {errors}

                **Original Script:**
                {script}

                Can you help me fix the issue and provide a corrected version of the script?
                Please make sure the new script runs correctly without errors, and that it still
                satisfies every requirement of the original request.
                """
                script = chat(cv.system_prompt, followup)
                path = cv.extract_python_code(script, "%s-%s-r%d-v%de%d" % (task_id, cond, rep, vattempt, n_inner))
                if not path:
                    break
                stderr, rc, secs = execute(cv, path, run_dir, 100 + vattempt)
                errors = cv.extract_error_messages(stderr)
                print("%s/%s validation-repair %d, error-fix %d: rc=%s errors=%d"
                      % (cond, task_id, vattempt, n_inner, rc, len(errors)), flush=True)

            check = check_run.check(spec, run_dir)
            improved = quality(check, errors) < quality(best_check, best_errors)
            if improved:
                best_check, best_errors, best_script = check, errors, script
                snapshot_outputs(run_dir, best_dir)
            result["validation_repairs"].append({
                "attempt": vattempt, "script": os.path.basename(path), "returncode": rc,
                "run_seconds": round(secs, 1), "errors_after": len(errors),
                "satisfied_after": check["satisfied"], "failed_after": check["failed_checks"],
                "kept": improved})
            print("%s/%s validation-repair %d: satisfied=%s failed=%s kept=%s"
                  % (cond, task_id, vattempt, check["satisfied"], check["failed_checks"], improved), flush=True)

        # A repair attempt that did not improve the run is discarded, together with the images it wrote.
        if quality(check, errors) > quality(best_check, best_errors):
            restore_outputs(best_dir, run_dir)
            check, errors, script, reverted = best_check, best_errors, best_script, True
            print("%s/%s validation repair discarded: kept the better earlier result %s"
                  % (cond, task_id, check["failed_checks"]), flush=True)
        result["validation_repair_reverted"] = reverted
        if os.path.isdir(best_dir):
            shutil.rmtree(best_dir)

    result.update({"ran_without_errors": not errors, "n_repairs": len(result["attempts"]) - 1,
                   "n_validation_repairs": len(result["validation_repairs"]),
                   "llm_calls": chat.calls, "llm_failed_calls": chat.failed_calls,
                   "llm_seconds": round(chat.seconds, 1), "wall_seconds": round(time.time() - t_start, 1)})
    json.dump(check, open(os.path.join(run_dir, "check.json"), "w"), indent=2)
    result["satisfied"] = check["satisfied"]
    result["failed_checks"] = check["failed_checks"]
    json.dump(result, open(os.path.join(run_dir, "result.json"), "w"), indent=2)
    print("%s/%s DONE ran=%s satisfied=%s failed=%s" % (cond, task_id, result["ran_without_errors"],
                                                          result["satisfied"], result["failed_checks"]), flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", choices=["baseline", "explicit", "checked"], required=True)
    ap.add_argument("--tasks", default="all")
    ap.add_argument("--out", default=os.path.abspath("runs_pilot"))
    ap.add_argument("--reps", type=int, default=1, help="number of repeats per task")
    ap.add_argument("--rep-index", type=int, default=None,
                    help="run only this repeat number, so that repeats can be the outer loop of a study "
                         "and an interrupted run still leaves a balanced set of earlier repeats")
    args = ap.parse_args()
    out_root = os.path.abspath(args.out)  # resolve before the agent changes the working directory
    data_dir = os.environ["DATA_DIR"]
    ids = sorted(d for d in os.listdir(TASKS_DIR) if d.startswith("task")) if args.tasks == "all" else args.tasks.split(",")
    cv = load_agent()
    reps = [args.rep_index] if args.rep_index else range(1, args.reps + 1)
    for rep in reps:
      for tid in ids:
        try:
            run_one_task(cv, tid, args.cond, out_root, data_dir, rep)
        except Exception as e:  # keep going; a failed task is recorded and can be rerun with --tasks
            print("%s/%s r%d FAILED: %r" % (args.cond, tid, rep, e), flush=True)
            d = os.path.join(out_root, args.cond, tid if rep == 1 else "%s_r%d" % (tid, rep))
            os.makedirs(d, exist_ok=True)
            json.dump({"task": tid, "condition": args.cond, "runner_error": repr(e)}, open(os.path.join(d, "runner_error.json"), "w"))


if __name__ == "__main__":
    main()
