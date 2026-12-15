# SPDX-License-Identifier: LGPL-2.1-or-later
"""Keep Updated switched back on, and Redraw Page, draw the model as it is now.

Register 482 (found on Windows). While a page does not keep updated, a change of its
model still recomputes its views: each one returned without drawing, and the recompute
took the change as done. Keep Updated back on, and Redraw Page, then recomputed views
that nothing touched, which a recompute skips: the views kept the model of before.

A 60x40x20 block with a hole; Insert Default Page; page Scale 0.5; a front view of it.
The view's width is read from its own visible edges. Without GT_MODE, workers are
switched off: everything is made here. Claims:
  - Insert Default Page's undo step has the command's name (register 483);
  - Keep Updated on: Length 60 -> 70, recompute: the view is 35 wide;
  - Keep Updated off: Length 80, recompute: still 35 (held);
  - Keep Updated back on, recompute: 40;
  - Keep Updated off: Length 90, recompute: still 40; Redraw Page alone: 45;
  - GT_MODE=worker: the recomputes are the Recompute command, which goes to a worker:
    Keep Updated back on, Recompute: 40, and the recompute was a worker's;
  - GT_MODE=redraw-worker: an object that reads the view crashed a worker once, and was
    mended: every recompute that reaches the view goes to a worker (docs/WorkerProcess.md
    sec 37). With Keep Updated off and the view held at 35 for a Length of 80, Redraw
    Page alone: 40, and that drawing was a worker's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODE = os.environ.get("GT_MODE", "")
BY_WORKER = MODE == "worker"
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def width(view):
    xs = [v.Point.x for e in view.getVisibleEdges() for v in e.Vertexes]
    return round(max(xs) - min(xs), 3) if xs else None


def recompute(doc):
    if not BY_WORKER:
        doc.recompute()
        settle(3)
        return None
    pool = FreeCAD.workerPool(doc)
    before = pool.recomputeInfo()["Applied"]
    FreeCADGui.runCommand("Std_Refresh")
    settle(0.3)
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        settle(0.05)
    settle(3)
    return pool.recomputeInfo()["Applied"] - before


def run():
    try:
        import Part
        import TechDrawGui  # noqa: F401  the commands

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        if not MODE:
            # made here, all of it: no recompute goes to a worker
            FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers").SetBool(
                "Enabled", False)
        doc = FreeCAD.newDocument("KeepUpdatedBackOn")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 60, 40, 20
        hole = doc.addObject("Part::Cylinder", "Hole")
        hole.Radius, hole.Height = 5, 40
        hole.Placement.Base = FreeCAD.Vector(20, 20, -10)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, hole
        doc.recompute()
        doc.UndoMode = 1
        FreeCADGui.runCommand("TechDraw_PageDefault", 0)
        settle(2)
        pages = doc.findObjects("TechDraw::DrawPage")
        if not check("Insert Default Page made a page", len(pages) == 1, len(pages)):
            return
        page = pages[0]
        names = list(doc.UndoNames[:1])
        check("Insert Default Page's undo step has the command's name",
              names == ["Insert Default Page"], names)
        page.Scale = 0.5
        page.KeepUpdated = True
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [cut]
        view.Direction = FreeCAD.Vector(0, -1, 0)
        view.ScaleType = "Page"
        doc.recompute()
        settle(4)
        note("INFO start: width %s" % width(view))

        box.Length = 70
        recompute(doc)
        w = width(view)
        check("Keep Updated on: Length 70, recompute: 35 wide", w == 35, w)

        page.KeepUpdated = False
        box.Length = 80
        recompute(doc)
        w = width(view)
        check("Keep Updated off: Length 80, recompute: still 35", w == 35, w)

        if MODE == "redraw-worker":
            # one that reads the view, crashed in a worker once and mended:
            # the next recompute that reaches it is handed to a worker, until
            # one has made it
            import TestWorkerPool

            crash = doc.addObject("App::FeaturePython", "Crash")
            TestWorkerPool._Crashing(crash)
            crash.setExpression("Input", "View.Scale * 2")
            pool = FreeCAD.workerPool(doc)
            crash.touch()
            FreeCADGui.runCommand("Std_Refresh")
            settle(0.3)
            end = time.time() + 120
            while pool.recomputing() and time.time() < end:
                settle(0.05)
            settle(1)
            check("... Crash crashed a worker", pool.recomputeInfo()["Crashed"] == ["Crash"],
                  pool.recomputeInfo()["Crashed"])
            doc.openTransaction("Mend it")
            crash.Crash = False
            doc.commitTransaction()
            before = pool.recomputeInfo()["Applied"]
            page.ViewObject.doubleClicked()
            settle(2)
            FreeCADGui.runCommand("TechDraw_RedrawPage", 0)
            settle(0.3)
            end = time.time() + 120
            while pool.recomputing() and time.time() < end:
                settle(0.05)
            settle(4)
            w = width(view)
            info = pool.recomputeInfo()
            check("Keep Updated off, Redraw Page by a worker: 40", w == 40, w)
            check("... the drawing was a worker's", info["Applied"] > before, info)
            return

        page.KeepUpdated = True
        settle(1)
        applied = recompute(doc)
        w = width(view)
        check("Keep Updated back on, recompute: 40", w == 40, w)
        if BY_WORKER:
            check("... the recompute was a worker's", applied == 1, applied)
            return

        page.KeepUpdated = False
        box.Length = 90
        recompute(doc)
        w = width(view)
        check("Keep Updated off: Length 90, recompute: still 40", w == 40, w)
        page.ViewObject.doubleClicked()
        settle(2)
        FreeCADGui.runCommand("TechDraw_RedrawPage", 0)
        settle(4)
        w = width(view)
        check("Redraw Page alone: 45", w == 45, w)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
