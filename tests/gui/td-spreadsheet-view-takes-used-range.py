# SPDX-License-Identifier: LGPL-2.1-or-later
"""A new spreadsheet view shows the sheet's cells as far as they are used.

Register 511. Insert Spreadsheet View made a view of cells A1 to B2, whatever the
spreadsheet held: a table larger than that was cut to its first two rows and columns
until the user found Cell End.

A spreadsheet filled from A1 to D7, a page, the spreadsheet selected, Insert
Spreadsheet View. Claims: the new view's cells run from A1 to D7; an empty spreadsheet
still gets a view, of A1 to B2.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def view_of(doc, sheet):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, sheet.Name)
    before = set(o.Name for o in doc.Objects)
    FreeCADGui.runCommand("TechDraw_SpreadsheetView", 0)
    settle(1.0)
    doc.recompute()
    made = [o for o in doc.Objects if o.Name not in before
            and o.TypeId == "TechDraw::DrawViewSpreadsheet"]
    return made[0] if made else None


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("SheetRange")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        full = doc.addObject("Spreadsheet::Sheet", "Full")
        for row in range(1, 8):
            for col in "ABCD":
                full.set("%s%d" % (col, row), "%s%d" % (col, row))
        empty = doc.addObject("Spreadsheet::Sheet", "Empty")
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2)
        view = view_of(doc, full)
        check("a sheet filled to D7: the new view shows A1 to D7",
              view is not None and (view.CellStart, view.CellEnd) == ("A1", "D7"),
              view and (view.CellStart, view.CellEnd))
        view = view_of(doc, empty)
        check("an empty sheet: still a view, of A1 to B2",
              view is not None and (view.CellStart, view.CellEnd) == ("A1", "B2"),
              view and (view.CellStart, view.CellEnd))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
