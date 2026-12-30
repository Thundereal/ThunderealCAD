# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two places asked for a name that is not there, found by scripts/names-asked-for.py (1511).

Claims:
  - in the panel of FEM's initial flow velocity the Formula box of X, of Y and of Z opens
    its field when it is ticked, and closes it again (Z raised an error, and its field
    stayed shut);
  - a tool that hides an object for a while (Show.TempoVis) can give that one back alone,
    and the others with the rest.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def seen(kind, name):
    for w in FreeCADGui.getMainWindow().findChildren(kind, name):
        if w.isVisible():
            return w
    raise RuntimeError("no %s in the panel" % name)


def formula_boxes():
    import ObjectsFem

    doc = FreeCAD.newDocument("Flow")
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    flow = ObjectsFem.makeConstraintInitialFlowVelocity(doc, "Velocity")
    analysis.addObject(flow)
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(flow.Name)
    settle(1.0)
    for axis in "XYZ":
        seen(QtWidgets.QCheckBox, "velocity%sBox" % axis).setChecked(False)
        tick = seen(QtWidgets.QCheckBox, "formula%sCB" % axis)
        field = seen(QtWidgets.QWidget, "formula" + axis)
        states = [field.isEnabled()]
        for _ in range(2):
            tick.click()
            settle(0.1)
            states.append(field.isEnabled())
        check("the Formula box of %s opens its field and closes it" % axis,
              states == [False, True, False], states)
    FreeCADGui.Control.closeDialog()
    settle()
    FreeCAD.closeDocument(doc.Name)


def one_given_back():
    from Show import TempoVis

    doc = FreeCAD.newDocument("Shown")
    one = doc.addObject("Part::Box", "One")
    two = doc.addObject("Part::Box", "Two")
    doc.recompute()
    settle()
    hidden = TempoVis(doc)
    hidden.hide([one, two])
    check("setup: both are hidden", not one.Visibility and not two.Visibility)
    hidden.restoreVPProperty(one, "Visibility")
    states = [one.Visibility, two.Visibility]
    check("one is given back alone", states == [True, False], states)
    hidden.restore()
    check("and the other with the rest", one.Visibility and two.Visibility)
    FreeCAD.closeDocument(doc.Name)


def run():
    for part in (formula_boxes, one_given_back):
        try:
            part()
        except Exception:
            check("%s ran" % part.__name__, False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
