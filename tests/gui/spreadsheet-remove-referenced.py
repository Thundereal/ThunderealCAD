"""Removing rows or columns a reference points into is refused (register 787).

Removing a row that a single cell reference pointed into re-aimed the
reference without a word: "=A2" with row 2 removed became "=A1", and
another object's Sheet.A2 kept its address and read the cell that moved up
into it. The remove is now refused before anything changes, and the table's
"Failed to remove rows" box names what blocks it.

The table's own Remove rows / Remove columns commands (its header menu's):

  - rows 2 and 3 removed together while B2 refers to A3: the reference goes
    with them, so nothing is refused -- the command removes neighbouring
    rows in one call, not one row at a time;
  - row 2 removed while C1 refers to A2: refused, the box names C1, and the
    sheet is as it was;
  - rows 2 and 5 removed while C1 refers to A2: the whole selection is
    checked before anything goes, so nothing is removed and the box names
    "rows 2 and 5";
  - rows 2 and 5 removed while B2 refers to A5 and B5 to A2: the selection
    is checked as one removed set, so references between its runs go with
    them and nothing is refused;
  - column B removed while E1 refers to B2: refused, the box names E1.

Scored against main 9c0f9a8732: every remove goes through and re-aims.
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
    note(("PASS " if cond else "FAIL ") + name + ("" if detail == "" else " (%s)" % (detail,)))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


class Answer:
    """Closes every message box that comes up and remembers its text."""

    def __init__(self):
        self.texts = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)

    def poll(self):
        box = QtWidgets.QApplication.activeModalWidget()
        if not isinstance(box, QtWidgets.QMessageBox):
            return
        self.texts.append(box.text())
        box.accept()

    def take(self):
        texts, self.texts = self.texts, []
        return texts

    def stop(self):
        self.timer.stop()


def run():
    answer = Answer()
    try:
        import Spreadsheet  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument("SheetRemoveReferenced")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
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

        def fill(cells):
            for address in sheet.getNonEmptyCells():
                sheet.clear(address)
            for row in range(1, 7):
                sheet.set("A%d" % row, str(row))
            for address, content in cells.items():
                sheet.set(address, content)
            doc.recompute()
            settle()

        def contents():
            return {c: sheet.getContents(c) for c in sheet.getNonEmptyCells()}

        def select(lines, rows=True):
            table.clearSelection()
            sm = table.selectionModel()
            flag = QtCore.QItemSelectionModel.Rows if rows else QtCore.QItemSelectionModel.Columns
            for i in lines:
                index = model.index(i, 0) if rows else model.index(0, i)
                sm.select(index, QtCore.QItemSelectionModel.Select | flag)
            table.setFocus(QtCore.Qt.OtherFocusReason)
            settle()
            got = sm.selectedRows() if rows else sm.selectedColumns()
            if len(got) != len(lines):
                raise RuntimeError("selected %d, not %d" % (len(got), len(lines)))

        def remove(rows=True):
            answer.take()
            QtCore.QMetaObject.invokeMethod(table, "removeRows" if rows else "removeColumns")
            settle(30)
            doc.recompute()
            settle()
            return answer.take()

        # rows 2 and 3 together, B2 referring to A3: nothing refused
        fill({"B2": "=A3 * 10", "B6": "=A1"})
        select([1, 2])
        boxes = remove()
        check(
            "neighbouring rows removed together: a reference between them does not refuse",
            not boxes and sheet.getContents("A2") == "4" and sheet.getContents("B4") == "=A1",
            (boxes, contents()),
        )

        # row 2 while C1 refers to A2: refused
        fill({"C1": "=A2"})
        before = contents()
        select([1])
        boxes = remove()
        check(
            "a reference into the row refuses the remove, the box names it",
            len(boxes) == 1 and "cell C1 uses A2" in boxes[0],
            boxes,
        )
        check("and the sheet is as it was", contents() == before, contents())

        # rows 2 and 5 while C1 refers to A2: refused as a whole
        fill({"C1": "=A2"})
        before = contents()
        select([1, 4])
        boxes = remove()
        check(
            "a refused run in the command", len(boxes) == 1 and "cell C1 uses A2" in boxes[0], boxes
        )
        check(
            "the box names the whole selection",
            boxes and boxes[0].startswith("Cannot remove rows 2 and 5:"),
            boxes,
        )
        check("leaves nothing of the command behind", contents() == before, contents())

        # rows 2 and 5 referring to each other: one removed set, not refused
        fill({"B2": "=A5", "B5": "=A2", "C6": "=A6"})
        select([1, 4])
        boxes = remove()
        check(
            "two runs referring to each other are removed together",
            not boxes
            and sheet.getContents("A2") == "3"
            and sheet.getContents("A4") == "6"
            and sheet.getContents("C4") == "=A4"
            and not sheet.getContents("B2")
            and not sheet.getContents("B4"),
            (boxes, contents()),
        )

        # column B while E1 refers to B2: refused
        fill({"B2": "7", "E1": "=B2 * 3"})
        before = contents()
        select([1], rows=False)
        boxes = remove(rows=False)
        check(
            "a reference into the column refuses the remove, the box names it",
            len(boxes) == 1 and "cell E1 uses B2" in boxes[0],
            boxes,
        )
        check("and the sheet is as it was (column)", contents() == before, contents())
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    answer.stop()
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
