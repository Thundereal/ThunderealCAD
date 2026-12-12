"""A sketch's solver state, in its edit, is the same whether its recompute
was made here or by a worker (314).

A worker's put-in brings the properties its execute() wrote. A sketch's
solver state -- its degrees of freedom, whether the solve failed, its
conflicting, redundant and malformed constraints -- was kept beside them,
in members the solve fills and a signal tells the edit's panel of. A
recompute made by a worker ran no solve here and fired no signal: the
panel kept what it said before.

The case: a triangle, two sides 3 and 4 long, the third side's length an
expression of a variable (Vars.L). L = 5 solves; L = 20 cannot (no triangle
has those sides). The variable changed with the sketch in its edit, then
the document recomputed: here (the reference), or by a worker. Claims:
  - here: the panel says the solve failed after L = 20, and says again what
    it said before after L = 5 (the reference the worker rows are held to);
  - by a worker, the sketch made by it: after L = 20 the panel says what it
    said here; after L = 5, the same again;
  - the sketch's DoF read from Python is the same on both routes.
And the lists: one line, two length constraints, the second an expression
of L. L = 3: the two are redundant; L = 4: they conflict. Here and by a
worker, after each: the panel says the same, and the sketch's
ConflictingConstraints and RedundantConstraints are the same.
Each recompute, here and by a worker, updates the panel once
(SketcherGui._solverPanelUpdates), and so does an undo and a redo of one:
L = 20 recomputed here in a transaction, undone (the panel says again what
it said before), redone (it says the solve failed).
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def panel_text():
    """What the edit's solver panel says, its markup left out"""
    labels = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLabel, "labelStatus")
        if w.isVisible()
    ]
    if not labels:
        return None
    return re.sub(r"<[^>]+>", "", labels[0].text()).strip()


def make(name):
    """A document with the triangle, recomputed here, the sketch in its edit"""
    import Part
    import Sketcher

    doc = FreeCAD.newDocument(name)
    var = doc.addObject("App::VarSet", "Vars")
    var.addProperty("App::PropertyFloat", "L")
    var.L = 5.0
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    V = FreeCAD.Vector
    pts = [V(0, 0, 0), V(3, 0, 0), V(3, 4, 0)]
    for i in range(3):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 3]), False)
    for i in range(3):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 3, 1))
    sk.addConstraint(Sketcher.Constraint("Distance", 0, 3.0))
    sk.addConstraint(Sketcher.Constraint("Distance", 1, 4.0))
    third = sk.addConstraint(Sketcher.Constraint("Distance", 2, 5.0))
    sk.setExpression("Constraints[%d]" % third, "Vars.L")
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(sk.Name)
    pump(1.5)
    return doc, var, sk


def make_pair(name):
    """A document with one line and two lengths of it, the second Vars.L,
    recomputed here, the sketch in its edit"""
    import Part
    import Sketcher

    doc = FreeCAD.newDocument(name)
    var = doc.addObject("App::VarSet", "Vars")
    var.addProperty("App::PropertyFloat", "L")
    var.L = 3.0
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(3, 0, 0)), False)
    sk.addConstraint(Sketcher.Constraint("Distance", 0, 3.0))
    second = sk.addConstraint(Sketcher.Constraint("Distance", 0, 3.0))
    sk.setExpression("Constraints[%d]" % second, "Vars.L")
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(sk.Name)
    pump(1.5)
    return doc, var, sk


def updates():
    import SketcherGui

    return SketcherGui._solverPanelUpdates()


def lists(sk):
    return (sorted(sk.ConflictingConstraints), sorted(sk.RedundantConstraints))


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


def run():
    try:
        # here: the reference
        doc, var, sk = make("SolverHere")
        before = panel_text()
        check("here: the edit's solver panel is shown", before is not None, before)
        var.L = 20.0
        count = updates()
        doc.recompute()
        pump(1.0)
        check("here, L = 20: the panel updated once", updates() - count == 1,
              updates() - count)
        failed = panel_text()
        dof_failed = sk.DoF
        check("here, L = 20: the panel says something else than before",
              failed != before, (before, failed))
        var.L = 5.0
        doc.recompute()
        pump(1.0)
        again = panel_text()
        check("here, L = 5: the panel says what it said before", again == before, (before, again))
        dof_again = sk.DoF
        # an undo and a redo of a recompute: told once each
        doc.openTransaction("L = 20")
        var.L = 20.0
        doc.recompute()
        doc.commitTransaction()
        pump(1.0)
        count = updates()
        doc.undo()
        pump(1.0)
        check("here, undo: the panel updated once", updates() - count == 1, updates() - count)
        text = panel_text()
        check("here, undo: the panel says what it said before", text == before, (before, text))
        count = updates()
        doc.redo()
        pump(1.0)
        check("here, redo: the panel updated once", updates() - count == 1, updates() - count)
        text = panel_text()
        check("here, redo: the panel says the solve failed", text == failed, (failed, text))
        close(doc)

        # by a worker
        doc, var, sk = make("SolverByWorker")
        pool = FreeCAD.workerPool(doc)
        check("the pool starts", pool.start(), pool.info()["Reason"])
        start = panel_text()
        check("by a worker: the panel starts as it did here", start == before, (before, start))
        var.L = 20.0
        count = updates()
        done, info = by_worker(doc)
        check("by a worker, L = 20: the panel updated once", updates() - count == 1,
              updates() - count)
        check("by a worker, L = 20: the recompute was made by a worker",
              done and info.get("Applied", 0) >= 1, info)
        text = panel_text()
        check("by a worker, L = 20: the panel says what it said here", text == failed,
              (failed, text))
        check("by a worker, L = 20: the sketch's DoF is what it was here",
              sk.DoF == dof_failed, (dof_failed, sk.DoF))
        var.L = 5.0
        done, info = by_worker(doc)
        check("by a worker, L = 5: the recompute was made by a worker",
              done and info.get("Applied", 0) >= 1, info)
        text = panel_text()
        check("by a worker, L = 5: the panel says what it said here", text == again,
              (again, text))
        check("by a worker, L = 5: the sketch's DoF is what it was here",
              sk.DoF == dof_again, (dof_again, sk.DoF))
        close(doc)

        # the lists: redundant, then conflicting
        seen = {}
        for route in ("here", "by a worker"):
            doc, var, sk = make_pair("Pair" + ("Here" if route == "here" else "ByWorker"))
            if route != "here":
                pool = FreeCAD.workerPool(doc)
                check("the pool starts (the lists)", pool.start(), pool.info()["Reason"])
            for value in (4.0, 3.0):
                var.L = value
                if route == "here":
                    doc.recompute()
                    pump(1.0)
                else:
                    done, info = by_worker(doc)
                    check("by a worker, the lists, L = %g: made by a worker" % value,
                          done and info.get("Applied", 0) >= 1, info)
                got = (panel_text(), lists(sk))
                if route == "here":
                    seen[value] = got
                    note("INFO here, the lists, L = %g: %s" % (value, got))
                else:
                    check("by a worker, the lists, L = %g: the panel and the lists are "
                          "what they were here" % value, got == seen[value],
                          (seen[value], got))
            close(doc)
        check("here, the lists: L = 4 and L = 3 differ", seen[4.0] != seen[3.0],
              (seen[4.0], seen[3.0]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        FreeCADGui.getMainWindow().close()


from PySide import QtCore  # noqa: E402

QtCore.QTimer.singleShot(2000, run)
