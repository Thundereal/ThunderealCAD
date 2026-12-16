"""A paste assigned onto an object here takes the look brought too (docs/TransactionLogJournal.md
sec 35.18), unless the paste dialog's check says not.

`Box` of document A is copied into B, where it is made longer, drawn with
thicker lines and coloured. B's box is copied and pasted into A, and
assigned onto A's box in the paste dialog.

Claims:
  - the dialog offers the look, checked;
  - checked: A's box takes their length and their look;
  - one Std_Undo takes both back;
  - unchecked: A's box takes their length and keeps its own look.
"""
# gui-test: offscreen
# (scripts/gui-test.cmd: the copy goes through the system clipboard, which a
# desktop may refuse a process -- offscreen, Qt's clipboard is the process's
# own; nothing here reads pixels)
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {}
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.objectName() == "DlgPasteSelection":
            return w
    return None


def look(obj):
    vp = obj.ViewObject
    return (vp.LineWidth, tuple(round(c, 3) for c in vp.ShapeAppearance[0].DiffuseColor[:3]))


def paste(into, keepLook, then):
    STATE["offered"] = None

    def drive(left=[25]):
        dlg = dialog()
        if dlg is None:
            left[0] -= 1
            if left[0] > 0:
                QtCore.QTimer.singleShot(100, drive)
            return
        left[0] = 25
        box = dlg.findChild(QtWidgets.QCheckBox, "copyLook")
        STATE["offered"] = box is not None and box.isChecked()
        tree = dlg.findChild(QtWidgets.QTreeWidget, "treeWidget")
        for i in range(tree.topLevelItemCount()):
            it = tree.topLevelItem(i)
            if it.text(0).startswith("Box"):
                it.setCheckState(1, Qt.Checked)
        if box is not None and keepLook:
            box.setChecked(False)

        def accept():
            dlg.findChild(QtWidgets.QDialogButtonBox, "buttonBox").button(
                QtWidgets.QDialogButtonBox.Ok).click()

        QtCore.QTimer.singleShot(300, accept)

    FreeCAD.setActiveDocument(into.Name)
    FreeCADGui.ActiveDocument = FreeCADGui.getDocument(into.Name)
    FreeCADGui.Selection.clearSelection()
    QtCore.QTimer.singleShot(100, drive)
    FreeCADGui.runCommand("Std_Paste")
    QtCore.QTimer.singleShot(2500, then)


def build():
    try:
        a = FreeCAD.newDocument("LookA")
        a.UndoMode = 1
        a.openTransaction("make")
        box = a.addObject("Part::Box", "Box")
        a.commitTransaction()
        a.recompute()
        box.ViewObject.LineWidth = 2
        STATE["a"] = a.Name
        STATE["before"] = look(box)
        b = FreeCAD.newDocument("LookB")
        theirs = b.copyObject([box])[0]
        b.recompute()
        theirs.Length = 25
        theirs.ViewObject.LineWidth = 5
        theirs.ViewObject.ShapeAppearance = (FreeCAD.Material(DiffuseColor=(1.0, 0.0, 0.0)),)
        b.recompute()
        STATE["b"] = b.Name
        STATE["theirs"] = look(theirs)
        FreeCAD.setActiveDocument(b.Name)
        FreeCADGui.ActiveDocument = FreeCADGui.getDocument(b.Name)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(theirs)
        FreeCADGui.runCommand("Std_Copy")
        data = QtWidgets.QApplication.clipboard().mimeData()
        if data is None or not data.hasFormat("application/x-documentobject"):
            note("SKIP: the clipboard refused the copy; run offscreen, "
                 "where Qt's clipboard is the process's own")
            finish()
            return
        paste(a, False, taken)
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


def taken():
    try:
        a = FreeCAD.getDocument(STATE["a"])
        check("the dialog offers the look, checked", STATE["offered"] is True, STATE["offered"])
        check("checked: our box takes their length and their look",
              a.Box.Length.Value == 25 and look(a.Box) == STATE["theirs"]
              and len(a.Objects) == 1,
              (a.Box.Length.Value, look(a.Box), STATE["theirs"], [o.Name for o in a.Objects]))
        FreeCADGui.runCommand("Std_Undo")
        QtCore.QTimer.singleShot(500, undone)
    except Exception:
        note("ABORT taken:\n" + traceback.format_exc())
        finish()


def undone():
    try:
        a = FreeCAD.getDocument(STATE["a"])
        check("one undo takes both back",
              a.Box.Length.Value == 10 and look(a.Box) == STATE["before"],
              (a.Box.Length.Value, look(a.Box), STATE["before"]))
        paste(a, True, kept)
    except Exception:
        note("ABORT undone:\n" + traceback.format_exc())
        finish()


def kept():
    try:
        a = FreeCAD.getDocument(STATE["a"])
        check("unchecked: our box takes their length and keeps its look",
              a.Box.Length.Value == 25 and look(a.Box) == STATE["before"],
              (a.Box.Length.Value, look(a.Box), STATE["before"]))
    except Exception:
        note("ABORT kept:\n" + traceback.format_exc())
    finish()


def finish():
    try:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
    except Exception:
        note("ABORT finish:\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)

def clipboard_is_the_runs():
    """This test writes the clipboard. Only a run's own may be written: Qt's
    offscreen platform keeps a clipboard of the process's own, and
    gui-test.sh's Xvfb or headless compositor is the run's own
    (GT_PRIVATE_DISPLAY=1). A real window anywhere else -- a Windows hidden
    desktop shares its window station's clipboard, a Mac account has one --
    has the user's, and what the user copied is not overwritten."""
    return (QtWidgets.QApplication.platformName() == "offscreen"
            or os.environ.get("GT_PRIVATE_DISPLAY") == "1")


def guarded(entry):
    def start():
        if not clipboard_is_the_runs():
            note("SKIP this test writes the clipboard, and this run's clipboard is the user's "
                 "own (platform %s)" % QtWidgets.QApplication.platformName())
            note("DONE")
            QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)
            return
        platform = QtWidgets.QApplication.platformName()
        note("INFO the clipboard is this run's own: %s" % (
            "platform offscreen" if platform == "offscreen"
            else "GT_PRIVATE_DISPLAY=1 (platform %s)" % platform))
        entry()
    return start


QtCore.QTimer.singleShot(1500, guarded(build))
