# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel says what its grey rows are (960).

The user, verbatim: "what are the gray rows in transaction panel", "also maybe find a way to
let user know what those grey rows mean", and "how about Hide records (grey rows)". A grey row
is a record: it changed nothing. Its tooltip said "recompute -- a recompute" and "workers --
workers", and there was none on its Kind. Claims:
  1. the tooltip on the Name and on the Kind of a grey row is the same, a sentence for its kind
     -- a recompute, with how many objects it rebuilt, their first names, the rest counted, and
     what failed; a save; a snapshot; the workers' copy -- and ends by saying that the row is a
     record, which changed nothing, so there is nothing to undo;
  2. selected, the row says the same in the value pane, where a finger gets at it;
  3. a row that changed something has its tooltip as before, on its Name alone;
  4. the box reads "Hide records (grey rows)", and hides just the grey ones.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
END = ("This row is a record: it changed nothing in the document, "
       "so there is nothing to undo.")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def plain(text):
    """A tooltip or the pane, its line breaks as spaces"""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", text)).strip()


class Panel:
    def __init__(self):
        mw = FreeCADGui.getMainWindow()
        dock = next(d for d in mw.findChildren(QtWidgets.QDockWidget) if d.widget() is not None
                    and d.widget().metaObject().className() == "Gui::DockWnd::TransactionLogView")
        dock.show()
        dock.setFloating(True)
        dock.resize(1400, 700)
        dock.raise_()
        self.log = dock.widget()
        pump(800)
        for t in self.log.findChildren(QtWidgets.QTreeView):
            m = t.model()
            heads = [str(m.headerData(c, Qt.Horizontal)) for c in range(m.columnCount())]
            # not the graph's, a view of the same rows with every other column hidden
            if ("Seq" in heads and "Name" in heads and "Kind" in heads
                    and not t.isColumnHidden(heads.index("Kind"))):
                self.tree, self.heads = t, heads

    def rows(self):
        """seq -> (row, kind, grey), of the rows shown"""
        m = self.tree.model()
        kind, seq = self.heads.index("Kind"), self.heads.index("Seq")
        return {int(m.index(r, seq).data()): (r, m.index(r, kind).data(),
                                              m.index(r, kind).data(Qt.ForegroundRole) is not None)
                for r in range(m.rowCount())}

    def last(self, kind):
        seqs = [s for s, r in self.rows().items() if r[1] == kind]
        return max(seqs) if seqs else None

    def tip(self, seq, head):
        """The tooltip over a cell, asked for as a resting mouse does"""
        QtWidgets.QToolTip.hideText()
        pump(400)
        index = self.tree.model().index(self.rows()[seq][0], self.heads.index(head))
        self.tree.scrollTo(index)
        pump(100)
        rect, port = self.tree.visualRect(index), self.tree.viewport()
        at = QtCore.QPoint(rect.left() + 5, rect.center().y())
        QtWidgets.QApplication.sendEvent(
            port, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, at, port.mapToGlobal(at)))
        pump(300)
        text = plain(QtWidgets.QToolTip.text())
        QtWidgets.QToolTip.hideText()
        return text

    def pane(self, seq):
        """What the panes below say with the row selected"""
        index = self.tree.model().index(self.rows()[seq][0], self.heads.index("Seq"))
        self.tree.setCurrentIndex(index)
        pump(400)
        return [plain(e.toPlainText()) for e in self.log.findChildren(QtWidgets.QPlainTextEdit)]


def grey(panel, kind, *words):
    seq = panel.last(kind)
    if not check("there is a '%s' row, and it is grey" % kind,
                 seq is not None and panel.rows()[seq][2], panel.rows()):
        return ""
    name, of_kind = panel.tip(seq, "Name"), panel.tip(seq, "Kind")
    # the fields of the row come after it (register 1301)
    said = name[:name.find(END) + len(END)] if END in name else ""
    check("1. %s: the Name says what it is" % kind,
          said != "" and all(re.search(w, said) for w in words), name)
    check("1. %s: the Kind says the same" % kind, of_kind == name and name != "", of_kind)
    texts = panel.pane(seq)
    check("2. %s: selected, the value pane says it" % kind,
          said != "" and any(t.startswith(said) for t in texts), texts)
    return name


def run():
    doc = None
    try:
        # the Kind is not shown by itself (register 1301)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TransactionLogView").SetString(
            "ColumnsShown", "Kind,Seq")
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        panel = Panel()
        doc = FreeCAD.newDocument("Greys")
        doc.UndoMode = 1
        doc.openTransaction("Boxes")
        boxes = [doc.addObject("Part::Box", "Post%d" % i) for i in range(8)]
        plate = doc.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 300
        holes = doc.addObject("Part::Feature", "Holes")
        holes.Shape = Part.makeCompound([
            Part.makeCylinder(2, 30, FreeCAD.Vector(5 + 8 * i, 5 + 8 * j, -10))
            for i in range(36) for j in range(36)])
        doc.commitTransaction()
        doc.recompute()
        pump(800)
        grey(panel, "recompute", r"^The document was recomputed: \d+ objects rebuilt in ",
             r"Rebuilt: Post0, Post1, Post2, Post3, Post4 and [1-9]\d* more")
        doc.openTransaction("One post")
        boxes[0].Length = 12
        doc.commitTransaction()
        doc.recompute()
        pump(800)
        grey(panel, "recompute", r"^The document was recomputed: 1 object rebuilt in ",
             r"Rebuilt: Post0 This")
        doc.openTransaction("Cut of nothing")
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base = plate
        doc.commitTransaction()
        doc.recompute()
        pump(800)
        grey(panel, "recompute", r"^The document was recomputed", r"Cut failed: \S")
        doc.saveAs(os.path.join(OUT, "Greys.FCStd"))
        pump(500)
        doc.snapshotTransactionLog()
        pump(500)

        # a recompute long enough for the worker processes
        doc.openTransaction("Cut")
        cut.Tool = holes
        doc.commitTransaction()
        doc.recompute()
        doc.openTransaction("Thicker")
        plate.Height = 12
        doc.commitTransaction()
        FreeCADGui.runCommand("Std_Refresh")
        pool, end = FreeCAD.workerPool(doc), time.time() + 90
        pump(300)
        while pool.recomputing() and time.time() < end:
            pump(50)
        pump(1000)
        grey(panel, "workers",
             r"^A copy of the document was made for the background worker processes\.")
        # looked at now: the list takes these in with the step after them
        grey(panel, "save", r"^The document was saved, as version \d+\.")
        grey(panel, "snapshot", r"^A snapshot of the document was stored in the log, as version ")

        step = panel.last("user")
        name = panel.tip(step, "Name")
        check("3. a step's Name has its summary as before",
              name.startswith("Thicker -- your step") and "record" not in name, name)
        check("3. ... and its Kind none", panel.tip(step, "Kind") == "")

        boxes_ = [b for b in panel.log.findChildren(QtWidgets.QCheckBox)
                  if b.text() == "Hide records (grey rows)"]
        if check("4. the box says which rows it hides", len(boxes_) == 1,
                 [b.text() for b in panel.log.findChildren(QtWidgets.QCheckBox)]):
            before = panel.rows()
            boxes_[0].click()
            pump(800)
            after = panel.rows()
            check("4. it hides just the grey ones", after and set(after) ==
                  {s for s, r in before.items() if not r[2]}, (sorted(before), sorted(after)))
            boxes_[0].click()
            pump(300)
        panel.log.grab().save(os.path.join(OUT, "grey-rows.png"))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
