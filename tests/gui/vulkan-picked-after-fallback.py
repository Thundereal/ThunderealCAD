"""Vulkan picked by name after the default gave it up is tried again, once.

Where Vulkan is the default and cannot share its frame with the view's GL,
the program draws with OpenGL. A Vulkan the user then picks by name is
theirs, shared or not -- but the views' renderer had that name already, so
the pick changed nothing until the next start (register 889).

The programs this row starts have Vulkan as the default and are made to fall
back: on Linux by FC_BGFX_READBACK_SHARE=0, on Windows by leaving Direct3D 11
out, whose GL shares with no Vulkan there. Each has two views of one
document. Claims:
  - picked by name: Vulkan draws both views, no reason given, and both show
    the box;
  - back to Default: OpenGL again, both show the box;
  - with a Vulkan that cannot start (its loader is told of no driver): one
    pick is one try -- one line in the log, also after more frames and with
    a third view opened -- and OpenGL draws the box in every view, the reason
    given;
  - the same for the cells of a split view.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
CASE = os.environ.get("GT_VULKAN_CASE", "")
RP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
VULKAN = "bgfx - Vulkan"
OPENGL = "bgfx - OpenGL"


def wait(s):
    QTest.qWait(int(s * 1000))


def until(cond, bound=20.0):
    t = 0.0
    while not cond() and t < bound:
        wait(0.1)
        t += 0.1
    return cond()


# --- a session, in a program of its own


def views():
    out = []
    for name in FreeCAD.listDocuments():
        out += FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor")
    return out


def shows_box(view, path):
    """Whether the view's own frame has the box, which is red: a tenth of
    the picture at least, fitted as it is"""
    view.saveRenderDump(path)
    image = QtGui.QImage(path)
    if image.isNull():
        return False
    colours = [image.pixelColor(x, y) for y in range(0, image.height(), 4)
               for x in range(0, image.width(), 4)]
    red = sum(c.red() > c.green() + 60 and c.red() > c.blue() + 60 for c in colours)
    return red > len(colours) / 10


def tries(log):
    with open(log, encoding="utf-8", errors="replace") as f:
        return sum("render backend: Vulkan" in line or "asked bgfx for" in line for line in f)


def make(name):
    doc = FreeCAD.newDocument(name)
    doc.addObject("Part::Box", "Box").ViewObject.ShapeColor = (0.9, 0.1, 0.1)
    doc.recompute()
    FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    wait(1.5)


def session():
    seen = {}
    log = os.environ["GT_VULKAN_LOG"]

    def see(name):
        # each window in sight: one that is covered draws no frame
        area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
        area.tileSubWindows()
        wait(0.5)
        for v in views():
            v.fitAll()
            v.redraw()
        until(lambda: all(v.getRenderInfo()["backend"] for v in views()), 20)
        wait(1)
        FreeCADGui.updateGui()
        infos = [v.getRenderInfo() for v in views()]
        seen[name] = {
            "backends": [i["backend"] for i in infos],
            "reasons": [i["fellBack"] for i in infos],
            "boxes": [shows_box(v, os.path.join(OUT, "%s-%s-%d.png" % (CASE, name, n)))
                      for n, v in enumerate(views())],
            "tries": tries(log),
        }

    try:
        make("One")
        if CASE.endswith("split"):
            FreeCADGui.runCommand("Std_ViewSplitRight")
        else:
            FreeCADGui.runCommand("Std_ViewCreate")
        wait(1.5)
        FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        see("start")
        RP.SetString("Type", VULKAN)
        see("picked")
        if CASE.startswith("fails"):
            for _ in range(20):
                for v in views():
                    v.redraw()
                wait(0.1)
            make("Two")
            see("later")
        RP.SetString("Type", "Default")
        see("default")
    except Exception:
        seen["error"] = traceback.format_exc()
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        with open(os.environ["GT_VULKAN_OUT"], "w", encoding="utf-8") as f:
            json.dump(seen, f)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


# --- the row: the sessions, and what they saw


def parent():
    from freecad import hiddenprocess
    result = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

    def note(msg):
        with open(result, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")

    def check(name, cond, detail=""):
        note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
        return cond

    def run(case):
        home = os.path.join(OUT, "home-" + case)
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home)
        mine = FreeCAD.ConfigGet("UserParameter")
        if mine and os.path.isfile(mine):
            shutil.copyfile(mine, os.path.join(home, "user.cfg"))
        out = os.path.join(OUT, case + ".json")
        log = os.path.join(OUT, case + ".log")
        for path in (out, log):
            if os.path.exists(path):
                os.remove(path)
        env = dict(os.environ)
        env.update(GT_VULKAN_CASE=case, GT_VULKAN_OUT=out, GT_VULKAN_LOG=log,
                   FREECAD_USER_HOME=home, FC_BGFX_VULKAN="1")
        if sys.platform == "win32":
            env["FC_BGFX_D3D11"] = "0"
        else:
            env["FC_BGFX_READBACK_SHARE"] = "0"
        if case.startswith("fails"):
            nothing = os.path.join(OUT, "no-such-driver.json")
            env.update(VK_DRIVER_FILES=nothing, VK_ICD_FILENAMES=nothing)
        script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
        prog = hiddenprocess.Popen(
            [QtCore.QCoreApplication.applicationFilePath(),
             "--user-cfg", os.path.join(home, "user.cfg"),
             "--system-cfg", os.path.join(home, "system.cfg"), "--log-file", log, script],
            env=env, cwd=OUT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 150
        while time.monotonic() < end and prog.poll() is None:
            wait(0.3)
        ended = prog.poll() is not None
        if not ended:
            prog.kill()
        seen = {}
        if os.path.exists(out):
            with open(out, encoding="utf-8") as f:
                seen = json.load(f)
        for name in seen:
            note("INFO %s, %s: %s" % (case, name, str(seen[name]).replace("\n", " | ")))
        if check("%s: it ran and ended" % case,
                 ended and prog.returncode == 0 and seen and "error" not in seen,
                 prog.returncode):
            return seen
        return None

    def drawn(what, s, backend, count):
        check(what, s["backends"] == [backend] * count and all(s["boxes"]), s)

    def works(case):
        s = run(case)
        if not s:
            return
        drawn("%s: set up, the default fell back to OpenGL in both views" % case, s["start"],
              OPENGL, 2)
        drawn("%s: Vulkan picked draws both views" % case, s["picked"], VULKAN, 2)
        check("%s: and no reason is given" % case, s["picked"]["reasons"] == [False, False],
              s["picked"]["reasons"])
        drawn("%s: back on Default, OpenGL draws both" % case, s["default"], OPENGL, 2)

    def fails(case):
        s = run(case)
        if not s:
            return
        drawn("%s: set up, the default fell back to OpenGL in both views" % case, s["start"],
              OPENGL, 2)
        note("INFO %s: tries logged %s" % (case, {n: s[n]["tries"] for n in s}))
        # what bgfx comes up on instead is its own choice
        now = s["picked"]["backends"]
        check("%s: Vulkan picked, both views are drawn by another" % case,
              len(set(now)) == 1 and now[0] not in (None, VULKAN) and all(s["picked"]["boxes"]),
              s["picked"])
        check("%s: and the reason is given" % case,
              all(r and "Vulkan" in r for r in s["picked"]["reasons"]), s["picked"]["reasons"])
        check("%s: one pick is one try" % case,
              s["picked"]["tries"] == s["start"]["tries"] + 1,
              (s["start"]["tries"], s["picked"]["tries"]))
        check("%s: no more with more frames and a view more" % case,
              s["later"]["tries"] == s["picked"]["tries"],
              (s["picked"]["tries"], s["later"]["tries"]))
        check("%s: every view is drawn, the new one too" % case,
              len(s["later"]["boxes"]) == 3 and all(s["later"]["boxes"]), s["later"])

    try:
        if sys.platform == "darwin":
            note("SKIP no Vulkan on macOS")
        else:
            works("works")
            works("works-split")
            fails("fails")
            fails("fails-split")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, session if CASE else parent)
