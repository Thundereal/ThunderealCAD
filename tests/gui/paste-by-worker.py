"""What a paste brought goes to a worker when it is long, or may crash (1003).

A paste makes what it pasted (GuiPasteMakesWhatItPasted). Made always in the
window's own process, a pasted object that takes long blocked the window, and
a copy of one that crashes a worker would have taken the program down: the
recompute would have gone around the workers, which are there for both. The
paste ends as an edit does (docs/WorkerProcess.md sec 28, 34): what it brought
is expected to take what its originals took, and is risky where one of them
crashed a worker; long or risky, the step of the paste is committed and the
pasted objects alone are handed to a worker; short, they are made here.

Claims, Part objects whose execute() says which process ran it and makes a
shape (a copy of an object with no shape comes whole and waits for nothing):
  - one that took 1 s when last made, copied and pasted: the paste is back at
    once, a recompute is with a worker, the copy is there and marked; then it
    is made, by a worker's process; one undo step; undone, it is gone;
  - pasted again and undone while the worker makes it: the copy is gone, the
    job dropped, and nothing comes of it later;
  - one that took no time: made here at once, no job;
  - RecomputeEdits off: the slow one's copy is made here;
  - a copy of one that crashed a worker: not executed in this process, the
    paste stands and the program with it;
  - a slow one duplicated: a worker's;
  - pasted with a group selected: under the group, made;
  - a body copied and pasted: the body and its feature are made.
Not driven here: the tree's drop with copy. The tree refuses a drop event
that no drag of its own began (TreeWidget::dropEvent's own check).

The copy goes through the system clipboard: offscreen, where Qt's clipboard
is the process's own. Nothing here reads pixels.
"""
# gui-test: offscreen
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import TestWorkerPool

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
ME = os.getpid()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def sweep():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is None:
        return
    text = w.text() if isinstance(w, QtWidgets.QMessageBox) else ""
    note("INFO a box: %s | %s | %s" % (w.metaObject().className(), w.windowTitle(),
                                       text.replace("\n", " ")))
    if w.metaObject().className() == "Gui::DlgObjectSelection":
        w.accept()   # what a body depends on goes with it
        return
    w.close()


def waits(o):
    return "Touched" in o.State or "MigrationPending" in o.State or o.MustExecute


def said(objs):
    return [(o.Name, list(o.State), getattr(o, "Result", None), getattr(o, "MadeBy", None))
            for o in objs]


def ran_here(o):
    """How often this process executed the object"""
    return TestWorkerPool._executions.get(o.Name, 0)


def counted(doc, name, sleep=0.0, value=1):
    obj = doc.addObject("Part::FeaturePython", name)
    TestWorkerPool._CountedShape(obj)
    obj.Sleep = sleep
    obj.Input = value
    return obj


def select(doc, picked):
    FreeCADGui.setActiveDocument(doc.Name)
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.Selection.clearSelection()
    for n in picked:
        FreeCADGui.Selection.addSelection(doc.getObject(n))
    pump(0.3)


def by_command(doc, picked, command="Std_Paste", onto=None):
    """What the command adds, and the seconds it took to come back"""
    select(doc, picked)
    had = set(o.Name for o in doc.Objects)
    if command == "Std_Paste":
        FreeCADGui.runCommand("Std_Copy")
        pump(0.3)
        if onto is not None:
            select(doc, [onto])
    began = time.time()
    FreeCADGui.runCommand(command)
    took = time.time() - began
    return [o for o in doc.Objects if o.Name not in had], took


def worker_done(pool, seconds=60):
    end = time.time() + seconds
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    pump(0.3)
    return not pool.recomputing()


def slow_and_quick():
    doc = FreeCAD.newDocument("PasteByWorker")
    doc.UndoMode = 1
    slow = counted(doc, "Slow", 1.0)
    quick = counted(doc, "Quick")
    doc.recompute()   # each made once here: what they take is known
    pool = FreeCAD.workerPool(doc)
    check("precondition: both made here first", slow.Result == 2 and slow.MadeBy == ME
          and quick.MadeBy == ME, said([slow, quick]))
    undos = list(doc.UndoNames)

    new, took = by_command(doc, ["Slow"])
    if check("the slow one pasted: one object is added", len(new) == 1, said(new)):
        copy = new[0]
        check("... the paste came back at once", took < 0.5, took)
        check("... its recompute is with a worker", pool.recomputing(), pool.recomputeInfo())
        check("... the copy is there, marked, not made here", waits(copy)
              and ran_here(copy) == 0, (said([copy]), ran_here(copy)))
        check("the worker's result comes", worker_done(pool), pool.recomputeInfo())
        check("... the copy is made, by a worker's process",
              copy.Result == 2 and copy.MadeBy not in (0, ME) and not waits(copy)
              and ran_here(copy) == 0, (said([copy]), ran_here(copy)))
        check("... the original was not made again", ran_here(slow) == 1 and not waits(slow),
              (said([slow]), ran_here(slow)))
        steps = [n for n in doc.UndoNames if n not in undos]
        check("... one undo step for the paste", len(doc.UndoNames) == len(undos) + 1,
              (undos, doc.UndoNames, steps))
        name = copy.Name
        doc.undo()
        pump(0.3)
        check("... undone, the copy is gone", doc.getObject(name) is None,
              [o.Name for o in doc.Objects])

    started = pool.recomputeInfo()["Started"]
    new, took = by_command(doc, ["Slow"])
    if check("pasted again: one object, a job for it", len(new) == 1
             and pool.recomputeInfo()["Started"] == started + 1,
             (said(new), started, pool.recomputeInfo()["Started"])):
        name = new[0].Name
        check("... the worker is at it", pool.recomputing(), pool.recomputeInfo())
        doc.undo()
        pump(0.5)
        check("undone while the worker makes it: the copy is gone",
              doc.getObject(name) is None, [o.Name for o in doc.Objects])
        gone = worker_done(pool, 20)
        pump(2.0)
        check("... the job is dropped, and nothing comes of it",
              gone and doc.getObject(name) is None and not [o for o in doc.Objects if waits(o)],
              (pool.recomputeInfo(), said(doc.Objects)))

    started = pool.recomputeInfo()["Started"]
    new, took = by_command(doc, ["Quick"])
    check("the quick one pasted: made here at once, no job",
          len(new) == 1 and ran_here(new[0]) == 1 and not waits(new[0])
          and pool.recomputeInfo()["Started"] == started and not pool.recomputing(),
          (said(new), took, started, pool.recomputeInfo()["Started"]))

    started = pool.recomputeInfo()["Started"]
    new, took = by_command(doc, ["Slow"], "Std_DuplicateSelection")
    if check("the slow one duplicated: one object, a worker's", len(new) == 1 and took < 0.5
             and pool.recomputeInfo()["Started"] == started + 1,
             (said(new), took, started, pool.recomputeInfo()["Started"])):
        worker_done(pool)
        check("... made by a worker's process", new[0].MadeBy not in (0, ME)
              and not waits(new[0]) and ran_here(new[0]) == 0, (said(new), ran_here(new[0])))

    WORKERS.SetBool("RecomputeEdits", False)
    try:
        new, took = by_command(doc, ["Slow"])
        check("RecomputeEdits off: the slow one's copy is made here",
              len(new) == 1 and ran_here(new[0]) == 1 and took >= 1.0
              and not pool.recomputing() and not waits(new[0]), (said(new), took))
    finally:
        WORKERS.RemBool("RecomputeEdits")
    FreeCAD.closeDocument(doc.Name)


def crashed_before():
    doc = FreeCAD.newDocument("PasteOfCrashed")
    doc.UndoMode = 1
    crash = doc.addObject("App::FeaturePython", "Crash")
    TestWorkerPool._Crashing(crash)
    pool = FreeCAD.workerPool(doc)
    TestWorkerPool._executions.pop("crashed here", None)
    handed = pool.recompute()
    waited = pool.waitRecompute(120)
    info = pool.recomputeInfo()
    if not check("precondition: its recompute crashed a worker", handed and waited
                 and info["Crashed"] == ["Crash"], info):
        FreeCAD.closeDocument(doc.Name)
        return
    here = TestWorkerPool._executions.get("crashed here", 0)
    new, took = by_command(doc, ["Crash"])
    pump(0.5)
    worker_done(pool, 120)
    pump(1.0)
    check("a copy of one that crashed a worker: the paste stands, one object", len(new) == 1,
          said(new))
    check("... it was not executed in this process",
          TestWorkerPool._executions.get("crashed here", 0) == here
          and all(ran_here(o) == 0 for o in new),
          (here, TestWorkerPool._executions.get("crashed here", 0), said(new)))
    note("INFO a copy of one that crashed a worker: %s; the recompute %s" % (
        said(new), pool.recomputeInfo()))
    FreeCAD.closeDocument(doc.Name)


def into_a_group():
    import Part  # noqa: F401
    doc = FreeCAD.newDocument("PasteIntoGroup")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    doc.recompute()
    pool = FreeCAD.workerPool(doc)
    started = pool.recomputeInfo()["Started"]
    new, took = by_command(doc, ["Box"], onto="Group")
    pump(0.5)
    worker_done(pool)
    note("INFO pasted with a group selected: back in %.2f s, jobs %d" % (
        took, pool.recomputeInfo()["Started"] - started))
    check("pasted with a group selected: one box, under the group",
          len(new) == 1 and new[0] in group.Group, (said(new), [o.Name for o in group.Group]))
    # the group is the user's and not the paste's to make: touched by what
    # was put in it, as before
    check("... made, with its names; the box copied from as it was",
          len(new) == 1 and new[0].Shape.ElementMapSize > 0 and not waits(new[0])
          and not waits(box), [(o.Name, list(o.State)) for o in doc.Objects])
    FreeCAD.closeDocument(doc.Name)


def a_body():
    doc = FreeCAD.newDocument("PasteOfBody")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    feat = body.newObject("PartDesign::AdditiveBox", "PBox")
    doc.recompute()
    check("precondition: a body with a box in it, made", not waits(body) and not waits(feat)
          and feat.Shape.Volume > 0, [(o.Name, list(o.State)) for o in doc.Objects])
    had = set(o.Name for o in doc.Objects)
    select(doc, ["Body"])
    FreeCADGui.runCommand("Std_Copy")
    pump(0.3)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Std_Paste")
    pump(1.0)
    pool = FreeCAD.workerPool(doc)
    worker_done(pool)
    new = [o for o in doc.Objects if o.Name not in had]
    note("INFO a body pasted: jobs %d" % pool.recomputeInfo()["Started"])
    bodies = [o for o in new if o.TypeId == "PartDesign::Body"]
    boxes = [o for o in new if o.TypeId == "PartDesign::AdditiveBox"]
    if check("a body copied and pasted: a body and its box are added", bodies and boxes,
             [(o.Name, o.TypeId) for o in new]):
        check("... both made, the box in the body, with its names",
              not [o.Name for o in new if waits(o)] and boxes[0] in bodies[0].Group
              and boxes[0].Shape.ElementMapSize > 0 and bodies[0].Shape.Volume > 0,
              [(o.Name, list(o.State)) for o in new])
        check("... the body copied from is as it was", not waits(body) and not waits(feat),
              [(o.Name, list(o.State)) for o in (body, feat)])
    FreeCAD.closeDocument(doc.Name)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        WORKERS.RemBool("RecomputeEdits")
        for case in (slow_and_quick, crashed_before, into_a_group, a_body):
            try:
                case()
            except Exception:
                check("%s ran" % case.__name__, False,
                      traceback.format_exc().replace("\n", " | "))
                for n in list(FreeCAD.listDocuments()):
                    FreeCAD.closeDocument(n)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeEdits")
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


timer = QtCore.QTimer()
timer.timeout.connect(sweep)
timer.start(300)
QtCore.QTimer.singleShot(3000, run)
