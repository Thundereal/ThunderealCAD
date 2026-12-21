"""A cell's number keeps every digit through editing and copy/paste (register 824).

An expression's number was printed at 15 digits for the cell's content, so
editing a cell holding 0.1 + 0.2 (0.30000000000000004) and pressing Enter
stored 0.3, and so did copying it to another cell. Numbers print in the
shortest text that reads back exactly.

Checks, A1 = 0.30000000000000004 mm:

  - the content line shows every digit;
  - A1 opened in the editor and Enter pressed: A1 keeps its value;
  - A1 copied and pasted to B1: B1 has the same value;
  - the grid shows the cell as its format says (0.30 mm), as before.

Scored against main 9c0f9a8732: 0.3 after Enter and after the paste.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}
X = 0.1 + 0.2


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
    try:
        import Spreadsheet  # noqa: F401
        from PySide6 import QtTest

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("SheetNumbersExact")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "=0.30000000000000004 mm")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        settle(20)
        table = None
        for w in mw.findChildren(QtWidgets.QTableView):
            if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                table = w
        model = table.model()

        def go(row, col):
            table.setCurrentIndex(model.index(row, col))
            table.selectionModel().select(
                model.index(row, col), QtCore.QItemSelectionModel.ClearAndSelect
            )
            table.setFocus(QtCore.Qt.OtherFocusReason)
            settle()

        go(0, 0)
        line = [
            w.text()
            for w in mw.findChildren(QtWidgets.QLineEdit)
            if w.isVisible() and "0.3" in w.text()
        ]
        check("the content line shows every digit", "=0.30000000000000004 mm" in line, line)

        table.edit(model.index(0, 0))
        settle(5)
        editor = QtWidgets.QApplication.focusWidget()
        text = editor.text() if hasattr(editor, "text") else None
        QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)
        settle(10)
        doc.recompute()
        check(
            "edited and Enter: A1 keeps its value",
            sheet.A1.Value == X,
            (repr(sheet.A1.Value), text),
        )

        go(0, 0)
        QtCore.QMetaObject.invokeMethod(table, "copySelection")
        settle()
        go(0, 1)
        QtCore.QMetaObject.invokeMethod(table, "pasteClipboard")
        settle(10)
        doc.recompute()
        b1 = getattr(sheet, "B1", None)
        check(
            "copied and pasted to B1: the same value",
            b1 is not None and b1.Value == X,
            (repr(getattr(b1, "Value", b1)), sheet.getContents("B1")),
        )
        shown = model.data(model.index(0, 0), QtCore.Qt.DisplayRole)
        check("the grid shows the format's digits", shown.replace(",", ".") == "0.30 mm", shown)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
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
