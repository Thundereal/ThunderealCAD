"""A document with an object whose class is missing is recomputed by a worker.

Report 294, docs/WorkerProcess.md sec 93 as amended: a Python object whose
module this session cannot import (an addon not installed) sent every
recompute of its document to this process, where it is made no better than
in a worker -- by its base class, in both. Now the recompute goes to a
worker all the same.

A document that comes back wanting the migration (boxes and a cut naming
elements by counted ids), holding among them a Python feature whose module
is removed before the open. Opened twice, the migration prompt answered Yes
by a timer:
  - workers off: the reference;
  - workers on: the recompute is a worker's (Started 1, Applied 1, Unfit
    0, no "nor in a worker" reason), every object's State and isValid() the
    same as the reference, the missing class said once as a warning and no
    "recomputed in this process" said; the worker button's tooltip names
    no recompute made here.
Then, the module put back and the worker-made document saved and opened
again (the module loaded first, as its addon would be): the object's class
is there -- the worker's put-in kept what the
file says the object is.
"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
MODULE = "fc_unmade_gui_%d" % os.getpid()
KEPT = (
    "class Kept:\n"
    "    def __init__(self, obj):\n"
    "        obj.addProperty('App::PropertyInteger', 'Input')\n"
    "        obj.Proxy = self\n"
    "    def execute(self, obj):\n"
    "        pass\n"
    "    def dumps(self):\n"
    "        return None\n"
    "    def loads(self, state):\n"
    "        return None\n"
)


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
    """Answers Yes to the migration prompt; closes a recompute error box"""

    def __init__(self):
        self.asked = False
        self.answered = 0.0
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(100)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
                continue
            if "migration" in w.text():
                self.asked = True
                self.answered = time.time()
                w.button(QtWidgets.QMessageBox.Yes).click()
                return
            if "Failed to recompute" in w.text():
                w.close()
                return

    def stop(self):
        self.timer.stop()


class Heard:
    """The report view's warnings and messages while it is attached"""

    def __init__(self):
        self.lines = []
        FreeCAD.Console.AttachObserver(self.observe)

    def observe(self, notifier, message, level):
        if level in ("Warning", "Message", "Log"):
            self.lines.append((level, message.strip()))

    def stop(self):
        FreeCAD.Console.DetachObserver(self.observe)

    def count(self, text, level=None):
        return len([m for lv, m in self.lines if text in m and (level is None or lv == level)])


def make(folder):
    """The migrating document, its Python feature's module removed after"""
    source = os.path.join(folder, MODULE + ".py")
    with open(source, "w", encoding="utf-8") as f:
        f.write(KEPT)
    sys.path.insert(0, folder)
    path = os.path.join(folder, "unmade.FCStd")
    try:
        kept = __import__(MODULE)
        PARAM.SetBool("ContentStringIds", False)
        try:
            doc = FreeCAD.newDocument("Unmade")
        finally:
            PARAM.RemBool("ContentStringIds")
        box = doc.addObject("Part::Box", "Box")
        a = doc.addObject("Part::Box", "A")
        b = doc.addObject("Part::Box", "B")
        b.Placement.Base = FreeCAD.Vector(5, 5, 5)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base = a
        cut.Tool = b
        fillet = doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = cut
        fillet.Edges = [(1, 1.0, 1.0)]
        gone = doc.addObject("App::FeaturePython", "Gone")
        kept.Kept(gone)
        gone.Input = 7
        doc.recompute()
        box.Shape = Part.makeBox(10, 10, 10)
        for obj in doc.Objects:
            obj.purgeTouched()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(20)
    finally:
        sys.path.remove(folder)
        sys.modules.pop(MODULE, None)
    os.remove(source)
    shutil.rmtree(os.path.join(folder, "__pycache__"), True)
    importlib.invalidate_caches()
    return path


def state(doc):
    return {o.Name: [sorted(o.State), o.isValid()] for o in doc.Objects}


def tooltip():
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className() == "Gui::WorkerIndicator":
            return w.toolTip()
    return None


def opened(path, workers, seconds=180):
    WORKERS.SetBool("Enabled", workers)
    boxes = Boxes()
    heard = Heard()
    began = time.time()
    doc = FreeCAD.openDocument(path)
    pool = FreeCAD.workerPool(doc)
    end = time.time() + seconds
    quiet = 0
    while time.time() < end and quiet < 20:
        pump(10)
        quiet = 0 if (pool.recomputing() or doc.Recomputing) else quiet + 1
    pump(50)
    boxes.stop()
    heard.stop()
    # The counts of a document just opened: the migration recompute is
    # handed over inside openDocument(), so they are read as they stand
    info = pool.recomputeInfo()
    run = {
        "workers": workers,
        "asked": boxes.asked,
        "seconds": round(time.time() - (boxes.answered or began), 2),
        "started": info["Started"],
        "applied": info["Applied"],
        "unfit": info["Unfit"],
        "failed": info["Failed"],
        "reason": info["Reason"],
        "state": state(doc),
        "proxy": doc.getObject("Gone").Proxy is None,
        "missing": heard.count("its class is missing", "Warning"),
        "madeHere": heard.count("recomputed in this process"),
        "tooltip": tooltip(),
    }
    name = "run-%s.json" % ("on" if workers else "off")
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(run, f, indent=1)
    return doc, run


def run():
    folder = tempfile.mkdtemp(prefix="fc-unmade-gui-")
    had = WORKERS.GetBools()
    was = WORKERS.GetBool("Enabled", True)
    try:
        path = make(folder)
        doc, off = opened(path, False)
        FreeCAD.closeDocument(doc.Name)
        pump(20)
        doc, on = opened(path, True)
        note("INFO off: %s" % json.dumps({k: v for k, v in off.items() if k != "state"}))
        note("INFO on: %s" % json.dumps({k: v for k, v in on.items() if k != "state"}))
        check("the document asked for the migration, both times", off["asked"] and on["asked"])
        check("the class is missing here: the object has no Proxy", on["proxy"] and off["proxy"])
        check("workers off: made here, no worker started", off["started"] == 0, off["started"])
        check("workers on: the recompute is a worker's and put in",
              (on["started"], on["applied"], on["unfit"], on["failed"]) == (1, 1, 0, 0),
              (on["started"], on["applied"], on["unfit"], on["failed"], on["reason"]))
        check("workers on: no reason that it cannot be made in a worker",
              "nor in a worker" not in on["reason"], on["reason"])
        diff = {n: (off["state"].get(n), on["state"].get(n))
                for n in set(off["state"]) | set(on["state"])
                if off["state"].get(n) != on["state"].get(n)}
        check("every object's State and isValid() are as made here", not diff, diff)
        check("the missing class is said once, as a warning", on["missing"] == 1, on["missing"])
        check("no recompute is said to be made in this process", on["madeHere"] == 0,
              on["madeHere"])
        check("the worker button's tooltip names no recompute made here",
              on["tooltip"] is not None and "Last made in this process" not in on["tooltip"],
              on["tooltip"])
        # The module back, the worker-made document saved and opened again:
        # what the file says the object is, the put-in kept
        saved = os.path.join(folder, "after.FCStd")
        doc.saveAs(saved)
        FreeCAD.closeDocument(doc.Name)
        pump(20)
        with open(os.path.join(folder, MODULE + ".py"), "w", encoding="utf-8") as f:
            f.write(KEPT)
        importlib.invalidate_caches()
        sys.path.insert(0, folder)
        # Loaded first, as an addon's Init.py loads it: a restore imports
        # no module that is neither loaded nor under a Mod directory
        __import__(MODULE)
        WORKERS.SetBool("Enabled", False)
        boxes = Boxes()
        try:
            again = FreeCAD.openDocument(saved)
            pump(50)
            proxy = again.getObject("Gone").Proxy
            check("saved after the worker's put-in, the object's class comes back",
                  proxy is not None and type(proxy).__name__ == "Kept",
                  type(proxy).__name__)
            check("and its own value with it", again.getObject("Gone").Input == 7,
                  again.getObject("Gone").Input)
            FreeCAD.closeDocument(again.Name)
        finally:
            boxes.stop()
            sys.path.remove(folder)
            sys.modules.pop(MODULE, None)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if "Enabled" in had:
            WORKERS.SetBool("Enabled", was)
        else:
            WORKERS.RemBool("Enabled")
        for d in list(FreeCAD.listDocuments().values()):
            FreeCAD.closeDocument(d.Name)
        shutil.rmtree(folder, True)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
