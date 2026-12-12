"""A sketch in its edit is coloured, and "select elements with degrees of
freedom" selects, the same after a recompute made by a worker as after one
made here (314).

The edit colours a fully constrained element apart from one with something
free, and Sketcher_SelectElementsWithDoFs selects the free parts. Both read
the per-element diagnosis the last solve left on the elements. A recompute
made by a worker solves there: its diagnosis comes back in SolverDependent
and is made again on the elements here.

Two cases, each fully constrained, then with its last constraint taken
away, then with it back:
  - a line with four distances, two on each end;
  - an arc with its centre, radius, sweep and start height.
The constraints are set from Python with the sketch in its edit, so nothing
solves until the document recomputes: here (the reference) or by a worker.
Claims, per case:
  - here: fully constrained, nothing is selected; with the constraint taken
    away, something is, and the colours differ;
  - by a worker: before its recompute the edit still shows the last solve
    (so what follows is the worker's), and after it the colours and the
    selection are what they were here, both ways.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def line(sk):
    import Part
    import Sketcher

    V = FreeCAD.Vector
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(4, 3, 0)), False)
    return [
        Sketcher.Constraint("DistanceX", 0, 1, 0.0),
        Sketcher.Constraint("DistanceY", 0, 1, 0.0),
        Sketcher.Constraint("DistanceX", 0, 2, 4.0),
        Sketcher.Constraint("DistanceY", 0, 2, 3.0),
    ]


def arc(sk):
    import Part
    import Sketcher

    V = FreeCAD.Vector
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 4.0), 0.2, 2.0), False)
    start = sk.getPoint(0, 1)
    return [
        Sketcher.Constraint("DistanceX", 0, 3, 0.0),
        Sketcher.Constraint("DistanceY", 0, 3, 0.0),
        Sketcher.Constraint("Radius", 0, 4.0),
        Sketcher.Constraint("Angle", 0, 1.8),
        Sketcher.Constraint("DistanceY", 0, 1, start.y),
    ]


def make(name, geometry):
    """The case fully constrained, recomputed here, the sketch in its edit"""
    doc = FreeCAD.newDocument(name)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    full = geometry(sk)
    sk.Constraints = full
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(sk.Name)
    pump(1.5)
    return doc, sk, full


def seen(doc):
    """The edit's colours and what "select elements with DoFs" selects"""
    import SketcherGui

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Sketcher_SelectElementsWithDoFs")
    pump(0.3)
    names = sorted(n for s in FreeCADGui.Selection.getSelectionEx(doc.Name)
                   for n in s.SubElementNames)
    FreeCADGui.Selection.clearSelection()
    return SketcherGui._editColours(), names


def by_worker(doc):
    """The document's recompute by a worker; what the pool says of it"""
    pool = FreeCAD.workerPool(doc)
    if not pool.recompute():
        return False, pool.recomputeInfo()
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    pump(1.0)
    return not pool.recomputing(), pool.recomputeInfo()


def close(doc):
    try:
        FreeCADGui.getDocument(doc.Name).resetEdit()
    except Exception:
        pass
    pump(0.5)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def case(label, geometry):
    # here: the reference
    doc, sk, full = make(label + "Here", geometry)
    here_full = seen(doc)
    check("%s, here, fully constrained: nothing selected" % label, not here_full[1],
          here_full[1])
    sk.Constraints = full[:-1]
    doc.recompute()
    pump(1.0)
    here_free = seen(doc)
    check("%s, here, a constraint taken away: something selected" % label,
          bool(here_free[1]), here_free[1])
    check("%s, here: the colours differ" % label, here_free[0] != here_full[0],
          (here_full[0], here_free[0]))
    close(doc)

    # by a worker
    doc, sk, full = make(label + "ByWorker", geometry)
    pool = FreeCAD.workerPool(doc)
    check("%s: the pool starts" % label, pool.start(), pool.info()["Reason"])
    got = seen(doc)
    check("%s, by a worker: fully constrained as here" % label, got == here_full,
          (here_full, got))
    for step, constraints, want in (("taken away", full[:-1], here_free),
                                    ("back", full, here_full)):
        last = seen(doc)
        sk.Constraints = constraints
        pump(1.0)
        before = seen(doc)
        check("%s, by a worker, %s: before the recompute the edit shows the last solve"
              % (label, step), before == last, (last, before))
        done, info = by_worker(doc)
        check("%s, by a worker, %s: made by a worker" % (label, step),
              done and info.get("Applied", 0) >= 1 and info.get("ExecutedHere", 1) == 0,
              {k: info.get(k) for k in ("Applied", "ExecutedHere", "Failed", "Reason")})
        got = seen(doc)
        check("%s, by a worker, %s: the colours are what they were here" % (label, step),
              got[0] == want[0], (want[0], got[0]))
        check("%s, by a worker, %s: the same elements selected as here" % (label, step),
              got[1] == want[1], (want[1], got[1]))
    close(doc)


def run():
    try:
        case("line", line)
        case("arc", arc)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(2000, run)
