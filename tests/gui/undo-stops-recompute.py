"""Ctrl+Z while a recompute runs stops it and undoes the change (567).

The user, 2026-12-16: "ctrl+z cancel and undo". Before, Ctrl+Z during a
recompute here went nowhere -- the progress bar's input filter swallows
every key while the recompute holds the GUI thread -- and the recompute ran
to its end. With the workers it was already so: the undo changes the design,
and the job made from the state before is dropped.

The documents of stop-command.py; each change in its own undo step. Claims:
  - a recompute here after a change of Height, Ctrl+Z pressed twice while it
    runs (one press after the other, before it comes to its next step): it stops well before its full time, and once it has returned the
    change of Height is undone -- one undo, the change of Width before it
    kept;
  - a recompute with the workers after a change of Height, Ctrl+Z while it
    runs: the job cancelled, the change undone.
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


def press_undo():
    w = QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow()
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def changed(doc, obj, prop, value):
    doc.openTransaction(prop)
    setattr(obj, prop, value)
    doc.commitTransaction()


def run():
    try:
        WATCH.start()
        DOCP.SetBool("CanAbortRecompute", True)
        doc, box, last, full = make_here()
        doc.UndoMode = 1
        changed(doc, box, "Width", 310)
        doc.recompute()
        changed(doc, box, "Height", 13)
        # both while it runs: the second before it has come to a step
        QtCore.QTimer.singleShot(800, lambda: (press_undo(), press_undo()))
        t = time.time()
        try:
            doc.recompute()
        except BaseException as e:  # a stopped recompute raises FreeCADAbort
            note("INFO the recompute raised %s" % e)
        took = time.time() - t
        pump(1.5)
        check("Ctrl+Z twice in a recompute here: it stops well before its full time",
              took < 0.6 * full, (round(took, 1), round(full, 1)))
        check("... and once it has returned, the change of Height is undone",
              box.Height.Value == 10, box.Height.Value)
        check("... one undo: the change of Width before it kept",
              box.Width.Value == 310 and list(doc.RedoNames) == ["Height"],
              (box.Width.Value, list(doc.RedoNames), list(doc.UndoNames)[:3]))
        check("... no question asked", not ASKED, ASKED)
        FreeCAD.closeDocument(doc.Name)

        import Part
        wdoc = FreeCAD.newDocument("Worker")
        wdoc.UndoMode = 1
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
        changed(wdoc, plate, "Height", 12)
        before = pool.recomputeInfo()
        FreeCADGui.runCommand("Std_Refresh")
        pump(0.3)
        running = pool.recomputing()
        press_undo()
        end = time.time() + 60
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        pump(0.5)
        info = pool.recomputeInfo()
        check("Ctrl+Z in a recompute with the workers: the job cancelled",
              running and info["Cancelled"] == before["Cancelled"] + 1, (running, info))
        check("... and the change undone", plate.Height.Value == 10
              and list(wdoc.RedoNames) == ["Height"], (plate.Height.Value, list(wdoc.RedoNames)))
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
