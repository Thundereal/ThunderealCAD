"""A formula that cannot be read is marked, and says why (register 821).

"=1 +" typed into a cell was marked red with the parser's reason, and the
recompute that follows every edit in the grid wiped both: the cell was read
back as the text "'=1 +", with a quote the user never typed.

Checks, all through the table's own model:

  - typed through the grid, the cell shows "=1 +" as typed, red, the tooltip
    says in plain words why and shows the place, and editing it offers "=1 +";
  - the same after another recompute, an undo and redo, and a reopening;
  - other mistakes have their own words, an unknown one a general sentence,
    and no tooltip shows the parser's token names;
  - an alias stays in the tooltip;
  - a merged cell and a cell of a configuration table are marked too, and the
    table still switches;
  - a copied and pasted cell is marked, each one when pasted over several, and
    a quoted text pasted over them is not (only where the clipboard is the
    run's own: otherwise these claims are left out and that is said);
  - a text typed with a quote is not marked, and correcting or clearing the
    cell takes the mark away;
  - computed together with a cyclic reference the cell says that, not the
    parse error.

Scored against main 1d06b9485e: see the commit message.
"""

import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BAD = "=1 +"
EARLY = "This formula can't be read: it ends too early."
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


class Grid:
    """a sheet's table, read as the view reads it"""

    def __init__(self, sheet):
        self.sheet = sheet
        sheet.ViewObject.doubleClicked()
        settle(20)
        self.table = None
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTableView):
            if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                self.table = w
        if self.table is None:
            raise RuntimeError("no spreadsheet table view")
        self.model = self.table.model()

    def index(self, cell):
        return self.model.index(int(cell[1:]) - 1, ord(cell[0]) - ord("A"))

    def type(self, cell, text):
        """what the cell's editor does on Enter: set, and recompute"""
        self.model.setData(self.index(cell), text, QtCore.Qt.EditRole)
        settle()

    def look(self, cell):
        i = self.index(cell)
        fg = self.model.data(i, QtCore.Qt.ForegroundRole)
        doc = QtGui.QTextDocument()
        tip = self.model.data(i, QtCore.Qt.ToolTipRole) or ""
        doc.setHtml(tip) if tip.startswith("<") else doc.setPlainText(tip)
        return {
            "shows": self.model.data(i, QtCore.Qt.DisplayRole),
            "red": fg is not None and QtGui.QColor(fg) == QtGui.QColor(255, 0, 0),
            "tip": doc.toPlainText(),
            "edit": self.model.data(i, QtCore.Qt.EditRole),
        }

    def marked(self, cell, text=BAD, why=EARLY):
        got = self.look(cell)
        ok = got["shows"] == text and got["red"] and why in got["tip"] and got["edit"] == text
        return ok, got


def plain(got):
    """not marked as an error"""
    return not got["red"] and "can't be read" not in got["tip"]


def select(grid, first, last):
    sm = grid.table.selectionModel()
    sm.setCurrentIndex(grid.index(first), QtCore.QItemSelectionModel.NoUpdate)
    sm.select(
        QtCore.QItemSelection(grid.index(first), grid.index(last)),
        QtCore.QItemSelectionModel.ClearAndSelect,
    )
    grid.table.setFocus(QtCore.Qt.OtherFocusReason)
    settle()


def action(grid, word):
    for a in grid.table.findChildren(QtGui.QAction):
        if word in a.text().replace("&", ""):
            return a
    raise RuntimeError("no action %s" % word)


def configure(grid, prop):
    """Configuration table... on the top row A1:C1, accepted"""
    select(grid, "A1", "C1")
    seen = {"boxes": [], "asked": False}

    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if w is None:
            QtCore.QTimer.singleShot(100, look)
            return
        seen["asked"] = True
        w.findChild(QtWidgets.QLineEdit, "lineEditProp").setText(prop)
        QtCore.QTimer.singleShot(300, leave)
        for b in w.findChildren(QtWidgets.QAbstractButton):
            if b.text().replace("&", "") == "OK":
                b.click()
                break

    def leave():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            seen["boxes"].append(w.text())
            w.accept()
            QtCore.QTimer.singleShot(200, leave)
        elif w is not None:
            w.reject()

    QtCore.QTimer.singleShot(300, look)
    action(grid, "Configuration").trigger()
    settle(40)
    return seen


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
        doc = FreeCAD.newDocument("Unreadable")
        doc.UndoMode = 1
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        doc.recompute()
        grid = Grid(sheet)

        grid.type("A1", BAD)
        ok, got = grid.marked("A1")
        check("typed through the grid: as typed, red, plain reason", ok, got)
        lines = got["tip"].splitlines()
        check(
            "the tooltip shows the place under the reason",
            len(lines) >= 3 and lines[-1] == "1 +" and lines[-2] == "  v",
            lines,
        )
        sheet.touch()
        doc.recompute()
        settle()
        ok, got = grid.marked("A1")
        check("after another recompute", ok, got)

        for text, why in (
            ("=1 + 2)", "This formula can't be read: unexpected ')'."),
            ("=1 2", "This formula can't be read: unexpected '2'."),
            ("=foo bar", "This formula can't be read: unexpected 'bar'."),
            ("=(1 + 2", EARLY),
            ("=", "This formula can't be read: '=' needs a formula after it."),
            ("=@#", "This formula can't be read: unexpected '@'."),
            ("=99999999999999999999 + 1", "This formula can't be read."),
        ):
            grid.type("A2", text)
            ok, got = grid.marked("A2", text, why)
            jargon = re.search(r"syntax error|expecting|undefined|[A-Z]{4,}|overflow", got["tip"])
            check("%s says: %s" % (text, why), ok and not jargon, got)

        sheet.setAlias("A1", "len")
        doc.recompute()
        ok, got = grid.marked("A1")
        check("an alias stays in the tooltip", ok and got["tip"].startswith("len\n"), got)

        grid.type("A3", "'" + BAD)
        got = grid.look("A3")
        check("a text typed with a quote is not marked", plain(got) and got["shows"] == BAD, got)

        sheet.mergeCells("C1:D2")
        grid.type("C1", BAD)
        ok, got = grid.marked("C1")
        check("a merged cell is marked", ok, got)

        grid.type("A4", "5")
        doc.openTransaction("edit")
        sheet.set("A4", BAD)
        doc.recompute()
        doc.commitTransaction()
        doc.undo()
        settle()
        undone = grid.look("A4")
        doc.redo()
        settle()
        ok, got = grid.marked("A4")
        check(
            "undo takes the mark away, redo brings it and its reason back",
            plain(undone) and undone["shows"] == "5" and ok,
            (undone, got),
        )

        if clipboard_is_the_runs():
            select(grid, "A1", "A1")
            action(grid, "Copy").trigger()
            settle(20)
            select(grid, "B5", "B5")
            action(grid, "Paste").trigger()
            settle(20)
            doc.recompute()
            settle()
            ok, got = grid.marked("B5")
            check("a copied and pasted cell is marked", ok, got)
            grid.type("B7", "'" + BAD)
            select(grid, "B6", "B7")
            action(grid, "Paste").trigger()
            settle(20)
            doc.recompute()
            settle()
            results = [grid.marked(c) for c in ("B6", "B7")]
            check("pasted over several cells, each is marked", all(r[0] for r in results), results)
            grid.type("A6", "'" + BAD)
            select(grid, "A6", "A6")
            action(grid, "Copy").trigger()
            settle(20)
            select(grid, "B6", "B7")
            action(grid, "Paste").trigger()
            settle(20)
            doc.recompute()
            settle()
            results = [grid.look(c) for c in ("B6", "B7")]
            check(
                "a quoted text pasted over marked cells takes the mark away",
                all(plain(r) and r["shows"] == BAD for r in results),
                results,
            )
        else:
            note("INFO copy and paste left out: this run's clipboard is the user's own")

        path = os.path.join(OUT, "unreadable.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle()
        doc = FreeCAD.openDocument(path)
        sheet = doc.getObject("Sheet")
        settle(20)
        grid = Grid(sheet)
        results = [grid.marked(c) for c in ("A1", "C1", "A4")]
        check("reopened: marked, the merged cell too", all(r[0] for r in results), results)
        got = grid.look("A3")
        check("reopened: the quoted text is not", plain(got) and got["shows"] == BAD, got)

        grid.type("A1", "=1 + 2")
        got = grid.look("A1")
        check("correcting it takes the mark away", plain(got) and got["shows"] == "3", got)
        sheet.clear("A4")
        doc.recompute()
        settle()
        got = grid.look("A4")
        check("clearing it takes the mark away", plain(got) and not got["shows"], got)

        # in one recompute: a cycle marks the cells computed with it
        for a, t in (("E1", "=E2 + 1"), ("E2", "=E1 + 1"), ("F1", BAD)):
            sheet.set(a, t)
        doc.recompute()
        settle()
        got = grid.look("F1")
        check(
            "computed with a cycle, the tooltip says that",
            got["red"] and "cyclic" in got["tip"] and "can't be read" not in got["tip"],
            got,
        )
        FreeCAD.closeDocument(doc.Name)
        settle()

        doc = FreeCAD.newDocument("UnreadableConf")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        for a, t in {
            "A2": "small",
            "B2": "10 mm",
            "C2": "5 mm",
            "A3": "big",
            "B3": "20 mm",
        }.items():
            sheet.set(a, t)
        doc.recompute()
        grid = Grid(sheet)
        grid.type("C3", BAD)
        seen = configure(grid, "Sheet.Config")
        offered = sheet.getEnumerationsOfProperty("Config") if hasattr(sheet, "Config") else None
        values = []
        for name in ("big", "small"):
            if offered:
                sheet.Config = name
                doc.recompute()
                values.append(str(sheet.B1))
        settle()
        ok, got = grid.marked("C3")
        check(
            "a configuration table's cell is marked, and the table switches",
            ok and offered == ["small", "big"] and values == ["20.0 mm", "10.0 mm"],
            (got, offered, values, seen),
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


def clipboard_is_the_runs():
    """Only a run's own clipboard may be written (register 780): Qt's
    offscreen platform keeps its own, and gui-test.sh's display is the run's
    (GT_PRIVATE_DISPLAY=1)"""
    return (
        QtWidgets.QApplication.platformName() == "offscreen"
        or os.environ.get("GT_PRIVATE_DISPLAY") == "1"
    )


QtCore.QTimer.singleShot(1500, run)
