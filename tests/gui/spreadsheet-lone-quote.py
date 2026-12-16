"""A lone quote typed into a spreadsheet cell and Enter: an empty cell, not a crash.

Cell::setContent took the quote branch, set the text to null and then read
through it -- an access violation the moment Enter was pressed on a cell
whose text was only ' (found 2026-11-30 through a bend table's empty
field; the typed form crashed the same way).

A sheet with 5 in B1, its view open, A1 current. Claims:
  - a ' typed into A1 and Enter: still running, A1 empty;
  - B1 kept its 5;
  - a quote and text typed into A2 ('12) and Enter: A2 is the text 12.

Driven with QTest key clicks, which start the cell's editor and commit it
the way a real key does.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if detail == "" else " (%s)" % (detail,)))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


def type_into(table, row, text):
    model = table.model()
    table.setCurrentIndex(model.index(row, 0))
    table.setFocus(QtCore.Qt.OtherFocusReason)
    settle()
    # the first key starts the cell's editor, which takes the rest
    QtTest.QTest.keyClicks(table, text[0])
    settle()
    editor = QtWidgets.QApplication.focusWidget() or table
    if len(text) > 1:
        QtTest.QTest.keyClicks(editor, text[1:])
        settle()
    note("INFO typing %r into row %d, the editor %s" % (text, row + 1,
                                                      editor.metaObject().className()))
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)
    settle(20)


def run():
    try:
        import Spreadsheet  # noqa: F401
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("SheetLoneQuote")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("B1", "5")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        settle(20)
        table = None
        for w in mw.findChildren(QtWidgets.QTableView):
            if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                table = w
        if not table:
            note("FAIL no spreadsheet table view")
            return
        note("INFO pressing Enter on a lone quote; a build with the crash ends here")
        type_into(table, 0, "'")
        doc.recompute()
        check("a lone ' and Enter: still running, A1 empty", sheet.getContents("A1") == "",
              repr(sheet.getContents("A1")))
        check("B1 kept its 5", sheet.getContents("B1") == "5", repr(sheet.getContents("B1")))
        type_into(table, 1, "'12")
        doc.recompute()
        note("INFO cells with content: %s" % {c: sheet.getContents(c) for c in sheet.getUsedCells()})
        check("'12 and Enter: A2 is the text 12", sheet.getContents("A2") == "'12",
              repr(sheet.getContents("A2")))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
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
