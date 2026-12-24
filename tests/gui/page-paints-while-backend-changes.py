"""A TechDraw page that paints while the backend changes does not stop it.

With "Draw Pages with the 3D Renderer" on, a page that paints when no graphics
device is up starts one of its own. A backend picked takes the old device down
at once and starts the new one at the 3D view's next frame: a page painting in
between had its device in the way (register 903). The new backend was refused,
Vulkan until the next start of the program, and the page, taking its device to
be up still when it was gone, crashed the program at the switch after.

Each case is a program of its own, two pages and a 3D view of one document in
sight. A page is painted at once after the pick, so in the gap every time.
Claims, for a switch between the default backend and another, and for a Vulkan
picked by name after the default fell back from it (Windows and Linux). Where
the default is OpenGL off Windows there is no other backend but Vulkan, whose
case is the second one: the first says so and claims nothing more.
  - twice there and back: the 3D view is on the backend picked, the log has no
    refused start, and both pages show all their lines;
  - a PDF exported in the gap has its page, and the backend comes up after;
  - the last 3D view closed, the pages stay whole when painted again; a 3D
    view opened then draws on the backend picked, and the pages stay whole.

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
import Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
CASE = os.environ.get("GT_PAGE_CASE", "")
VG = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
RP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
REFUSED = ("init failed", "did not come up", "asked bgfx for", "already running")


def wait(s):
    QTest.qWait(int(s * 1000))


def until(cond, bound=20.0):
    t = 0.0
    while not cond() and t < bound:
        wait(0.1)
        t += 0.1
    return cond()


# --- a session, in a program of its own


def pages():
    out = [v for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
           if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible()]
    return sorted(out, key=lambda v: v.mapToGlobal(QtCore.QPoint(0, 0)).toTuple())


def ink(page):
    """The page's dark points as it paints now: its lines"""
    page.viewport().update()
    wait(1)
    image = page.viewport().grab().toImage()
    return sum(image.pixelColor(x, y).lightness() < 90
               for y in range(0, image.height(), 2) for x in range(0, image.width(), 2))


def views():
    return FreeCADGui.getDocument("Pages").mdiViewsOfType("Gui::View3DInventor")


def tile():
    FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea).tileSubWindows()
    wait(1.5)


def make():
    VG.SetBool("PageRendererVgVerify", False)
    VG.SetBool("PageRendererVgComposite", False)
    VG.SetBool("PageRendererVg", True)
    # each view in a window of its own, so that all are in sight tiled
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView").SetString(
        "DocViewTarget", "Tab")
    doc = FreeCAD.newDocument("Pages")
    plate = doc.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5).cut(
        Part.makeCylinder(6, 9, FreeCAD.Vector(20, 10, -1)))
    for n in (1, 2):
        page = doc.addObject("TechDraw::DrawPage", "Page%d" % n)
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template%d" % n)
        template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                         "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        view = doc.addObject("TechDraw::DrawViewPart", "View%d" % n)
        page.addView(view)
        view.Source = [plate]
        view.Direction = FreeCAD.Vector(0, 0, 1)
        view.ScaleType = "Custom"
        view.Scale = 3.0 + n
        view.X, view.Y = 140.0, 110.0
    doc.recompute()
    for n in (1, 2):
        FreeCADGui.getDocument("Pages").getObject("Page%d" % n).show()
        wait(2)
    tile()


def session():
    import TechDrawGui
    seen = {"steps": []}
    log = os.environ["GT_PAGE_LOG"]

    def see(name, view=True):
        backend = None
        if view:
            until(lambda: views()[0].getRenderInfo()["backend"], 15)
            backend = views()[0].getRenderInfo()["backend"]
        with open(log, encoding="utf-8", errors="replace") as f:
            refused = [line.strip()[:160] for line in f if any(r in line for r in REFUSED)]
        seen["steps"].append({"name": name, "backend": backend, "refused": refused,
                              "ink": [ink(p) for p in pages()],
                              "drawn": [p.property("vgItemsCovered") for p in pages()]})

    def pick(name):
        RP.SetString("Type", name)
        for p in pages():
            p.viewport().repaint()

    try:
        make()
        see("start")
        default = views()[0].getRenderInfo()["backend"]
        other = os.environ.get("GT_PAGE_OTHER") or next(
            t for t in ("bgfx - OpenGL", "bgfx - Direct3D11") if t != default)
        seen["other"] = other
        if other == "bgfx - Direct3D11" and sys.platform != "win32":
            # the default fell back to OpenGL, and Vulkan is the other case's
            seen["none"] = ("the default backend here is %s, and the one beside it, "
                            "Direct3D11, only Windows has; the vulkan case changes "
                            "between the two of here" % default)
            return
        for turn in (1, 2):
            pick(other)
            wait(2)
            see("there %d" % turn)
            pick("Default")
            wait(2)
            see("back %d" % turn)
        pdf = os.path.join(OUT, CASE + ".pdf")
        RP.SetString("Type", other)
        TechDrawGui.exportPageAsPdf(FreeCAD.ActiveDocument.Page1, pdf)
        wait(2)
        see("after the export")
        seen["pdf"] = os.path.getsize(pdf) if os.path.exists(pdf) else 0
        # the last 3D view goes, the pages stay
        area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
        for w in area.subWindowList():
            if not w.findChildren(QtWidgets.QGraphicsView) or not any(
                    p in w.findChildren(QtWidgets.QGraphicsView) for p in pages()):
                w.close()
        wait(1.5)
        seen["views left"] = len(views())
        tile()
        see("no 3D view", view=False)
        FreeCADGui.activateView("Gui::View3DInventor", True)
        wait(2)
        tile()
        see("a 3D view again")
    except Exception:
        seen["error"] = traceback.format_exc()
    finally:
        with open(os.environ["GT_PAGE_OUT"], "w", encoding="utf-8") as f:
            json.dump(seen, f)
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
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

    def run(case, more):
        home = os.path.join(OUT, "home-" + case)
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home)
        mine = FreeCAD.ConfigGet("UserParameter")
        if mine and os.path.isfile(mine):
            shutil.copyfile(mine, os.path.join(home, "user.cfg"))
        out, log = os.path.join(OUT, case + ".json"), os.path.join(OUT, case + ".log")
        for path in (out, log):
            if os.path.exists(path):
                os.remove(path)
        env = dict(os.environ)
        env.update(more, GT_PAGE_CASE=case, GT_PAGE_OUT=out, GT_PAGE_LOG=log,
                   FREECAD_USER_HOME=home)
        script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
        prog = hiddenprocess.Popen(
            [QtCore.QCoreApplication.applicationFilePath(),
             "--user-cfg", os.path.join(home, "user.cfg"),
             "--system-cfg", os.path.join(home, "system.cfg"), "--log-file", log, script],
            env=env, cwd=OUT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 200
        while time.monotonic() < end and prog.poll() is None:
            wait(0.3)
        ended = prog.poll() is not None
        if not ended:
            prog.kill()
        seen = {}
        if os.path.exists(out):
            with open(out, encoding="utf-8") as f:
                seen = json.load(f)
        check("%s: the program ran and ended, no crash" % case,
              ended and prog.returncode == 0 and seen and "error" not in seen,
              (seen.get("error", "").replace("\n", " | "), prog.returncode))
        steps = seen.get("steps", [])
        if not steps:
            return
        start = steps[0]
        if not check("%s: set up, two pages drawn by the renderer beside a 3D view" % case,
                     len(start["ink"]) == 2 and all(n > 50 for n in start["ink"])
                     and all(start["drawn"]), start):
            return
        if seen.get("none"):
            note("SKIP %s: %s" % (case, seen["none"]))
            return
        for s in steps[1:]:
            note("INFO %s: %s" % (case, s))
            want = start["backend"] if s["name"].startswith("back") else seen["other"]
            if s["backend"] is not None or s["name"] != "no 3D view":
                check("%s, %s: the 3D view is on %s" % (case, s["name"], want),
                      s["backend"] == want, s["backend"])
            check("%s, %s: no start was refused" % (case, s["name"]),
                  s["refused"] == start["refused"], s["refused"][len(start["refused"]):])
        # tiled anew without the 3D view: other sizes, so lines there at all
        for s in steps[1:]:
            same = s["name"].startswith(("there", "back", "after"))
            check("%s, %s: both pages show their lines" % (case, s["name"]),
                  len(s["ink"]) == 2 and all(s["drawn"]) and all(
                      abs(a - b) <= b * 0.1 if same else a > 50
                      for a, b in zip(s["ink"], start["ink"])), (start["ink"], s["ink"]))
        check("%s: the page exported in the gap is in its PDF" % case, seen.get("pdf", 0) > 1000,
              seen.get("pdf"))
        check("%s: the last 3D view was closed" % case, seen.get("views left") == 0,
              seen.get("views left"))

    try:
        if sys.platform == "darwin":
            note("SKIP one backend draws on macOS, there is none to change to")
        else:
            run("switch", {})
            vulkan = {"FC_BGFX_VULKAN": "1", "GT_PAGE_OTHER": "bgfx - Vulkan"}
            if sys.platform == "win32":
                vulkan["FC_BGFX_D3D11"] = "0"
            else:
                vulkan["FC_BGFX_READBACK_SHARE"] = "0"
            run("vulkan", vulkan)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, session if CASE else parent)
