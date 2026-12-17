"""A TechDraw view undone out of its error is recomputed, and draws (636).

The undo leaves the touched state the rows record (TransactionLogDesign.md
2.3): for an edit a recompute followed, the clean state before it. The rows
do not carry the error, so a view put in error -- its Source emptied, "The
view has no source objects to draw" -- and the edit undone was left Invalid
and untouched: no recompute ran it again, and it stayed blank and in error
with its box back in Source.

A box seen from the front, on a page. Claims:
  - its Source emptied and recomputed: in error, saying why;
  - undone: the box is its Source again, the view touched;
  - recomputed: Up-to-date, drawing the box's four edges again;
  - a redo: in error again; undone again: drawn again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ViewUndo636"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    return any(getattr(o, "waitingForResult", lambda: False)() for o in doc.Objects
               if hasattr(o, "waitingForResult"))


def settle(doc, seconds=60):
    end = time.time() + seconds
    pump(0.5)
    while (making(doc) or doc.Recomputing) and time.time() < end:
        pump(0.1)
    pump(1.0)


def state(h):
    return (h.State, h.getStatusString()[:90])


def drawn(view):
    try:
        return len(view.getVisibleEdges())
    except Exception:
        return 0


def run():
    try:
        from TDTest.TechDrawTestUtilities import createPageWithSVGTemplate
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        page = createPageWithSVGTemplate(doc)
        page.Scale = 5.0
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        view.Source = [box]
        page.addView(view)
        doc.recompute()
        settle(doc)
        check("first: the view is Up-to-date and draws the box", "Up-to-date" in view.State
              and drawn(view) == 4, (state(view), drawn(view)))

        doc.openTransaction("no source")
        view.Source = []
        doc.commitTransaction()
        doc.recompute()
        settle(doc)
        check("its Source emptied: in error, saying why", "Invalid" in view.State
              and "no source" in view.getStatusString(), state(view))

        doc.undo()
        pump(0.5)
        check("undone: the box is its Source again", [o.Name for o in view.Source] == ["Box"],
              [o.Name for o in view.Source])
        check("undone: the view, left in error, is touched", "Touched" in view.State,
              state(view))
        doc.recompute()
        settle(doc)
        check("undone and recomputed: Up-to-date", "Up-to-date" in view.State
              and "Invalid" not in view.State, state(view))
        check("undone and recomputed: the box's edges drawn again", drawn(view) == 4,
              drawn(view))

        doc.redo()
        doc.recompute()
        settle(doc)
        check("a redo: in error again", "Invalid" in view.State, state(view))
        doc.undo()
        doc.recompute()
        settle(doc)
        check("undone again: Up-to-date and drawn", "Invalid" not in view.State
              and drawn(view) == 4, (state(view), drawn(view)))
        FreeCAD.closeDocument(doc.Name)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
