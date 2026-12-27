"""A field that takes a shortcut takes the keys, whatever command has them.

Register 1234. The omni search is a tool window, and Qt has the shortcuts of
the main window work in one. Its editor of a parameter that is a shortcut
("EditorTrigger") is a line edit, which claims the keys that type or edit and
no other: Ctrl+N pressed in it made a new document and was not recorded.

Claims: with the parameter's editor open in the search, Ctrl+N is written in
the field and no document is made; so is the key of a command without a
modifier; and in the main window Ctrl+N still makes a document.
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


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def wait(condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QTest.qWait(20)
        if condition():
            return True
    return condition()


def named(name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == name:
            return w
    return None


def popup():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible() and w.model() is not None:
            return w
    return None


def keys(sequence):
    return QtGui.QKeySequence(sequence)[0]


def press(widget, sequence):
    combined = keys(sequence)
    QTest.keyClick(widget, combined.key(), combined.keyboardModifiers())
    QTest.qWait(300)


def run():
    try:
        FreeCAD.newDocument("Field")
        QTest.qWait(300)
        FreeCADGui.runCommand("Std_OmniSearch")
        edit = named("OmniSearchEdit")
        if not check("the search is up and has the keyboard", wait(edit.hasFocus)):
            return
        edit.setText("/param EditorTrigger")
        edit.textEdited.emit(edit.text())
        wait(lambda: popup() is not None and popup().model().rowCount() == 1, 5)
        QTest.keyClick(popup(), Qt.Key_Tab)
        QTest.qWait(300)
        panel = named("OmniParamPanel")
        fields = [w for w in panel.findChildren(QtWidgets.QLineEdit)
                  if w.metaObject().className() == "Gui::PrefAccelLineEdit"]
        if not check("the parameter's field is open and has the keyboard",
                     len(fields) == 1 and wait(fields[0].hasFocus, 5), len(fields)):
            return
        field = fields[0]
        stood = field.text()
        field.clear()
        for sequence in ("Ctrl+N", "F8"):
            before = len(FreeCAD.listDocuments())
            press(field, sequence)
            want = QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)
            check("%s is written in the field" % sequence, field.text() == want, field.text())
            check("%s made no document" % sequence, len(FreeCAD.listDocuments()) == before,
                  sorted(FreeCAD.listDocuments()))
            field.clear()
        field.setText(stood)
        named("OmniSearchBox").hide()
        QTest.qWait(300)
        mw = FreeCADGui.getMainWindow()
        mw.activateWindow()
        wait(mw.isActiveWindow, 5)
        before = len(FreeCAD.listDocuments())
        press(mw, "Ctrl+N")
        check("in the main window Ctrl+N makes a document",
              wait(lambda: len(FreeCAD.listDocuments()) == before + 1, 5),
              sorted(FreeCAD.listDocuments()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
