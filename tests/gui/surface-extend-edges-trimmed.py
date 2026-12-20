"""Extend edges refuses an edge that runs inside its face's surface (register 743).

Extend edges carries on only a surface's own boundary (docs/Surface.md sec
5.2). A Filling's face is a trimmed piece of a larger plate surface, so its
edges run inside that surface. Picked, the command used to make the Extend
feature anyway, which then failed: an invalid object left in the tree, and
a line in the report view only. Now:
  - Extend edges on a Filling's edge makes nothing: no new object, no
    transaction left open, the undo list as it was;
  - and says why, in the report view and on the status bar, where it stays:
    the face is a trimmed piece of its surface, and Untrim gives the whole
    surface;
  - on a GeomFillSurface's edge, which is its surface's own boundary, it
    still carries the face on: one valid Extend, larger than the face.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SurfaceExtendTrimmed"
V = FreeCAD.Vector
WHY = "trimmed piece"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def status_text():
    # the main window's showMessage() writes into a label of the status bar
    bar = FreeCADGui.getMainWindow().statusBar()
    return " ".join(w.text() for w in bar.findChildren(QtWidgets.QLabel) if w.text())


def report_text():
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className().endswith("ReportOutput"):
            return w.toPlainText()
    return ""


def line(doc, name, a, b):
    o = doc.addObject("Part::Line", name)
    o.X1, o.Y1, o.Z1 = a
    o.X2, o.Y2, o.Z2 = b
    return o


def arc(doc, name, x, h):
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.Arc(V(x, 0, 0), V(x, 15, h), V(x, 30, 0)).toShape()
    return o


def extend_edge(doc, obj):
    """Extend edges on obj's Edge1, as the user runs it; what it made"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, obj.Name, "Edge1")
    pump()
    before = {o.Name for o in doc.Objects}
    FreeCADGui.runCommand("Surface_ExtendEdges")
    pump()
    return [o for o in doc.Objects if o.Name not in before]


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        FreeCADGui.activateWorkbench("SurfaceWorkbench")
        pump()
        doc.openTransaction("Loop")
        loop = [line(doc, "L1", (0, 0, 0), (40, 0, 0)), arc(doc, "A2", 40, 9),
                line(doc, "L2", (0, 30, 0), (40, 30, 0)), arc(doc, "A1", 0, 9)]
        filling = doc.addObject("Surface::Filling", "Filling")
        filling.BoundaryEdges = [(o, "Edge1") for o in loop]
        geomfill = doc.addObject("Surface::GeomFillSurface", "GeomFill")
        geomfill.BoundaryList = [(o, "Edge1") for o in loop]
        doc.recompute()
        doc.commitTransaction()
        pump()
        if not check(
            "a Filling and a GeomFillSurface on one loop, both valid",
            filling.Shape.isValid() and len(filling.Shape.Faces) == 1
            and geomfill.Shape.isValid() and len(geomfill.Shape.Faces) == 1,
            (filling.State, geomfill.State),
        ):
            return

        undo = list(doc.UndoNames)
        # the recompute's progress, when it goes, clears the status bar's
        # message whoever set it (ProgressBar's teardown): a user picks after
        # it has gone
        wait(1.5)
        made = extend_edge(doc, filling)
        check(
            "Extend edges on a Filling's edge makes nothing",
            not made,
            [(o.Name, o.TypeId, o.State) for o in made],
        )
        check(
            "and leaves no transaction open, the undo list as it was",
            not doc.HasPendingTransaction and list(doc.UndoNames) == undo,
            (doc.HasPendingTransaction, list(doc.UndoNames)[:3], undo[:3]),
        )
        shown = status_text()
        check("the status bar says why: a trimmed piece of its surface", WHY in shown, shown[-200:])
        wait(1.0)
        shown = status_text()
        check("and still says it a second later", WHY in shown, shown[-200:])
        check("and the report view", WHY in report_text(), report_text()[-200:])

        made = extend_edge(doc, geomfill)
        ext = made[-1] if made else None
        check(
            "Extend edges on a GeomFillSurface's edge still carries the face on",
            len(made) == 1
            and ext.TypeId == "Surface::Extend"
            and "Invalid" not in ext.State
            and ext.Shape.isValid()
            and ext.Shape.Area > geomfill.Shape.Area + 1,
            ext and (ext.TypeId, ext.State, ext.Shape.Area, geomfill.Shape.Area),
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
