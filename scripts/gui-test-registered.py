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
      [--summary-only]

Rules it keeps, as the Windows suite does:

- strictly one test at a time, and one run of this script at a time for the
  account: every test is a whole FreeCAD. The lock is the GUI lock
  scripts/gui-test.sh takes (GT_LOCK_FILE, /var/tmp/gui-test-registered.<uid>.lock),
  held EXCLUSIVE for the whole column, so no ctest GUI row of the account runs
  beside it; its runs are told so (GT_LOCK_HELD=1). A hold (GT_HOLD_FILE) whose
  token GT_HOLD_TOKEN does not name stops it before anything runs, exit 4;
- every test in a home of its own -- gui-test.sh makes it, under <out>/<name>;
- the registration wins over the caller's environment for a key it registers,
  but never for the keys that point a run at another profile (the suite's
  PROFILE_KEYS), and those are cleared from the caller's environment as well;
- a test with a verdict in --out is not run again (--again redoes it), so a
  run of hours can be stopped and picked up.

What a regular expression cannot know it says: registrations inside an if()
block are run all the same, and the header names them with their condition.
Each of them has to end in SKIP or PASS on its own where the condition is false
(the chess import says SKIP without the MaterialX submodule).

A test that registers an entry this runner cannot give -- a generator
expression ($<TARGET_FILE:...>), a variable it does not know, a key that points
a run at another profile, or LD_PRELOAD -- is NOT RUN: one line naming the
entry and why, counted on its own, neither a pass, a failure nor a skip. Run
without it, it would test something other than its registration asks (the
clock pair needs its preloaded shim; under ctest a missing one fails loudly,
and rightly). That holds everywhere, so the clock pair is NOT RUN on every
platform.

Before the first test it checks what gui-test.sh needs and it can see: the
launcher, <repo>/.conda/run.sh, the FreeCAD binary of the build gui-test.sh
will use, each selected script, and each registered seed profile
(GT_SEED_CFG). Anything missing is a setup error, not a row of failures: one
line, exit 2, nothing run. What gui-test.sh decides for itself -- its display,
xvfb-run on Linux -- it is left to decide.

Nothing here is platform-specific beyond what gui-test.sh decides: a bare
Linux box can run the set the same way.

A PASS whose run.log holds Python tracebacks -- an exception in a callback
the test did not claim, which its own verdict never sees -- is said, as the
Windows suite says it: "PASS with N tracebacks" on its line, and a WARN line
in the summary naming each with its count. A WARN, not a failure, for now.
The count is taken from run.log when the summary is made, so a column run
before this counted is counted by re-reading it.

--summary-only re-reads a finished column: the verdicts in --out, the
tracebacks counted afresh, summary.txt written again. It runs nothing and
needs neither FreeCAD nor the lock; a selected test without a verdict is
said so and makes the exit 1.

Exit 0 when every selected test has a verdict and passed, skipped or was not
run; 1 otherwise; 2 for a usage error, a setup error or a lock held by another
run.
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
TRACEBACK = SUITE["TRACEBACK"]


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


def preloads(text):
    """{test: [entry]} for every LD_PRELOAD entry registered in `text`, which
    registered_env leaves out without a word"""
    found = {}
    body = r'((?:"(?:[^"\\]|\\.)*"|[^")])*)\)'
    for m in re.finditer(r"set_property\s*\(\s*TEST\s+" + body, text):
        a = SUITE["cmake_args"](m.group(1))
        if "PROPERTY" not in a or a[a.index("PROPERTY") + 1:a.index("PROPERTY") + 2] != [
                "ENVIRONMENT"]:
            continue
        i = a.index("PROPERTY")
        for name in a[:i]:
            if name in ("APPEND", "APPEND_STRING"):
                continue
            for value in a[i + 2:]:
                for entry in value.split(";"):
                    if entry.startswith("LD_PRELOAD="):
                        found.setdefault(name, []).append(entry)
    for m in re.finditer(r"set_tests_properties\s*\(" + body, text):
        a = SUITE["cmake_args"](m.group(1))
        if "PROPERTIES" not in a:
            continue
        i = a.index("PROPERTIES")
        pairs = a[i + 1:]
        for k in range(0, len(pairs) - 1, 2):
            if pairs[k] == "ENVIRONMENT":
                for entry in pairs[k + 1].split(";"):
                    if entry.startswith("LD_PRELOAD="):
                        for name in a[:i]:
                            found.setdefault(name, []).append(entry)
    return found


def preflight(chosen, env_of, base_env):
    """What gui-test.sh needs and this can see; [] when all is there"""
    missing = []
    run_sh = os.path.join(REPO, ".conda", "run.sh")
    if not os.access(LAUNCHER, os.X_OK):
        missing.append("the launcher %s (not executable or not there)" % LAUNCHER)
    if not os.access(run_sh, os.X_OK):
        missing.append("%s, which gui-test.sh runs FreeCAD through" % run_sh)
    # the build gui-test.sh will take: GT_FC_BUILD, FC_BUILD, its default
    build = base_env.get("GT_FC_BUILD") or base_env.get("FC_BUILD") \
        or os.path.join(REPO, "build", "conda-relwithdebinfo-801")
    fcbin = os.path.join(build, "bin", "FreeCAD")
    if not os.access(fcbin, os.X_OK):
        missing.append("a FreeCAD binary at %s (--build, or FC_BUILD)" % fcbin)
    for name, script, _ in chosen:
        path = os.path.join(REPO, "tests", "gui", script)
        if not os.path.isfile(path):
            missing.append("%s's script %s" % (name, path))
        for key, val in env_of.get(name, []):
            if key == "GT_SEED_CFG" and not os.path.isfile(val):
                missing.append("%s's seed profile %s" % (name, val))
    return missing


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


def tracebacks(out, name):
    """Python tracebacks in a test's run.log: one header each, counted where
    it stands -- a header can follow other text on its line"""
    try:
        with open(os.path.join(out, name, "run.log"), errors="replace") as f:
            return f.read().count(TRACEBACK)
    except OSError:
        return 0


def said(line, n):
    """A verdict line with its PASS said as one with tracebacks, when it has"""
    if not n:
        return line
    return re.sub(r"^(\S+: PASS) ", r"\1 with %d traceback%s " % (n, "" if n == 1 else "s"),
                  line, count=1)


def given_text(pairs):
    return " ".join("%s=%s" % kv for kv in pairs) if pairs else "nothing registered"


def hold_path():
    return os.environ.get("GT_HOLD_FILE") or "/var/tmp/gui-test-registered.%d.hold" % os.getuid()


def hold_owner():
    """The owner a hold names when one stands against this run (its first
    line, \"\" for none), else None: no hold, or one whose token
    GT_HOLD_TOKEN names -- gui-test.sh's rule"""
    path = hold_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            owner = f.readline().strip()
    except OSError:
        owner = ""
    token = os.environ.get("GT_HOLD_TOKEN", "")
    if token and token == owner:
        return None
    return owner


def run_one(args, name, script, timeout, pairs, base_env):
    work = os.path.join(args.out, name)
    log = os.path.join(args.out, name + ".log")
    env = dict(base_env)
    env.update(pairs)
    # the column holds the GUI lock: the run must not wait for it
    env["GT_LOCK_HELD"] = "1"
    # <out>/<name> is this test's alone: the launcher empties it first
    env["GT_OWN_OUT"] = "1"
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
    ap.add_argument("--summary-only", action="store_true",
                    help="re-read the verdicts in --out and write the summary; run nothing")
    args = ap.parse_args()
    args.out = os.path.abspath(args.out)
    build = os.path.abspath(args.build) if args.build else ""

    tests = SUITE["registered"](CMAKE)
    text = SUITE["cmake_text"](CMAKE)
    env_of, dropped = SUITE["registered_env"](
        text, build or os.path.join(REPO, "build", "conda-relwithdebinfo-801"))
    conds = conditional(text)
    not_run = {}
    for name, entry, why in dropped:
        not_run.setdefault(name, []).append((entry, why))
    for name, entries in preloads(text).items():
        for entry in entries:
            not_run.setdefault(name, []).append(
                (entry, "a loader variable this runner does not set"))
    # only the GUI tests: the file registers a plain one or two beside them
    names = {t[0] for t in tests}
    not_run = {k: v for k, v in not_run.items() if k in names}
    # A registration CMake makes only under a condition false here (the Linux
    # block's on a Mac, read from the build's cache and this system's name) is
    # not one: NOT RUN, said. One it cannot read is run all the same, as before.
    cache = SUITE["cache_values"](build or os.path.join(REPO, "build", "conda-relwithdebinfo-801"))
    cache.setdefault("CMAKE_SYSTEM_NAME", __import__("platform").system())
    for name, cond in list(conds.items()):
        parts = []
        for piece in cond.split(" and "):
            m = re.fullmatch(r"(?:else)?if\((.*)\)", piece)
            parts.append(("if", m.group(1)) if m else None)
        if None in parts:
            continue
        if SUITE["evaluate"](parts, cache) is False and name in names:
            not_run.setdefault(name, []).append(
                (cond, "CMake does not register it on this system: false here"))
    conds = {k: v for k, v in conds.items() if k not in not_run}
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
    if not_run:
        head.append("NOT RUN, registered with an entry this runner cannot give:")
        for name in sorted(not_run):
            head.append("  %s: %s" % (name, "; ".join(
                "%s -- %s" % ew for ew in not_run[name])))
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

    if args.summary_only:
        if not os.path.isdir(args.out):
            print("no column in %s" % args.out)
            return 2
    else:
        missing = preflight(chosen, env_of, base_env)
        if missing:
            print("SETUP: gui-test.sh cannot run here, nothing was run -- missing: "
                  + "; ".join(missing))
            return 2
        held = hold_owner()
        if held is not None:
            print("held: %s (%s): nothing was run" % (hold_path(), held or "no owner named"))
            return 4
        os.makedirs(args.out, exist_ok=True)
        # The GUI lock gui-test.sh takes (shared, per run): exclusive here, for
        # the column -- a ctest's GUI rows wait for it, and it for them
        lock_path = os.environ.get("GT_LOCK_FILE") or os.path.join(
            "/var/tmp" if os.path.isdir("/var/tmp") else tempfile.gettempdir(),
            "gui-test-registered.%d.lock" % os.getuid())
        lock = open(lock_path, "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("another run holds the GUI lock %s: one FreeCAD at a time"
                  % lock_path)
            return 2
        # a hold made while the lock was being had
        held = hold_owner()
        if held is not None:
            print("held: %s (%s): nothing was run" % (hold_path(), held or "no owner named"))
            return 4
        with open(os.path.join(args.out, "header.txt"), "w") as f:
            f.write("\n".join(head) + "\n")
        print("\n".join(head), flush=True)

    lines = []
    warned = []
    for i, (name, script, timeout) in enumerate(chosen, 1):
        done = os.path.join(args.out, name + ".verdict")
        if name in not_run:
            entry, why = not_run[name][0]
            line = "NOT RUN %s: needs %s, which this runner cannot give (%s)" % (
                name, entry, why)
        elif os.path.exists(done) and (args.summary_only or not args.again):
            with open(done) as f:
                line = f.read().strip() + " [from an earlier run]"
        elif args.summary_only:
            line = "NO VERDICT %s: not run in this column" % name
        else:
            line = run_one(args, name, script, timeout, env_of.get(name, []), base_env)
        n = tracebacks(args.out, name) if line.startswith(name + ": PASS ") else 0
        line = said(line, n)
        if n:
            warned.append((name, n))
        lines.append(line)
        print("[%d/%d] %s" % (i, len(chosen), line), flush=True)

    tally = {"PASS": 0, "SKIP": 0, "FAIL": 0, "NOT RUN": 0}
    for line in lines:
        m = re.match(r"\S+: (PASS|SKIP|FAIL) ", line)
        if m:
            tally[m.group(1)] += 1
        elif line.startswith("NOT RUN "):
            tally["NOT RUN"] += 1
    warn = ("%d passed with Python tracebacks (a WARN, not a failure: an exception the test "
            "did not claim; its run.log has them): %s" % (
                len(warned), ", ".join("%s (%d)" % w for w in warned) or "none"))
    missing = sum(1 for line in lines if line.startswith("NO VERDICT "))
    total = "%d passed (%d of them with tracebacks), %d skipped, %d failed, %d not run%s, of %d" % (
        tally["PASS"], len(warned), tally["SKIP"], tally["FAIL"], tally["NOT RUN"],
        ", %d without a verdict" % missing if missing else "", len(chosen))
    with open(os.path.join(args.out, "summary.txt"), "w") as f:
        f.write("\n".join(lines + [warn, total]) + "\n")
    print(warn)
    print(total)
    return 0 if tally["PASS"] + tally["SKIP"] + tally["NOT RUN"] == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
