"""A saved picture waits only for the exact mesh that can come, and says when it could not (register 798, A, B and C).

A picture saved with the 3D view's renderer (Save Picture's call) is of
the exact mesh: while an object shows a coarser rung of its level ladder,
the capture asks the level plan for the exact one and waits for it, for
at most 10 s. Measured on a plate of 2300 round holes (dell):
  - the capture waited its whole 10 s for an exact build that takes 11 s,
    then saved the coarse picture without a word; a picture whose exact
    build was refused (under the memory floor) was saved coarse at once,
    without a word either (C).

What is done: plates of GT_HOLES holes, each in a new document, the view
top-down and fit; the builds of the exact rung are counted through
ViewProviderPartExt.getLevelJobStats() (started, dropped, refused,
adopted, landed), and the Report view is read from the run's log.

What is asserted:
  A - with fast meshing of flat faces on (Preferences/Mod/Part,
      FastFlatFaceMeshing, the default), a picture saved as a new plate's
      exact build starts gets the exact mesh well inside the wait (under
      A_BOUND s), and nothing is said;
  B - a new plate's exact rung is built once: from the plate's creation
      to its exact rung landing, one build started and none was dropped.
      (A guard: the second build first seen was for a shape an edit had
      replaced, dropped rightly; a new plate builds once already.)
  C - with fast meshing of flat faces off, a picture saved while the
      exact build runs longer than the wait (the plate's takes about
      11 s) says once in the Report view that it
      used a coarser mesh;
    - with the exact builds refused (Render/LevelCeilingSimulateMB above
      what the machine has free), a picture saved returns well inside
      the 10 s and says so too, once. Last: the ceiling it observes
      stands for the rest of the session.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: nothing was said either way (C); B held.
Before fast meshing of flat faces: A's picture waited its 10 s and was
coarse.
"""
import ctypes
import math
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "2300"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
PART = "User parameter:BaseApp/Preferences/Mod/Part"
FLAT = "FastFlatFaceMeshing"
A_BOUND = 6.0
LINE = "A picture was saved with a coarser mesh"
FAST = 4.0


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)


def plate(pitch):
    n = int(math.ceil(math.sqrt(HOLES)))
    s = pitch * (n + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(0, 0, 0), V(s, 0, 0), V(s, s, 0), V(0, s, 0), V(0, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(V(pitch * (k % n + 1), pitch * (k // n + 1), 0), V(0, 0, 1),
                             pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """The console as the run wrote it: FreeCAD.log (the --log-file) on
    Windows, whose GUI build has no stdout; run.log elsewhere"""
    flush_stdio()
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def stats(vp):
    try:
        return dict(vp.getLevelJobStats())
    except AttributeError:
        return None


def delta(a, b):
    return {k: b[k] - a.get(k, 0) for k in b} if a is not None and b is not None else None


def wait_for(cond, limit):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


def new_plate(name, pitch):
    doc = FreeCAD.newDocument(name)
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(pitch)
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    return doc, obj, view


def run():
    probe = FreeCAD.newDocument("Probe")
    pobj = probe.addObject("Part::Box", "Box")
    probe.recompute()
    pump(1.0)
    if stats(pobj.ViewObject) is None:
        note("FAIL setup: no getLevelJobStats on this build")
        return
    FreeCAD.closeDocument(probe.Name)

    # B: one build of a new plate's exact rung
    doc, obj, view = new_plate("OnceB", 10.0)
    vp = obj.ViewObject
    s0 = stats(vp)
    # the climb's first landing, then long enough for a second build of
    # the same mesh to end too
    landed = wait_for(lambda: stats(vp)["landed"] > s0["landed"], 60.0)
    pump(4.0)
    d = delta(s0, stats(vp))
    note("INFO B: exact builds of the new plate %s (landed %s)" % (d, landed))
    if not landed:
        note("FAIL setup: B's exact rung never landed")
    else:
        check("B: a new plate's exact rung is built once, none for nothing",
              d["started"] == 1 and d["dropped"] == 0, d)
    FreeCAD.closeDocument(doc.Name)
    pump(1.0)

    # A: with fast meshing of flat faces (the default) the exact rung comes in time
    FreeCAD.ParamGet(PART).RemBool(FLAT)
    doc, obj, view = new_plate("FastA", 10.03)
    vp = obj.ViewObject
    s0 = stats(vp)
    started = wait_for(lambda: stats(vp)["started"] > s0["started"], 60.0)
    before = len(log_text())
    t0 = time.monotonic()
    view.saveImage(os.path.join(OUT, "fast.png"), 0, 0, "#ffffff")
    took = time.monotonic() - t0
    said = log_text()[before:].count(LINE)
    d = delta(s0, stats(vp))
    note("INFO A fast: the picture took %.3f s, builds %s, the Report view said it %d time(s)"
         % (took, d, said))
    if not started:
        note("FAIL setup: A's exact build never started")
    else:
        check("A: with fast meshing of flat faces the exact rung lands for the picture"
              " (under %.0f s)" % A_BOUND, took < A_BOUND and d["landed"] >= 1,
              "%.3f s, %s" % (took, d))
        check("A: and nothing is said of a coarser mesh", said == 0, "%d time(s)" % said)
    FreeCAD.closeDocument(doc.Name)
    pump(1.0)

    # C, too slow: the exact build runs longer than the picture waits --
    # with fast meshing of flat faces off, as every plate's was before it
    FreeCAD.ParamGet(PART).SetBool(FLAT, False)
    doc, obj, view = new_plate("SlowC", 10.02)
    vp = obj.ViewObject
    s0 = stats(vp)
    started = wait_for(lambda: stats(vp)["started"] > s0["started"], 60.0)
    before = len(log_text())
    t0 = time.monotonic()
    view.saveImage(os.path.join(OUT, "slow.png"), 0, 0, "#ffffff")
    took = time.monotonic() - t0
    said = log_text()[before:].count(LINE)
    note("INFO C slow: the picture took %.3f s, builds %s, the Report view said it %d time(s)"
         % (took, delta(s0, stats(vp)), said))
    if not started:
        note("FAIL setup: C's exact build never started")
    elif stats(vp)["landed"] > s0["landed"]:
        note("INFO C slow: the exact rung landed inside the wait; nothing to say")
        check("C: a picture whose exact rung came in time says nothing", said == 0, said)
    else:
        check("C: a picture saved before its exact rung could arrive says so once", said == 1,
              "%d time(s), took %.3f s" % (said, took))
    FreeCAD.closeDocument(doc.Name)
    pump(1.0)

    # C, refused: the exact builds turned down under a simulated memory floor
    FreeCAD.ParamGet(PART).RemBool(FLAT)
    FreeCAD.ParamGet(RENDER).SetInt("LevelCeilingSimulateMB", 1 << 22)
    try:
        doc, obj, view = new_plate("RefusedC", 10.01)
        vp = obj.ViewObject
        s0 = stats(vp)
        refused = wait_for(lambda: stats(vp)["refused"] > s0["refused"], 60.0)
        pump(1.0)
        before = len(log_text())
        t0 = time.monotonic()
        view.saveImage(os.path.join(OUT, "refused.png"), 0, 0, "#ffffff")
        took = time.monotonic() - t0
        said = log_text()[before:].count(LINE)
        note("INFO C refused: builds %s; the picture took %.3f s, the Report view said it"
             " %d time(s)" % (delta(s0, stats(vp)), took, said))
        if not refused:
            note("FAIL setup: C's exact build was never refused")
        else:
            check("C: with the exact build refused, a picture saved does not wait for it"
                  " (under %.0f s)" % FAST, took < FAST, "%.3f s" % took)
            check("C: and the Report view says once that it used a coarser mesh", said == 1,
                  "%d time(s)" % said)
        FreeCAD.closeDocument(doc.Name)
    finally:
        FreeCAD.ParamGet(RENDER).RemInt("LevelCeilingSimulateMB")
    pump(1.0)


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
