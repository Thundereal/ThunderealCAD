"""Edit > Stop stops what computes, asking nothing (register 567).

The user, 2026-12-16: "agree ctrl+shift+r is good, ctrl+z cancel and undo,
esc no longer cancels". One command, Std_Stop, Ctrl+Shift+R by default, and
a stop button beside the progress bar.

Two documents. "Worker": a plate cut by 1296 holes, whose recompute after an
edit goes to the worker processes. "Here": a box cut by 120 pins one after
another, a recompute of many steps run here, on the GUI thread. Claims:
  - Std_Stop is in the Edit menu, its shortcut is Ctrl+Shift+R, and it is
    disabled with nothing being computed;
  - a recompute with the workers: Stop is enabled, and run it stops it --
    the worker job counted cancelled, nothing put in, the cut left marked
    for the next recompute, no question asked;
  - a recompute here: its key, pressed while it runs, stops it -- it returns
    well before its full time, with the last cuts left marked, and no
    question asked;
  - the same with the stop button beside the progress bar, clicked while
    it runs;
  - with the preference "Allow stopping a recompute" off, the key does not
    stop a recompute here: it runs to its end.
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
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QToolButton, "stopButton")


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


RAISED = []


def recompute_here(doc, box, during):
    """Box changed, recomputed here; `during` runs once it is underway.
    Answers the seconds it took and the steps left marked; RAISED holds
    whether the recompute was stopped (it raises FreeCADAbort)"""
    RAISED[:] = [False]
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
        RAISED[:] = [True]
        note("INFO the recompute raised %s" % e)
    took = time.time() - t
    # what the next recompute has to do
    left = [o.Name for o in doc.Objects if "Touched" in o.State]
    if doc.mustExecute() and not left:
        left = ["(the document must recompute)"]
    return took, left


def run():
    try:
        WATCH.start()
        DOCP.SetBool("CanAbortRecompute", True)
        cmd = stop_cmd()
        check("Std_Stop's shortcut is Ctrl+Shift+R", cmd.getShortcut() == "Ctrl+Shift+R",
              cmd.getShortcut())
        edit = [a for a in FreeCADGui.getMainWindow().menuBar().actions()
                if a.text().replace("&", "") == "Edit"]
        names = [a.objectName() for a in edit[0].menu().actions()] if edit else []
        check("Std_Stop is in the Edit menu", "Std_Stop" in names, names[:14])
        check("Stop is disabled with nothing being computed", not cmd.isActive())

        # --- with the workers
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
        active = stop_cmd().isActive()
        FreeCADGui.runCommand("Std_Stop")
        end = time.time() + 60
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        pump(0.5)
        info = pool.recomputeInfo()
        check("a recompute with the workers: Stop is enabled while it runs", running and active,
              (running, active))
        check("... and stops it: cancelled, nothing put in",
              info["Cancelled"] == before["Cancelled"] + 1
              and info["Applied"] == before["Applied"], info)
        check("... the edit left for the next recompute",
              wdoc.mustExecute() and "Touched" in plate.State, (plate.State, cut.State))
        check("... no question asked", not ASKED, ASKED)
        FreeCAD.closeDocument("Worker")

        # --- here
        doc, box, last, full = make_here()
        note("INFO a recompute here takes %.1f s" % full)
        took, left = recompute_here(doc, box, press_stop)
        check("a recompute here: its key pressed while it runs stops it, well before its "
              "full time", took < 0.6 * full, (round(took, 1), round(full, 1)))
        check("... what it did not reach left for the next recompute", len(left) > 0, left[-3:])
        check("... no question asked", not ASKED, ASKED)
        doc.recompute()

        def click():
            b = stop_button()
            note("INFO the stop button: %s, shown %s" % (
                "found" if b is not None else "not found", b is not None and b.isVisible()))
            if b is not None:
                QtTest.QTest.mouseClick(b, QtCore.Qt.LeftButton)

        took, left = recompute_here(doc, box, click)
        check("the stop button, clicked while it runs, stops it too",
              took < 0.6 * full and len(left) > 0, (round(took, 1), left[-3:]))
        check("... no question asked", not ASKED, ASKED)
        doc.recompute()

        DOCP.SetBool("CanAbortRecompute", False)
        took, left = recompute_here(doc, box, press_stop)
        # judged by what it leaves, not by its time: the first recompute,
        # which `full` is, is a cold one (on a loaded machine 37.6 s against
        # this one's 19.8 s, 567's Windows leg)
        check("with stopping a recompute not allowed, the key does not stop it: it runs to "
              "its end, nothing left marked, not stopped",
              not left and not RAISED[0], (round(took, 1), left[-3:], RAISED[0]))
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
