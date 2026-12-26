"""A cell name that cannot be used is written in a red to be read in every theme.

Register 1066. The field for a cell's name (its alias) turns red while what is
typed cannot be one: a light red for a dark theme, a dark red for the others. It
asked whether the word "dark" is in the program's style sheet, which is so in
the sheet Light has too, so Light had the light red on its white field.

Claims, in Dark, in Light after it, in Dark again and in Classic:
  - precondition: the theme is on;
  - the name typed turns red, and the red is the one for that theme;
  - a good name is not red any more.

Run through scripts/gui-test.sh.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LIGHT_RED, DARK_RED = (255, 90, 90), (200, 0, 0)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(quiet=1.0, limit=60):
    """Until no turn has held the program for `quiet` seconds"""
    stop = time.monotonic() + limit
    end = time.monotonic() + quiet
    while time.monotonic() < min(end, stop):
        t = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if time.monotonic() - t > 0.05:
            end = time.monotonic() + quiet
        time.sleep(0.005)


def text_colour(field):
    field.ensurePolished()
    return field.palette().color(QtGui.QPalette.Active, QtGui.QPalette.Text).getRgb()[:3]


def run():
    doc = FreeCAD.newDocument("AliasRed")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "1")
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle()
    fields = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit, "cellAlias")
              if w.isVisible()]
    if not check("precondition: the sheet's field for a cell's name", len(fields) == 1,
                 len(fields)):
        return
    field = fields[0]
    cells = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTableView, "cells")
             if w.isVisible()]
    if cells:
        cells[0].setCurrentIndex(cells[0].model().index(0, 0))
        settle(0.3)
    if not check("precondition: with a cell chosen a name can be typed",
                 cells and field.isEnabled()):
        return
    for theme, want in (("Dark", LIGHT_RED), ("Light", DARK_RED), ("Dark", LIGHT_RED),
                        ("Classic", DARK_RED)):
        FreeCADGui.applyTheme(theme)
        settle()
        ground = FreeCADGui.getMainWindow().palette().color(QtGui.QPalette.Window).lightness()
        check("%s: precondition, it is on" % theme, (ground < 128) == (theme == "Dark"), ground)
        field.clear()
        QtTest.QTest.keyClicks(field, "1 bad")
        settle(0.3)
        check("%s: a name that cannot be is in the red for it" % theme, text_colour(field) == want,
              (text_colour(field), want))
        field.clear()
        QtTest.QTest.keyClicks(field, "good")
        settle(0.3)
        check("%s: a good name is not red" % theme,
              text_colour(field) not in (LIGHT_RED, DARK_RED), text_colour(field))
    field.clear()


def main():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
