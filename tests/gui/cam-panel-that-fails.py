# SPDX-License-Identifier: LGPL-2.1-or-later
"""A CAM operation's panel opens whatever is selected, and one that cannot leaves nothing (1531).

Engrave with the job itself selected asked the job's empty shape for its volume. The
panel was gone, the operation stayed without having been set up, and the panel that was
gone went on watching the selection, so that each click after it was an error, with
every other operation's panel too.

Claims:
  - with the job selected each operation that has a tool opens its panel, with nothing
    picked, and a click on the job in it is no error; Cancel takes the operation back,
    with its step;
  - an operation whose panel fails, as it is made or as it is filled, is not left in the
    document, nor its step; nobody watches the selection, everything can be selected,
    and nothing is edited;
  - an operation that is there already stays, if its panel fails, as it was;
  - the next panel opens and closes as ever;
  - the same for a job's panel that fails.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)

# those that need another tool than a new job has are not made at all
OPERATIONS = ("Adaptive", "Custom", "Deburr", "Drilling", "Engrave", "Helix", "MillFace",
              "MillFacing", "Pocket3D", "Pocket_Shape", "Profile", "Slot", "Tapping")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def cancel():
    which = QtWidgets.QDialogButtonBox.Cancel
    for box in QtWidgets.QApplication.allWidgets():
        if isinstance(box, QtWidgets.QDialogButtonBox) and box.isVisible() and box.button(which):
            box.button(which).click()
            break
    settle()


def select(obj, *subs):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj.Document.Name, obj.Name, *subs)
    settle(0.1)


def errors(clear=False):
    """What the report view has of errors"""
    # a line of its own: one that comes again is only counted, and shown later
    FreeCAD.Console.PrintMessage("--- %f\n" % time.monotonic())
    settle(0.1)
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if view.metaObject().className() == "Gui::DockWnd::ReportOutput":
            if clear:
                view.clear()
            return " / ".join(x for x in view.toPlainText().splitlines() if "Error" in x)
    raise RuntimeError("no report view")


class Failing:
    """While in it, the function of the class fails, and counts how often it is asked"""

    def __init__(self, cls, name):
        self.cls, self.name, self.asked = cls, name, 0

    def __enter__(self):
        self.own = self.name in vars(self.cls)
        self.was = getattr(self.cls, self.name)

        def fail(*args, **kwds):
            self.asked += 1
            raise RuntimeError("fails for the test")

        setattr(self.cls, self.name, fail)
        return self

    def __exit__(self, *args):
        if self.own:
            setattr(self.cls, self.name, self.was)
        else:
            delattr(self.cls, self.name)


HEARD = []


def listen(cls):
    """Notes each selection a panel of this class hears of; from before it is opened, for
    its functions are asked for once, as it begins to watch"""
    def heard_by(was):
        def hear(self, *args):
            HEARD.append(cls.__module__)
            return was(self, *args)
        return hear

    for name in ("addSelection", "setSelection", "clearSelection"):
        if hasattr(cls, name):
            setattr(cls, name, heard_by(getattr(cls, name)))


def watched(doc):
    """If a panel hears of a click on the box, and if its corner can be selected"""
    HEARD.clear()
    select(doc.Box)
    select(doc.Box, "Vertex1")
    subs = FreeCADGui.Selection.getSelectionEx()
    FreeCADGui.Selection.clearSelection()
    return bool(HEARD), bool(subs) and list(subs[0].SubElementNames) == ["Vertex1"]


def nothing_left(name, doc):
    check(name + ": no panel, and nothing is edited",
          not FreeCADGui.Control.activeDialog()
          and FreeCADGui.getDocument(doc.Name).getInEdit() is None,
          (FreeCADGui.Control.activeDialog(), FreeCADGui.getDocument(doc.Name).getInEdit()))
    check(name + ": nobody watches the selection, and all can be selected",
          watched(doc) == (False, True), watched(doc))


def new_job():
    import Path.Main.Gui.Job as JobGui
    import Path.Main.Job as Job

    doc = FreeCAD.newDocument("Failing")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = Job.Create("Job", [box], None)
    job.ViewObject.Proxy = JobGui.ViewProvider(job.ViewObject)
    job.ViewObject.Proxy.deleteOnReject = False
    doc.recompute()
    settle()
    doc.clearUndos()
    return doc, job


def operations(doc, job):
    import Path.Op.Gui.Engrave as Engrave

    kept = [o.Name for o in doc.Objects]

    def made():
        return [o for o in doc.Objects if o.Name not in kept]

    def create(kind):
        select(job)
        FreeCADGui.runCommand("CAM_" + kind)
        settle()
        return made()

    for kind in OPERATIONS:
        new = create(kind)
        name = kind + " with the job selected"
        check(name + ": it opens its panel", len(new) == 1 and FreeCADGui.Control.activeDialog(),
              [o.Name for o in new])
        if new:
            check(name + ": nothing is picked",
                  not getattr(new[0], "Base", None) and not getattr(new[0], "BaseShapes", None),
                  getattr(new[0], "Base", None))
            check(name + ": setup, its panel hears of a selection", watched(doc)[0])
            errors(clear=True)
            select(job)
            select(doc.Box)
            check(name + ": a click on the job in it is no error", errors() == "", errors())
        cancel()
        check(name + ": Cancel takes it back with its step",
              made() == [] and doc.UndoNames == [], (made(), doc.UndoNames))
        nothing_left(name + ", after it", doc)
        for o in made():
            doc.removeObject(o.Name)
        doc.clearUndos()

    for cls, method, when in ((Engrave.TaskPanelOpPage, "initPage", "as it is made"),
                              (Engrave.TaskPanelOpPage, "setFields", "as it is filled")):
        name = "a new operation, its panel fails " + when
        shown = [o.Name for o in doc.Objects if o.ViewObject.Visibility]
        with Failing(cls, method) as failing:
            new = create("Engrave")
        check(name + ": setup, it failed", failing.asked > 0)
        check(name + ": it is not left, nor its step", new == [] and doc.UndoNames == [],
              ([o.Name for o in new], doc.UndoNames))
        nothing_left(name, doc)
        check(name + ": what was shown is", shown == [
            o.Name for o in doc.Objects if o.ViewObject.Visibility], shown)
        for o in made():
            doc.removeObject(o.Name)
        doc.clearUndos()

        op = create("Engrave")[0]
        for box in QtWidgets.QApplication.allWidgets():
            if isinstance(box, QtWidgets.QDialogButtonBox) and box.isVisible():
                box.button(QtWidgets.QDialogButtonBox.Ok).click()
                break
        settle()
        name = "an operation that is there, its panel fails " + when
        steps, shows = doc.UndoNames, op.ViewObject.Visibility
        with Failing(cls, method) as failing:
            FreeCADGui.ActiveDocument.setEdit(op.Name)
            settle()
        check(name + ": setup, it failed", failing.asked > 0)
        check(name + ": it stays, and shows as it did",
              made() == [op] and op.ViewObject.Visibility == shows, [o.Name for o in made()])
        check(name + ": no step is made", doc.UndoNames == steps, (steps, doc.UndoNames))
        nothing_left(name, doc)
        FreeCADGui.ActiveDocument.setEdit(op.Name)
        settle()
        check(name + ": the next time it opens", bool(FreeCADGui.Control.activeDialog())
              and FreeCADGui.ActiveDocument.getInEdit() is not None)
        cancel()
        check(name + ": and stays on Cancel", made() == [op], [o.Name for o in made()])
        nothing_left(name + ", the next time", doc)
        for o in made():
            doc.removeObject(o.Name)
        doc.clearUndos()


def job_panel(doc, job):
    import Path.Main.Gui.Job as JobGui

    name = "a job, its panel fails"
    with Failing(JobGui.TaskPanel, "setFields") as failing:
        FreeCADGui.ActiveDocument.setEdit(job.Name)
        settle()
    check(name + ": setup, it failed", failing.asked > 0)
    check(name + ": it stays, without a step", doc.getObject("Job") and doc.UndoNames == [],
          doc.UndoNames)
    nothing_left(name, doc)
    FreeCADGui.ActiveDocument.setEdit(job.Name)
    settle()
    check(name + ": the next time it opens", bool(FreeCADGui.Control.activeDialog()))
    cancel()
    check(name + ": and stays on Cancel", doc.getObject("Job") is not None)
    nothing_left(name + ", the next time", doc)


def run():
    try:
        FreeCADGui.activateWorkbench("CAMWorkbench")
        settle(1.0)
        import Path.Main.Gui.Job as JobGui
        import Path.Op.Gui.Base as Base

        listen(Base.TaskPanel)
        listen(JobGui.TaskPanel)
        doc, job = new_job()
        operations(doc, job)
        job_panel(doc, job)
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
