"""A configuration table set up from the whole table (register 813).

Selecting the whole table -- names down column A, values to the right --
and choosing Configuration table... ticked "Vertical" by itself (any
selection of several rows did), and the setup then failed with "Expects
cell B1 evaluates to string. B1:- is supposed to contain a list of
configuration names". Only the top row alone worked.

The dialog now reads the orientation from the table: names under the
top-left cell mean one configuration per row, names to its right one per
column. A refusal says in plain words which cell should hold a name and
what the Vertical box does.

Checks:

  - A1:C3 with names in A2:A3: Vertical is not ticked, and OK makes the
    Config property offer small/big, switching the values in B1:C1;
  - A1:C3 with names in B1:C1 (one configuration per column): Vertical is
    ticked, and OK offers the column names;
  - a table with no names: the message names the cell and the Vertical
    box, without the internal ":-" / ":|" notation.

Scored against main 9c0f9a8732: the first table is refused.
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
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Spreadsheet").SetBool(
            "VerticalConfTable", False
        )
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()

        def setup(docname, cells, prop):
            """the whole table A1:C3 selected, Configuration table..., OK"""
            doc = FreeCAD.newDocument(docname)
            sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
            for a, t in cells.items():
                sheet.set(a, t)
            doc.recompute()
            sheet.ViewObject.doubleClicked()
            settle(20)
            table = None
            for w in mw.findChildren(QtWidgets.QTableView):
                if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                    table = w
            model = table.model()
            sm = table.selectionModel()
            sm.setCurrentIndex(model.index(0, 0), QtCore.QItemSelectionModel.NoUpdate)
            sm.select(
                QtCore.QItemSelection(model.index(0, 0), model.index(2, 2)),
                QtCore.QItemSelectionModel.ClearAndSelect,
            )
            settle()
            seen = {"boxes": []}

            def look():
                w = QtWidgets.QApplication.activeModalWidget()
                if w is None:
                    QtCore.QTimer.singleShot(100, look)
                    return
                if isinstance(w, QtWidgets.QMessageBox):
                    seen["boxes"].append(w.text())
                    w.accept()
                    QtCore.QTimer.singleShot(100, look)
                    return
                if "vertical" in seen:
                    return
                seen["vertical"] = w.findChild(QtWidgets.QCheckBox, "checkBoxVertical").isChecked()
                w.findChild(QtWidgets.QLineEdit, "lineEditProp").setText(prop)
                # scheduled first: an error box's own loop runs inside the click
                QtCore.QTimer.singleShot(300, close_dialog)
                for b in w.findChildren(QtWidgets.QAbstractButton):
                    if b.text().replace("&", "") == "OK":
                        b.click()
                        break

            def close_dialog():
                w = QtWidgets.QApplication.activeModalWidget()
                if isinstance(w, QtWidgets.QMessageBox):
                    seen["boxes"].append(w.text())
                    w.accept()
                    QtCore.QTimer.singleShot(200, close_dialog)
                elif w is not None:
                    w.reject()

            QtCore.QTimer.singleShot(300, look)
            menu_action = [
                a for a in table.findChildren(QtGui.QAction) if "Configuration" in a.text()
            ]
            if menu_action:
                menu_action[0].trigger()
            settle(40)
            doc.recompute()
            return doc, sheet, seen

        doc, sheet, seen = setup(
            "ConfRows",
            {"A2": "small", "B2": "10 mm", "C2": "5 mm", "A3": "big", "B3": "20 mm", "C3": "8 mm"},
            "Sheet.Config",
        )
        check("names down column A: Vertical not ticked", seen.get("vertical") is False, seen)
        offered = sheet.getEnumerationsOfProperty("Config") if hasattr(sheet, "Config") else None
        check("OK offers small/big", offered == ["small", "big"], (offered, seen["boxes"]))
        if offered:
            sheet.Config = "big"
            doc.recompute()
            check("big switches B1 to 20 mm", str(sheet.B1) == "20.0 mm", str(sheet.B1))
        FreeCAD.closeDocument(doc.Name)
        settle()

        doc, sheet, seen = setup(
            "ConfColumns",
            {"B1": "small", "C1": "big", "B2": "10 mm", "C2": "20 mm", "B3": "5 mm", "C3": "8 mm"},
            "Sheet.Config",
        )
        check("names along row 1: Vertical ticked", seen.get("vertical") is True, seen)
        offered = sheet.getEnumerationsOfProperty("Config") if hasattr(sheet, "Config") else None
        check("OK offers the column names", offered == ["small", "big"], (offered, seen["boxes"]))
        FreeCAD.closeDocument(doc.Name)
        settle()

        doc, sheet, seen = setup(
            "ConfNoNames",
            {"B2": "10 mm", "C2": "5 mm", "B3": "20 mm", "C3": "8 mm"},
            "Sheet.Config",
        )
        text = " ".join(seen["boxes"])
        check(
            "no names: the message names the cell and the Vertical box, plainly",
            seen["boxes"] and "Vertical" in text and ":-" not in text and ":|" not in text,
            seen["boxes"],
        )
        FreeCAD.closeDocument(doc.Name)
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
