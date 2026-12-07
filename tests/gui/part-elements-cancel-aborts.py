"""The Elements task panel's Cancel takes back its whole step.

The panel (Part_EditElements, src/Mod/Part/PartElements/TaskElements.py)
opens an "Edit elements" step as it opens; OK commits it, Cancel aborts it.
A Cancel with nothing done aborted nothing: Document.abortTransaction()
closes the step only through a document that has recorded a change in it,
so the step stayed the active one, and the next change anywhere -- the next
command's, a macro's -- went into it, a step under the panel's name that no
Cancel takes back (an exploded view made and cancelled after it left its
group behind, 2026-12-07). A dialog closed without OK or Cancel -- a macro's
Gui.Control.closeDialog(), the command run again with a panel open --
aborted nothing either way: what the panel had added stayed.

On a box in an App::Part, for each way the panel goes -- Cancel, a macro's
closeDialog(), the command replacing it -- with nothing done, and after an
element was added:
  - no step is left the active one (replaced: the new panel's is);
  - no "Edit elements" step is left to undo, and a change after it is not
    recorded under that name;
  - what the panel added is gone.
OK is the control: what it added stays, under an "Edit elements" step.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEP = "Edit elements"

reported = []
panels = []      # every panel made, in order


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-200:]))


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle()
            return True
    return False


class Run:
    def __init__(self):
        import PartElements.TaskElements as TE
        self.TE = TE
        self.doc = FreeCAD.newDocument("ElementsCancelAborts")
        self.doc.UndoMode = 1
        self.part = self.doc.addObject("App::Part", "Part")
        self.box = self.part.newObject("Part::Box", "Box")
        self.doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle()

    def open(self):
        """The panel as a user opens it: the Part selected, the command run"""
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.part.Name)
        before = len(panels)
        FreeCADGui.runCommand("Part_EditElements")
        settle()
        return panels[-1] if len(panels) > before else None

    def add(self, panel):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.part.Name, "Box.Face2")
        settle()
        panel.add()
        settle()
        FreeCADGui.Selection.clearSelection()
        settle()

    def case(self, how, work):
        label = "%s, %s" % (how, "after an element was added" if work else "with nothing done")
        self.doc.clearUndos()
        made = len(self.doc.Objects)
        panel = self.open()
        if not check("%s: the command opens the panel" % label, panel is not None):
            return
        if work:
            self.add(panel)
            check("%s: the element was added" % label, len(self.doc.Objects) > made,
                  "%d objects, %d before" % (len(self.doc.Objects), made))
        reported.clear()
        replacing = None
        if how == "OK":
            press(QtWidgets.QDialogButtonBox.Ok)
        elif how == "Cancel":
            press(QtWidgets.QDialogButtonBox.Cancel)
        elif how == "closeDialog":
            FreeCADGui.Control.closeDialog()
            settle()
        else:
            replacing = self.open()
            check("%s: the command replaces the panel" % label,
                  replacing is not None and replacing is not panel)
        current = FreeCAD.getActiveTransaction(self.doc)
        if replacing is not None:
            check("%s: the replacing panel's step is the active one" % label,
                  current is not None and current[0] == STEP and current != panel.own_at_open,
                  (current, panel.own_at_open))
            press(QtWidgets.QDialogButtonBox.Cancel)
            current = FreeCAD.getActiveTransaction(self.doc)
        check("%s: no step is left the active one" % label, current is None, current)
        kept = how == "OK" and work
        check("%s: what it added is %s" % (label, "kept" if kept else "gone"),
              (len(self.doc.Objects) > made) == kept,
              "%d objects, %d before" % (len(self.doc.Objects), made))
        undo = list(self.doc.UndoNames)
        check("%s: %s" % (label, "its step is there to undo" if kept
                          else "no \"%s\" step is left to undo" % STEP),
              (STEP in undo) == kept, undo)
        # the next change, made outside any panel or command
        self.doc.clearUndos()
        self.box.Length = self.box.Length + 1
        self.doc.recompute()
        settle()
        undo = list(self.doc.UndoNames)
        check("%s: a change after it is not recorded under \"%s\"" % (label, STEP),
              STEP not in undo, undo)
        check("%s: nothing is reported" % label, not reported, reported[:3])
        if FreeCADGui.Control.activeDialog():
            note("INFO %s: a dialog was still open; closed" % label)
            FreeCADGui.Control.closeDialog()
            settle()


def run():
    FreeCADGui.activateWorkbench("PartWorkbench")
    r = Run()
    # the step each panel opened, kept to tell the replacing panel's from it
    init = r.TE.ElementsTaskPanel.__init__

    def made(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.own_at_open = FreeCAD.getActiveTransaction(self.doc)
        panels.append(self)

    r.TE.ElementsTaskPanel.__init__ = made
    FreeCAD.Console.AttachObserver(observe)
    for how in ("OK", "Cancel", "closeDialog", "replaced"):
        for work in (False, True):
            r.case(how, work)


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
