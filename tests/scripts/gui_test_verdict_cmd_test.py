"""The Windows GUI test launcher's verdict (scripts/gui-test.cmd), end to end,
on a stand-in for FreeCAD: a small .cmd that copies the lines of the "test
script" into the run's result file, leaves a crash log where a case asks for
one, and exits 0 or as the case says. Nothing of FreeCAD runs.

gui_test_verdict_test.sh asks the same of scripts/gui-test.sh. Per result, what
the launcher exits with and says:
  - PASS lines and DONE: PASS, 0;
  - SKIP lines and DONE: SKIP, 77;
  - a FAIL line, no DONE, or DONE with no claim: FAIL, 1;
  - PASS, DONE and an exit code other than 0, as a crash leaves it: FAIL, 1,
    with the code;
  - the same with exit code 0 and a crash log that says FATAL: FAIL, 1, with
    the log's name;
  - a crash log that says CAUGHT, of a worker that crashed: PASS, 0.
Until register 1633 the launcher passed a program that died after DONE.

Prints a PASS or FAIL line a case; exits 1 if a verdict is wrong.
"""
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# an access violation's code, as the process leaves it and cmd prints it
FAULT = "-1073741819"
ENTRY = "===== 2027-01-01 04:29:58.060  %-6s  pid 1  thread 1  a stand-in ====="
STANDIN = """@echo off
type "%GT_SCRIPT%" >> "%GT_RESULT%"
if defined STANDIN_CRASH copy /y "%STANDIN_CRASH%" "%FREECAD_USER_HOME%\\crash-1.log" > nul
exit %STANDIN_EXIT%
"""
# name, the result's lines, the exit code, the word of the crash log,
# the launcher's exit code, what it says
CASES = (
    ("pass", "PASS a claim|DONE", "0", "", 0, "gui-test: PASS"),
    ("skip", "SKIP not here|DONE", "0", "", 77, "gui-test: SKIP"),
    ("fail", "PASS one|FAIL another|DONE", "0", "", 1, "gui-test: FAIL (exit 0)"),
    ("no-done", "PASS a claim", "0", "", 1, "gui-test: FAIL, no DONE"),
    ("done-only", "DONE", "0", "", 1, "gui-test: FAIL, DONE with no claim"),
    ("dies-after-done", "PASS a claim|DONE", FAULT, "", 1,
     "gui-test: FAIL, the process wrote DONE but exited with " + FAULT),
    ("fatal-and-exit-0", "PASS a claim|DONE", "0", "FATAL", 1,
     "gui-test: FAIL, the process wrote DONE but its crash log says FATAL"),
    ("a-worker-crashed", "PASS a claim|DONE", "0", "CAUGHT", 0, "gui-test: PASS"),
)


def main():
    root = tempfile.mkdtemp(prefix="gtverdict")
    wrong = 0
    try:
        program = os.path.join(root, "standin.cmd")
        with open(program, "w", newline="\r\n") as f:
            f.write(STANDIN)
        for name, lines, code, word, want_rc, want in CASES:
            script = os.path.join(root, name + ".py")
            with open(script, "w", newline="\r\n") as f:
                f.write(lines.replace("|", "\n") + "\n")
            env = dict(os.environ, FC_EXE=program, STANDIN_EXIT=code)
            for key in ("FC_RUNNER", "GT_NEUTRAL_HOME", "GT_CLONE", "GT_CHECKS", "GT_SEED_CFG",
                        "GT_ADDONS", "STANDIN_CRASH"):
                env.pop(key, None)
            if word:
                env["STANDIN_CRASH"] = os.path.join(root, name + ".log")
                with open(env["STANDIN_CRASH"], "w", newline="\r\n") as f:
                    f.write(ENTRY % word + "\n\n")
            done = subprocess.run(
                ["cmd", "/c", os.path.join(REPO, "scripts", "gui-test.cmd"), script,
                 os.path.join(root, "out-" + name), "60"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            said = [s for s in done.stdout.splitlines()
                    if s.startswith(("gui-test: PASS", "gui-test: SKIP", "gui-test: FAIL"))]
            ok = done.returncode == want_rc and len(said) == 1 and said[0].startswith(want)
            print("%s %s: exit %d (want %d), said %s (want %r)"
                  % ("PASS" if ok else "FAIL", name, done.returncode, want_rc, said, want))
            if not ok:
                wrong += 1
                print("".join("    %s\n" % s for s in done.stdout.splitlines()[-8:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("DONE: " + ("%d verdict(s) wrong" % wrong if wrong else "every verdict as wanted"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
