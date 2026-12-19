"""What a GT_NEUTRAL_HOME=1 run leaves in its home is reported and kept.

dwin, 2026-12-19, on gui-test.cmd: with the variable on, FreeCAD's home is a
folder of its own that the launcher removes after the run, and the end
checks still looked only under the output folder's home. The temp guard's
count of FreeCAD's own temporary folder read an empty folder, and a crash
log or dump went with the neutral home: a crash reported clean and its stack
was deleted. The same held for gui-test.sh, which removed the neutral home
with whatever was in it.

This runs a launcher on gui-test-neutral-home.py with GT_KIND=leftovers,
where the run leaves a crash.log where FreeCAD writes its own and a file in
FreeCAD's temporary folder, and reads what the launcher says and leaves.
Claims:
  - the row itself passes;
  - the launcher reports the crash file;
  - the temp guard counts the stray file in FreeCAD's own temporary folder,
    and lists it;
  - both are kept in the output folder after the run;
  - the neutral home is gone.

Usage: gui-test-neutral-home-leftovers.py <launcher> <row script> <outdir>
(scripts/gui-test.sh, or scripts\\gui-test.cmd on Windows). A launcher that
skips (77: held, no display) makes this skip too.
"""
import os
import re
import subprocess
import sys


def _hidden_run():
    """freecad.hiddenprocess's run(): the launcher started with no console
    window of its own (TestHiddenProcess's rule for tests/gui). This runs
    under the plain Python, where the freecad package may not import, so the
    module is loaded from the source tree beside this file -- it needs
    nothing but subprocess."""
    import importlib.util

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir,
                        "src", "Ext", "freecad", "hiddenprocess.py")
    spec = importlib.util.spec_from_file_location("hiddenprocess", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run


def main():
    launcher, script, out = sys.argv[1:4]
    env = dict(os.environ, GT_NEUTRAL_HOME="1", GT_KIND="leftovers")
    # gui-test.sh takes --timeout N; gui-test.cmd its timeout as the bare
    # third argument (it refuses anything but a number since dwin's run)
    if launcher.lower().endswith(".cmd"):
        cmd = ["cmd", "/c", launcher, script, out, "120"]
    else:
        cmd = [launcher, script, out, "--timeout", "120"]
    done = _hidden_run()(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, errors="replace")
    said = done.stdout
    print(said)
    if done.returncode == 77:
        print("SKIP the launcher skipped the run (77)")
        return 77
    fails = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
        if not cond:
            fails.append(name)

    check("the row passes", done.returncode == 0, "launcher exit %d" % done.returncode)
    m = re.search(r"gui-test: the run's home (.+?) \(GT_NEUTRAL_HOME\)", said)
    neutral = m.group(1).strip() if m else None
    check("the launcher says where the neutral home is", neutral is not None)

    check("the crash file is reported",
          re.search(r"gui-test: crash file left: .*crash\.log", said) is not None)
    # gui-test.sh: "temp guard: N left in the run's temporary folders"
    # gui-test.cmd: "temp guard: A left in the run's temporary folder, B in FreeCAD's own"
    own = re.search(r"temp guard: \d+ left in the run's temporary folder, (\d+) in FreeCAD's own",
                    said)
    count = re.search(r"temp guard: (\d+) left", said)
    counted = int(own.group(1)) if own else (int(count.group(1)) if count else 0)
    check("the temp guard counts the stray file in FreeCAD's own temporary folder",
          counted >= 1, own.group(0) if own else (count.group(0) if count else "no guard line"))
    check("and lists it",
          re.search(r"gui-test: temp left: .*stray-leftover\.txt", said) is not None)

    kept = {}
    for root, dirs, files in os.walk(out):
        for name in ("crash.log", "stray-leftover.txt"):
            if name in files:
                kept[name] = os.path.join(root, name)
    check("the crash file is kept in the output folder", "crash.log" in kept, kept)
    check("the stray file is kept in the output folder", "stray-leftover.txt" in kept, kept)
    check("the neutral home is gone", neutral is not None and not os.path.exists(neutral),
          neutral)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
