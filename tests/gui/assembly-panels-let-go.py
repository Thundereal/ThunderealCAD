"""The Assembly task panels give back their selection observer however they
close.

Six panels -- contact set, flexible body, load (and the bushing made on
it), spring, exploded view, joint -- add a selection observer (and most a
selection gate, view callbacks, a preview) as they open, and gave them back
only in their deactivate(), which their OK and Cancel call. A dialog also
goes without either: a macro's Gui.Control.closeDialog(), a command
replacing the open dialog, the task view's teardown. The closed panel then
stayed an observer, called at every pick on its deleted widgets, its gate
refused picks, and the transaction it held stayed open. Each now gives
them back in closed(), which the task view calls as the dialog is removed
(docs/TaskPanelPerView.md sec 13.2), through UtilsAssembly.TaskPanelLetGo,
and aborts its own transaction if it is still the current one.

For each panel, opened by its command on picks the command takes, and
closed each way -- OK and Cancel (the controls), a macro's closeDialog(),
Part's Elements panel replacing it -- then picks on the parts:
  - no call reaches the closed panel, and nothing is reported;
  - the picks are taken: no gate of the panel is left;
  - its transaction is not the current one, and what its command made is
    gone unless OK kept it;
  - replaced, the replacing panel's transaction is the current one.
While a panel is open a pick reaches it -- the control the first claim can
fail.
"""

import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)

# name, module, panel class, command, the picks it takes (part, element, x, y, z).
# The exploded view first: once Part's Elements panel has been cancelled in a
# document, an exploded view made and cancelled there leaves its empty
# Exploded_Views group behind -- with no Assembly panel involved, a separate
# fault (2026-12-07), which the cases before it would otherwise set up.
PANELS = [
    ("exploded view", "CommandCreateView", "TaskAssemblyCreateView", "Assembly_CreateView", []),
    ("contact set", "CommandCreateContact", "TaskContact", "Assembly_CreateContact",
     [("Box", "Face6"), ("Cyl1", "Face1")]),
    ("flexible body", "CommandCreateFlexibleBody", "TaskFlexibleBody",
     "Assembly_CreateFlexibleBody", [("Box", "Face1")]),
    ("load", "CommandCreateLoad", "TaskFramed", "Assembly_CreateLoad",
     [("Box", "Face6", 5, 5, 10)]),
    ("spring", "CommandCreateSpring", "TaskSpring", "Assembly_CreateSpring",
     [("Box", "Face6", 5, 5, 10), ("Cyl1", "Face3", 30, 0, 10)]),
    ("joint", "JointObject", "TaskAssemblyCreateJoint", "Assembly_CreateJointFixed",
     [("Cyl1", "Edge1"), ("Cyl2", "Edge1")]),
]
CALLBACKS = ("addSelection", "removeSelection", "setSelection", "clearSelection",
             "setPreselection", "removePreselection")

reported = []
calls = {}      # id(panel) -> selection callbacks it received
panels = []     # every panel made, in order


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


MARKERS = ("Traceback", "Error", "already deleted", "Internal C++ object", "TaskPanelLetGo")


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or (level == "Warning" and any(m in msg for m in MARKERS)):
        reported.append("%s: %s" % (level, msg.strip()[-200:]))
    elif any(m in msg for m in MARKERS):
        reported.append("%s: %s" % (level, msg.strip()[-200:]))


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def instrument(cls):
    if getattr(cls, "_letGoCounted", False):
        return
    cls._letGoCounted = True
    init = cls.__init__

    def made(self, *args, **kwargs):
        panels.append(self)
        init(self, *args, **kwargs)

    cls.__init__ = made
    for name in CALLBACKS:
        fn = getattr(cls, name, None)
        if fn is None:
            continue

        def counted(self, *args, _fn=fn, **kwargs):
            calls[id(self)] = calls.get(id(self), 0) + 1
            return _fn(self, *args, **kwargs)

        setattr(cls, name, counted)


def okCancel():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok) is not None:
            return box
    return None


def press(which):
    box = okCancel()
    if box is not None:
        box.button(which).click()
    settle()
    return box is not None


class Run:
    def __init__(self):
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        import UtilsAssembly
        self.doc = FreeCAD.newDocument("AsmPanelsLetGo")
        FreeCAD.setActiveDocument(self.doc.Name)
        settle()
        FreeCADGui.runCommand("Assembly_CreateAssembly")
        settle()
        self.assembly = UtilsAssembly.activeAssembly()
        box = self.assembly.newObject("Part::Box", "Box")
        cyl1 = self.assembly.newObject("Part::Cylinder", "Cyl1")
        cyl1.Placement.Base = FreeCAD.Vector(30, 0, 0)
        cyl2 = self.assembly.newObject("Part::Cylinder", "Cyl2")
        cyl2.Placement.Base = FreeCAD.Vector(0, 30, 0)
        # what Part's Elements panel opens on, outside the assembly
        self.holder = self.doc.addObject("App::Part", "Holder")
        self.doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle()

    def current(self):
        return FreeCAD.getActiveTransaction(self.doc)

    def count(self):
        return len(self.doc.Objects)

    def names(self):
        return {o.Name: o.TypeId for o in self.doc.Objects}

    def open(self, spec):
        name, module, cls, command, picks = spec
        mod = __import__(module)
        instrument(getattr(mod, cls))
        FreeCADGui.Selection.clearSelection()
        for p in picks:
            FreeCADGui.Selection.addSelection(self.doc.Name, self.assembly.Name,
                                              "%s.%s" % (p[0], p[1]), *p[2:])
        before = len(panels)
        cmd = FreeCADGui.Command.get(command)
        settle()
        if cmd is None or not cmd.isActive():
            return None
        FreeCADGui.runCommand(command)
        settle()
        reported.clear()
        return panels[-1] if len(panels) > before and FreeCADGui.Control.activeDialog() else None

    def picks(self):
        """Picks on the parts; returns whether each was taken."""
        taken = []
        for sub in ("Box.Face2", "Cyl1.Face1", "Cyl2.Face2"):
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(self.doc.Name, self.assembly.Name, sub)
            settle(80)
            taken.append(len(FreeCADGui.Selection.getSelectionEx("*", 0)) > 0)
        FreeCADGui.Selection.clearSelection()
        settle(80)
        return taken

    def letGo(self, label, panel, held, made, kept):
        cur = self.current()
        check("%s: its transaction is not the current one" % label,
              held is None or cur != held, (cur, held))
        check("%s: what its command made is %s" % (label, "kept" if kept else "gone"),
              (self.count() > made) == kept, "%d objects, %d before; new %s" % (
                  self.count(), made,
                  sorted((n, t) for n, t in self.names().items() if n not in self.before)))
        start = calls.get(id(panel), 0)
        taken = self.picks()
        got = calls.get(id(panel), 0) - start
        check("%s: no call reaches the closed panel, nothing is reported" % label,
              got == 0 and not reported, "%d call(s); reported: %s" % (got, reported[:3]))
        check("%s: the picks are taken, no gate of its is left" % label, all(taken), taken)

    def one(self, spec):
        name = spec[0]
        ways = os.environ.get("GT_ASSEMBLY_WAYS", "Cancel,OK,closeDialog,replaced")
        for how in ways.split(","):
            label = "%s, %s" % (name, {"closeDialog": "after a macro's closeDialog()",
                                       "replaced": "after Part's Elements panel replaced it",
                                       "OK": "after OK", "Cancel": "after Cancel"}[how])
            made = self.count()
            self.before = self.names()
            panel = self.open(spec)
            if not check("%s: its command opens it" % label, panel is not None):
                if FreeCADGui.Control.activeDialog():
                    FreeCADGui.Control.closeDialog()
                    settle()
                continue
            held = self.current()
            if how == "Cancel":
                # the control: an open panel is reached by a pick
                start = calls.get(id(panel), 0)
                FreeCADGui.Selection.clearSelection()
                FreeCADGui.Selection.addSelection(self.doc.Name, self.assembly.Name, "Box.Face2")
                settle()
                check("%s: while it is open, a pick reaches it" % name,
                      calls.get(id(panel), 0) > start, calls.get(id(panel), 0) - start)
                FreeCADGui.Selection.clearSelection()
                settle()
                press(QtWidgets.QDialogButtonBox.Cancel)
                self.letGo(label, panel, held, made, False)
            elif how == "OK":
                press(QtWidgets.QDialogButtonBox.Ok)
                if FreeCADGui.Control.activeDialog():
                    note("INFO %s: OK did not close it (it wants more); cancelled" % name)
                    press(QtWidgets.QDialogButtonBox.Cancel)
                    self.letGo(label, panel, held, made, False)
                else:
                    self.letGo(label, panel, held, made, True)
                    if self.count() > made:
                        # back to the fixture for the next way
                        self.doc.undo()
                        self.doc.recompute()
                        settle()
            elif how == "closeDialog":
                FreeCADGui.Control.closeDialog()
                settle()
                self.letGo(label, panel, held, made, False)
            else:
                import PartElements.TaskElements as TE
                TE.edit(self.holder)
                settle()
                check("%s: the replacing panel's transaction is the current one" % label,
                      (self.current() or ("",))[0] == "Edit elements", self.current())
                press(QtWidgets.QDialogButtonBox.Cancel)   # the Elements panel's own
                self.letGo(label, panel, held, made, False)
            if FreeCADGui.Control.activeDialog():
                note("INFO %s: a dialog was still open; closed" % label)
                FreeCADGui.Control.closeDialog()
                settle()
            reported.clear()


def run():
    r = Run()
    FreeCAD.Console.AttachObserver(observe)
    only = os.environ.get("GT_ASSEMBLY_PANEL")
    for spec in PANELS:
        if only and spec[0] != only:
            continue
        r.one(spec)


def main():
    try:
        run()
    except Exception:  # pylint: disable=broad-except
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.Console.DetachObserver(observe)
        except Exception:  # pylint: disable=broad-except
            pass
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
