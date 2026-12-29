# SPDX-License-Identifier: LGPL-2.1-or-later
"""A recompute the user asked for and an edit dropped is taken up again (register 1268).

The user, 2026-12-10: a drop that is not the user's own stop is resumed, by a worker again on a
copy that carries the change; here in this process when the workers fail or it is dropped again;
only a stop leaves things marked. It was so for a drop by no edit alone: after an edit a line in
the status bar said that the objects are left for the next recompute, and none came.
Claims, on Refresh handed to a worker, with no recompute of the edits' own:
  1. a saved value written under the job: taken up again by a worker, made with the new value;
     it makes no undo step, and is in none of the edit's;
  2. an object changed besides, which was not asked for and nothing asked for reads, stays marked;
  3. edited again under the second job: made by the third;
  4. edited under every job: made here after the third drop, and no more are started;
  5. not begun while a step is open;
  6. stopped (Edit > Stop) under the second job: left marked, and not taken up again;
  7. the document closed while it waits: nothing happens to the others.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
COUNT = 40


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def pump(seconds=0.0):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.002)


def until(asked, seconds=90):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if asked():
            return True
        pump(0.002)
    return False


class Case:
    """A chain of cuts read by nobody else, and a box beside it"""

    def __init__(self, name):
        self.doc = doc = FreeCAD.newDocument(name)
        doc.UndoMode = 1
        self.box = doc.addObject("Part::Box", "Box")
        last = self.box
        self.chain = []
        for i in range(COUNT):
            tool = doc.addObject("Part::Box", "Tool%d" % i)
            tool.Length = tool.Width = tool.Height = 1
            tool.Placement.Base = FreeCAD.Vector(0.2 * i, 0.2 * i, 9.5)
            cut = doc.addObject("Part::Cut", "Cut%d" % i)
            cut.Base, cut.Tool = last, tool
            self.chain.append(cut)
            last = cut
        self.side = doc.addObject("Part::Box", "Side")
        doc.recompute()
        self.pool = FreeCAD.workerPool(doc)
        self.base = self.info()
        self.box.touch()
        for cut in self.chain:
            cut.touch()
        pump(0.2)

    def info(self):
        info = self.pool.recomputeInfo()
        return {k: info[k] for k in ("Started", "Applied", "Cancelled", "Failed")}

    def since(self):
        now = self.info()
        return tuple(now[k] - self.base[k] for k in ("Started", "Applied", "Cancelled", "Failed"))

    def refresh(self):
        FreeCAD.setActiveDocument(self.doc.Name)
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.runCommand("Std_Refresh")

    def job(self, number):
        """Until the job of that number is with a worker"""
        return until(lambda: self.since()[0] >= number and self.pool.recomputing())

    def edit(self, length, commit=True):
        self.doc.openTransaction("Edit")
        self.box.Length = length
        if commit:
            self.doc.commitTransaction()

    def marked(self):
        return [o.Name for o in self.doc.Objects if "Touched" in o.State]

    def quiet(self, seconds=2.0):
        """Until nothing has been under way for that long. Of a turn of the loop no more than
        0.05 s counts: one that took two seconds is one look of the program's, which takes a
        dropped recompute up after three"""
        end = time.monotonic() + 120
        still = 0.0
        while time.monotonic() < end and still < seconds:
            began = time.monotonic()
            pump(0.01)
            still += min(time.monotonic() - began, 0.05)
            if self.pool.recomputing() or self.doc.Recomputing:
                still = 0.0

    def made(self, length):
        shape = self.chain[-1].Shape
        return not [n for n in self.marked() if n != "Side"] \
            and abs(shape.BoundBox.XLength - length) < 1e-6

    def close(self):
        FreeCAD.closeDocument(self.doc.Name)
        pump(0.2)


def once():
    case = Case("Once")
    case.refresh()
    check("1 the instrument: handed to a worker", case.job(1), case.since())
    case.edit(12)
    case.side.Length = 3
    undo = (case.doc.UndoCount, list(case.doc.UndoNames))
    case.quiet()
    check("1 dropped once, taken up again by a worker", case.since() == (2, 1, 1, 0),
          (case.since(), case.pool.recomputeInfo()["Reason"]))
    check("1 made with the new value", case.made(12), case.marked())
    check("1 no undo step of its own", (case.doc.UndoCount, list(case.doc.UndoNames)) == undo,
          (undo, case.doc.UndoCount, case.doc.UndoNames))
    check("2 what was not asked for stays marked", case.marked() == ["Side"], case.marked())
    case.doc.undo()
    check("1 the edit's undo takes the edit back", case.box.Length.Value == 10,
          case.box.Length.Value)
    case.close()


def twice():
    case = Case("Twice")
    case.refresh()
    case.job(1)
    case.edit(12)
    check("3 the instrument: a second job", case.job(2), case.since())
    case.edit(13)
    case.quiet()
    check("3 made by the third job", case.since() == (3, 1, 2, 0) and case.made(13),
          (case.since(), case.marked()))
    case.close()


def always():
    case = Case("Always")
    case.refresh()
    for number in range(1, 4):
        check("4 the instrument: job %d" % number, case.job(number), case.since())
        case.edit(10 + number)
    case.quiet()
    check("4 made here after the third drop", case.since() == (3, 0, 3, 0) and case.made(13),
          (case.since(), case.marked()))
    case.close()


def open_step():
    case = Case("Open")
    case.refresh()
    case.job(1)
    case.edit(12, commit=False)
    pump(3)
    check("5 not begun while a step is open", case.since()[0] == 1 and case.marked(),
          case.since())
    case.doc.commitTransaction()
    case.quiet()
    check("5 begun once it is closed", case.since() == (2, 1, 1, 0) and case.made(12),
          (case.since(), case.marked()))
    case.close()


def stopped():
    case = Case("Stopped")
    case.refresh()
    case.job(1)
    case.edit(12)
    check("6 the instrument: a second job", case.job(2), case.since())
    FreeCADGui.runCommand("Std_Stop")
    case.quiet(3)
    check("6 stopped: left marked, not taken up again",
          case.since()[:2] == (2, 0) and "Cut0" in case.marked(), (case.since(), case.marked()))
    case.close()


def closed():
    other = Case("Other")
    case = Case("Closed")
    case.refresh()
    case.job(1)
    case.edit(12)
    case.close()
    pump(2)
    check("7 closed while it waits: the other is as it was", other.since() == (0, 0, 0, 0)
          and "Cut0" in other.marked(), other.since())
    other.refresh()
    other.quiet()
    check("7 and is made when asked", other.made(10), (other.since(), other.marked()))
    other.close()


def run():
    for part in (once, twice, always, open_step, stopped, closed):
        try:
            part()
        except Exception:
            note("FAIL %s: %s" % (part.__name__, traceback.format_exc().replace("\n", " | ")))
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
