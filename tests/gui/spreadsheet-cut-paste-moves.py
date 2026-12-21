"""Cut and Paste in a sheet moves the cells (register 780).

A paste after a cut used to be a copy followed by a clear: the pasted
formula's references were offset as a copy's are (=A1*2 cut from B1 and
pasted at B3 became =A3*2), and every reference to the cut cell, in the
sheet or in another object, still pointed at the now empty cell.

Now a plain Paste after a Cut in the same sheet moves the cells: the
moved formula keeps its references, references to the moved cells follow
them, the alias moves with its cell. If the cut cells or the clipboard
changed since the cut, the Paste is a plain paste and clears nothing.
Cut and Paste are the table's own actions (its context menu's).

Checks:

  - B1 (=A1*2, alias "twice") cut and pasted at B3: B3 holds =A1*2, B1
    is empty, C1 (=B1+1) reads =B3+1, the alias is on B3, a Box's Length
    bound to Sheet.B1 is bound to Sheet.B3 and its Width to Sheet.twice
    still, and the values are right;
  - a second Paste has nothing to paste;
  - one Undo puts it all back, one Redo moves it again;
  - an overlapping move (A5:A7 to A6:A8) keeps every value, and a range
    over the block follows it;
  - a move over a cell another cell refers to: the reference keeps its
    address and reads the moved content;
  - a cut cell edited before the Paste: the Paste pastes the clipboard
    and the edit stays;
  - the clipboard replaced after the cut: the Paste pastes the clipboard
    and the cut cell stays.

Scored against main 9c0f9a8732: the paste offsets the formula, nothing
follows, and the edited or replaced cases lose the cut cell.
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
        doc = FreeCAD.newDocument("SheetCutPasteMoves")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        cells = {
            "A1": "2",
            "B1": "=A1*2",
            "C1": "=B1+1",
            "A5": "1",
            "A6": "2",
            "A7": "3",
            "A10": "=sum(A5:A7)",
            "F1": "old",
            "G1": "=F1",
            "H1": "new",
            "D1": "keep",
            "E1": "mine",
        }
        for address, content in cells.items():
            sheet.set(address, content)
        sheet.setAlias("B1", "twice")
        box = doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "Sheet.B1")
        box.setExpression("Width", "Sheet.twice")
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
        actions = {}
        for a in table.findChildren(QtGui.QAction):
            actions.setdefault(a.text().replace("&", ""), a)
        if "Cut" not in actions or "Paste" not in actions:
            note("FAIL no Cut/Paste action: %s" % sorted(actions))
            finish()
            return

        def select(r0, c0, r1=None, c1=None):
            r1 = r0 if r1 is None else r1
            c1 = c0 if c1 is None else c1
            table.clearSelection()
            sm = table.selectionModel()
            # current first and without a selection command: the view's own
            # setCurrentIndex selects that one cell and drops the range
            sm.setCurrentIndex(model.index(r0, c0), QtCore.QItemSelectionModel.NoUpdate)
            sel = QtCore.QItemSelection(model.index(r0, c0), model.index(r1, c1))
            sm.select(sel, QtCore.QItemSelectionModel.Select)
            table.setFocus(QtCore.Qt.OtherFocusReason)
            settle()
            want = (r1 - r0 + 1) * (c1 - c0 + 1)
            if len(sm.selectedIndexes()) != want:
                raise RuntimeError(
                    "the selection has %d cells, not %d" % (len(sm.selectedIndexes()), want)
                )

        def act(name):
            actions[name].trigger()
            settle(20)

        def exprs():
            return dict((p, e) for p, e in box.ExpressionEngine)

        def get(c):
            return sheet.getContents(c)

        b1 = get("B1")
        c1 = get("C1")
        boxBefore = exprs()

        # the move
        select(0, 1)
        act("Cut")
        select(2, 1)
        act("Paste")
        doc.recompute()
        check("the moved formula keeps its references", get("B3") == b1, (get("B3"), b1))
        check("the cut cell is empty", get("B1") == "", get("B1"))
        check("a reference in the sheet follows", get("C1") == c1.replace("B1", "B3"), get("C1"))
        check(
            "the alias moves with its cell",
            sheet.getAlias("B3") == "twice" and not sheet.getAlias("B1"),
            (sheet.getAlias("B3"), sheet.getAlias("B1")),
        )
        moved = exprs()
        check(
            "another object's reference follows",
            moved.get("Length") == "Sheet.B3" and moved.get("Width") == "Sheet.twice",
            moved,
        )
        check(
            "the values are right",
            sheet.get("C1") == 5
            and abs(box.Length.Value - 4) < 1e-9
            and abs(box.Width.Value - 4) < 1e-9,
            (sheet.get("C1"), box.Length, box.Width),
        )
        movedState = {c: get(c) for c in ("B1", "B3", "C1")}

        select(4, 1)
        act("Paste")
        check("a second Paste has nothing to paste", get("B5") == "", get("B5"))

        FreeCADGui.runCommand("Std_Undo")
        settle(20)
        doc.recompute()
        check(
            "one Undo puts the cells back",
            get("B1") == b1 and get("B3") == "" and get("C1") == c1,
            {c: get(c) for c in ("B1", "B3", "C1")},
        )
        check(
            "and the alias and the Box's binding",
            sheet.getAlias("B1") == "twice" and exprs() == boxBefore,
            (sheet.getAlias("B1"), exprs()),
        )
        FreeCADGui.runCommand("Std_Redo")
        settle(20)
        doc.recompute()
        check(
            "one Redo moves them again",
            {c: get(c) for c in ("B1", "B3", "C1")} == movedState
            and exprs().get("Length") == "Sheet.B3",
            ({c: get(c) for c in ("B1", "B3", "C1")}, exprs()),
        )

        # overlapping move A5:A7 -> A6:A8
        select(4, 0, 6, 0)
        act("Cut")
        select(5, 0)
        act("Paste")
        doc.recompute()
        check(
            "an overlapping move keeps every value",
            [get(c) for c in ("A5", "A6", "A7", "A8")] == ["", "1", "2", "3"],
            [get(c) for c in ("A5", "A6", "A7", "A8")],
        )
        check(
            "and a range over the block follows it",
            get("A10") == "=sum(A6:A8)" and sheet.get("A10") == 6,
            (get("A10"), sheet.get("A10")),
        )

        # a move over a referred-to cell: the reference keeps its address
        select(0, 7)
        act("Cut")
        select(0, 5)
        act("Paste")
        doc.recompute()
        check(
            "a move over a cell: the reference to it keeps its address",
            get("F1") == "new"
            and get("H1") == ""
            and get("G1") == "=F1"
            and sheet.get("G1") == "new",
            (get("F1"), get("H1"), get("G1"), sheet.get("G1")),
        )

        # a stale cut: the cell edited after the Cut
        select(0, 3)
        act("Cut")
        sheet.set("D1", "edited")
        doc.recompute()
        select(2, 3)
        act("Paste")
        check("a cut cell edited before the Paste keeps the edit", get("D1") == "edited", get("D1"))
        check("and the Paste pastes what was cut", get("D3") == "keep", get("D3"))

        # a stale cut: the clipboard replaced after the Cut
        select(0, 4)
        act("Cut")
        QtWidgets.QApplication.clipboard().setText("other")
        settle()
        select(2, 4)
        act("Paste")
        check("the clipboard replaced: the cut cell stays", get("E1") == "mine", get("E1"))
        check("and the Paste pastes the clipboard", get("E3") == "other", get("E3"))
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
    """This test writes the clipboard (Cut, Copy and a setText). Only a run's
    own may be written: Qt's offscreen platform keeps a clipboard of the
    process's own, and gui-test.sh's Xvfb or headless compositor is the run's
    own (GT_PRIVATE_DISPLAY=1). A real window anywhere else -- a Windows
    hidden desktop shares its window station's clipboard, a Mac account has
    one -- has the user's, and what the user copied is not overwritten."""
    return (QtWidgets.QApplication.platformName() == "offscreen"
            or os.environ.get("GT_PRIVATE_DISPLAY") == "1")


def guarded(entry):
    def start():
        platform = QtWidgets.QApplication.platformName()
        if not clipboard_is_the_runs():
            note("SKIP this test writes the clipboard, and this run's clipboard is the user's "
                 "own (platform %s)" % platform)
            finish()
            return
        note("INFO the clipboard is this run's own: %s" % (
            "platform offscreen" if platform == "offscreen"
            else "GT_PRIVATE_DISPLAY=1 (platform %s)" % platform))
        entry()
    return start


QtCore.QTimer.singleShot(1500, guarded(run))
