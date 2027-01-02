# A sheet's cells are typed and shown by the number setting and stored with points
# (register 1730).
#
# Claims, with a point set (English) and with a comma set (German), for a cell's own
# editor and for the line over the sheet:
#   - a number, one with a unit and a formula are stored with a point, and both editors
#     show them by the setting;
#   - a text that is one number with the other sign is refused with what to write and how
#     to keep it as text; so are the signs of a formula. The cell keeps its content, the
#     editor what was typed;
#   - a date, a measure such as 1,5 x 3 and a text behind an apostrophe stay as typed;
#   - who clicks another cell is led back to the refused one, and Esc gives it up;
#   - Enter on what nobody changed leaves the stored text as it was, to the byte;
#   - the sheet itself shows its numbers by the setting, not by the system's language.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# typed, stored, shown
TAKEN = {
    "English": [
        ("1.5", "1.5", "1.5"),
        ("1.5 mm", "=1.5 mm", "=1.5 mm"),
        ("=min(1.5, 2)", "=min(1.5, 2)", "=min(1.5, 2)"),
        ("1.5.2027", "1.5.2027", "1.5.2027"),
        ("1,5 x 3", "1,5 x 3", "1,5 x 3"),
        ("'1,5", "'1,5", "'1,5"),
    ],
    "German": [
        ("1,5", "1.5", "1,5"),
        ("1,5 mm", "=1.5 mm", "=1,5 mm"),
        ("=min(1,5; 2)", "=min(1.5, 2)", "=min(1,5; 2)"),
        ("1.5.2027", "1.5.2027", "1.5.2027"),
        ("1,5 x 3", "1,5 x 3", "1,5 x 3"),
        ("'1.5", "'1.5", "'1.5"),
    ],
}
# typed, the end of the first line of what is said
REFUSED = {
    "English": [
        ("1,5", ": 1.5"),
        ("1,5 mm", ": 1.5"),
        ("1,234", "1.234, or write 1234"),
        ("1.234,5", ": 1234.5"),
        ("=1,5 * 2", ": 1.5"),
    ],
    "German": [
        ("1.5", ": 1,5"),
        ("1.5 mm", ": 1,5"),
        ("1.234", "1,234, or write 1234"),
        ("1.234,5", ": 1234,5"),
        ("=min(1.5; 2)", ": 1,5"),
        ("=min(1,5,2)", ": min(1,5; 2)"),
    ],
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def wait(ms=80):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def cls(widget):
    return widget.metaObject().className()


def hide_lists():
    for w in QtWidgets.QApplication.allWidgets():
        if cls(w) == "QListView" and w.isVisible():
            w.hide()


class View:
    def __init__(self, sheet):
        self.sheet = sheet
        sheet.ViewObject.doubleClicked()
        wait(300)

    @property
    def table(self):
        return [
            w
            for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTableView)
            if w.isVisible() and cls(w).endswith("SheetTableView")
        ][0]

    @property
    def line(self):
        return [
            w
            for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit)
            if w.isVisible() and w.objectName() == "cellContent"
        ][0]

    def go(self, row):
        self.table.setCurrentIndex(self.table.model().index(row, 0))
        self.table.setFocus()
        wait()

    def current(self):
        return self.table.currentIndex().row()

    def editors(self):
        return [
            w
            for w in self.table.viewport().findChildren(QtWidgets.QPlainTextEdit)
            if w.isVisible()
        ]

    def open(self, row):
        self.go(row)
        QTest.keyClick(self.table, Qt.Key_F2)
        wait()
        return self.editors()[0]

    def content(self, row):
        return self.sheet.getContents("A%d" % (row + 1))


def type_over(widget, text):
    widget.selectAll()
    QTest.keyClicks(widget, text)
    hide_lists()
    wait()


def says(widget):
    return str(widget.property("refusal") or "")


def cells(language, view):
    for row, (typed, stored, shown) in enumerate(TAKEN[language]):
        where = "%s, a cell, %s" % (language, typed)
        type_over(view.open(row), typed)
        QTest.keyClick(view.editors()[0], Qt.Key_Return)
        wait(150)
        check(where + ": stored", view.content(row) == stored, view.content(row))
        check(where + ": the next cell is the current one", view.current() == row + 1)
        edit = view.open(row)
        check(where + ": the editor shows it", edit.toPlainText() == shown, edit.toPlainText())
        QTest.keyClick(edit, Qt.Key_Return)
        wait(150)
        check(where + ": and Enter leaves it", view.content(row) == stored, view.content(row))
        view.go(row)
        check(where + ": the line shows it", view.line.text() == shown, view.line.text())


def in_the_sheet(language, view):
    """What the cells show, whatever language the system has"""
    sign = "," if language == "German" else "."
    for row, (stored, shown) in enumerate(
        (("1.5", "1%s50"), ("=1.5 mm", "1%s50 mm"), ("=min(1.5, 2)", "1%s50"), ("7", "7"))
    ):
        view.sheet.set("A%d" % (row + 1), stored)
        view.sheet.Document.recompute()
        wait()
        got = str(view.table.model().index(row, 0).data())
        want = shown.replace("%s", sign)
        check("%s, %s in the sheet: shown as %s" % (language, stored, want), got == want, got)


def told(where, text, end, got):
    first, _, second = got.partition("\n")
    check(where + ": what to write", first.endswith(end), got)
    check(where + ": how to keep it", bool(second) != text.startswith("="), got)


def cells_refused(language, view):
    view.sheet.set("A20", "7")
    view.sheet.Document.recompute()
    for text, end in REFUSED[language]:
        where = "%s, a cell, %s refused" % (language, text)
        edit = view.open(19)
        type_over(edit, text)
        QTest.keyClick(edit, Qt.Key_Return)
        wait(150)
        open_now = view.editors()
        kept = bool(open_now) and open_now[0].toPlainText() == text
        check(where + ": the editor keeps it", kept)
        check(where + ": the cell is as it was", view.content(19) == "7", view.content(19))
        if not kept:
            continue
        told(where, text, end, says(open_now[0]))
        spot = view.table.visualRect(view.table.model().index(17, 0)).center()
        QTest.mouseClick(view.table.viewport(), Qt.LeftButton, Qt.NoModifier, spot)
        wait(250)
        open_now = view.editors()
        check(
            where + ": a click elsewhere leads back",
            bool(open_now)
            and open_now[0].toPlainText() == text
            and open_now[0].hasFocus()
            and view.current() == 19,
            (len(open_now), view.current()),
        )
        if text == REFUSED[language][0][0]:
            FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, language + "-cell.png"))
        QTest.keyClick(open_now[0], Qt.Key_Escape)
        wait(150)
        check(where + ": Esc gives it up", not view.editors() and view.content(19) == "7")
    edit = view.open(19)
    type_over(edit, REFUSED[language][0][0])
    QTest.keyClick(edit, Qt.Key_Return)
    wait(150)
    typed, stored, _ = TAKEN[language][0]
    type_over(view.editors()[0], typed)
    check("%s, a cell, mended: nothing is said any more" % language, not says(view.editors()[0]))
    QTest.keyClick(view.editors()[0], Qt.Key_Return)
    wait(150)
    check("%s, a cell, mended: stored" % language, view.content(19) == stored, view.content(19))


def the_line(language, view):
    for typed, stored, shown in TAKEN[language]:
        view.go(8)
        view.line.setFocus()
        type_over(view.line, typed)
        QTest.keyClick(view.line, Qt.Key_Return)
        wait(150)
        check(
            "%s, the line, %s: stored" % (language, typed),
            view.content(8) == stored,
            view.content(8),
        )
    for text, end in REFUSED[language]:
        where = "%s, the line, %s refused" % (language, text)
        view.sheet.set("A10", "7")
        view.sheet.Document.recompute()
        view.go(9)
        view.line.setFocus()
        type_over(view.line, text)
        QTest.keyClick(view.line, Qt.Key_Return)
        wait(150)
        check(
            where + ": it keeps it, the cell is as it was",
            view.line.text() == text and view.content(9) == "7",
            (view.line.text(), view.content(9)),
        )
        told(where, text, end, says(view.line))
        if text == REFUSED[language][0][0]:
            FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, language + "-line.png"))
        view.go(8)
        check(where + ": gone with another cell", not says(view.line))


def untouched(language, view):
    """What a script set, opened and Enter pressed"""
    texts = ("=min(1.5, 2)", "=1.5 * 2", "1.5 mm", "1.234,5", "1,234.5", "'1.5", "'1,5", "1.5.2027")
    for row, text in enumerate(texts):
        view.sheet.set("A%d" % (row + 1), text)
    view.sheet.Document.recompute()
    for row, text in enumerate(texts):
        before = view.content(row)
        QTest.keyClick(view.open(row), Qt.Key_Return)
        wait(150)
        left = not view.editors()
        check(
            "%s, %s by a script, opened and Enter: the same to the byte" % (language, text),
            left and view.content(row) == before,
            (before, view.content(row), left),
        )
        for editor in view.editors():
            QTest.keyClick(editor, Qt.Key_Escape)
            wait()


def main():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        for language in TAKEN:
            general.SetString("Language", language)
            general.SetInt("UseLocaleFormatting", 1)
            wait(500)
            for part in (cells, in_the_sheet, cells_refused, the_line, untouched):
                doc = FreeCAD.newDocument("Sheets")
                sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
                doc.recompute()
                try:
                    part(language, View(sheet))
                except Exception:
                    where = "%s, %s" % (language, part.__name__)
                    note("FAIL %s | %s" % (where, traceback.format_exc().replace("\n", " / ")))
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
