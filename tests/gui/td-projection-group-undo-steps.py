# SPDX-License-Identifier: LGPL-2.1-or-later
"""A new projection group is one undo step, and an unchanged OK makes none.

Register 512. Inserting a projection group and pressing OK left two undo steps: the
command's "Create Projection Group", then the panel's "Edit Projection Group". And
reopening a group's panel and pressing OK with nothing changed left an "Edit ProjGroup"
step: the panel wrote the spacing it had just read back into the group.

A part and a page. Claims:
  - a new group, OK: one undo step, "Create Projection Group";
  - a new group, Cancel: no group left, and no undo step;
  - the group reopened, OK with nothing changed: no undo step;
  - the group reopened, Auto Distribute clicked, OK: an undo step.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panel_button(which):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which):
            box.button(which).click()
            settle(1.5)
            return True
    return False


def groups(doc):
    return [o for o in doc.Objects if o.TypeId == "TechDraw::DrawProjGroup"]


def new_group(doc, part, page):
    doc.clearUndos()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, part.Name)
    FreeCADGui.Selection.addSelection(doc.Name, page.Name)
    FreeCADGui.runCommand("TechDraw_ProjectionGroup", 0)
    settle(2)


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("GroupSteps")
        part = doc.addObject("Part::Box", "Block")
        doc.recompute()
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2)

        new_group(doc, part, page)
        panel_button(QtWidgets.QDialogButtonBox.Ok)
        doc.recompute()
        settle(1)
        check("a new group, OK: one undo step, Create Projection Group",
              len(groups(doc)) == 1 and list(doc.UndoNames) == ["Create Projection Group"],
              (len(groups(doc)), list(doc.UndoNames)))

        new_group(doc, part, page)
        panel_button(QtWidgets.QDialogButtonBox.Cancel)
        doc.recompute()
        settle(1)
        check("a new group, Cancel: no group left, and no undo step",
              len(groups(doc)) == 1 and doc.UndoCount == 0,
              (len(groups(doc)), list(doc.UndoNames)))

        group = groups(doc)[0]
        doc.clearUndos()
        group.ViewObject.doubleClicked()
        settle(1.5)
        panel_button(QtWidgets.QDialogButtonBox.Ok)
        doc.recompute()
        settle(1)
        check("the group reopened, OK with nothing changed: no undo step",
              doc.UndoCount == 0, list(doc.UndoNames))

        doc.clearUndos()
        auto = group.AutoDistribute
        group.ViewObject.doubleClicked()
        settle(1.5)
        box = next(w for w in mw().findChildren(QtWidgets.QCheckBox)
                   if w.objectName() == "cbAutoDistribute" and w.isVisible())
        QTest.mouseClick(box, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                         QtCore.QPoint(8, box.height() // 2))
        settle(1)
        panel_button(QtWidgets.QDialogButtonBox.Ok)
        doc.recompute()
        settle(1)
        check("the group reopened, Auto Distribute clicked, OK: an undo step",
              group.AutoDistribute != auto and doc.UndoCount >= 1,
              (group.AutoDistribute, list(doc.UndoNames)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
