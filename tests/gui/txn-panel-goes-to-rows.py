"""The menu of a row in the transaction panel goes to the rows it has to do with
(register 1301).

The user: "if it is 'invert', is there a context menu action to go to the inverted
row? add it if no", and of the two further ones: "your suggested extra entries are good
too". A document with steps "Pad" and "Label", undone and redone, a branch "side" with a
step of its own merged, and an undo of a row chosen in the log. Claims:
  1. on an undo's row "Go to the undone row N ('Pad')", on a redo's "Go to the redone
     row N ('Pad')", N the step's row, and choosing it selects that row;
  2. on a step taken back "Go to the undo of this row, row N ('Undo Pad')", the newest
     undo; none on a step made again since, nor on one never taken back;
  3. on a merge's row "Go to the last step merged, row N", the branch's last step;
  4. an undo of a row chosen in the log goes to that row, and that row to it;
  5. where the list hides the row -- the filter text, the branch, "Selected objects" --
     the status line says why and a box asks; No leaves the list as it is, Yes lets go of
     what hides the row and selects it.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def panel():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def list_of(log):
    """The list of transactions, not the graph's view of the same rows"""
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None or m.columnCount() < 12:
            continue
        heads = [str(m.headerData(c, QtCore.Qt.Horizontal)) for c in range(m.columnCount())]
        if "Objects" in heads and not v.isColumnHidden(heads.index("Name")):
            return v, heads
    return None, None


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.commitTransaction()


def shown(kind):
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, kind) and w.isVisible():
            return w
    return None


class Rows:
    def __init__(self, log):
        self.log = log
        self.view, self.heads = list_of(log)

    def index(self, seq):
        m, at = self.view.model(), self.heads.index("Seq")
        for r in range(m.rowCount()):
            if m.index(r, at).data() == str(seq):
                return m.index(r, self.heads.index("Name"))
        return None

    def selected(self):
        m, at = self.view.model(), self.heads.index("Seq")
        return [int(m.index(ix.row(), at).data())
                for ix in self.view.selectionModel().selectedRows(at)]

    def menu(self, seq, choose=False, answer=QtWidgets.QMessageBox.Yes):
        """The "Go to" entries of the row's menu; the first taken, and a box
        that asks answered: (entries, the box's text or None)"""
        seen = {"entries": None, "box": None}

        def watch():
            box = shown(QtWidgets.QMessageBox)
            if box is not None:
                seen["box"] = box.text()
                box.button(answer).click()
                return
            menu = shown(QtWidgets.QMenu)
            if menu is None or seen["entries"] is not None:
                return
            actions = [a for a in menu.actions() if a.text().replace("&", "").startswith("Go to")]
            seen["entries"] = [a.text().replace("&", "") for a in actions]
            if choose and actions:
                menu.setActiveAction(actions[0])
                QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Return)
            else:
                menu.close()

        timer = QtCore.QTimer()
        timer.timeout.connect(watch)
        timer.start(100)
        index = self.index(seq)
        if index is None:
            return None, None
        self.view.scrollTo(index)
        self.view.customContextMenuRequested.emit(self.view.visualRect(index).center())
        pump(0.6)
        timer.stop()
        return seen["entries"], seen["box"]

    def status(self):
        return " / ".join(w.text() for w in self.log.findChildren(QtWidgets.QLabel))


def run():
    try:
        dock, log = panel()
        dock.show()
        dock.raise_()
        dock.setFloating(True)
        dock.resize(1300, 700)
        doc = FreeCAD.newDocument("GoTo")
        doc.UndoMode = 1
        made = {}

        def make():
            made["box"] = doc.addObject("Part::Box", "Box")
            made["cyl"] = doc.addObject("Part::Cylinder", "Cylinder")

        step(doc, "Make", make)
        step(doc, "Pad", lambda: setattr(made["box"], "Length", 25))

        def newest(name, kind=None):
            return max(r["seq"] for r in doc.getTransactionLog()
                       if r["name"] == name and (kind is None or r["kind"] == kind))

        pad = newest("Pad", "user")
        doc.undo()
        first = newest("Pad", "undo")
        pump(1.0)
        rows = Rows(log)
        if not check("the list is there", rows.view is not None):
            return

        entries, _ = rows.menu(first, True)
        check("1. the undo's row", entries == ["Go to the undone row %d ('Pad')" % pad], entries)
        check("1. chosen: that row selected", rows.selected() == [pad], (rows.selected(), pad))
        entries, _ = rows.menu(pad, True)
        check("2. the step taken back", entries == [
            "Go to the undo of this row, row %d ('Undo Pad')" % first], entries)
        check("2. chosen: the undo selected", rows.selected() == [first], rows.selected())

        doc.redo()
        pump(0.6)
        redo = newest("Pad", "redo")
        entries, _ = rows.menu(redo, True)
        check("1. the redo's row", entries == ["Go to the redone row %d ('Pad')" % pad], entries)
        check("1. chosen: the step selected", rows.selected() == [pad], rows.selected())
        check("2. a step made again: no entry", rows.menu(pad)[0] == [], rows.menu(pad)[0])
        doc.undo()
        pump(0.6)
        second = newest("Pad", "undo")
        entries, _ = rows.menu(second)
        check("1. the second undo's row goes to the step too",
              entries == ["Go to the undone row %d ('Pad')" % pad], entries)
        entries, _ = rows.menu(pad)
        check("2. taken back again: the newest undo", second != first and entries == [
            "Go to the undo of this row, row %d ('Undo Pad')" % second], entries)
        doc.redo()

        # 4. a row chosen in the log, not the last
        step(doc, "Label", lambda: setattr(made["cyl"], "Label", "Shaft"))
        step(doc, "Wide", lambda: setattr(made["box"], "Width", 31))
        label = newest("Label", "user")
        done = doc.undoTransactionFromLog(label)
        if done:
            pump(0.6)
            chosen = newest("Undo Label")
            entries, _ = rows.menu(chosen)
            check("4. an undo of a row chosen goes to it",
                  entries == ["Go to the undone row %d ('Label')" % label], entries)
            entries, _ = rows.menu(label)
            check("4. and that row to the undo", entries == [
                "Go to the undo of this row, row %d ('Undo Label')" % chosen], entries)
        else:
            check("4. a row chosen in the log can be undone", False, done)

        # 5. hidden by the filter text: No, then Yes
        box = next(e for e in log.findChildren(QtWidgets.QLineEdit)
                   if e.placeholderText().startswith("Filter by"))
        last = newest("Pad", "redo")
        box.setText("Redo")
        pump(0.8)
        check("5. the step is hidden by the filter", rows.index(pad) is None)
        _, asked = rows.menu(last, True, QtWidgets.QMessageBox.No)
        check("5. it says why, and asks", bool(asked) and "Row %d" % pad in asked
              and "filter" in asked, asked)
        check("5. the status line has it", "Row %d is not in the list" % pad in rows.status())
        check("5. No: the filter stays", box.text() == "Redo" and rows.index(pad) is None)
        rows.menu(last, True, QtWidgets.QMessageBox.Yes)
        pump(0.5)
        check("5. Yes: the filter goes and the row is selected",
              box.text() == "" and rows.selected() == [pad], (box.text(), rows.selected()))

        # hidden by "Selected objects"
        only = log.findChild(QtWidgets.QCheckBox, "TransactionOnlySelection")
        if done and only is not None:
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Box")
            only.setChecked(True)
            pump(0.5)
            check("5. 'Selected objects' hides the cylinder's row", rows.index(label) is None)
            FreeCADGui.Selection.clearSelection()
            only.setChecked(False)
            pump(0.4)

        # 3. a merge
        doc.createTransactionBranch("side")
        step(doc, "On the side", lambda: setattr(made["cyl"], "Height", 44))
        side = newest("On the side")
        doc.switchTransactionBranch("main")
        made["box"].Height = 12
        doc.mergeTransactionBranch("side")
        pump(1.0)
        merges = [r for r in doc.getTransactionLog() if r.get("merge_from") or r["kind"] == "merge"]
        if check("3. there is a merge", bool(merges), [r["kind"] for r in doc.getTransactionLog()]):
            merge = merges[-1]["seq"]
            every = next((b for b in log.findChildren(QtWidgets.QCheckBox)
                          if b.text().replace("&", "") == "All branches"), None)
            every.setChecked(False)
            pump(0.5)
            hidden = rows.index(side) is None
            entries, asked = rows.menu(merge, True, QtWidgets.QMessageBox.Yes)
            pump(0.5)
            check("3. the merge's row", bool(entries) and entries[0] ==
                  "Go to the last step merged, row %d ('On the side')" % side, entries)
            check("3. chosen: the branch's step selected", rows.selected() == [side],
                  (rows.selected(), side))
            check("5. asked where the branch hid it, not else", hidden == bool(asked),
                  (hidden, asked))
            if hidden:
                check("5. every branch shown now", every.isChecked() and "branch" in asked, asked)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for each in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(each)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
