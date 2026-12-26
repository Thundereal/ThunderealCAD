"""What cannot be used in a cell's Properties is red in every theme.

Register 1225. The dialog writes a display unit or a name for the cell in red when
it cannot be one. It set the red in the field's palette, which has no say where the
theme's style sheet gives the colour: in Dark and Light nothing turned red, and OK
was greyed without a sign of why.

Claims, in Dark, Light and Classic, for both fields, by the picture of the field:
  - precondition: the theme is on, and the dialog is open at the cell;
  - what is typed and can be used stands out from the field, and is not red;
  - what cannot be used stands out, is red, and OK is not offered;
  - a wrong unit taken out again: OK is offered, also after a good name is typed.
    It was greyed for the unit that was not there any more.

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
# the contrast of WCAG 2 between the text and the field: 4.5 is its bound for text of
# this size. The darkest or lightest pixel of a stroke is a little short of its colour
ENOUGH = 3.5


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


def luminance(rgb):
    def part(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(rgb[0]) + 0.7152 * part(rgb[1]) + 0.0722 * part(rgb[2])


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def ink(field, name):
    """(the text's colour, its contrast to the field) as painted: of the pixels, the
    one that stands out most from the colour most of them have"""
    field.window().setFocus()  # no cursor and no frame of the focus in the picture
    settle(0.3)
    image = field.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    image.save(os.path.join(OUT, name + ".png"))
    count = {}
    for y in range(4, image.height() - 4):
        for x in range(4, image.width() - 4):
            rgb = image.pixelColor(x, y).getRgb()[:3]
            count[rgb] = count.get(rgb, 0) + 1
    ground = max(count, key=count.get)
    text = max(count, key=lambda c: contrast(c, ground))
    return text, round(contrast(text, ground), 1)


def is_red(rgb):
    return rgb[0] > rgb[1] + 60 and rgb[0] > rgb[2] + 60


def looks(dialog, theme):
    """The claims, made while the dialog is open"""
    ok = dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    tabs = dialog.findChild(QtWidgets.QTabWidget, "tabWidget")
    for key, good, bad in (("alias", "good", "1 bad"), ("displayUnit", "mm", "mm mm x")):
        field = dialog.findChild(QtWidgets.QLineEdit, key)
        tabs.setCurrentWidget(next(tabs.widget(i) for i in range(tabs.count())
                                   if tabs.widget(i).isAncestorOf(field)))
        settle(0.3)
        for text, red in ((good, False), (bad, True)):
            field.setFocus()
            field.selectAll()
            QtTest.QTest.keyClicks(field, text)
            settle(0.4)
            colour, much = ink(field, "%s-%s-%s" % (theme, key, "bad" if red else "good"))
            what = "%s, %s: '%s'" % (theme, key, text)
            check(what + " stands out from the field", much >= ENOUGH, (colour, much))
            check(what + (" is red" if red else " is not red"), is_red(colour) == red, colour)
            check(what + (": no OK" if red else ": OK is offered"), ok.isEnabled() != red)
        field.selectAll()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_Backspace)
        settle(0.2)
        check("%s, %s: taken out again, OK is offered" % (theme, key), ok.isEnabled())
    field = dialog.findChild(QtWidgets.QLineEdit, "alias")
    tabs.setCurrentWidget(next(tabs.widget(i) for i in range(tabs.count())
                               if tabs.widget(i).isAncestorOf(field)))
    field.setFocus()
    QtTest.QTest.keyClicks(field, "good")
    settle(0.2)
    check("%s: a good name after it, OK is still offered" % theme, ok.isEnabled())


def run():
    doc = FreeCAD.newDocument("CellDialog")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "1")
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle()
    cells = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTableView, "cells")
             if w.isVisible()]
    if not check("precondition: the sheet is open", len(cells) == 1, len(cells)):
        return
    cells[0].setCurrentIndex(cells[0].model().index(0, 0))
    settle(0.3)
    entries = [a for menu in cells[0].findChildren(QtWidgets.QMenu) for a in menu.actions()]
    opens = [a for a in entries if a.text().replace("&", "").startswith("Properties")]
    if not check("precondition: the cell's menu has Properties", len(opens) == 1,
                 [a.text() for a in entries]):
        return
    for theme in ("Dark", "Light", "Classic"):
        FreeCADGui.applyTheme(theme)
        settle()
        ground = FreeCADGui.getMainWindow().palette().color(QtGui.QPalette.Window).lightness()
        check("%s: precondition, it is on" % theme, (ground < 128) == (theme == "Dark"), ground)
        seen = []

        def inside():
            dialog = QtWidgets.QApplication.activeModalWidget()
            if dialog is None:
                return
            try:
                seen.append(dialog.windowTitle())
                looks(dialog, theme)
            except Exception:
                note("FAIL " + traceback.format_exc().replace("\n", " | "))
            dialog.reject()

        QtCore.QTimer.singleShot(500, inside)
        opens[0].trigger()
        check("%s: precondition, the dialog came up" % theme, len(seen) == 1, seen)
        settle(0.3)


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
