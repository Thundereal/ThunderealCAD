#!/usr/bin/env python3
"""gui-test-registered.py: the tests/gui suite where ctest does not register it,
one test at a time through scripts/gui-test.sh, each with its registered
environment.

tests/gui/CMakeLists.txt registers its tests only where xvfb-run is found, so a
Mac's ctest has none of them (gui-test.sh itself runs there, on the window
system's own platform). A loop over the scripts misses what a registration adds
-- QT_SCALE_FACTOR=2 for the HiDpi test, GT_KIND=sheet for the sheet view's,
a seed profile for the title bar's -- and a hand-kept table of those goes stale.
This reads the registrations the way scripts/gui-test-suite.py does on Windows,
with its own registered() and registered_env() (imported, not copied), and runs
each test as ctest would: gui-test.sh <script> <out>/<name> --timeout N, with
FC_BUILD and what the test registers.

  python3 scripts/gui-test-registered.py --out /tmp/gui-run
      [--build build/mac-relwithdebinfo-801] [--filter REGEX] [--again] [--list]

Rules it keeps, as the Windows suite does:

- strictly one test at a time, and one run of this script at a time for the
  account (a lock in the temporary folder): every test is a whole FreeCAD;
- every test in a home of its own -- gui-test.sh makes it, under <out>/<name>;
- the registration wins over the caller's environment for a key it registers,
  but never for the keys that point a run at another profile (the suite's
  PROFILE_KEYS), and those are cleared from the caller's environment as well;
- a test with a verdict in --out is not run again (--again redoes it), so a
  run of hours can be stopped and picked up.

What a regular expression cannot know it says: registrations inside an if()
block are run all the same, and the header names them with their condition.
Each of them has to end in SKIP or PASS on its own where the condition is false
(the Linux-only clock pair says SKIP, for one).

Nothing here is platform-specific beyond what gui-test.sh decides: a bare
Linux box can run the set the same way.

Exit 0 when every selected test has a verdict and passed or skipped; 1
otherwise; 2 for a usage error or a lock held by another run.
"""
import argparse
import fcntl
import os
import re
import runpy
import signal
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMAKE = os.path.join(REPO, "tests", "gui", "CMakeLists.txt")
LAUNCHER = os.path.join(REPO, "scripts", "gui-test.sh")
SUITE = runpy.run_path(os.path.join(REPO, "scripts", "gui-test-suite.py"),
                       run_name="gui_test_suite")


def balanced(text, start):
    """End of the parenthesised group opening at text[start] ("("), quotes
    respected; -1 when it does not close"""
    depth, i, n = 0, start, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def conditional(text):
    """{test: condition} for each fc_add_gui_test inside an if() block, from
    `text` (the suite's cmake_text, comments out)"""
    found, stack = {}, []
    word = re.compile(r"\b(if|elseif|else|endif|function|endfunction|macro|endmacro"
                      r"|fc_add_gui_test)\s*\(", re.IGNORECASE)
    pos = 0
    while True:
        m = word.search(text, pos)
        if not m:
            break
        kw = m.group(1).lower()
        end = balanced(text, m.end() - 1)
        if end < 0:
            break
        body = " ".join(text[m.end():end].split())
        pos = end + 1
        if kw == "if":
            stack.append(("if", "if(%s)" % body))
        elif kw == "elseif" and stack:
            stack[-1] = ("if", "elseif(%s)" % body)
        elif kw == "else" and stack:
            stack[-1] = ("if", "else of " + stack[-1][1])
        elif kw in ("function", "macro"):
            stack.append((kw, body))
        elif kw in ("endif", "endfunction", "endmacro") and stack:
            stack.pop()
        elif kw == "fc_add_gui_test":
            if any(k in ("function", "macro") for k, _ in stack):
                continue  # the function's own definition
            conds = [c for k, c in stack if k == "if"]
            if conds:
                found[body.split()[0]] = " and ".join(conds)
    return found


def counts(result):
    out = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    try:
        with open(result, errors="replace") as f:
            for line in f:
                for k in out:
                    if line.startswith(k):
                        out[k] += 1
    except OSError:
        pass
    return out


def given_text(pairs):
    return " ".join("%s=%s" % kv for kv in pairs) if pairs else "nothing registered"


def run_one(args, name, script, timeout, pairs, base_env):
    work = os.path.join(args.out, name)
    log = os.path.join(args.out, name + ".log")
    env = dict(base_env)
    env.update(pairs)
    # ctest's own limit for the test (tests/gui/CMakeLists.txt): the
    # launcher's and a minute, no less than 600
    ceiling = max(600, timeout + 60)
    cmd = [LAUNCHER, os.path.join(REPO, "tests", "gui", script), work,
           "--timeout", str(timeout)]
    t0 = time.monotonic()
    killed = False
    with open(log, "wb") as f, open(os.devnull, "rb") as nul:
        p = subprocess.Popen(cmd, cwd=REPO, env=env, stdin=nul, stdout=f,
                             stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = p.wait(timeout=ceiling)
        except subprocess.TimeoutExpired:
            killed = True
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            code = p.wait()
    took = time.monotonic() - t0
    c = counts(os.path.join(work, "result.txt"))
    if killed:
        verdict = "FAIL"
        why = "killed by this runner at %d s" % ceiling
    elif code == 0:
        verdict, why = "PASS", ""
    elif code == 77:
        verdict, why = "SKIP", ""
    else:
        verdict, why = "FAIL", ""
    line = "%s: %s (exit %s, %d pass %d fail %d skip, %d s%s) | given: %s" % (
        name, verdict, code, c["PASS"], c["FAIL"], c["SKIP"], took,
        ", " + why if why else "", given_text(pairs))
    with open(os.path.join(args.out, name + ".verdict"), "w") as f:
        f.write(line + "\n")
    return line


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="a folder for the runs and their verdicts")
    ap.add_argument("--build", default=os.environ.get("FC_BUILD", ""),
                    help="the build tree (FC_BUILD); default: $FC_BUILD, else gui-test.sh's")
    ap.add_argument("--filter", default="", help="run only the tests whose name this matches")
    ap.add_argument("--again", action="store_true", help="run tests that have a verdict too")
    ap.add_argument("--list", action="store_true", help="print the header and the tests; run nothing")
    args = ap.parse_args()
    args.out = os.path.abspath(args.out)
    build = os.path.abspath(args.build) if args.build else ""

    tests = SUITE["registered"](CMAKE)
    text = SUITE["cmake_text"](CMAKE)
    env_of, dropped = SUITE["registered_env"](
        text, build or os.path.join(REPO, "build", "conda-relwithdebinfo-801"))
    conds = conditional(text)
    sel = re.compile(args.filter) if args.filter else None
    chosen = [t for t in tests if not sel or sel.search(t[0])]

    base_env = dict(os.environ)
    cleared = sorted(k for k in SUITE["PROFILE_KEYS"] if k in base_env)
    for k in cleared:
        del base_env[k]
    if build:
        base_env["FC_BUILD"] = build

    head = ["%d tests registered in tests/gui/CMakeLists.txt; %d selected%s" % (
        len(tests), len(chosen), " (--filter %s)" % args.filter if args.filter else "")]
    head.append("build: %s%s" % (build or "gui-test.sh's default",
                                 "; GT_FC_BUILD=%s wins over it in gui-test.sh"
                                 % base_env["GT_FC_BUILD"] if base_env.get("GT_FC_BUILD") else ""))
    if cleared:
        head.append("cleared from this environment (they point a run at another profile): "
                    + " ".join(cleared))
    head.append("registered environment (%d tests):" % len(env_of))
    for name in sorted(env_of):
        head.append("  %s: %s" % (name, given_text(env_of[name])))
    if dropped:
        head.append("registered but not applied:")
        for name, entry, why in dropped:
            head.append("  %s: %s -- %s" % (name, entry, why))
    if conds:
        head.append("inside an if() this runner does not evaluate -- run all the same, each "
                    "must end in SKIP or PASS on its own where its condition is false:")
        for name in sorted(conds):
            head.append("  %s: %s" % (name, conds[name]))
    if args.list:
        print("\n".join(head))
        for name, script, timeout in chosen:
            print("%s %s %d" % (name, script, timeout))
        return 0

    os.makedirs(args.out, exist_ok=True)
    lock_path = os.path.join(tempfile.gettempdir(), "gui-test-registered.%d.lock" % os.getuid())
    lock = open(lock_path, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another gui-test-registered.py run holds %s: one FreeCAD at a time" % lock_path)
        return 2
    with open(os.path.join(args.out, "header.txt"), "w") as f:
        f.write("\n".join(head) + "\n")
    print("\n".join(head), flush=True)

    lines = []
    for i, (name, script, timeout) in enumerate(chosen, 1):
        done = os.path.join(args.out, name + ".verdict")
        if os.path.exists(done) and not args.again:
            with open(done) as f:
                line = f.read().strip() + " [from an earlier run]"
        else:
            line = run_one(args, name, script, timeout, env_of.get(name, []), base_env)
        lines.append(line)
        print("[%d/%d] %s" % (i, len(chosen), line), flush=True)

    tally = {"PASS": 0, "SKIP": 0, "FAIL": 0}
    for line in lines:
        m = re.match(r"\S+: (PASS|SKIP|FAIL) ", line)
        if m:
            tally[m.group(1)] += 1
    total = "%d passed, %d skipped, %d failed, of %d" % (
        tally["PASS"], tally["SKIP"], tally["FAIL"], len(chosen))
    with open(os.path.join(args.out, "summary.txt"), "w") as f:
        f.write("\n".join(lines + [total]) + "\n")
    print(total)
    return 0 if tally["PASS"] + tally["SKIP"] == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
