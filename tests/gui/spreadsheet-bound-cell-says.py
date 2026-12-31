"""Typing into a bound cell says why it is not taken (register 811).

A cell bound to another sheet's cells (Bind...) cannot be edited; typing
into it did nothing on screen -- the key press vanished, and the only trace
was an error line in the report view. Now a tooltip-style note at the cell,
and the status bar, say the cell is bound and how to unbind it. No dialog.

Checks, on Dst.B1:B3 bound to Src.A1:A3:

  - a key typed on B2: the cell keeps its bound value, no editor opens, no
    dialog comes up, and a note at the cell and the status bar both say
    B2 is bound;
  - a key typed on C2 (not bound) still opens the editor.

Scored against main 9c0f9a8732: no note, no status bar message.
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if detail == "" else " (%s)" % (detail,)))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


def run():
    dialogs = []

    def watch():
        w = QtWidgets.QApplication.activeModalWidget()
        if w is not None:
            dialogs.append(w.windowTitle())
            w.reject()

    timer = QtCore.QTimer()
    timer.timeout.connect(watch)
    timer.start(100)
    try:
        import Spreadsheet  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("SheetBoundCell")
        src = doc.addObject("Spreadsheet::Sheet", "Src")
        for i, v in enumerate(("10 mm", "20 mm", "30 mm"), 1):
            src.set("A%d" % i, v)
        dst = doc.addObject("Spreadsheet::Sheet", "Dst")
        dst.setExpression(".cells.Bind.B1.B3", "tuple(Src.cells, <<A1>>, <<A3>>)")
        doc.recompute()
        dst.ViewObject.doubleClicked()
        settle(20)
        table = None
        for w in mw.findChildren(QtWidgets.QTableView):
            if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                table = w
        if not table:
            note("FAIL no spreadsheet table view")
            finish()
            return
        model = table.model()

        def type_on(row, col):
            table.setCurrentIndex(model.index(row, col))
            table.setFocus(QtCore.Qt.OtherFocusReason)
            settle()
            mw.statusBar().clearMessage()
            QtWidgets.QToolTip.hideText()
            settle()
            from PySide6 import QtTest

            QtTest.QTest.keyClick(table, QtCore.Qt.Key_9)
            settle(15)

        type_on(1, 1)
        tip = QtWidgets.QToolTip.text() if QtWidgets.QToolTip.isVisible() else ""
        # the main window's message label in the status bar
        status = " ".join(l.text() for l in mw.statusBar().findChildren(QtWidgets.QLabel))
        editing = table.state() == QtWidgets.QAbstractItemView.EditingState
        check("a key on bound B2: no editor", not editing)
        check(
            "the cell keeps its bound value",
            dst.getContents("B2") == "=Src.A2",
            dst.getContents("B2"),
        )
        if sys.platform == "darwin" and not tip:
            # Qt takes a tip away there at any key, and this one comes up within a key press
            note("SKIP a note at the cell says B2 is bound: not on macOS yet (register 1599)")
        else:
            check("a note at the cell says B2 is bound", "B2" in tip and "bound" in tip, repr(tip))
        check("the status bar says it too", "B2" in status and "bound" in status, repr(status))
        check("no dialog", not dialogs, dialogs)
        table.closePersistentEditor(model.index(1, 1))

        type_on(1, 2)
        editing = table.state() == QtWidgets.QAbstractItemView.EditingState
        check("a key on unbound C2 still opens the editor", editing)
        if editing:
            QtTest = __import__("PySide6.QtTest", fromlist=["QtTest"])
            QtTest.QTest.keyClick(table.focusWidget(), QtCore.Qt.Key_Escape)
            settle()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    timer.stop()
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
