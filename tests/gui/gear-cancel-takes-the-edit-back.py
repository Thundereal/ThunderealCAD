"""Cancel in the involute gear's and the sprocket's panel takes the edit back.

Register 890: a gear edited to 42 teeth kept them after Cancel. The panels
ended the edit first, which commits its step, and aborted a transaction that
was no more. Seen here as a user does it.

Claims, for the gear and for the sprocket, two values changed in the panel:
  - edited by a double click in the tree, or by the Edit command: the change
    shows in the object at once; Cancel puts back both values and the shape,
    ends the edit, leaves no step to undo and the object not touched;
  - an object that waited for a recompute before the edit waits again after
    Cancel, its shape the old one still;
  - Escape does the same where the user has it end an edit (the setting
    View/EscapeEndsEdit, off as it comes);
  - Undo right after Cancel takes back the step before the edit;
  - with Apply pressed between two changes, Cancel takes back the whole edit;
  - the same with OK: the values stay, and one Undo takes the edit back;
  - made by its command and cancelled: the object is gone, no step is left,
    and what the user made before it is as it was.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
KINDS = {
    # what makes one, its command, and the panel's fields of two properties
    "gear": ("InvoluteGearFeature", "makeInvoluteGear", "PartDesign_InvoluteGear",
             ("NumberOfTeeth", "spinBox_NumberOfTeeth", 42),
             ("AddendumCoefficient", "doubleSpinBox_Addendum", 0.8)),
    "sprocket": ("SprocketFeature", "makeSprocket", "PartDesign_Sprocket",
                 ("NumberOfTeeth", "spinBox_NumberOfTeeth", 42),
                 ("Pitch", "Quantity_Pitch", 15.0)),
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(s):
    QTest.qWait(int(s * 1000))


def until(cond, bound=15.0):
    t = 0.0
    while not cond() and t < bound:
        wait(0.1)
        t += 0.1
    return cond()


def mouse(widget, kind, pos, buttons):
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)),
                           Qt.LeftButton, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


def tree_item(label):
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget" or not tree.isVisible():
            continue
        for item in tree.findItems(label, Qt.MatchExactly | Qt.MatchRecursive):
            tree.scrollToItem(item)
            return tree, tree.visualItemRect(item)
    return None, None


def double_click(obj):
    until(lambda: tree_item(obj.Label)[0] is not None)
    tree, rect = tree_item(obj.Label)
    if tree is None:
        raise RuntimeError("%s is not in the tree" % obj.Label)
    pos = QtCore.QPoint(rect.left() + 30, rect.center().y())
    port = tree.viewport()
    mouse(port, QtCore.QEvent.MouseButtonPress, pos, Qt.LeftButton)
    mouse(port, QtCore.QEvent.MouseButtonRelease, pos, Qt.NoButton)
    mouse(port, QtCore.QEvent.MouseButtonDblClick, pos, Qt.LeftButton)
    mouse(port, QtCore.QEvent.MouseButtonRelease, pos, Qt.NoButton)


def edit_command(obj):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    wait(0.3)
    FreeCADGui.runCommand("Std_Edit")


def panel(field):
    """The panel's field, once it is up"""
    def find():
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget, field):
            if w.isVisible():
                return w
        return None
    until(lambda: find() is not None)
    if find() is None:
        raise RuntimeError("no panel with %s" % field)
    return find()


def press(button):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(button)
        if b is not None and b.isVisible():
            b.click()
            until(lambda: not FreeCADGui.Control.activeDialog())
            wait(0.5)
            return
    raise RuntimeError("no such button in the panel")


def escape(kind):
    w = panel(KINDS[kind][3][1])
    w.setFocus()
    for event in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(event, Qt.Key_Escape, Qt.NoModifier))
    until(lambda: not FreeCADGui.Control.activeDialog(), 5)
    wait(0.5)


def apply():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Apply)
        if b is not None and b.isVisible():
            b.click()
            wait(0.5)
            return
    raise RuntimeError("no Apply in the panel")


def value(obj, name):
    v = getattr(obj, name)
    return round(getattr(v, "Value", v), 6)


def state(obj, kind):
    return tuple(value(obj, f[0]) for f in KINDS[kind][3:]) + (round(obj.Shape.Length, 4),)


def change(kind, fields=(0, 1)):
    for _prop, field, new in (KINDS[kind][3 + n] for n in fields):
        w = panel(field)
        if w.metaObject().indexOfProperty("rawValue") >= 0:  # Gui::QuantitySpinBox
            w.setProperty("rawValue", float(new))
        else:
            w.setValue(new)
        wait(0.3)


def make(kind):
    module, maker = KINDS[kind][:2]
    doc = FreeCAD.newDocument("Gear")
    doc.UndoMode = 1
    doc.openTransaction("Before")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.commitTransaction()
    doc.openTransaction("Make")
    obj = getattr(__import__(module), maker)("Item")
    doc.recompute()
    doc.commitTransaction()
    wait(1)
    return doc, obj


def edited(kind, how, start, end):
    ok = end == "OK"
    name = "%s, %s, %s" % (kind, how, end)
    doc, obj = make(kind)
    before, steps = state(obj, kind), list(doc.UndoNames)
    start(obj)
    if end == "Apply, Cancel":
        change(kind, (0,))
        apply()
        change(kind, (1,))
    else:
        change(kind)
    during = state(obj, kind)
    check("%s: set up, the change shows in the object" % name,
          during[:2] == tuple(f[2] for f in KINDS[kind][3:]) and during[2] != before[2],
          (before, during))
    if end == "Escape":
        VIEW.SetBool("EscapeEndsEdit", True)
        try:
            escape(kind)
        finally:
            VIEW.RemBool("EscapeEndsEdit")
    else:
        press(QtWidgets.QDialogButtonBox.Ok if ok else QtWidgets.QDialogButtonBox.Cancel)
    after = state(obj, kind)
    check("%s: the edit has ended" % name,
          FreeCADGui.getDocument(doc.Name).getInEdit() is None
          and not FreeCADGui.Control.activeDialog())
    if ok:
        check("%s: the values stay" % name, after[:2] == during[:2], (during, after))
        doc.undo()
        wait(0.5)
        check("%s: one Undo takes the edit back" % name,
              state(obj, kind) == before and list(doc.UndoNames) == steps,
              (before, state(obj, kind), steps, doc.UndoNames))
    else:
        check("%s: the values and the shape are back" % name, after == before, (before, after))
        check("%s: no step is left" % name, list(doc.UndoNames) == steps, (steps, doc.UndoNames))
        check("%s: nothing is left touched" % name,
              not any("Touched" in o.State for o in doc.Objects),
              [(o.Name, o.State) for o in doc.Objects])
        FreeCADGui.runCommand("Std_Undo")
        wait(0.5)
        check("%s: Undo then takes back the step before the edit" % name,
              [o.Name for o in doc.Objects] == ["Box"] and list(doc.UndoNames) == steps[1:],
              ([o.Name for o in doc.Objects], doc.UndoNames))
    FreeCAD.closeDocument(doc.Name)
    wait(0.5)


def waiting(kind):
    name = "%s, waiting for a recompute before, Cancel" % kind
    doc, obj = make(kind)
    doc.openTransaction("Later")
    obj.NumberOfTeeth = 30
    doc.commitTransaction()
    before, steps = state(obj, kind), list(doc.UndoNames)
    check("%s: set up, it waits" % name, "Touched" in obj.State, obj.State)
    double_click(obj)
    change(kind)
    press(QtWidgets.QDialogButtonBox.Cancel)
    check("%s: the values are back" % name, state(obj, kind)[:2] == before[:2],
          (before, state(obj, kind)))
    check("%s: the shape is the one from before, not computed" % name,
          state(obj, kind)[2] == before[2], (before, state(obj, kind)))
    check("%s: it waits again" % name, "Touched" in obj.State, obj.State)
    check("%s: no step is left" % name, list(doc.UndoNames) == steps, (steps, doc.UndoNames))
    FreeCAD.closeDocument(doc.Name)
    wait(0.5)


def created(kind):
    name = "%s, made and cancelled" % kind
    doc = FreeCAD.newDocument("Gear")
    doc.UndoMode = 1
    doc.openTransaction("Before")
    box = doc.addObject("Part::Box", "Box")
    box.Length = 33
    doc.recompute()
    doc.commitTransaction()
    wait(1)
    steps = list(doc.UndoNames)
    FreeCADGui.runCommand(KINDS[kind][2])
    change(kind)
    check("%s: set up, it is there" % name, len(doc.Objects) == 2, [o.Name for o in doc.Objects])
    press(QtWidgets.QDialogButtonBox.Cancel)
    check("%s: it is gone, what was there before is not" % name,
          [o.Name for o in doc.Objects] == ["Box"] and box.Length.Value == 33,
          [o.Name for o in doc.Objects])
    check("%s: no step is left" % name, list(doc.UndoNames) == steps, (steps, doc.UndoNames))
    check("%s: the edit has ended" % name, not FreeCADGui.Control.activeDialog())
    FreeCAD.closeDocument(doc.Name)
    wait(0.5)


def run():
    try:
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        wait(2)
        for kind in KINDS:
            for job in (lambda: edited(kind, "double click", double_click, "Cancel"),
                        lambda: edited(kind, "Edit command", edit_command, "Cancel"),
                        lambda: edited(kind, "double click", double_click, "Escape"),
                        lambda: edited(kind, "double click", double_click, "Apply, Cancel"),
                        lambda: edited(kind, "double click", double_click, "OK"),
                        lambda: waiting(kind),
                        lambda: created(kind)):
                try:
                    job()
                except Exception:
                    note("FAIL a step of the %s ran | %s" % (
                        kind, traceback.format_exc().replace("\n", " | ")))
                    if FreeCADGui.Control.activeDialog():
                        FreeCADGui.Control.closeDialog()
                    for n in list(FreeCAD.listDocuments()):
                        FreeCAD.closeDocument(n)
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
