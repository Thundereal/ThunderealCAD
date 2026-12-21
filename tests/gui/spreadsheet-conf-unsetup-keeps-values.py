"""A configuration table's Unsetup keeps the values (register 812).

The user's ruling for Unbind holds for the configuration table too:
Unsetup removes the table's binding and leaves each cell of its bound row
with its current value, in one undo step.

Checks, on a table A1:C3 (names small/big in A2:A3, set up from its top
row, "big" chosen):

  - after Unsetup, B1:C1 hold 20 mm and 8 mm as plain values, the binding
    is gone, and editing big's row no longer changes B1;
  - one Undo brings back the binding.

Scored against main 9c0f9a8732: B1:C1 stay bound formulas.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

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
    try:
        import Spreadsheet  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("ConfUnsetup")
        doc.UndoMode = 1
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        for a, t in {
            "A2": "small",
            "B2": "10 mm",
            "C2": "5 mm",
            "A3": "big",
            "B3": "20 mm",
            "C3": "8 mm",
        }.items():
            sheet.set(a, t)
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        settle(20)
        table = None
        for w in mw.findChildren(QtWidgets.QTableView):
            if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                table = w
        model = table.model()

        def dialog(button, prop=None):
            sm = table.selectionModel()
            sm.setCurrentIndex(model.index(0, 0), QtCore.QItemSelectionModel.NoUpdate)
            sm.select(
                QtCore.QItemSelection(model.index(0, 0), model.index(0, 2)),
                QtCore.QItemSelectionModel.ClearAndSelect,
            )
            settle()
            seen = []

            def look():
                w = QtWidgets.QApplication.activeModalWidget()
                if w is None:
                    QtCore.QTimer.singleShot(100, look)
                    return
                if isinstance(w, QtWidgets.QMessageBox):
                    seen.append(w.text())
                    w.accept()
                    return
                if prop:
                    w.findChild(QtWidgets.QLineEdit, "lineEditProp").setText(prop)
                QtCore.QTimer.singleShot(300, close)
                for b in w.findChildren(QtWidgets.QAbstractButton):
                    if b.text().replace("&", "") == button:
                        seen.append(button)
                        b.click()
                        return

            def close():
                w = QtWidgets.QApplication.activeModalWidget()
                if isinstance(w, QtWidgets.QMessageBox):
                    seen.append(w.text())
                    w.accept()
                elif w is not None:
                    w.reject()

            QtCore.QTimer.singleShot(300, look)
            for a in table.findChildren(QtGui.QAction):
                if "Configuration" in a.text():
                    a.trigger()
                    break
            settle(30)
            doc.recompute()
            return seen

        seen = dialog("OK", "Sheet.Config")
        sheet.Config = "big"
        doc.recompute()
        set_up = str(sheet.B1) == "20.0 mm"
        check("set up, big chosen: B1 is 20 mm", set_up, (seen, str(getattr(sheet, "B1", None))))
        bound = [sheet.getContents(c) for c in ("A1", "B1", "C1")]
        doc.clearUndos()

        seen = dialog("Unsetup")
        values = [str(getattr(sheet, c, None)) for c in ("A1", "B1", "C1")]
        contents = [sheet.getContents(c) for c in ("A1", "B1", "C1")]
        check("Unsetup pressed", "Unsetup" in seen, seen)
        check(
            "B1:C1 keep 20 mm and 8 mm",
            values[1:] == ["20.0 mm", "8.0 mm"],
            (values, contents),
        )
        check(
            "as plain values: the binding is gone",
            not any(".cells.Bind" in p for p, _ in sheet.ExpressionEngine)
            and contents[1:] == ["=20 mm", "=8 mm"],
            ([p for p, _ in sheet.ExpressionEngine], contents),
        )
        sheet.set("B3", "25 mm")
        doc.recompute()
        check("big's row edited: B1 stays 20 mm", str(sheet.B1) == "20.0 mm", str(sheet.B1))
        while doc.UndoCount and doc.UndoNames[0] != "Unsetup conf table":
            doc.undo()
        doc.undo()
        doc.recompute()
        check(
            "one Undo brings back the binding",
            [sheet.getContents(c) for c in ("A1", "B1", "C1")] == bound,
            ([sheet.getContents(c) for c in ("A1", "B1", "C1")], bound, list(doc.UndoNames)),
        )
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
