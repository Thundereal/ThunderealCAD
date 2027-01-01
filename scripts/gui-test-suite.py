"""gui-test-suite.py: the tests/gui suite on Windows, in one mode or two, with the
checks of docs/SmokeTesting.md sec 2.2 (1 the log, 2 dialogs, 8 the end).

Each test registered in tests/gui/CMakeLists.txt (fc_add_gui_test) is run by
scripts/gui-test.cmd with GT_CHECKS=1, in each mode asked for:

  normal  the GUI test profile, as the suite always runs
  clone   on a COPY of a real profile (GT_CLONE): its user.cfg and system.cfg,
          no normalising, the window at its stored size, the screen's own DPI

and the two are compared test by test: a log line, a message box or an end
finding of the clone run that the normal run of the same test does not have
is a finding of the clone. summary.md and summary.json in --out say how many
pass in both, which fail only under the clone, and what the checks found.

Two things keep that comparison about the profile and not the rig:

- user.cfg keys (check 8) are held against the normal run by KEY: a key the
  normal run of the same test wrote is the test's own (its SetBool/SetInt) or
  any profile's, whether the clone run added it or changed it. A key the clone
  run removed is held only against a removal: the normal run writing a key
  the clone's run loses is a finding.
- the log is compared at one verbosity: the clone's copy of the profile has
  its BaseApp/LogLevels group taken out, as the test profile has none, so a
  profile logging at a higher level does not count as new log lines.

A test's registered ENVIRONMENT -- set_property(TEST <name> [APPEND] PROPERTY
ENVIRONMENT ...) or set_tests_properties(<names> PROPERTIES ENVIRONMENT ...) in
the same file, what ctest gives it on Linux -- is given to its run here too
(registered_env below says which entries, and who wins over the caller). The
suite starts by listing every test that has one, and names any entry it cannot
apply; each test's line after its verdict says what it was given.

A run already in --out with its verdict is not run again (--again to redo):
a suite of hours can be stopped and picked up.

A PASS whose log holds Python tracebacks -- an exception in a callback the
test did not claim, which its own verdict never sees -- is said: "PASS with
N tracebacks" on its line, and in summary.md and summary.json, by test. A
WARN, not a failure, for now: it becomes one when the tests that have them
are fixed or each has a reason.

It exits 0 only when every test has a verdict in every mode and passed or
skipped in each; a failure, a stale WASM viewer or a missing verdict make it
1 (the counts are in summary.md either way). It exited 0 whatever the
results before 2026-11-30; gui-test-attribute.py, its one caller in the
tree, reads the verdicts and not the status.

  python scripts/gui-test-suite.py --out D:/runs/smoke --jobs 3
      --runner D:/path/runx.cmd --addons D:/path/test-addons/Mod
      [--modes normal,clone] [--clone %APPDATA%/Thundereal] [--filter regex]

--runner is what FC_RUNNER is for gui-test.cmd: a .cmd that puts the run-time on
PATH and runs the rest. It is run once, at the start, and every test gets the
environment it makes: by itself it took 9 s of each test on opwin's box (Visual
Studio's vcvars64 and conda activate, register 1046).

At the start and at the end the suite says which screens Windows has, the size,
scale and rate of each, whether the display is on, and how many frames a second
Windows composes, with a WARNING under FEW_FRAMES (register 1208). The hidden
desktops have the same screens and the same frames. A monitor switched off or
gone may leave another screen, smaller or with some five frames a second while it
sleeps, and tests that passed in the morning are red in the evening, alone too:
one that waits a fixed time for a panel, one that clicks where a smaller window
has something else.

A test whose program has written no log START_LIMIT seconds after its launch is
ended and started once more, its first folder kept as <name>.not-started
(register 1041).

The clone run gets --addons as its Mod; the normal run gets
none, as the suite always runs. The profile folder given to --clone is only
read, once: its user.cfg and system.cfg are copied to <out>/profile at the
start, and every clone run starts from that copy.
"""
import argparse
import concurrent.futures
import json
import os
import platform
import re
import runpy
import subprocess
import sys
import threading
import time
import uuid

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The line a browser test ends on when build/wasm is older than the tree:
# scripts/wasm-viewer-source.py's, which says why
STALE_VIEWER = runpy.run_path(os.path.join(REPO, "scripts", "wasm-viewer-source.py"))["STALE"]


def cmake_text(cmake):
    """tests/gui/CMakeLists.txt with its comments taken out"""
    with open(cmake, encoding="utf-8") as f:
        return re.sub(r"#[^\n]*", "", f.read())


def registered(cmake):
    """(name, script, timeout) of each fc_add_gui_test, in the file's order"""
    text = cmake_text(cmake)
    tests = []
    # the script stops at the bracket: a row without options has nothing between
    for m in re.finditer(r"fc_add_gui_test\(\s*(\S+)\s+([^\s)]+)([^)]*)\)", text):
        name, script, rest = m.groups()
        if name == "name":  # the function's own definition
            continue
        t = re.search(r"--timeout\s+(\d+)", rest)
        tests.append((name, script, int(t.group(1)) if t else 300))
    return tests


# A test's registered ENVIRONMENT is its own condition: ctest gives it on Linux,
# and until 2026-12-01 this suite read only fc_add_gui_test and ran without it --
# GuiSketchHiDpiSizes got no QT_SCALE_FACTOR and failed its precondition, the GL
# sketch label tests ran on the default renderer, GuiTaskPanelKeptSheetView ran
# its default kind and GuiTitleBarKeepsItsRoom never had its seed profile.
#
# Who wins, key by key:
# - the registration over the caller's environment: a key a test registers is
#   the condition it is about (a caller's QT_SCALE_FACTOR=1 must not make the
#   HiDpi test vacuous);
# - the suite over the registration for the keys it sets itself (SUITE_KEYS);
#   FC_BUILD=${CMAKE_BINARY_DIR}, in every registration, is the suite's --build
#   or gui-test.cmd's default build anyway;
# - never from a registration: the keys that point a run at a profile other
#   than its own made home (PROFILE_KEYS). The suite clears them for every
#   normal run to keep the real profile out of reach, and that stands. A seed
#   (GT_SEED_CFG) is applied: it is a file copied INTO the test's own home, and
#   gui-test.cmd fails a run whose seed is not there.
# An entry not applied for any other reason -- a variable other than KNOWN, a
# generator expression, one of those keys -- is named at the start of the run.
# LD_PRELOAD alone is left out without a word: a Linux loader variable, and the
# tests that need it say SKIP here.
SUITE_KEYS = {"GT_CHECKS", "FC_PYTHON", "GT_DESKTOP_NAME", "FC_RUNNER", "FC_BUILD"}
PROFILE_KEYS = {"GT_CLONE", "GT_NO_PROFILE", "GT_ADDONS", "GT_EXPECT_OLD", "FREECAD_USER_HOME"}


def cmake_args(body):
    """The arguments of a CMake command's body, quoted ones unquoted"""
    return [m.group(1) if m.group(1) is not None else m.group(2)
            for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([^\s"]+)', body)]


def cache_values(build):
    """{name: value} of the build tree's CMakeCache.txt, {} without one"""
    values = {}
    try:
        with open(os.path.join(build, "CMakeCache.txt"), encoding="utf-8",
                  errors="replace") as f:
            for line in f:
                m = re.match(r"([A-Za-z_][\w.+-]*):[A-Z_]+=(.*)$", line.rstrip("\r\n"))
                if m:
                    values[m.group(1)] = m.group(2)
    except OSError:
        pass
    return values


def cmake_true(value):
    """CMake's truth of a variable's value (if(<variable>))"""
    v = (value or "").strip().upper()
    return bool(v) and v not in ("0", "OFF", "NO", "FALSE", "N", "IGNORE", "NOTFOUND") \
        and not v.endswith("-NOTFOUND")


def branch_conditions(text):
    """[(start, end, conditions)] of the if()/elseif()/else() branches in
    `text`, each with the conditions it stands under as [(kind, body)] from the
    outermost in: ("if", body) taken, ("not", body) one an earlier branch of
    the same block took, so not this one"""
    word = re.compile(r"\b(if|elseif|else|endif)\s*\(", re.IGNORECASE)
    out, stack, pos = [], [], 0
    while True:
        m = word.search(text, pos)
        if not m:
            break
        depth, i = 0, m.end() - 1
        end = -1
        while i < len(text):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    end = i
                    break
            i += 1
        if end < 0:
            break
        kw, cond = m.group(1).lower(), " ".join(text[m.end():end].split())
        pos = end + 1
        if kw == "if":
            stack.append({"start": pos, "prior": [], "cond": [("if", cond)], "under": [
                c for b in stack for c in b["cond"]]})
        elif kw in ("elseif", "else") and stack:
            b = stack[-1]
            out.append((b["start"], m.start(), b["under"] + b["cond"]))
            b["prior"] += [("not", c) for k, c in b["cond"] if k == "if"]
            b["start"] = pos
            b["cond"] = b["prior"] + ([("if", cond)] if kw == "elseif" else [])
        elif kw == "endif" and stack:
            b = stack.pop()
            out.append((b["start"], m.start(), b["under"] + b["cond"]))
    return out


def system_values(build):
    """cache_values(), and what CMake calls the system it configured for: this one's"""
    cache = cache_values(build)
    system = platform.system()
    cache.setdefault("CMAKE_SYSTEM_NAME", system)
    for name, here in (("WIN32", system == "Windows"), ("UNIX", system != "Windows"),
                       ("APPLE", system == "Darwin")):
        cache.setdefault(name, "1" if here else "")
    return cache


def evaluate_one(cond, cache, known=False):
    """The truth of one if(), None where this cannot tell: VAR and
    VAR STREQUAL "x", each with NOT or without, joined by AND and OR, which
    CMake takes from left to right, neither before the other. A variable that
    is not in `cache` is false, or with `known` one this cannot tell: it may
    be set in the file itself"""
    value = join = None
    for part in re.split(r"\s+(AND|OR)\s+", cond):
        if part in ("AND", "OR"):
            join = part
            continue
        m = re.fullmatch(r"(NOT\s+)?([A-Za-z_][\w.+-]*)", part)
        eq = re.fullmatch(r'(NOT\s+)?([A-Za-z_][\w.+-]*)\s+STREQUAL\s+"?([^"]*)"?', part)
        if m:
            one = cmake_true(cache.get(m.group(2)))
        elif eq:
            one = cache.get(eq.group(2)) == eq.group(3)
        else:
            return None
        if known and (m or eq).group(2) not in cache:
            return None
        if (m or eq).group(1):
            one = not one
        value = one if join is None else (value and one) if join == "AND" else (value or one)
    return value


def evaluate(conditions, cache):
    """True, False, or the condition it cannot evaluate (evaluate_one)"""
    for kind, cond in conditions:
        value = evaluate_one(cond, cache)
        if value is None:
            return "if(%s)" % cond
        if kind == "not":
            value = not value
        if not value:
            return False
    return True


def conditions_at(branches, at):
    """The conditions `at` stands under, of branch_conditions()"""
    conds = []
    for start, end, c in branches:
        if start <= at < end and len(c) > len(conds):
            conds = c
    return conds


def left_out(text, cache):
    """({row: its conditions}, {row: its conditions}) of the rows in `text`
    (cmake_text) inside an if(): first those it leaves out, false in this build
    and on this system, where cmake would register none (register 1681); then
    those under a condition this cannot tell, which are not left out: such a row
    runs, and says SKIP where it has nothing to do"""
    branches = branch_conditions(text)
    out, unsure = {}, {}
    for m in re.finditer(r"fc_add_gui_test\(\s*(\S+)", text):
        conds = conditions_at(branches, m.start())
        truths = []
        for kind, cond in conds:
            value = evaluate_one(cond, cache, known=True)
            truths.append(not value if kind == "not" and value is not None else value)
        where = out if False in truths else unsure if None in truths else None
        if where is not None:
            where[m.group(1)] = " and ".join(
                "%sif(%s)" % ("not " if kind == "not" else "", cond) for kind, cond in conds)
    return out, unsure


def addons_given(value, known):
    """Whether a registered GT_ADDONS may be given: gui-test.sh links it as
    the Mod folder of the run's own made home and refuses a home in the
    user's profile, so a folder of the source tree, or a path a cache variable
    of the build names (${FC_TEST_OPTICS_MOD}), is applied"""
    names = re.findall(r"\$\{(\w+)\}", value)
    if re.fullmatch(r"\$\{(\w+)\}", value) and names[0] in known \
            and names[0] not in ("CMAKE_CURRENT_SOURCE_DIR", "CMAKE_SOURCE_DIR",
                                 "CMAKE_BINARY_DIR"):
        return True
    path = os.path.normpath(re.sub(r"\$\{(\w+)\}", lambda v: known.get(v.group(1), ""), value))
    return path.startswith(os.path.normpath(REPO) + os.sep)


def registered_env(text, build):
    """({test: [(key, value)]}, [(test, entry, why not applied)]) from the
    ENVIRONMENT properties in `text` (cmake_text), `build` standing for
    ${CMAKE_BINARY_DIR}. A property set inside an if() counts as CMake counts
    it: the condition read from the build's CMakeCache.txt (a cache variable,
    if(VAR) / if(NOT VAR)), not applied where false; one it cannot evaluate is
    dropped and said. ${VAR} of a cache variable is known too."""
    found = {}
    cache = system_values(build)
    branches = branch_conditions(text)
    undecided = {}

    def standing(at):
        conds = conditions_at(branches, at)
        return evaluate(conds, cache) if conds else True

    # a body runs to the first ")" outside a quoted argument
    body = r'((?:"(?:[^"\\]|\\.)*"|[^")])*)\)'
    for m in re.finditer(r"set_property\s*\(\s*TEST\s+" + body, text):
        a = cmake_args(m.group(1))
        verdict = standing(m.start())
        if verdict is False:
            continue
        if verdict is not True:
            for name in a[:a.index("PROPERTY")] if "PROPERTY" in a else []:
                if name not in ("APPEND", "APPEND_STRING"):
                    undecided.setdefault(name, verdict)
            continue
        if "PROPERTY" not in a or a[a.index("PROPERTY") + 1:a.index("PROPERTY") + 2] != [
                "ENVIRONMENT"]:
            continue
        i = a.index("PROPERTY")
        for name in a[:i]:
            if name not in ("APPEND", "APPEND_STRING"):
                found.setdefault(name, []).extend(a[i + 2:])
    for m in re.finditer(r"set_tests_properties\s*\(" + body, text):
        a = cmake_args(m.group(1))
        if "PROPERTIES" not in a:
            continue
        verdict = standing(m.start())
        if verdict is False:
            continue
        if verdict is not True:
            for name in a[:a.index("PROPERTIES")]:
                undecided.setdefault(name, verdict)
            continue
        i = a.index("PROPERTIES")
        pairs = a[i + 1:]
        for k in range(0, len(pairs) - 1, 2):
            if pairs[k] == "ENVIRONMENT":
                for name in a[:i]:
                    found.setdefault(name, []).append(pairs[k + 1])
    known = dict(cache)
    known.update({
        "CMAKE_CURRENT_SOURCE_DIR": os.path.join(REPO, "tests", "gui"),
        "CMAKE_SOURCE_DIR": REPO,
        "CMAKE_BINARY_DIR": build,
    })
    env, dropped = {}, []
    for name, cond in undecided.items():
        dropped.append((name, "a property set inside %s" % cond,
                        "a condition this runner cannot evaluate"))
    for name, values in found.items():
        for value in values:
            for entry in value.split(";"):
                key, _, val = entry.partition("=")
                if not key or key == "LD_PRELOAD":
                    continue
                if key == "FC_BUILD":
                    continue
                why = None
                unknown = [v for v in re.findall(r"\$\{(\w+)\}", val) if v not in known]
                if "$<" in val:
                    why = "a generator expression"
                elif unknown:
                    why = "${%s} is not known here" % unknown[0]
                elif key == "GT_ADDONS" and addons_given(val, known):
                    why = None   # the made home's own Mod link (gui-test.sh)
                elif key in PROFILE_KEYS:
                    why = "a key that points a run at another profile"
                elif key in SUITE_KEYS:
                    why = "a key the suite sets itself"
                if why:
                    dropped.append((name, entry, why))
                    continue
                if "${" in val:
                    val = os.path.normpath(
                        re.sub(r"\$\{(\w+)\}", lambda v: known[v.group(1)], val))
                env.setdefault(name, []).append((key, val))
    return env, dropped


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return [line.rstrip("\r\n") for line in f]


# Seconds. A program that starts at all has its log in a few, and the slowest whole
# start measured, beside a build of sixteen jobs, took 26 (register 1046)
START_LIMIT = 90

# Frames a second that Windows composes, under which the suite warns. Measured on one
# box: 50 to 111 with the display on, or off with the monitor still there; 4 or 5 with
# it off and a virtual screen alone (register 1208)
FEW_FRAMES = 30


def prepared_env(runner):
    """The environment the runner gives what it runs, made once. It comes by the pipe
    and is written to no file: a caller's environment may hold a token or a key"""
    mark = "gui-test-suite environment:"
    code = "import json, os, sys; print('\\n' + sys.argv[1] + json.dumps(dict(os.environ)))"
    why = ""
    for _ in range(3):
        try:
            # call: a runner with a blank in its path, as gui-test.cmd calls it
            done = subprocess.run(["cmd", "/c", "call", runner, sys.executable, "-I", "-c", code,
                                   mark],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180)
            # json.dumps writes ASCII, whatever the console's code page
            for line in done.stdout.decode("ascii", "replace").splitlines():
                if line.startswith(mark):
                    env = json.loads(line[len(mark):])
                    env.pop("FC_RUNNER", None)
                    return env
            why = "exit %s and no environment printed" % done.returncode
        # said by its kind alone: neither text may bring what was printed along
        except (subprocess.SubprocessError, OSError, ValueError) as e:
            why = type(e).__name__
    sys.exit("gui-test-suite: the runner made no environment: %s" % why)


def launch(cmd, out, env, limit):
    """The launcher's exit code, or "timeout", or "not started" for a program that has no
    log after START_LIMIT; and the last of what the launcher printed"""
    log = os.path.join(out, "FreeCAD.log")
    printed = out + ".launcher.txt"
    started = time.time()
    begun = False
    with open(printed, "wb") as to:
        proc = subprocess.Popen(cmd, env=env, cwd=REPO, stdout=to, stderr=subprocess.STDOUT)
        while True:
            try:
                rc = proc.wait(1)
                break
            except subprocess.TimeoutExpired:
                took = time.time() - started
                # not in the first seconds: a folder of an earlier run has its log until
                # the launcher has replaced it
                begun = begun or (took > 5 and os.path.exists(log))
                if took <= limit and (begun or took <= START_LIMIT):
                    continue
                subprocess.run(["taskkill", "/t", "/f", "/pid", str(proc.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc.wait()
                rc = "timeout" if begun else "not started"
                break
    with open(printed, "rb") as f:
        tail = f.read().decode("utf-8", "replace")[-2000:]
    try:
        os.remove(printed)
    except OSError:
        pass  # held by something the launcher left: a file more in the output folder
    return rc, tail


def run_one(args, name, script, timeout, mode, desktop, test_env=()):
    out = os.path.join(args.out, mode, name)
    verdict_file = os.path.join(out, "suite-verdict.txt")
    if os.path.exists(verdict_file) and not args.again:
        return
    env = dict(args.env)
    env.update({
        "GT_CHECKS": "1",
        "FC_PYTHON": sys.executable,
        "GT_DESKTOP_NAME": desktop,
    })
    for key in ("GT_CLONE", "GT_ADDONS", "GT_SEED_CFG", "GT_EXPECT_OLD", "GT_NO_PROFILE",
                "GT_SCREEN"):
        env.pop(key, None)
    if args.build:
        env["FC_BUILD"] = args.build
    if mode == "clone":
        env["GT_CLONE"] = args.clone
        if args.addons:
            env["GT_ADDONS"] = args.addons
    # the test's registered environment, after the clears above and over the
    # caller's (registered_env: none of its keys is one cleared for the profile)
    env.update(dict(test_env))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    started = time.time()
    cmd = ["cmd", "/c", os.path.join(REPO, "scripts", "gui-test.cmd"),
           os.path.join(REPO, "tests", "gui", script), out, str(timeout)]
    rc, tail = launch(cmd, out, env, timeout + 240)
    again = rc == "not started"
    if again:
        # a folder that cannot be moved is gui-test.cmd's to replace
        try:
            os.replace(out, "%s.not-started-%d" % (out, started))
        except OSError:
            pass
        rc, tail = launch(cmd, out, env, timeout + 240)
    result = read(os.path.join(out, "result.txt"))
    fails = [l for l in result if l.startswith("FAIL") or l.startswith("ABORT")]
    verdict = {
        "name": name, "mode": mode, "rc": rc, "seconds": round(time.time() - started),
        "passed": rc == 0 and not fails and any(l.startswith("DONE") for l in result),
        # SKIP lines and nothing else: gui-test.cmd's exit 77. Counted apart,
        # neither a pass nor a failure
        "skipped": (rc == 77 and not fails and any(l.startswith("DONE") for l in result)
                    and not any(l.startswith("PASS") for l in result)),
        "fails": fails[:5], "tail": tail if rc != 0 else "",
        # the browser tests' one line for a viewer the tree has moved past
        # (scripts/wasm-viewer-source.py): counted apart from real failures
        "stale_viewer": any(l.startswith(STALE_VIEWER) for l in fails),
        "env": ["%s=%s" % kv for kv in test_env],
        "started_twice": again,
    }
    os.makedirs(out, exist_ok=True)
    with open(verdict_file, "w", encoding="utf-8") as f:
        json.dump(verdict, f)


TRACEBACK = "Traceback (most recent call last)"
# a skip's reason naming an environment variable the run did not set
UNSET = re.compile(r"\b([A-Z][A-Z0-9_]+) is unset\b")


def load(args, name, mode):
    out = os.path.join(args.out, mode, name)
    try:
        with open(os.path.join(out, "suite-verdict.txt"), encoding="utf-8") as f:
            verdict = json.load(f)
    except (OSError, ValueError):
        return None
    verdict["checks"] = read(os.path.join(out, "checks.txt"))
    # Python tracebacks the run's log has: one header each, counted where it
    # stands -- gui-test-checks.py keeps every Err: line, repeats included,
    # but a header can follow a second "Err: " or close a line a warning
    # without its newline began ("...ShapeMaterialErr: Traceback")
    verdict["tracebacks"] = sum(c.count(TRACEBACK) for c in verdict["checks"]
                                if c.startswith("log | "))
    return verdict


def said(v):
    """A verdict as the run's line and summary.md say it"""
    if v and v["passed"]:
        n = v.get("tracebacks", 0)
        return "PASS with %d traceback%s" % (n, "" if n == 1 else "s") if n else "PASS"
    return "SKIP" if v and v.get("skipped") else "FAIL"


CFG_FINDING = "end | user.cfg "


def cfg_key(check):
    """A check-8 finding ("end | user.cfg added /Root/...") as (wrote, key): wrote is
    True for added or changed, False for removed; None for any other check"""
    if not check.startswith(CFG_FINDING):
        return None
    parts = check[len(CFG_FINDING):].split(" ", 1)  # the kind, then the key
    if len(parts) != 2:
        return None
    return (parts[0] != "removed", parts[1])


def pin_log_levels(cfg):
    """Take BaseApp/LogLevels out of the clone's copy of user.cfg (the test
    profile has none); what it held, as "name=value" strings"""
    import xml.etree.ElementTree as ET

    if not os.path.exists(cfg):
        return []
    tree = ET.parse(cfg)
    removed = []
    for base in tree.getroot().iter("FCParamGroup"):
        if base.get("Name") != "BaseApp":
            continue
        for group in list(base):
            if group.tag == "FCParamGroup" and group.get("Name") == "LogLevels":
                removed += ["%s=%s" % (c.get("Name"), c.get("Value", c.text or ""))
                            for c in group]
                base.remove(group)
    if removed:
        tree.write(cfg, encoding="utf-8", xml_declaration=True)
    return removed


def summarise(args, tests, modes):
    rows = []
    cfg_keys = {}
    for name, script, _ in tests:
        v = {m: load(args, name, m) for m in modes}
        if any(x is None for x in v.values()):
            continue
        row = {"name": name, "script": script}
        for m in modes:
            # a skip fails nothing: row[m] is True for it, as for a pass
            # (summary.json, which gui-test-attribute.py reads, keeps that
            # meaning); the counts below tell the two apart by _skipped
            row[m] = v[m]["passed"] or v[m].get("skipped", False)
            row[m + "_skipped"] = v[m].get("skipped", False)
            # the variables a skip says are unset ("SKIP PUPPETEER_PATH is
            # unset ..."): the browser rows skip so under a runner that sets
            # none of them, and quietly, unless the summary says it
            row[m + "_unset"] = sorted({u for l in read(os.path.join(args.out, m, name,
                                                                     "result.txt"))
                                        if l.startswith("SKIP")
                                        for u in UNSET.findall(l)}) if row[m + "_skipped"] else []
            row[m + "_stale"] = v[m].get("stale_viewer", False)
            # a pass whose log has Python tracebacks: a WARN, not a failure
            row[m + "_tracebacks"] = v[m].get("tracebacks", 0) if v[m]["passed"] else 0
        if "clone" in modes and "normal" in modes:
            base = set(v["normal"]["checks"])
            # a key the clone run wrote and the normal run wrote too (added on the
            # empty test profile, changed on the clone) is the same write; a key
            # the clone run lost while the normal run wrote it is not
            base_keys = {k for k in map(cfg_key, base) if k is not None}
            new = [c for c in v["clone"]["checks"]
                   if c not in base and cfg_key(c) not in base_keys]
            row["new_in_clone"] = new
            row["clone_fails"] = v["clone"]["fails"]
            for c in new:
                if c.startswith("end | user.cfg"):
                    cfg_keys[c] = cfg_keys.get(c, 0) + 1
        for m in modes:
            row[m + "_checks"] = v[m]["checks"]
        rows.append(row)

    def count(pred):
        return [r for r in rows if pred(r)]

    lines = ["# GUI suite: %s" % ", ".join(modes), ""]
    lines.append("%d tests with a verdict in every mode, of %d registered." % (
        len(rows), len(tests)))
    skipped = count(lambda r: any(r[m + "_skipped"] for m in modes))
    lines.append("%d skipped in some mode (SKIP and nothing else; each says why in its "
                 "result.txt): %s" % (len(skipped), ", ".join(r["name"] for r in skipped) or "none"))
    unset = sorted({u for r in rows for m in modes for u in r[m + "_unset"]})
    if unset:
        lines.append("%d of them for an unset variable (%s): this run did not set what "
                     "they need (docs/Testing.md, \"A GUI test's skip\")" % (
                         len(count(lambda r: any(r[m + "_unset"] for m in modes))),
                         ", ".join(unset)))
    warned = count(lambda r: any(r[m + "_tracebacks"] for m in modes))
    lines.append("%d passed with Python tracebacks in some mode (a WARN, not a failure: "
                 "an exception the test did not claim; checks.txt lists them, FreeCAD.log "
                 "has them): %s" % (len(warned), ", ".join(
                     "%s (%s)" % (r["name"], ", ".join(
                         "%d %s" % (r[m + "_tracebacks"], m) if len(modes) > 1
                         else str(r[m + "_tracebacks"])
                         for m in modes if r[m + "_tracebacks"]))
                     for r in warned) or "none"))
    stale = count(lambda r: any(r[m + "_stale"] for m in modes))
    lines.append("%d failed for a stale WASM viewer in some mode (rebuild build/wasm; not a "
                 "defect of theirs): %s" % (len(stale), ", ".join(r["name"] for r in stale)
                                           or "none"))
    pinned = read(os.path.join(args.out, "profile", "pinned.txt"))
    if "clone" in modes and pinned:
        lines.append("The clone's LogLevels taken out, as the test profile has none: %s." %
                     ", ".join(pinned))
    if "clone" in modes and "normal" in modes:
        both = count(lambda r: r["normal"] and r["clone"]
                     and not r["normal_skipped"] and not r["clone_skipped"])
        skip_some = count(lambda r: r["normal"] and r["clone"]
                          and (r["normal_skipped"] or r["clone_skipped"]))
        only_clone = count(lambda r: r["normal"] and not r["clone"])
        only_normal = count(lambda r: not r["normal"] and r["clone"])
        neither = count(lambda r: not r["normal"] and not r["clone"])
        lines += ["", "| | tests |", "|---|---|",
                  "| pass in both | %d |" % len(both),
                  "| skip in some mode, fail in neither | %d |" % len(skip_some),
                  "| fail only under the clone | %d |" % len(only_clone),
                  "| fail only on the test profile | %d |" % len(only_normal),
                  "| fail in both | %d |" % len(neither), ""]
        lines += ["## Fail only under the clone", ""]
        for r in only_clone:
            lines.append("- `%s`: %s" % (r["name"], "; ".join(r["clone_fails"][:3])))
        lines += ["", "## Fail in both", ""]
        for r in neither:
            lines.append("- `%s`" % r["name"])
        lines += ["", "## Checks: new under the clone (log, dialog, end; user.cfg keys below)",
                  ""]
        for r in rows:
            new = [c for c in r["new_in_clone"] if not c.startswith("end | user.cfg")]
            if new:
                lines.append("- `%s`" % r["name"])
                for c in new[:12]:
                    lines.append("  - %s" % c)
                if len(new) > 12:
                    lines.append("  - ... %d more" % (len(new) - 12))
        lines += ["", "## user.cfg keys the clone runs changed, by how many tests", ""]
        for key, n in sorted(cfg_keys.items(), key=lambda kv: -kv[1]):
            lines.append("- %d: %s" % (n, key[len("end | "):]))
    else:
        # a skip is neither a pass nor a failure (docs/Testing.md, "A GUI
        # test's skip"): counted apart, so one SKIP is not "1 pass"
        for m in modes:
            lines.append("%s: %d pass (%d of them with tracebacks), %d skip, %d fail" % (
                m, len(count(lambda r: r[m] and not r[m + "_skipped"])),
                len(count(lambda r: r[m + "_tracebacks"])),
                len(count(lambda r: r[m + "_skipped"])), len(count(lambda r: not r[m]))))
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
    print("\n".join(lines[:16]))
    # The exit status (main): a run that is not all passes is not 0, so a
    # caller cannot take a report of failures for a pass. A skip passes; a
    # stale viewer, a failure and a test with no verdict in some mode do not.
    failed = [r["name"] for r in rows if not all(r[m] for m in modes)]
    missing = len(tests) - len(rows)
    return failed, missing


def screens():
    """What Windows has for a screen: (one text for each, the main one first; the
    display on, off or dimmed, None if not told; frames composed in a second)"""
    import ctypes
    from ctypes import wintypes as wt

    user32, power = ctypes.WinDLL("user32"), ctypes.WinDLL("powrprof")

    class Info(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("all", wt.RECT), ("work", wt.RECT),
                    ("flags", wt.DWORD), ("name", wt.WCHAR * 32)]

    class Mode(ctypes.Structure):  # DEVMODEW, a display's
        _fields_ = [("name", wt.WCHAR * 32), ("version", wt.WORD * 2), ("size", wt.WORD),
                    ("extra", wt.WORD), ("fields", wt.DWORD), ("place", wt.LONG * 2),
                    ("turned", wt.DWORD * 2), ("shorts", ctypes.c_short * 5),
                    ("form", wt.WCHAR * 32), ("dots", wt.WORD), ("bits", wt.DWORD),
                    ("width", wt.DWORD), ("height", wt.DWORD), ("flags", wt.DWORD),
                    ("rate", wt.DWORD), ("rest", wt.DWORD * 8)]

    # the pixels a screen has, and not those shown to a program that knows no scale
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    before = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    found = []
    called = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT),
                                wt.LPARAM)

    def one(monitor, _dc, _rect, _data):
        info, mode = Info(), Mode()
        info.size, mode.size = ctypes.sizeof(Info), ctypes.sizeof(Mode)
        user32.GetMonitorInfoW(wt.HMONITOR(monitor), ctypes.byref(info))
        user32.EnumDisplaySettingsW(info.name, wt.DWORD(0xFFFFFFFF), ctypes.byref(mode))
        dpi = (wt.UINT(), wt.UINT())
        ctypes.WinDLL("shcore").GetDpiForMonitor(wt.HMONITOR(monitor), 0, ctypes.byref(dpi[0]),
                                                 ctypes.byref(dpi[1]))
        main = bool(info.flags & 1)
        found.append((not main, "%s%s %dx%d at %d %%, %d Hz" % (
            info.name.replace("\\\\.\\", ""), " (main)" if main else "",
            info.all.right - info.all.left, info.all.bottom - info.all.top,
            round(dpi[0].value / 0.96), mode.rate)))
        return True

    user32.EnumDisplayMonitors(None, None, called(one), 0)
    if before:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(before))

    # GUID_CONSOLE_DISPLAY_STATE: told once at the registration, from another thread
    told, state = threading.Event(), []
    heard = ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p, wt.ULONG, ctypes.c_void_p)

    def hear(_context, _type, setting):
        # POWERBROADCAST_SETTING: a GUID, the data's length, the data
        state.append(ctypes.c_uint32.from_address(setting + 20).value)
        told.set()
        return 0

    class Heard(ctypes.Structure):
        _fields_ = [("call", heard), ("context", ctypes.c_void_p)]

    which = (ctypes.c_ubyte * 16).from_buffer_copy(
        uuid.UUID("6fe69556-704a-47a0-8f24-c28d936fda47").bytes_le)
    asked, handle = Heard(heard(hear), None), ctypes.c_void_p()
    if power.PowerSettingRegisterNotification(ctypes.byref(which), 2, ctypes.byref(asked),
                                              ctypes.byref(handle)) == 0:
        told.wait(2)
        power.PowerSettingUnregisterNotification(handle)
    display = {0: "off", 1: "on", 2: "dimmed"}.get(state[0]) if state else None

    flush, frames = ctypes.WinDLL("dwmapi").DwmFlush, 0
    begun = time.monotonic()
    while time.monotonic() - begun < 1.0:
        if flush() != 0:  # nothing is composed: no wait either
            frames = None
            break
        frames += 1
    if frames is not None:
        frames = round(frames / (time.monotonic() - begun))
    return [text for _, text in sorted(found)], display, frames


def say_screens(when):
    """The line of screens() at the start and the end; a suite does not fail by it"""
    try:
        found, display, frames = screens()
    except Exception as e:  # noqa: BLE001 -- any: a line for the reader and no more
        print("screens at the %s: not read (%s: %s)" % (when, type(e).__name__, e), flush=True)
        return
    print("screens at the %s: %s; the display %s; %s frames a second" % (
        when, "; ".join(found) or "none", display or "not told",
        "no" if frames is None else frames), flush=True)
    if frames is not None and frames < FEW_FRAMES:
        print("WARNING: under %d frames a second: what waits for a window to paint is slow,"
              " and a test that waits a fixed time may be red by that alone. Turn the display"
              " on and run it again" % FEW_FRAMES, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--runner", required=True, help="the .cmd that makes the run-time's environment")
    ap.add_argument("--modes", default="normal,clone")
    ap.add_argument("--clone", default=os.path.join(os.environ.get("APPDATA", ""), "Thundereal"))
    ap.add_argument("--addons", default="")
    ap.add_argument("--build", default="")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--filter", default="")
    ap.add_argument("--again", action="store_true")
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()
    modes = [m for m in args.modes.split(",") if m]
    # patterns separated by "+" or ",": cmd takes a "|" for a pipe, and a
    # comma for the end of an argument
    patterns = [p for p in re.split(r"[+,]", args.filter) if p] or [""]
    cmake = os.path.join(REPO, "tests", "gui", "CMakeLists.txt")
    build = args.build or os.environ.get("FC_BUILD") or os.path.join(
        REPO, "build", "win-relwithdebinfo-801")
    every = registered(cmake)
    elsewhere, unsure = left_out(cmake_text(cmake), system_values(build))
    every = [t for t in every if t[0] not in elsewhere]
    for name, cond in sorted(elsewhere.items()):
        print("left out, as cmake does here: %s, in %s" % (name, cond), flush=True)
    for name, cond in sorted(unsure.items()):
        print("not left out, this cannot tell its condition: %s, in %s" % (name, cond), flush=True)
    tests = [t for t in every
             if any(re.search(p, t[0]) for p in patterns)
             and os.path.exists(os.path.join(REPO, "tests", "gui", t[1]))]
    # The registered environments, listed in full at the start whatever the
    # filter: a set_property added to the file shows up here on its next run.
    names = {t[0] for t in every}
    test_envs, dropped = registered_env(cmake_text(cmake), build)
    test_envs = {n: kv for n, kv in test_envs.items() if n in names}
    in_run = {t[0] for t in tests}
    print("registered environment: %d of %d tests, %d of them in this run (a key a test"
          " registers wins over the caller's; the profile keys are never taken from it)" % (
              len(test_envs), len(every), len(in_run & set(test_envs))), flush=True)
    for n, kv in sorted(test_envs.items()):
        print("  %s%s: %s" % (n, "" if n in in_run else " (not in this run)",
                              " ".join("%s=%s" % e for e in kv)), flush=True)
    for n, entry, why in dropped:
        if n in names:
            print("  NOT APPLIED %s: %s -- %s" % (n, entry, why), flush=True)
    os.makedirs(args.out, exist_ok=True)
    if "clone" in modes:
        # One copy taken at the start, and every clone run made from it: the
        # profile may be in use, and change, while a suite of hours runs
        import shutil

        snap = os.path.join(args.out, "profile")
        if not os.path.exists(os.path.join(snap, "user.cfg")):
            os.makedirs(snap, exist_ok=True)
            for name in ("user.cfg", "system.cfg"):
                src = os.path.join(args.clone, name)
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(snap, name))
        # the log compared at the test profile's verbosity; a copy made by an
        # earlier run of the suite is pinned as well, once
        removed = pin_log_levels(os.path.join(snap, "user.cfg"))
        if removed:
            with open(os.path.join(snap, "pinned.txt"), "a", encoding="utf-8") as f:
                f.write("".join(r + "\n" for r in removed))
        args.clone = snap
    if not args.summary_only:
        say_screens("start")
        args.env = prepared_env(args.runner)
        work = [(t, m) for t in tests for m in modes]
        desktops = ["fcad-gui-suite-%d" % i for i in range(args.jobs)]
        free = list(desktops)
        lock = threading.Lock()
        done = [0]

        def job(item):
            (name, script, timeout), mode = item
            with lock:
                desktop = free.pop()
            try:
                run_one(args, name, script, timeout, mode, desktop, test_envs.get(name, ()))
            finally:
                with lock:
                    free.append(desktop)
                    done[0] += 1
                    v = load(args, name, mode)
                    print("%4d/%d %-6s %-60s %s" % (
                        done[0], len(work), mode, name, said(v)), flush=True)
                    if v and v.get("started_twice"):
                        print("          started twice: no log %d s after the first launch"
                              % START_LIMIT, flush=True)
                    if v and v.get("env"):
                        print("          with its registered environment: %s"
                              % " ".join(v["env"]), flush=True)

        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(job, work))
        say_screens("end")
    failed, missing = summarise(args, tests, modes)
    if failed or missing:
        print("gui-test-suite: %d failed in some mode (a stale viewer included), %d without a "
              "verdict in every mode: exit 1" % (len(failed), missing), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
