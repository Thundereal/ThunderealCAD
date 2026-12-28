"""An older file's Inner tolerance set again in the panel (register 1325)

A Pad from before, of which one hole grew and the other shrank by its Inner tolerance,
keeps its sizes and says in the Report view "set the Inner tolerance again, the same number
too, to have all go the same way". In the panel:
  - OK with nothing typed sets nothing: the holes stay;
  - the number it has typed again: both holes grow, and one Undo has the older ones back.

  scripts/gui-test.sh tests/gui/pd-inner-tolerance-older-file.py /tmp/pd-inner-tolerance-older
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def rectangle(sketch, x, y, w, h):
    at = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
    sketch.addGeometry([Part.LineSegment(at[i], at[(i + 1) % 4]) for i in range(4)], False)


def edit(feature):
    FreeCADGui.ActiveDocument.setEdit(feature)
    pump(60)


def type_in(box, text):
    box.setFocus()
    box.selectAll()
    pump(3)
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Tab)
    pump(80)


def inner_box():
    """The panel's Inner tolerance: the second length of its Fitting group"""
    group = next(g for g in mw().findChildren(QtWidgets.QGroupBox)
                 if g.isVisible() and g.title() == "Fitting")
    boxes = group.findChildren(QtWidgets.QAbstractSpinBox)
    return sorted(boxes, key=lambda w: w.mapTo(group, QtCore.QPoint(0, 0)).y())[1]


def ok():
    box = next(b for b in mw().findChildren(QtWidgets.QDialogButtonBox)
               if b.isVisible() and b.button(QtWidgets.QDialogButtonBox.Ok))
    box.button(QtWidgets.QDialogButtonBox.Ok).click()
    pump(80)


def run():
    doc = FreeCAD.newDocument("OlderInnerTolerance")
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    rectangle(sketch, 0, 0, 100, 60)
    rectangle(sketch, 10, 20, 30, 20)
    sketch.addGeometry(Part.Circle(V(75, 30, 0), V(0, 0, 1), 5), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    pad.InnerFit = 2
    pad._InnerFitRule = 0
    pad.touch()
    doc.recompute()
    doc.UndoMode = 1

    def widths():
        """Of the holes, from left to right"""
        top = max(pad.Shape.Faces, key=lambda f: f.CenterOfMass.z)
        boxes = sorted((w.BoundBox for w in top.Wires), key=lambda b: b.Center.x)
        return [round(b.XLength, 1) for b in boxes if b.XLength < 90]

    older = widths()
    check("from before: not both holes are 4 mm wider", pad.isValid() and older != [34, 14], older)

    edit(pad)
    ok()
    check("OK with nothing typed: they stay",
          FreeCADGui.ActiveDocument.getInEdit() is None and widths() == older
          and pad._InnerFitRule == 0, (widths(), pad._InnerFitRule))
    edit(pad)
    type_in(inner_box(), "2")
    ok()
    check("the number it has typed again: both are wider by it",
          widths() == [34, 14] and pad.InnerFit.Value == 2, (widths(), pad.InnerFit))
    doc.undo()
    doc.recompute()
    pump()
    check("one Undo has the older ones back", widths() == older and pad._InnerFitRule == 0,
          (widths(), pad._InnerFitRule))


def start():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(500, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
