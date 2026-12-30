# SPDX-License-Identifier: LGPL-2.1-or-later
"""The value dialog of a sketch constraint takes what is typed after its Reference box.

The dialog (the preference Mod/Sketcher/General/EditDatumInPlace off) kept a pointer to the
constraint it was opened for, and its Reference box puts a new list of constraints in. OK
then asked a constraint already deleted for its type, where the value has no unit: a weight
of a B-spline's pole, the ratio of Snell's law. Claims, for each and for a length:
  - Reference clicked twice, so that it is as before, a value typed, OK: the constraint has it;
  - it is one constraint of its kind still, a driving one.

ONLY=weight|snell|length runs one.
"""
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = os.environ.get("ONLY", "")
GENERAL = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
V = App.Vector
SEEN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def answer():
    """in the dialog: Reference twice, a value, OK; from a timer, the dialog is modal"""
    dialog = QtWidgets.QApplication.activeModalWidget()
    if dialog is None:
        return
    box = dialog.findChild(QtWidgets.QAbstractSpinBox, "labelEdit")
    reference = dialog.findChild(QtWidgets.QCheckBox, "cbDriving")
    if box is None or reference is None:
        SEEN["other"] = dialog.windowTitle()
        dialog.reject()
        return
    SEEN["title"] = dialog.windowTitle()
    reference.click()
    reference.click()
    SEEN["reference"] = reference.isChecked()
    line = box.lineEdit()
    line.setText("2.5")
    line.textEdited.emit("2.5")
    QtCore.QCoreApplication.processEvents()
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()


def weight(sketch):
    curve = Part.BSplineCurve()
    curve.buildFromPoles([V(-20, 0, 0), V(-5, 15, 0), V(5, -15, 0), V(20, 0, 0)])
    sketch.addGeometry(curve, False)
    # the first pole gets a weight, the others are set equal to it
    sketch.exposeInternalGeometry(0)
    return "Weight"


def snell(sketch):
    sketch.addGeometry(Part.LineSegment(V(-20, 15, 0), V(0, 0, 0)), False)
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(15, -20, 0)), False)
    sketch.addGeometry(Part.LineSegment(V(-30, 0, 0), V(30, 0, 0)), False)
    sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
    sketch.addConstraint(Sketcher.Constraint("PointOnObject", 0, 2, 2))
    sketch.addConstraint(Sketcher.Constraint("SnellsLaw", 0, 2, 1, 1, 2, 1.2))
    return "SnellsLaw"


def length(sketch):
    sketch.addGeometry(Part.LineSegment(V(-20, 15, 0), V(0, 0, 0)), False)
    sketch.addConstraint(Sketcher.Constraint("Distance", 0, 20.0))
    return "Distance"


def one(make):
    label = make.__name__
    SEEN.clear()
    doc = App.newDocument("Reference")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    kind = make(sketch)
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(sketch)
    yield 1200
    mine = [i for i, c in enumerate(sketch.Constraints) if c.Type == kind]
    if not check(label + ": the constraint is there", len(mine) == 1, len(mine)):
        return
    rows = Gui.getMainWindow().findChild(QtWidgets.QListWidget, "listWidgetConstraints")
    same = rows.count() == len(sketch.Constraints)
    if not check(label + ": the panel lists every constraint", same, rows.count()):
        return
    item = rows.item(mine[0])
    QtCore.QTimer.singleShot(700, answer)
    QtCore.QTimer.singleShot(0, lambda: rows.itemActivated.emit(item))
    yield 2200
    check(label + ": its dialog was open, Reference as before",
          SEEN.get("reference") is False, dict(SEEN))
    now = [c for c in sketch.Constraints if c.Type == kind]
    check(label + ": what was typed is taken", len(now) == 1 and abs(now[0].Value - 2.5) < 1e-9,
          [c.Value for c in now])
    check(label + ": it is a driving one", len(now) == 1 and now[0].Driving)


def steps():
    GENERAL.SetBool("EditDatumInPlace", False)
    for make in (weight, snell, length):
        if ONLY and ONLY != make.__name__:
            continue
        yield from one(make)
        for name in list(App.listDocuments()):
            Gui.getDocument(name).resetEdit()
            App.closeDocument(name)
        yield 500


RUN = steps()


def turn():
    try:
        wait = next(RUN)
    except StopIteration:
        wait = None
    except Exception:
        check("ran", False, traceback.format_exc())
        wait = None
    if wait is None:
        GENERAL.RemBool("EditDatumInPlace")
        note("DONE")
        Gui.getMainWindow().close()
        return
    QtCore.QTimer.singleShot(wait, turn)


QtCore.QTimer.singleShot(1500, turn)
