"""A change the log takes no op of books no step to an edit.

An edit counts as its own every step a change to its object is made in
while a step is pending (Gui::Document::slotChangedObject), and its Cancel
takes those back. A property the log holds no value of -- never saved: a
cache, the solver state a sketch's recompute leaves (Prop_WorkerResult) --
makes no op of the pending step, so its change says nothing of whose step
that is; counted, it made the edit's own start one of its steps, which
its Cancel could not take back (GuiSketchEditTwoViews hung on the box).

The case, with the log on: a sketch in its edit; a step pending, opened by
a write to its view provider (LineWidth). Claims:
  - the sketch's SolverStatus written then (Sketcher._putInSolverStatus,
    as a worker's put-in writes it) books no step to the edit;
  - its Label2 written then -- a property the log holds -- books the
    pending step, as before.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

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


def run():
    try:
        import Part
        import Sketcher

        V = FreeCAD.Vector
        doc = FreeCAD.newDocument("Unlogged")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)), False)
        doc.recompute()
        check("the log is on", bool(doc.getTransactionLog()))
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.setEdit(sk.Name)
        pump(1.5)
        start = gdoc._editStepsOf(sk)

        # each write and its check in one go: a pending step is committed
        # at the next turn of the event loop
        sk.ViewObject.LineWidth = sk.ViewObject.LineWidth + 1
        pending = doc.HasPendingTransaction
        Sketcher._putInSolverStatus(sk, 2)  # read-only to a script's attribute
        after = gdoc._editStepsOf(sk)
        check("a step is pending", pending is True, pending)
        check("the solver state written books no step", after == start, (start, after))
        sk.Label2 = "described"
        booked = gdoc._editStepsOf(sk)
        check("a property the log holds, written then, books the step",
              len(booked) == len(start) + 1, (start, booked))
        pump(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
