"""A document is closed while a sketch is in edit in another one.

A view has a selection of its own while it edits. The closed document's edit left what it had
selected in the one that all share, and closing cleared the active view's alone: the shared one
went on pointing at the objects of the closed document, and the end of the other edit read it.

Claims:
  - the selections hold nothing of the closed document;
  - the other document's edit ends, by itself or as its document is closed, whichever of the
    two was closed first.
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def settle(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def edited(name):
    doc = App.newDocument(name)
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(30, 20, 0)))
    doc.recompute()
    Gui.getDocument(name).setEdit(sketch)
    settle(700)
    Gui.Selection.addSelection(sketch)
    settle(100)


def names():
    return sorted({s.DocumentName for s in Gui.Selection.getCompleteSelection()})


def steps():
    for first, other in (("One", "Two"), ("Two", "One")):
        for end in ("its edit ended", "closed as well"):
            edited("One")
            edited("Two")
            yield
            App.closeDocument(first)
            yield
            check("%s closed, nothing of it is selected" % first, first not in names(), names())
            # said before, as a crash says nothing
            note("INFO %s closed, now %s: %s" % (first, other, end))
            if end == "its edit ended":
                Gui.getDocument(other).resetEdit()
                yield
                check("... and nothing of it after the other edit", first not in names(), names())
            App.closeDocument(other)
            yield
            check("%s closed first, then %s: %s" % (first, other, end), not App.listDocuments())


def turn(script):
    try:
        next(script)
    except StopIteration:
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)
        return
    QtCore.QTimer.singleShot(300, lambda: turn(script))


QtCore.QTimer.singleShot(1500, lambda: turn(steps()))
