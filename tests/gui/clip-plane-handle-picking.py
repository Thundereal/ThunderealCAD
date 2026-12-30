# SPDX-License-Identifier: LGPL-2.1-or-later
"""While the handle of View > Clipping Plane shows, nothing else is picked in its 3D view.

The panel shares this with a PMI view's clipping (register 1475). A box in two 3D views, the panel
opened on the first. Claims:
  1. a plane on and its handle shown: nothing of the box is picked in that view, all of it in the
     other;
  2. the handle switched off, or the plane: it is picked;
  3. the panel closed with the handle showing: it is picked.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def part(name):
    return next((w for w in mw().findChildren(QtWidgets.QWidget, name)), None)


def picked(view):
    """How many of the points looked at, all over the 3D view, have something of the model"""
    width, high = view.getSize()
    return sum(1 for y in range(high // 8, high, high // 8)
               for x in range(width // 8, width, width // 8)
               if (view.getObjectInfo((x, y)) or {}).get("Object"))


def run():
    try:
        doc = FreeCAD.newDocument("HandlePicking")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        gui = FreeCADGui.ActiveDocument
        first = gui.ActiveView
        first.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        FreeCADGui.runCommand("Std_ViewCreate")
        QTest.qWait(500)
        second = next(v for v in gui.mdiViewsOfType("Gui::View3DInventor") if v != first)
        second.viewIsometric()
        mw().setActiveWindow(second)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        mw().setActiveWindow(first)
        QTest.qWait(500)
        check("0. the box is picked in both", picked(first) and picked(second),
              (picked(first), picked(second)))
        FreeCADGui.runCommand("Std_ToggleClipPlane")
        QTest.qWait(800)
        show, plane = part("checkBoxShowPlane"), part("groupBoxZ")
        if not check("0. the panel is there", show is not None and plane is not None):
            return
        plane.setChecked(True)
        show.setChecked(True)
        QTest.qWait(400)
        check("1. with the handle nothing of the box is picked", not picked(first), picked(first))
        check("1. in the other view it is", picked(second), picked(second))
        show.setChecked(False)
        QTest.qWait(300)
        check("2. the handle off, it is picked", picked(first), picked(first))
        show.setChecked(True)
        plane.setChecked(False)
        QTest.qWait(300)
        check("2. the plane off, it is picked", picked(first), picked(first))
        plane.setChecked(True)
        QTest.qWait(300)
        check("3. on again, nothing is", not picked(first), picked(first))
        # held while it is asked: PySide lets go of a box with nothing on it
        boxes = mw().findChildren(QtWidgets.QDialogButtonBox)
        mine = next(b for b in boxes if b.button(QtWidgets.QDialogButtonBox.SaveAll))
        close = mine.button(QtWidgets.QDialogButtonBox.Close)
        close.click()
        QTest.qWait(800)
        check("3. the panel closed, it is picked", picked(first), picked(first))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
