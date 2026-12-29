"""A revert asks the migration question as an open does, and the Refresh it
leaves grey while the document loads says why and comes back by itself
(docs/WorkerProcess.md sec 103.1; reports 287, 289).

The user, 2026-12-09, on the staged copy: after File > Revert of an old file
the migration question sometimes did not come though many objects were
marked; Refresh then did nothing -- "objects are touched, and Section003 not
shown on page". Measured: a revert (Document::restore(), in place) never
emitted the end of an open, the only place the question is asked (21 of 21
reverts on scanner.FCStd); and the Refresh the user pressed next came while
the view providers were still being restored -- Restoring set again by the
drain, Std_Refresh refused (grey, nothing said, a shortcut not taken) for
14-22 s on dwin (19 of 19 pressed inside it).

A file that comes back wanting the migration (a box whose shape has no
element names, a cut naming elements by counted ids), made here. The drain
after each load held 4 s (View/TestDrainHoldMS, a test's) so that the
document stays loading for that long on any box. Claims:
  - open: the question comes; Yes makes it, nothing left marked;
  - Std_Revert: the question comes again; Yes makes it, nothing left marked;
  - Std_Revert, No: the objects stay marked; while the document loads
    Std_Refresh is grey and its tool tip says why ("still loading"); it is
    lit again with nothing but the event loop running; then it recomputes
    and nothing is left marked.
What the progress bar shows during the grey window is noted (INFO), not
claimed.

The hold is a timer each load arms as its restore ends, and one armed by an
earlier load fires into whichever load is parked when it runs. The Yes
revert's drain is over well inside its 4 s (the recompute Yes starts takes the
view providers), but its timer still runs; the No revert came about 2 s later,
so that timer started the No load's drain after about 2 s, or at once when the
settle in between took longer -- Refresh lit again after 0.05 s, and the claim
that it stays grey failed about one run in five (register 581). So the No
revert waits until every earlier load's hold has run out. On the build before the fix the revert's question never comes and
the grey tool tip says nothing of the load: those claims fail.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HOLD_MS = 4000
LOADS = []  # when each load's restore was over: its hold timer runs from about then


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


class Boxes:
    """Answers the migration question as told (Yes or No) and counts it;
    Yes to Revert's own question; closes anything else"""

    def __init__(self):
        self.answer = "Yes"
        self.asked = 0
        self.reverts = 0
        self.other = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(50)

    def look(self):
        w = QtWidgets.QApplication.activeModalWidget()
        if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
            return
        if "migration" in w.text():
            self.asked += 1
            w.button(QtWidgets.QMessageBox.Yes if self.answer == "Yes"
                     else QtWidgets.QMessageBox.No).click()
            return
        if "discard all the changes" in w.text():
            self.reverts += 1
            w.button(QtWidgets.QMessageBox.Yes).click()
            return
        self.other.append(w.windowTitle())
        w.close()

    def stop(self):
        self.timer.stop()


def make(path):
    PARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Reverting")
    finally:
        PARAM.RemBool("ContentStringIds")
    box = doc.addObject("Part::Box", "Box")
    a = doc.addObject("Part::Box", "A")
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = FreeCAD.Vector(5, 5, 5)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = a
    cut.Tool = b
    doc.recompute()
    box.Shape = Part.makeBox(10, 10, 10)
    for obj in doc.Objects:
        obj.purgeTouched()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(20)


def state(doc):
    return {
        "touched": sorted(o.Name for o in doc.Objects if "Touched" in o.State),
        "pending": sorted(o.Name for o in doc.Objects if "MigrationPending" in o.State),
    }


def settle(doc, seconds=120):
    """Until nothing is being made, here or by the workers"""
    pool = FreeCAD.workerPool(doc)
    end = time.time() + seconds
    quiet = 0
    while time.time() < end and quiet < 20:
        pump(5)
        quiet = 0 if (pool.recomputing() or doc.Recomputing) else quiet + 1
    pump(20)


def refreshAction():
    try:
        acts = FreeCADGui.Command.get("Std_Refresh").getAction()
        if acts:
            return acts[0]
    except Exception:
        pass
    for a in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
        if a.objectName() == "Std_Refresh":
            return a
    return None


def progressBar():
    for bar in FreeCADGui.getMainWindow().findChildren(QtWidgets.QProgressBar):
        if bar.metaObject().className() == "Gui::ProgressBar":
            return bar
    return None


def revert(doc, boxes):
    """Std_Revert as the user runs it; refused while a load still runs (it
    alters the document), so tried again each second until its own question
    has been answered"""
    before = boxes.reverts
    end = time.time() + 60
    while time.time() < end and boxes.reverts == before:
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)
        FreeCADGui.runCommand("Std_Revert")
        tried = time.time()
        while time.time() - tried < 1.0 and boxes.reverts == before:
            pump(5)
    LOADS.append(time.time())
    return boxes.reverts > before


def holds_run_out():
    """until the hold timer of every earlier load has fired (with half a second
    to spare), so that none of them starts the next load's drain early"""
    end = (LOADS[-1] if LOADS else time.time()) + HOLD_MS / 1000.0 + 0.5
    while time.time() < end:
        pump(5)


def run():
    warn = PARAM.GetBool("WarnRecomputeOnRestore", True)
    boxes = Boxes()
    try:
        PARAM.SetBool("WarnRecomputeOnRestore", True)
        VIEW.SetInt("TestDrainHoldMS", HOLD_MS)
        path = os.path.join(OUT, "reverting.TStd")
        make(path)

        # The open: asked, Yes, made
        doc = FreeCAD.openDocument(path)
        LOADS.append(time.time())
        settle(doc)
        got = state(doc)
        check("open: the migration question comes", boxes.asked == 1, boxes.asked)
        check("open: Yes makes it, nothing left marked",
              not got["pending"] and not got["touched"], got)

        # Revert, Yes: asked again, made
        reverted = revert(doc, boxes)
        settle(doc)
        got = state(doc)
        check("revert: Std_Revert ran", reverted, boxes.reverts)
        check("revert: the migration question comes again", boxes.asked == 2, boxes.asked)
        check("revert: Yes makes it, nothing left marked",
              not got["pending"] and not got["touched"], got)

        # Revert, No: marked, Refresh grey while loading, saying why; lit
        # again by itself; then it makes it
        boxes.answer = "No"
        asked = boxes.asked
        holds_run_out()
        reverted = revert(doc, boxes)
        action = refreshAction()
        # The grey window is the load's: sampled from when the document says
        # it is loading. Sampled from the revert's return, a load not begun
        # within half a second found Refresh lit, and the loop ended there
        # with no grey sample at all (register 525: alone on a quiet box,
        # 1 run in 3 and 1 in 5)
        loaded = FreeCAD.getDocument(doc.Name)
        began = time.time()
        while not loaded.Loading and time.time() - began < 10:
            pump(1)
        note("INFO revert, No: Document.Loading %s after %.2f s" % (
            loaded.Loading, time.time() - began))
        samples = []
        t0 = time.time()
        while time.time() - t0 < 30:
            bar = progressBar()
            samples.append((round(time.time() - t0, 2), action.isEnabled() if action else None,
                            action.toolTip() if action else "",
                            bool(bar and bar.isVisible()),
                            bar.format() if bar and bar.isVisible() else ""))
            if action is not None and action.isEnabled() and time.time() - t0 > 0.5:
                break
            pump(5)
        got = state(doc)
        check("revert, No: the question came and the objects stay marked",
              reverted and boxes.asked == asked + 1 and got["pending"], (boxes.asked, got))
        grey = [s for s in samples if s[1] is False]
        loading = [s for s in grey if "loading" in s[2]]
        check("revert, No: while the document loads, Refresh is grey and its tool tip "
              "says why",
              len(grey) >= 3 and len(loading) >= len(grey) - 1,
              (len(samples), len(grey), len(loading),
               [(s[0], s[1], s[2][:60]) for s in (grey or samples)[:3]]))
        check("revert, No: Refresh is lit again with nothing but the event loop running",
              samples and samples[-1][1] is True, samples[-1:] if samples else None)
        check("revert, No: lit, its tool tip is its own again",
              samples and "loading" not in samples[-1][2], samples[-1:] if samples else None)
        shown = [s for s in grey if s[3]]
        note("INFO the progress bar during the grey window: shown in %d of %d grey samples%s"
             % (len(shown), len(grey),
                (", e.g. %r" % shown[0][4]) if shown else ""))
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)
        FreeCADGui.runCommand("Std_Refresh")
        settle(doc)
        got = state(doc)
        check("revert, No, then Refresh: it makes it, nothing left marked",
              not got["pending"] and not got["touched"], got)
        if boxes.other:
            note("INFO other boxes: %s" % boxes.other)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        boxes.stop()
        VIEW.RemInt("TestDrainHoldMS")
        PARAM.SetBool("WarnRecomputeOnRestore", warn)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
