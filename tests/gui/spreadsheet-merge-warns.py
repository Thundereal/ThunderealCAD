"""Merging cells asks first when it would remove content (register 781).

Merge keeps only the top-left cell's content; every other cell it covers
is cleared. The command did that without a word, so content the user
could not see any more was simply gone. It now asks first, when (and only
when) a covered cell other than the top-left one holds content.

Driven through the Spreadsheet_MergeCells command on a selection in the
sheet's table; the question box is answered by a timer.

Checks:

  - merging empty cells merges without asking;
  - merging cells with content asks, naming the top-left cell and how many
    cells would lose their content;
  - Cancel leaves the cells as they were, not merged;
  - Merge merges and clears them; one Undo brings them back, not merged.

Scored against main 9c0f9a8732: no question is ever asked, and B1 and B2
are cleared on the first merge.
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


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + ("" if detail == "" else " (%s)" % (detail,)))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


class Answer:
    """Answers the next message box with the button named `button`, and
    remembers its text; a box seen when none was expected is answered
    Cancel."""

    def __init__(self, button):
        self.button = button
        self.texts = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)

    def poll(self):
        box = QtWidgets.QApplication.activeModalWidget()
        if not isinstance(box, QtWidgets.QMessageBox):
            return
        self.texts.append(box.text())
        box.grab().save(os.path.join(OUT, "merge-question-%d.png" % len(self.texts)))
        wanted = self.button or "Cancel"
        for b in box.buttons():
            if b.text().replace("&", "") == wanted:
                b.click()
                return
        box.reject()

    def stop(self):
        self.timer.stop()


def contents(sheet, cells):
    return {c: sheet.getContents(c) for c in cells}


def run():
    try:
        import Spreadsheet  # noqa: F401
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("SheetMergeWarns")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "top")
        sheet.set("B1", "x")
        sheet.set("B2", "=1+1")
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

        def select(r0, c0, r1, c1):
            table.clearSelection()
            sel = QtCore.QItemSelection(model.index(r0, c0), model.index(r1, c1))
            table.selectionModel().select(sel, QtCore.QItemSelectionModel.Select)
            table.setFocus(QtCore.Qt.OtherFocusReason)
            settle()

        def merge(button):
            answer = Answer(button)
            FreeCADGui.runCommand("Spreadsheet_MergeCells")
            settle(20)
            answer.stop()
            return answer.texts

        cells = ["A1", "B1", "B2"]
        before = contents(sheet, cells)

        # empty cells: no question
        select(0, 3, 1, 4)  # D1:E2
        asked = merge(None)
        check("merging empty cells does not ask", asked == [], asked)
        check("and merges them", table.columnSpan(0, 3) == 2 and table.rowSpan(0, 3) == 2,
              (table.rowSpan(0, 3), table.columnSpan(0, 3)))

        # content: asked; Cancel changes nothing
        select(0, 0, 1, 1)  # A1:B2
        asked = merge("Cancel")
        check("merging cells with content asks", len(asked) == 1, asked)
        text = asked[0] if asked else ""
        check("the question names the top-left cell", "(A1)" in text, text)
        check("and how many cells would lose content", "2 other cells" in text, text)
        check("Cancel keeps the cells", contents(sheet, cells) == before,
              contents(sheet, cells))
        check("Cancel does not merge", table.columnSpan(0, 0) == 1, table.columnSpan(0, 0))

        # Merge: merged and cleared; one Undo restores
        select(0, 0, 1, 1)
        asked = merge("Merge")
        check("asked again before the merge", len(asked) == 1, asked)
        check("Merge merges", table.columnSpan(0, 0) == 2 and table.rowSpan(0, 0) == 2,
              (table.rowSpan(0, 0), table.columnSpan(0, 0)))
        check("and clears the other cells",
              contents(sheet, cells) == {"A1": "top", "B1": "", "B2": ""},
              contents(sheet, cells))
        FreeCADGui.runCommand("Std_Undo")
        settle(20)
        check("one Undo brings the content back", contents(sheet, cells) == before,
              contents(sheet, cells))
        check("and the cells are not merged", table.columnSpan(0, 0) == 1,
              table.columnSpan(0, 0))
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
