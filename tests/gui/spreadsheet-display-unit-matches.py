"""A cell's display unit applies only to a value of that unit (register 809).

A display unit was applied to whatever the cell held: on a plain number it
took the number as millimetres and converted it (7 with display unit cm
showed "0.70 cm"), and a unit of another kind showed "#ERR: display unit
mismatch". The Properties dialog took any unit, kg for a length too
(round 1's F7).

Checks:

  - 25 mm with display unit cm shows 2.50 cm (as before);
  - a plain 7 with display unit cm shows 7, not converted, no unit;
  - 2 kg with display unit cm shows 2 kg in its own unit, not #ERR;
  - the Properties dialog refuses kg for 25 mm -- OK disabled, the field
    red, the tooltip saying why -- and takes g for 2 kg and cm for 25 mm.

Scored against main 9c0f9a8732: 0.70 cm, #ERR, and kg taken.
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
        doc = FreeCAD.newDocument("SheetDisplayUnit")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "25 mm")
        sheet.set("A2", "7")
        sheet.set("A3", "2 kg")
        for cell in ("A1", "A2", "A3"):
            sheet.setDisplayUnit(cell, "cm")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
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

        def shown(row):
            return model.data(model.index(row, 0), QtCore.Qt.DisplayRole)

        check("25 mm in cm shows 2.50 cm", shown(0).replace(",", ".") == "2.50 cm", shown(0))
        check(
            "a plain 7 in cm shows 7, unconverted, no unit",
            shown(1).replace(",", ".") in ("7", "7.00"),
            shown(1),
        )
        check(
            "2 kg in cm shows 2 kg, not #ERR", "kg" in shown(2) and "ERR" not in shown(2), shown(2)
        )

        def dialog_takes(row, unit):
            """the Properties dialog on the cell, display unit typed: OK enabled?"""
            seen = {}

            def look():
                w = QtWidgets.QApplication.activeModalWidget()
                if w is None:
                    QtCore.QTimer.singleShot(100, look)
                    return
                edit = w.findChild(QtWidgets.QLineEdit, "displayUnit")
                edit.setText(unit)
                settle(3)
                ok = w.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
                seen["ok"] = ok.isEnabled()
                seen["red"] = edit.palette().color(QtGui.QPalette.Text) == QtGui.QColor(
                    QtCore.Qt.red
                )
                seen["tip"] = edit.toolTip()
                w.reject()

            table.setCurrentIndex(model.index(row, 0))
            table.selectionModel().select(
                model.index(row, 0), QtCore.QItemSelectionModel.ClearAndSelect
            )
            settle()
            QtCore.QTimer.singleShot(200, look)
            QtCore.QMetaObject.invokeMethod(table, "cellProperties")
            settle(10)
            return seen

        got = dialog_takes(0, "kg")
        check(
            "the dialog refuses kg for 25 mm: OK disabled, red, says why",
            got.get("ok") is False and got.get("red") and "kg" in got.get("tip", ""),
            got,
        )
        got = dialog_takes(0, "cm")
        check("the dialog takes cm for 25 mm", got.get("ok") is True and not got.get("red"), got)
        got = dialog_takes(2, "g")
        check("the dialog takes g for 2 kg", got.get("ok") is True, got)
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
