"""Esc while a recompute is with the workers asks the progress bar's abort
question, and Yes cancels it (docs/WorkerProcess.md sec 104; the user,
2026-12-09: "esc will prompt a dialog asking user to confirm abort. so yes,
it shall cancel the recompute regardless where it is done").

The question is opened, not executed: it runs no event loop of its own, and
the workers and the bar go on while it is asked. This script drives itself
from timers and never runs the event loop itself.

A chain of forty Python features (TestWorkerPool._Counted), each sleeping
0.25 s, recomputed by Std_Refresh. Claims:
  - Esc while the worker makes it asks "Do you really want to abort the
    operation?"; Yes cancels it: counted cancelled, "stopped by the user",
    nothing put in, the chain left touched, no error box, the bar gone;
  - Esc again, No: it goes on and is put in, nothing left touched;
  - Esc, and no answer: the recompute ends meanwhile and is put in, and the
    question closes itself -- nothing is left to abort;
  - a sketch in edit in another document: Esc is not taken -- no question,
    the recompute not cancelled.
On a build where Esc is not taken while the workers work, no question is
asked: the first three claims fail.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

import TestWorkerPool

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
CHAIN = 40
SLEEP = 0.25


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def theBar():
    for bar in FreeCADGui.getMainWindow().findChildren(QtWidgets.QProgressBar):
        if bar.metaObject().className() == "Gui::ProgressBar":
            return bar
    return None


def boxes():
    """The message boxes shown now, as (title, text, box)"""
    found = []
    for w in QtWidgets.QApplication.topLevelWidgets() + FreeCADGui.getMainWindow().findChildren(
            QtWidgets.QMessageBox):
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            found.append((w.windowTitle(), w.text(), w))
    seen = set()
    out = []
    for t in found:
        if id(t[2]) not in seen:
            seen.add(id(t[2]))
            out.append(t)
    return out


# The question's title. Qt's QMessageBox::setWindowTitle ignores the title on
# macOS (Apple's guidelines give message boxes none), so there the box has
# none to judge; its text and its default button are judged everywhere.
TITLES = ("Aborting", "") if sys.platform == "darwin" else ("Aborting",)


def abortBox():
    for title, text, box in boxes():
        if "abort the operation" in text:
            return box
    return None


def pressEsc():
    mw = FreeCADGui.getMainWindow()
    focus = QtWidgets.QApplication.focusWidget() or mw
    ev = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(focus, ev)
    return focus.metaObject().className()


def making(pool, least=3):
    p = pool.recomputeProgress() if hasattr(pool, "recomputeProgress") else None
    if p is None:
        return pool.recomputing()
    return any(w["Stage"] == "Making" and w["Done"] >= least for w in p["Workers"])


def touched(doc):
    return [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]


def chain(doc, n):
    objs = []
    for i in range(n):
        obj = doc.addObject("App::FeaturePython", "Step%03d" % i)
        TestWorkerPool._Counted(obj)
        obj.Input = 1
        if objs:
            obj.setExpression("Input", objs[-1].Name + ".Input")
        objs.append(obj)
    doc.recompute()
    return objs


def refresh(doc, sleep):
    for obj in doc.Objects:
        if "Sleep" in obj.PropertiesList:
            obj.Sleep = sleep
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("Std_Refresh")


class Run:
    def __init__(self):
        self.timer = QtCore.QTimer()
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.tick)
        self.phase = self.start
        self.errorBoxes = []

    def tick(self):
        try:
            # Any error box: noted and closed, so that nothing waits on it
            for title, text, box in boxes():
                if "error" in title.lower() and box not in [b for _, _, b in self.errorBoxes]:
                    self.errorBoxes.append((title, text, box))
                    QtCore.QTimer.singleShot(0, box.close)
            nxt = self.phase()
            if nxt is not None:
                self.phase = nxt
                self.since = time.time()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            self.phase = self.finish

    def start(self):
        WORKERS.RemBool("RecomputeCommand")
        self.doc = FreeCAD.newDocument("EscChain")
        self.doc.Label = "Esc chain"
        self.objs = chain(self.doc, CHAIN)
        self.pool = FreeCAD.workerPool(self.doc)
        self.round = 0
        return self.go

    def go(self):
        bar = theBar()
        if bar and bar.isVisible() and time.time() - self.since < 10:
            return None
        self.round += 1
        self.sleep = SLEEP * (1 + 0.01 * self.round)
        refresh(self.doc, self.sleep)
        self.t0 = time.time()
        self.asked = None
        self.focus = None
        self.answered = None
        self.ended = 0
        self.info0 = self.pool.recomputeInfo()
        if not self.pool.recomputing():
            note("ABORT round %d not handed to a worker: %s" % (
                self.round, self.pool.recomputeInfo()["Reason"]))
            return self.finish
        return [None, self.yes, self.no, self.escNo, self.open, self.sketch][self.round]

    # -- Yes
    def yes(self):
        if not self.focus and making(self.pool):
            self.focus = pressEsc()
            return None
        if self.focus and not self.answered:
            box = abortBox()
            if box:
                self.asked = box.text()
                self.title = box.windowTitle()
                self.defaultNo = box.defaultButton() is box.button(QtWidgets.QMessageBox.No)
                self.answered = "Yes"
                box.button(QtWidgets.QMessageBox.Yes).click()
            elif time.time() - self.t0 > 30 or not self.pool.recomputing():
                self.answered = "none"
            return None
        if self.answered and not self.pool.recomputing():
            if not self.ended:
                self.ended = time.time()
            if time.time() - self.ended < 2.0:  # an error box would come by now
                return None
            info = self.pool.recomputeInfo()
            check("Esc while the worker makes it asks the progress bar's abort question, "
                  "No the default",
                  self.asked == "Do you really want to abort the operation?"
                  and getattr(self, "title", "") in TITLES
                  and getattr(self, "defaultNo", False),
                  (self.asked, getattr(self, "title", None), getattr(self, "defaultNo", None),
                   self.focus))
            check("... Yes cancels it: cancelled, stopped by the user, nothing put in, the "
                  "chain left touched, no error box, the bar gone",
                  info["Cancelled"] == self.info0["Cancelled"] + 1
                  and info["Applied"] == self.info0["Applied"]
                  and info["Reason"] == "stopped by the user"
                  and len(touched(self.doc)) == CHAIN and not self.errorBoxes
                  and not theBar().isVisible(),
                  (info["Cancelled"], info["Applied"], info["Reason"], len(touched(self.doc)),
                   [(t, x[:60]) for t, x, _ in self.errorBoxes], theBar().isVisible()))
            return self.go
        if time.time() - self.t0 > 120:
            note("ABORT Yes round did not end")
            return self.finish
        return None

    # -- No
    def no(self):
        if not self.focus and making(self.pool):
            self.focus = pressEsc()
            return None
        if self.focus and not self.answered:
            box = abortBox()
            if box:
                self.asked = box.text()
                self.answered = "No"
                box.button(QtWidgets.QMessageBox.No).click()
            elif time.time() - self.t0 > 30 or not self.pool.recomputing():
                self.answered = "none"
            return None
        if self.answered and not self.pool.recomputing():
            info = self.pool.recomputeInfo()
            check("Esc again, No: it goes on and is put in, nothing left touched",
                  self.asked and info["Applied"] == self.info0["Applied"] + 1
                  and info["Cancelled"] == self.info0["Cancelled"] and not touched(self.doc),
                  (self.asked is not None, info["Applied"], info["Cancelled"],
                   touched(self.doc)[:3]))
            return self.go
        if time.time() - self.t0 > 120:
            note("ABORT No round did not end")
            return self.finish
        return None

    # -- Esc in the question: No
    def escNo(self):
        if not self.focus and making(self.pool):
            self.focus = pressEsc()
            return None
        if self.focus and not self.answered:
            box = abortBox()
            if box:
                self.asked = box.text()
                self.answered = "Esc"
                ev = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape,
                                     QtCore.Qt.NoModifier)
                QtWidgets.QApplication.sendEvent(box, ev)
                self.escAt = time.time()
                self.closedByEsc = None
            elif time.time() - self.t0 > 30 or not self.pool.recomputing():
                self.answered = "none"
            return None
        if self.answered == "Esc" and self.closedByEsc is None:
            # Up to 1 s for the box to go: on macOS QMessageBox answers Esc
            # with an animated click of its escape button, so the box closes
            # some 0.4 s after the key, not at once. Polled, not slept: where
            # it closes at once this is judged at the next poll, as before.
            if abortBox() is not None and time.time() - self.escAt < 1.0:
                return None
            self.closedByEsc = abortBox() is None and self.pool.recomputing()
            return None
        if self.answered and not self.pool.recomputing():
            info = self.pool.recomputeInfo()
            check("Esc in the question is No: it closes, the recompute goes on and is put in",
                  self.asked and self.closedByEsc
                  and info["Applied"] == self.info0["Applied"] + 1
                  and info["Cancelled"] == self.info0["Cancelled"] and not touched(self.doc),
                  (self.asked is not None, self.closedByEsc, info["Applied"],
                   info["Cancelled"], touched(self.doc)[:3]))
            return self.go
        if time.time() - self.t0 > 120:
            note("ABORT Esc-in-the-question round did not end")
            return self.finish
        return None

    # -- asked, not answered, over meanwhile
    def open(self):
        if not self.focus and making(self.pool):
            self.focus = pressEsc()
            return None
        if self.focus and self.asked is None:
            box = abortBox()
            self.asked = box.text() if box else ""
            return None
        if not self.pool.recomputing():
            if not self.ended:
                self.ended = time.time()
            if abortBox() and time.time() - self.ended < 3.0:
                return None
            info = self.pool.recomputeInfo()
            check("Esc, no answer: it is put in meanwhile and the question closes itself",
                  self.asked and info["Applied"] == self.info0["Applied"] + 1
                  and not touched(self.doc) and abortBox() is None
                  and time.time() - self.ended <= 0.6,
                  (bool(self.asked), info["Applied"], touched(self.doc)[:3],
                   abortBox() is not None, round(time.time() - self.ended, 2)))
            return self.prepSketch
        if time.time() - self.t0 > 120:
            note("ABORT open round did not end")
            return self.finish
        return None

    # -- a sketch in edit elsewhere
    def prepSketch(self):
        self.sdoc = FreeCAD.newDocument("EscSketch")
        self.sketchObj = self.sdoc.addObject("Sketcher::SketchObject", "Sketch")
        self.sdoc.recompute()
        self.round = 4
        return self.go

    def sketch(self):
        if not self.focus and making(self.pool):
            FreeCADGui.setActiveDocument(self.sdoc.Name)
            FreeCADGui.getDocument(self.sdoc.Name).setEdit(self.sketchObj.Name)
            self.focus = "edit"
            self.inEdit = FreeCADGui.getDocument(self.sdoc.Name).getInEdit() is not None
            return None
        if self.focus == "edit":
            self.focus = pressEsc()
            self.pressedAt = time.time()
            return None
        if self.focus and self.asked is None and time.time() - self.pressedAt > 1.0:
            self.asked = abortBox().text() if abortBox() else ""
            if abortBox():
                abortBox().button(QtWidgets.QMessageBox.No).click()
            gdoc = FreeCADGui.getDocument(self.sdoc.Name)
            if gdoc.getInEdit():
                gdoc.resetEdit()
            return None
        if self.asked is not None and not self.pool.recomputing():
            info = self.pool.recomputeInfo()
            check("a sketch in edit elsewhere: Esc not taken, no question, not cancelled",
                  self.inEdit and self.asked == ""
                  and info["Cancelled"] == self.info0["Cancelled"]
                  and info["Applied"] == self.info0["Applied"] + 1,
                  (self.inEdit, self.asked, info["Cancelled"], info["Applied"], self.focus))
            return self.prepTwo
        if time.time() - self.t0 > 120:
            note("ABORT sketch round did not end")
            return self.finish
        return None

    # -- two documents with the workers, Yes: both
    def prepTwo(self):
        bar = theBar()
        if bar and bar.isVisible() and time.time() - self.since < 10:
            return None
        self.docB = FreeCAD.newDocument("EscOther")
        self.docB.Label = "Esc other"
        chain(self.docB, 12)
        self.poolB = FreeCAD.workerPool(self.docB)
        self.info0 = self.pool.recomputeInfo()
        self.infoB0 = self.poolB.recomputeInfo()
        refresh(self.doc, SLEEP * 1.1)
        refresh(self.docB, SLEEP * 1.1)
        self.t0 = time.time()
        self.focus = None
        self.answered = None
        self.ended = 0
        if not (self.pool.recomputing() and self.poolB.recomputing()):
            note("ABORT two documents not both handed over")
            return self.finish
        return self.two

    def two(self):
        if not self.focus and making(self.pool) and making(self.poolB, 1):
            self.focus = pressEsc()
            return None
        if self.focus and not self.answered:
            box = abortBox()
            if box:
                self.answered = "Yes"
                box.button(QtWidgets.QMessageBox.Yes).click()
            elif time.time() - self.t0 > 30:
                self.answered = "none"
            return None
        if self.answered and not self.pool.recomputing() and not self.poolB.recomputing():
            if not self.ended:
                self.ended = time.time()
            if theBar().isVisible() and time.time() - self.ended < 3.0:
                return None
            a, b = self.pool.recomputeInfo(), self.poolB.recomputeInfo()
            check("two documents with the workers, Yes: both cancelled, the bar gone for both",
                  self.answered == "Yes"
                  and a["Cancelled"] == self.info0["Cancelled"] + 1
                  and b["Cancelled"] == self.infoB0["Cancelled"] + 1
                  and a["Applied"] == self.info0["Applied"]
                  and b["Applied"] == self.infoB0["Applied"]
                  and not theBar().isVisible() and time.time() - self.ended <= 0.6,
                  (self.answered, a["Cancelled"], b["Cancelled"], a["Applied"], b["Applied"],
                   theBar().isVisible(), round(time.time() - self.ended, 2)))
            return self.finish
        if time.time() - self.t0 > 120:
            note("ABORT two documents did not end")
            return self.finish
        return None

    def finish(self):
        self.timer.stop()
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)
        return None


_run = Run()
_run.since = time.time()
QtCore.QTimer.singleShot(3000, _run.timer.start)
