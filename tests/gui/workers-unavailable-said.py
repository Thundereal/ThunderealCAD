"""A session without worker processes says so, once (docs/WorkerProcess.md
sec 89).

A recompute asked of the workers -- Std_Refresh -- when no worker can be
had was done in the process and said nowhere: the refusal went to the log
at FC_LOG. The commonest cause was a socket path too long for sun_path (a
deep TMPDIR); here the worker program is one that is not there
(Workers/Command), which fails the same start the same way. Claims:
  - the recompute is still done, here;
  - the status bar says "Worker processes are not available, so their work
    is done in this process: <reason>", the reason naming the program --
    and still says it once the work is over: the progress bar clears the
    status message as it ends, which wiped one said during the work;
  - the pool says it is not available, and why;
  - a second recompute the same way does not say it again: once a session.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
SAID = "Worker processes are not available"
MISSING = os.path.join(OUT, "no-such-program", "ThunderealCmd")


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


def status_texts():
    """What the status bar's labels say"""
    bar = FreeCADGui.getMainWindow().statusBar()
    return [l.text() for l in bar.findChildren(QtWidgets.QLabel) if l.text()]


MESSAGES = []


def said():
    return [t for t in status_texts() if SAID in t]


def sent():
    return [m for m in MESSAGES if SAID in m]


def clear_status():
    FreeCADGui.getMainWindow().showMessage("", 1)
    pump(0.2)


def loaded(doc, seconds=120):
    end = time.time() + seconds
    while (doc.Restoring or doc.LiveImport) and time.time() < end:
        pump(0.05)
    return not doc.Restoring and not doc.LiveImport


def run():
    try:
        WORKERS.RemBool("RecomputeCommand")
        WORKERS.SetString("Command", MISSING)
        doc = FreeCAD.newDocument("Unavailable")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        # Saved and opened again, as a document a worker would be given
        path = os.path.join(OUT, "Unavailable.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(0.3)
        doc = FreeCAD.openDocument(path)
        check("loaded before it is edited", loaded(doc))
        box = doc.Box
        clear_status()
        FreeCADGui.getMainWindow().statusBar().messageChanged.connect(MESSAGES.append)
        check("nothing said before", said() == [] and sent() == [], status_texts())

        box.Length = 7
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.runCommand("Std_Refresh")
        pump(2.0)
        check("the recompute is done, here",
              "Touched" not in box.State and abs(box.Shape.BoundBox.XLength - 7) < 1e-9,
              (box.State, box.Shape.BoundBox))
        check("the status bar says the workers are not available", len(sent()) == 1,
              MESSAGES)
        texts = said()
        check("... and still says it once the work is over", len(texts) == 1,
              (status_texts(), MESSAGES))
        check("... and why: the program that is not there",
              bool(texts) and "cannot start" in texts[0] and "no-such-program" in texts[0],
              texts)
        info = FreeCAD.workerPool(doc).info()
        check("the pool says it is not available, and why",
              info["Available"] is False and "cannot start" in info["Reason"],
              (info["Available"], info["Reason"]))

        clear_status()
        box.Length = 8
        FreeCADGui.runCommand("Std_Refresh")
        pump(2.0)
        check("a second recompute is done here too",
              "Touched" not in box.State and abs(box.Shape.BoundBox.XLength - 8) < 1e-9,
              (box.State, box.Shape.BoundBox))
        check("... and not said again: once a session", said() == [] and len(sent()) == 1,
              (status_texts(), MESSAGES))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemString("Command")
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
