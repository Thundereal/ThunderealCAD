"""The main window of a new profile fills the screen, and one the user sized keeps its size (1160).

On macOS a new profile's main window opened at 640x519 in the middle of a 1920x1080 screen,
and so did the next start, which had that size stored by then. The other rows do not see it:
the profile they start from maximizes the window.

Several starts are needed: this script starts the sessions below one after another, each
running this same script with its step in the environment (GT_WINDOW_STEP), without the rows'
profile, and each writes what it saw. The size is taken after the program's first two
seconds, in which it may still be set.

Claims:
  - a new profile: the window has nine tenths of the free screen at least, each way;
  - the start after it, with nothing done to the window: the same;
  - a new profile, started with a file: the same, and the file is open;
  - a stored size larger than the screen, from a bigger monitor: the same, and not larger
    than the screen;
  - a size the user gave it: the next start has it;
  - maximized by the user, where that can be done here: the next start has it maximized.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb, macOS).
"""
import json
import os
import re
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

STEP = os.environ.get("GT_WINDOW_STEP", "")
mw = FreeCADGui.getMainWindow


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


# --- a session: what it saw, and what the user does to the window


def session():
    seen = {}

    def see(name):
        w = mw()
        free = w.screen().availableGeometry()
        seen[name] = {
            "at": [w.x(), w.y()],
            "size": [w.width(), w.height()],
            "maximized": w.isMaximized(),
            "free": [free.width(), free.height()],
        }

    try:
        settle(2.5)
        see("start")
        seen["documents"] = list(FreeCAD.listDocuments())
        free = mw().screen().availableGeometry()
        if STEP == "size":
            mw().showNormal()
            settle(0.5)
            mw().resize(free.width() * 3 // 4, free.height() * 3 // 4)
        elif STEP == "maximize":
            mw().showMaximized()
        settle(1)
        see("end")
    except Exception:
        seen["error"] = traceback.format_exc()
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        with open(os.environ["GT_WINDOW_OUT"], "w", encoding="utf-8") as f:
            json.dump(seen, f)
        QtCore.QTimer.singleShot(300, mw().close)


# --- the row: the sessions one after another, and what they saw


def parent():
    from freecad import hiddenprocess

    OUT = os.environ["GT_OUT"]
    RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

    def note(msg):
        with open(RESULT, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")

    def check(name, cond, detail=""):
        note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
        return cond

    def cfg_of(home):
        return os.path.join(OUT, "home-" + home, "user.cfg")

    def run(case, home, step="look", file=None):
        folder = os.path.join(OUT, "home-" + home)
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(OUT, case.replace(" ", "-").replace(",", "") + ".json")
        env = dict(os.environ)
        env.update(GT_WINDOW_STEP=step, GT_WINDOW_OUT=out, FREECAD_USER_HOME=folder)
        script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
        args = [QtCore.QCoreApplication.applicationFilePath(), "--user-cfg", cfg_of(home),
                "--system-cfg", os.path.join(folder, "system.cfg")]
        prog = hiddenprocess.Popen(args + ([file] if file else []) + [script], env=env, cwd=OUT,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 100
        while time.monotonic() < end and prog.poll() is None:
            settle(0.3)
        ended = prog.poll() is not None
        if not ended:
            prog.kill()
        seen = {}
        if os.path.exists(out):
            with open(out, encoding="utf-8") as f:
                seen = json.load(f)
        note("INFO %s: %s" % (case, seen))
        ok = check("%s: it ran and ended" % case, ended and seen and "error" not in seen,
                   seen.get("error", "").replace("\n", " | ") or prog.returncode)
        return seen if ok else None

    def fills(case, seen):
        s = seen["start"]
        check("%s: the window fills the screen" % case,
              s["size"][0] >= 0.9 * s["free"][0] and s["size"][1] >= 0.9 * s["free"][1], s)

    def new_profile():
        a = run("a new profile", "plain")
        if a:
            fills("a new profile", a)
        b = run("the start after it", "plain")
        if b:
            fills("the start after it", b)

    def with_a_file():
        doc = FreeCAD.newDocument("Given")
        doc.addObject("App::FeatureTest", "Obj")
        path = os.path.join(OUT, "Given.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        a = run("a new profile and a file", "file", file=path)
        if a:
            fills("a new profile and a file", a)
            check("a new profile and a file: the file is open", a["documents"] == ["Given"],
                  a["documents"])

    def sized():
        a = run("a size given by the user", "sized", "size")
        if not a:
            return
        given = a["end"]
        if not check("a size given by the user: precondition, it has it, and is not maximized",
                     not given["maximized"] and given["size"][0] <= 0.8 * given["free"][0],
                     given):
            return
        b = run("the start after a size", "sized")
        if b:
            s = b["start"]
            check("the start after a size: the window has the user's size",
                  not s["maximized"] and all(abs(x - y) <= 4
                                             for x, y in zip(s["size"], given["size"])),
                  (given, s))

    def too_large():
        # the profile of the case before, its size as from a bigger monitor
        path = cfg_of("sized")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        text, n = re.subn(r'(<FCText Name="Geometry">)(-?\d+ -?\d+) \d+ \d+(</FCText>)',
                          r"\g<1>\g<2> 9000 7000\g<3>", text)
        if not check("a size larger than the screen: precondition, one is stored", n == 1, n):
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        a = run("a size larger than the screen", "sized")
        if a:
            fills("a size larger than the screen", a)
            s = a["start"]
            check("a size larger than the screen: it is not larger than the screen",
                  s["size"][0] <= s["free"][0] and s["size"][1] <= s["free"][1], s)

    def maximized():
        a = run("maximized by the user", "maximized", "maximize")
        if not a:
            return
        if not a["end"]["maximized"]:
            note("INFO maximized by the user: not possible here (no window manager)")
            return
        b = run("the start after maximized", "maximized")
        if b:
            check("the start after maximized: the window is maximized",
                  b["start"]["maximized"], b["start"])

    try:
        new_profile()
        with_a_file()
        sized()
        too_large()
        maximized()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(0 if STEP else 1500, session if STEP else parent)
