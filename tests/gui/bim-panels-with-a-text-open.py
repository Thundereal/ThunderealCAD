# SPDX-License-Identifier: LGPL-2.1-or-later
"""The panel of a BIM object with a text among its options opens, and sets it (1530).

A space's panel has its finishes and an equipment's its model, in a line that takes a
formula too. That line could not be made by its name, and neither panel opened.

Claims:
  - each widget that takes a formula is made by its name and can be bound;
  - for a space and an equipment, a double click in the tree opens the panel, with the
    text the object has;
  - a text typed there is the object's after OK, and is not after Cancel;
  - a formula given by the line's button is the property's, and its value is the
    object's after OK; the panel opens again with it.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
QTest = QtTest.QTest
LEFT = QtCore.Qt.LeftButton
NONE = QtCore.Qt.NoModifier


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


def cls(w):
    return w.metaObject().className()


def seen(name):
    """The visible widgets of this class"""
    return [w for w in QtWidgets.QApplication.allWidgets() if cls(w) == name and w.isVisible()]


def double_click(label):
    """On the row of this label in the tree"""
    for tree in seen("Gui::TreeWidget"):
        tree.expandAll()
        settle(0.2)
        items = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
        if items:
            tree.scrollToItem(items[0])
            at = tree.visualItemRect(items[0]).center()
            QTest.mouseClick(tree.viewport(), LEFT, NONE, at)
            QTest.mouseDClick(tree.viewport(), LEFT, NONE, at)
            settle(1.0)
            return
    raise RuntimeError("no row %s in the tree" % label)


def line(text):
    """The panel's line with this text"""
    found = [w for w in seen("Gui::ExpLineEdit") if w.text() == text]
    return found[0] if found else None


def press(which):
    """A button of the panel"""
    box = [b for b in seen("QDialogButtonBox") if b.button(which)][0]
    QTest.mouseClick(box.button(which), LEFT)
    settle(0.7)


def give_formula(edit, formula):
    """As the user does: the mouse on the line, the button that shows there, the formula
    typed, OK"""
    at = QtCore.QPointF(edit.rect().center())
    where = QtCore.QPointF(edit.mapToGlobal(edit.rect().center()))
    QtWidgets.QApplication.sendEvent(edit, QtGui.QEnterEvent(at, at, where))
    settle(0.2)
    button = [w for w in edit.findChildren(QtWidgets.QLabel) if w.isVisible()][0]
    QTest.mouseClick(button, LEFT)
    settle(0.7)
    dialog = seen("Gui::Dialog::DlgExpressionInput")[0]
    field = [w for w in dialog.findChildren(QtWidgets.QWidget)
             if w.isVisible() and cls(w) in ("Gui::ExpressionTextEdit", "Gui::ExpressionLineEdit")]
    QTest.keyClicks(field[0], formula)
    settle(0.5)
    QTest.mouseClick(dialog.findChild(QtWidgets.QPushButton, "okBtn"), LEFT)
    settle(0.7)


def panel_of(obj, prop):
    name = "%s: " % obj.Name
    ok, cancel = QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel
    setattr(obj, prop, "as it was")
    obj.Document.recompute()

    def opened(text):
        double_click(obj.Label)
        edit = line(text)
        check(name + "its panel opens with the text '%s'" % text,
              bool(FreeCADGui.Control.activeDialog()) and edit is not None,
              (FreeCADGui.Control.activeDialog(), [w.text() for w in seen("Gui::ExpLineEdit")]))
        return edit

    edit = opened("as it was")
    if edit is None:
        return
    edit.selectAll()
    QTest.keyClicks(edit, "not kept")
    press(cancel)
    check(name + "a text typed is not kept on Cancel", getattr(obj, prop) == "as it was",
          getattr(obj, prop))
    edit = opened("as it was")
    edit.selectAll()
    QTest.keyClicks(edit, "by hand")
    press(ok)
    check(name + "a text typed is the object's on OK", getattr(obj, prop) == "by hand",
          getattr(obj, prop))
    edit = opened("by hand")
    give_formula(edit, "Texts.Label2")
    press(ok)
    check(name + "a formula is the property's on OK",
          [e for e in obj.ExpressionEngine if e[0] == prop] == [(prop, "Texts.Label2")],
          obj.ExpressionEngine)
    check(name + "and its value the object's", getattr(obj, prop) == "by formula",
          getattr(obj, prop))
    opened("by formula")
    press(cancel)


def run():
    try:
        for kind in ("ExpLineEdit", "InputField", "QuantitySpinBox", "UIntSpinBox",
                     "IntSpinBox", "DoubleSpinBox"):
            widget = FreeCADGui.UiLoader().createWidget("Gui::" + kind)
            try:
                FreeCADGui.ExpressionBinding(widget)
                said = ""
            except TypeError as e:
                said = str(e)
            check("Gui::%s is made by its name and can be bound" % kind,
                  widget is not None and not said, said)
        FreeCADGui.activateWorkbench("BIMWorkbench")
        settle(1.0)
        import Arch

        doc = FreeCAD.newDocument("Texts")
        doc.addObject("App::FeaturePython", "Texts").Label2 = "by formula"
        for name in ("Room", "Thing"):
            box = doc.addObject("Part::Box", name)
            box.Length = box.Width = box.Height = 3000
        doc.recompute()
        space = Arch.makeSpace(doc.Room)
        thing = Arch.makeEquipment(doc.Thing)
        doc.recompute()
        settle(0.5)
        panel_of(space, "FinishFloor")
        panel_of(thing, "Model")
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
