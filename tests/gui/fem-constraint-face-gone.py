"""A FEM constraint whose face is gone from the model can be looked at and edited.

Register 1375. A cylindrical transform constraint on a hole's face crashed
FreeCAD as the hole was moved out of the part.

Claims, for each kind of constraint, with the hole moved out of the part:
  - FreeCAD goes on, and the constraint is in error;
  - a double click on it in the tree opens its panel;
  - a click on the lost face in the panel's list, and then on Add, does no harm;
  - Cancel leaves the face it had, and with the hole back in the part the
    constraint is good again;
  - OK names the lost face and leaves the panel open, for another face to be
    picked or for Cancel; with the hole back OK closes it.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KINDS = ("Transform", "Bearing", "Gear", "Pulley", "Fixed", "Force", "PlaneRotation")
LISTS = ("lw_Rect", "listReferences", "lw_references")
ADD = ("btnAdd", "buttonReference")
STEPS = []
STATE = {"boxes": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def close_message():
    """A message box is read and closed, as a person does"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        STATE["boxes"].append(box.text())
        box.accept()


def shown(kind, names):
    for widget in mw().findChildren(kind):
        if widget.isVisible() and widget.objectName() in names:
            return widget
    return None


def press(button):
    """A standard button of the task panel, clicked"""
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        for b in box.buttons() if box.isVisible() else []:
            if b.isVisible() and box.standardButton(b) == button:
                b.click()
                settle(500)
                return not FreeCADGui.Control.activeDialog()
    return False


def drill_at(x):
    doc = STATE["doc"]
    doc.Drill.Placement.Base = FreeCAD.Vector(x, 5, 0)
    doc.recompute()
    settle(300)


def hole():
    for index, face in enumerate(STATE["doc"].Cut.Shape.Faces):
        if face.Surface.TypeId == "Part::GeomCylinder":
            return "Face%d" % (index + 1)
    return None


def row_of(tree, label):
    found = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
    return found[0] if found else None


def double_click(label):
    """The object's row in the tree, double clicked"""
    for tree in mw().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible() or row_of(tree, label) is None:
            continue
        # a row opened can be made anew, so each is looked up again
        tree.expandAll()
        settle(300)
        tree.scrollToItem(row_of(tree, label))
        settle(200)
        at = tree.visualItemRect(row_of(tree, label)).center()
        QtTest.QTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton,
                                QtCore.Qt.NoModifier, at)
        QtTest.QTest.mouseDClick(tree.viewport(), QtCore.Qt.LeftButton,
                                 QtCore.Qt.NoModifier, at)
        settle(1000)
        return bool(FreeCADGui.Control.activeDialog())
    return False


def the_model():
    import ObjectsFem
    FreeCADGui.activateWorkbench("FemWorkbench")
    doc = STATE["doc"] = FreeCAD.newDocument("FemFaceGone")
    block = doc.addObject("Part::Box", "Block")
    block.Length = 40
    drill = doc.addObject("Part::Cylinder", "Drill")
    drill.Placement.Base = FreeCAD.Vector(5, 5, 0)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = block, drill
    STATE["analysis"] = ObjectsFem.makeAnalysis(doc, "Analysis")
    doc.recompute()
    import FemGui
    FemGui.setActiveAnalysis(STATE["analysis"])
    check("a part with a hole", hole() is not None)


def edited(kind):
    def run():
        import ObjectsFem
        doc = STATE["doc"]
        constraint = getattr(ObjectsFem, "makeConstraint" + kind)(doc, kind)
        STATE["analysis"].addObject(constraint)
        if kind == "Transform":
            constraint.TransformType = "Cylindrical"
        constraint.References = [(doc.Cut, hole())]
        doc.recompute()
        lost = hole()
        for button, name in ((QtWidgets.QDialogButtonBox.Cancel, "Cancel"),
                             (QtWidgets.QDialogButtonBox.Ok, "OK")):
            drill_at(500)
            check("%s, %s: in error with the hole gone" % (kind, name),
                  hole() is None and "Invalid" in constraint.State
                  and lost in constraint.getStatusString(), constraint.getStatusString())
            if not check("%s, %s: its panel opens" % (kind, name), double_click(kind)):
                continue
            faces = shown(QtWidgets.QListWidget, LISTS)
            text = faces.item(0).text() if faces and faces.count() else None
            if check("%s, %s: the list has the lost face" % (kind, name),
                     text is not None and lost in text, text):
                at = faces.visualItemRect(faces.item(0)).center()
                QtTest.QTest.mouseClick(faces.viewport(), QtCore.Qt.LeftButton,
                                        QtCore.Qt.NoModifier, at)
                settle(300)
                shown(QtWidgets.QAbstractButton, ADD).click()
                settle(300)
                faces.clearSelection()
                FreeCADGui.Selection.clearSelection()
                FreeCADGui.Selection.addSelection(doc.Name, "Cut", "?" + lost)
                settle(300)
            closed = press(button)
            if name == "OK":
                check("%s, OK: refused, with the lost face named" % kind,
                      not closed and any(lost in text for text in STATE["boxes"]),
                      STATE["boxes"][-1:])
                closed = press(QtWidgets.QDialogButtonBox.Cancel)
            check("%s, %s: Cancel closes it" % (kind, name), closed)
            drill_at(5)
            check("%s, %s: good again with the hole back" % (kind, name),
                  "Invalid" not in constraint.State
                  and constraint.References == [(doc.Cut, (hole(),))],
                  "%s %s" % (constraint.getStatusString(), constraint.References))
        check("%s: with the hole back its panel opens, and OK closes it" % kind,
              double_click(kind) and press(QtWidgets.QDialogButtonBox.Ok))
        check("%s: good after that" % kind, "Invalid" not in constraint.State
              and constraint.References == [(doc.Cut, (hole(),))], constraint.References)
        note("INFO %s messages: %s" % (kind, STATE["boxes"]))
        STATE["boxes"] = []
        doc.removeObject(constraint.Name)
        doc.recompute()
    return run


STEPS.append(the_model)
STEPS.extend(edited(kind) for kind in KINDS)


def finish():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    try:
        FreeCAD.closeDocument("FemFaceGone")
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    fn = STEPS.pop(0)
    try:
        fn()
    except Exception:
        note("ABORT %s" % traceback.format_exc().replace("\n", " | "))
        STEPS.clear()
    QtCore.QTimer.singleShot(500, advance)


TIMER = QtCore.QTimer()
TIMER.timeout.connect(close_message)
TIMER.start(200)
QtCore.QTimer.singleShot(1500, advance)
