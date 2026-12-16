"""No Esc stops a recompute any more (register 567).

The user, 2026-12-16: "esc no longer cancels". Before, Esc during a
recompute asked "Do you really want to abort the operation?" -- the
progress bar's question for a recompute here, the worker progress's for one
with the workers -- and Yes stopped it. Stopping is Edit > Stop now
(stop-command.py).

The documents of stop-command.py. Claims:
  - Esc while a recompute with the workers runs: it runs on, and its result
    is put in; no question asked;
  - Esc while a recompute here runs: it runs to its end, nothing left
    marked; no question asked.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
HAD_ABORT = DOCP.GetBool("CanAbortRecompute", True)
ASKED = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def close_questions():
    """A question asked meanwhile is noted and answered No"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        ASKED.append(w.text())
        w.reject()


WATCH = QtCore.QTimer()
WATCH.setInterval(100)
WATCH.timeout.connect(close_questions)


def stop_cmd():
    return FreeCADGui.Command.get("Std_Stop")


def press_stop():
    w = QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow()
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_R,
                          QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier)


def stop_button():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QToolButton, "SB_StopButton")


def make_here():
    import Part  # noqa: F401
    doc = FreeCAD.newDocument("Here")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = 300
    box.Height = 10
    prev = box
    for i in range(120):
        c = doc.addObject("Part::Cut", "Step%02d" % i)
        c.Base = prev
        pin = doc.addObject("Part::Cylinder", "Pin%02d" % i)
        pin.Radius = 1
        pin.Height = 40
        pin.Placement.Base = FreeCAD.Vector(5 + (i % 30) * 9, 5 + (i // 30) * 9, -10)
        c.Tool = pin
        prev = c
    t = time.time()
    doc.recompute()
    return doc, box, prev, time.time() - t


def recompute_here(doc, box, during):
    """Box changed, recomputed here; `during` runs once it is underway.
    Answers the seconds it took and the steps left marked"""
    box.Height = box.Height.Value + 1
    t = time.time()

    def at():
        cmd = FreeCADGui.Command.get("Std_Stop")
        note("INFO at %.1f s into the recompute: Stop enabled %s" % (
            time.time() - t, cmd.isActive() if cmd else None))
        during()

    QtCore.QTimer.singleShot(800, at)
    try:
        doc.recompute()
    except BaseException as e:  # a stopped recompute raises FreeCADAbort
        note("INFO the recompute raised %s" % e)
    took = time.time() - t
    # what the next recompute has to do
    left = [o.Name for o in doc.Objects if "Touched" in o.State]
    if doc.mustExecute() and not left:
        left = ["(the document must recompute)"]
    return took, left


def press_esc():
    w = QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow()
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape)


def run():
    try:
        WATCH.start()
        DOCP.SetBool("CanAbortRecompute", True)
        import Part
        wdoc = FreeCAD.newDocument("Worker")
        plate = wdoc.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 300
        plate.Height = 10
        holes = wdoc.addObject("Part::Feature", "Holes")
        holes.Shape = Part.makeCompound([
            Part.makeCylinder(2, 30, FreeCAD.Vector(5 + 8 * i, 5 + 8 * j, -10))
            for i in range(36) for j in range(36)])
        cut = wdoc.addObject("Part::Cut", "Cut")
        cut.Base = plate
        cut.Tool = holes
        wdoc.recompute()
        pool = FreeCAD.workerPool(wdoc)
        plate.Height = 12
        before = pool.recomputeInfo()
        FreeCADGui.runCommand("Std_Refresh")
        pump(0.3)
        running = pool.recomputing()
        press_esc()
        end = time.time() + 60
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        pump(0.5)
        info = pool.recomputeInfo()
        check("Esc while a recompute with the workers runs: it runs on, its result put in",
              running and info["Applied"] == before["Applied"] + 1
              and info["Cancelled"] == before["Cancelled"], (running, info))
        check("... the cut made, nothing left to recompute",
              not wdoc.mustExecute() and cut.isValid(), (plate.State, cut.State))
        check("... no question asked", not ASKED, ASKED)
        FreeCAD.closeDocument("Worker")

        doc, box, last, full = make_here()
        took, left = recompute_here(doc, box, press_esc)
        check("Esc while a recompute here runs: it runs to its end, nothing left marked",
              not left and took > 0.6 * full, (round(took, 1), round(full, 1), left[-3:]))
        check("... no question asked", not ASKED, ASKED)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WATCH.stop()
        DOCP.SetBool("CanAbortRecompute", HAD_ABORT)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
