"""The Elements task panel lets the selection go however it closes.

The panel (Part_EditElements, src/Mod/Part/PartElements/TaskElements.py)
observes the selection to enable its buttons. It stopped observing only in
OK and Cancel. A dialog also goes without either: Gui.Control.closeDialog()
from a macro, and edit() itself closes an open panel that way when the
command runs again (or the Elements group is edited from the tree) with a
panel open. The closed panel's observer then stayed on a deleted form: every
later selection change wrote a "QTreeWidget already deleted" traceback to the
Report view, one more for each panel left behind (g1pro, 2026-12-06: 91 of
them in TestPartGui's run on Windows, which passed; on macOS one of them
stopped the run). A rename in its list queued a refresh with nothing to die
with it, which could run on the deleted form too.

A user's steps on a box in an App::Part, each followed by picks in the 3D
view (Gui.Selection changes, as a pick makes):
  - control: OK, and Cancel, let the selection go (as they did);
  - the command run again with a panel open, then OK: the panel it replaced
    gets no call, and no traceback is reported;
  - a macro's Gui.Control.closeDialog(): the same;
  - a rename in the list, then Gui.Control.closeDialog() before the queued
    refresh ran: the closed panel is not refreshed, no traceback.
While a panel is open a pick does reach it -- the control that the counting
counts.

Deferred deletes are flushed after each step, as the main loop does between
a user's actions: the form goes by deleteLater, and a script that never
returns to the event loop would never see it go.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

reported = []    # Report view lines naming a fault of the panel
calls = {}       # panel -> {"updateButtons": n, "refresh": n}
panels = []      # every panel made, in order


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if "TaskElements.py" in msg or "already deleted" in msg:
        reported.append(msg.strip().splitlines()[-1][:200] if msg.strip() else msg)


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def count(panel, what):
    return calls.get(id(panel), {}).get(what, 0)


def instrument(TE):
    cls = TE.ElementsTaskPanel
    init, update, refresh = cls.__init__, cls.updateButtons, cls.refresh

    def counted(name, fn):
        def wrapper(self, *args, **kwargs):
            entry = calls.setdefault(id(self), {})
            entry[name] = entry.get(name, 0) + 1
            return fn(self, *args, **kwargs)
        return wrapper

    def made(self, *args, **kwargs):
        panels.append(self)
        init(self, *args, **kwargs)

    cls.__init__ = made
    cls.updateButtons = counted("updateButtons", update)
    cls.refresh = counted("refresh", refresh)


def okCancel():
    mw = FreeCADGui.getMainWindow()
    for box in mw.findChildren(QtWidgets.QDialogButtonBox):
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
        self.doc = FreeCAD.newDocument("ElementsLetsGo")
        self.part = self.doc.addObject("App::Part", "Part")
        self.part.newObject("Part::Box", "Box")
        self.doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle()

    def open(self):
        """The panel as a user opens it: the Part selected, the command run"""
        before = len(panels)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.part.Name)
        FreeCADGui.runCommand("Part_EditElements")
        settle()
        return panels[-1] if len(panels) > before else None

    def picks(self):
        for sub in ("Box.Face1", "Box.Face3", "Box.Face6"):
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(self.doc.Name, self.part.Name, sub)
            settle(80)
        FreeCADGui.Selection.clearSelection()
        settle(80)

    def quiet(self, name, panel, what="updateButtons", action=None):
        """After `action`, nothing reaches `panel` and nothing is reported"""
        reported.clear()
        start = count(panel, what)
        (action or self.picks)()
        got = count(panel, what) - start
        check(name, got == 0 and not reported,
              "%d call(s) of %s; reported: %s" % (got, what, reported[:3]))


def run():
    FreeCADGui.activateWorkbench("PartWorkbench")
    import PartElements.TaskElements as TE
    instrument(TE)
    FreeCAD.Console.AttachObserver(observe)
    r = Run()

    # the control: an open panel is reached by a pick
    panel = r.open()
    if not check("the command opens the panel", panel is not None and okCancel() is not None):
        return
    start = count(panel, "updateButtons")
    r.picks()
    check("while it is open, a pick reaches the panel",
          count(panel, "updateButtons") > start, count(panel, "updateButtons") - start)

    press(QtWidgets.QDialogButtonBox.Ok)
    r.quiet("after OK, a pick reaches the panel not at all", panel)

    panel = r.open()
    press(QtWidgets.QDialogButtonBox.Cancel)
    r.quiet("after Cancel, a pick reaches the panel not at all", panel)

    # the command again with a panel open: edit() closes the first one
    first = r.open()
    second = r.open()
    check("running the command again replaces the panel",
          first is not None and second is not None and first is not second)
    press(QtWidgets.QDialogButtonBox.Ok)
    r.quiet("the panel the command replaced is reached by no pick, and nothing is reported",
            first)
    r.quiet("... nor is the one closed with OK after it", second)

    # a macro closing the dialog
    panel = r.open()
    FreeCADGui.Control.closeDialog()
    settle()
    r.quiet("after a macro's Gui.Control.closeDialog(), a pick reaches the panel not at all, "
            "and nothing is reported", panel)

    # a rename in the list, then the dialog closed before its refresh ran
    panel = r.open()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(r.doc.Name, r.part.Name, "Box.Face2")
    panel.add()
    settle()
    if check("an element to rename", panel.list.topLevelItemCount() > 0,
             panel.list.topLevelItemCount()):
        def renameThenClose():
            panel.list.topLevelItem(0).setText(0, "Renamed")   # queues the refresh
            FreeCADGui.Control.closeDialog()
            # the form goes first, as when the user's close is handled
            # before the queued refresh: then the refresh comes due
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            settle()

        r.quiet("a rename's queued refresh does not run on the panel closed before it, "
                "and nothing is reported", panel, "refresh", renameThenClose)
    r.quiet("... and a pick after it reaches that panel not at all", panel)


def main():
    try:
        run()
    except Exception:
        note("FAIL the test stopped: " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.Console.DetachObserver(observe)
        except Exception:
            pass
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
