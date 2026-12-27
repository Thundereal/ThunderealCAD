"""Customize > Keyboard sets a command's shortcut, clears and resets it.

The page's part that does this is shared with the omni search (register
1234); the page behaves as before. Claims, for Std_SelectAll (Ctrl+A) and the
keys of Std_ViewFitAll (V, F):
  - picked in the list, the command's keys are shown, and neither Assign nor
    Reset is to be had;
  - keys pressed in the field are written there, a sequence too; the commands
    that have them are listed, and Assign is to be had;
  - Assign stores them, shows them as the command's, empties the field, and
    the command comes first in the list of those with the keys;
  - Down puts it second, Up first again;
  - Clear leaves the command without keys, Reset gives it its own again and
    leaves nothing stored.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
COMMAND, OTHER = "Std_SelectAll", "Std_ViewFitAll"
STORE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Shortcut")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def native(sequence):
    return QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)


def same(text, sequence):
    return QtGui.QKeySequence(text) == QtGui.QKeySequence(sequence)


def click(button):
    QTest.mouseClick(button, Qt.LeftButton)
    QTest.qWait(600)


def run():
    try:
        FreeCADGui.runCommand("Std_DlgCustomize")
        QTest.qWait(1000)
        page = next(w for w in QtWidgets.QApplication.allWidgets()
                    if w.metaObject().className() == "Gui::Dialog::DlgCustomKeyboardImp")
        tabs = next(w for w in QtWidgets.QApplication.allWidgets()
                    if w.objectName() == "Gui__Dialog__TabWidget")
        tabs.setCurrentWidget(page)
        QTest.qWait(500)
        part = {w.objectName(): w for w in page.findChildren(QtWidgets.QWidget) if w.objectName()}
        combo, tree = part["categoryBox"], part["commandTreeWidget"]
        now, field = part["accelLineEditShortcut"], part["editShortcut"]
        assign, clear, reset = part["buttonAssign"], part["buttonClear"], part["buttonReset"]
        listed = part["assignedTreeWidget"]

        def names():
            return [listed.topLevelItem(i).text(0) for i in range(listed.topLevelItemCount())]

        def pick():
            for i in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(i)
                if bytes(item.data(1, Qt.UserRole)).decode() == COMMAND:
                    tree.setCurrentItem(item)
                    QTest.qWait(400)
                    return True
            return False

        own = native(STORE.GetString(COMMAND, "Ctrl+A"))
        combo.setCurrentIndex(combo.findData("Edit"))
        combo.activated.emit(combo.currentIndex())
        QTest.qWait(600)
        if not check("the command is in the page's list", pick()):
            return
        check("picked, its keys are shown", now.text() == own, now.text())
        check("picked, neither Assign nor Reset is to be had",
              (assign.isEnabled(), reset.isEnabled()) == (False, False),
              (assign.isEnabled(), reset.isEnabled()))
        field.setFocus()
        QTest.keyClick(field, Qt.Key_V)
        QTest.keyClick(field, Qt.Key_F)
        QTest.qWait(600)
        check("the sequence pressed is written in the field", same(field.text(), "V, F"),
              field.text())
        check("the command that has the keys is listed before Assign", names() == [OTHER], names())
        check("Assign is to be had", assign.isEnabled())
        click(assign)
        check("Assign stores the keys", same(STORE.GetString(COMMAND, ""), "V, F"),
              STORE.GetString(COMMAND, ""))
        check("Assign shows them as the command's, and empties the field",
              same(now.text(), "V, F") and field.text() == "", (now.text(), field.text()))
        check("the command they were given to comes first", names() == [COMMAND, OTHER], names())
        listed.setCurrentItem(listed.topLevelItem(0))
        click(part["buttonDown"])
        check("Down puts it second", names() == [OTHER, COMMAND], names())
        click(part["buttonUp"])
        check("Up puts it first again", names() == [COMMAND, OTHER], names())
        click(clear)
        check("Clear leaves the command without keys",
              now.text() == "" and STORE.GetString(COMMAND, "none") == "",
              (now.text(), STORE.GetString(COMMAND, "none")))
        check("Reset is to be had then", reset.isEnabled())
        click(reset)
        check("Reset gives it its own keys, and nothing stays stored",
              now.text() == own and STORE.GetString(COMMAND, "none") == "none",
              (now.text(), STORE.GetString(COMMAND, "none")))
        check("Reset is not to be had then", not reset.isEnabled())
        FreeCADGui.getMainWindow().activateWindow()
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.metaObject().className() == "Gui::Dialog::DlgCustomizeImp":
                w.close()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
