"""The Python attachment editor gives back what it holds however it closes.

AttachmentEditor.TaskAttachmentEditor (PartGui.AttachmentEditor.editAttachment,
the API addons and macros call; Part_EditAttachment itself is the C++
TaskAttacher) observes the selection and changes visibility through a
TempoVis: the object being attached at 70% transparency, its dependents
hidden -- and opens a transaction of its own. All three were given back
only by OK and Cancel. A dialog also goes without either:
Gui.Control.closeDialog() from a macro, and a command that replaces the open
dialog (Part_EditElements closes it that way). The closed editor then stayed
a selection observer, raising on its deleted widgets at every pick, its
TempoVis was never restored, and its transaction stayed open (g1pro,
2026-12-06). It gives them back in closed() now, which the task view calls
as the dialog is removed: before a replacing dialog is built, so that
dialog's transaction does not take in the restore (with the form's
destroyed() alone, the Elements panel's Cancel undid it).

On a box attached to nothing, with a second box to pick and an object that
depends on the first, for each way the editor closes -- OK and Cancel (the
controls), a macro's closeDialog(), Part_EditElements replacing it -- then
picks on the second box's faces:
  - no call reaches the closed editor, and nothing of its is reported;
  - the attached box's Placement and AttachmentSupport are as they were;
  - its transparency and its dependent's visibility are as before it opened;
  - the editor's transaction is not the current one: committed or aborted;
  - replaced, the replacing panel's transaction is the current one, as it
    opened it.
While the editor is open a pick does reach it, the box shows at 70% with
its dependent hidden, and its transaction is the current one -- the
controls that the claims can fail.

Deferred deletes are flushed after each step, as the main loop does between
a user's actions: the form goes by deleteLater.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

reported = []    # Report view lines naming a fault of the editor
EDITING = "Edit attachment of Target"
calls = {}       # editor -> number of selection callbacks
editors = []     # every editor made, in order


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if "getStandardButtons" in msg:
        return  # its PySide6 enum fault at every open, not what is claimed here
    if "TaskAttachmentEditor.py" in msg or "already deleted" in msg or "Attachment editor" in msg:
        reported.append(msg.strip().splitlines()[-1][:200] if msg.strip() else msg)


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def instrument(TAE):
    cls = TAE.AttachmentEditorTaskPanel
    init = cls.__init__

    def made(self, *args, **kwargs):
        editors.append(self)
        init(self, *args, **kwargs)

    cls.__init__ = made
    for name in ("addSelection", "removeSelection", "setSelection", "clearSelection"):
        fn = getattr(cls, name, None)
        if fn is None:
            continue

        def counted(self, *args, _fn=fn, **kwargs):
            calls[id(self)] = calls.get(id(self), 0) + 1
            return _fn(self, *args, **kwargs)

        setattr(cls, name, counted)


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
        doc = self.doc = FreeCAD.newDocument("AttachmentLetsGo")
        self.anchor = doc.addObject("Part::Box", "Anchor")
        self.target = doc.addObject("Part::Box", "Target")
        self.target.Placement.Base = FreeCAD.Vector(50, 0, 0)
        self.dep = doc.addObject("Part::Mirroring", "Dependent")
        self.dep.Source = self.target
        self.dep.Base = FreeCAD.Vector(0, 30, 0)
        self.dep.Normal = FreeCAD.Vector(0, 1, 0)
        self.holder = doc.addObject("App::Part", "Holder")
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle()

    def looks(self):
        return (self.target.ViewObject.Transparency, self.dep.ViewObject.Visibility)

    def current(self):
        got = FreeCAD.getActiveTransaction(self.doc)
        return got[0] if got else None

    def where(self):
        return (str(self.target.Placement), [str(s) for s in self.target.AttachmentSupport])

    def open(self):
        import AttachmentEditor.Commands as AEC
        before = len(editors)
        FreeCADGui.Selection.clearSelection()
        AEC.editAttachment(self.target)
        settle()
        reported.clear()
        return editors[-1] if len(editors) > before else None

    def picks(self):
        for sub in ("Face1", "Face3", "Face6"):
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(self.doc.Name, self.anchor.Name, sub)
            settle(80)
        FreeCADGui.Selection.clearSelection()
        settle(80)

    def letGo(self, how, editor, looks, where):
        check("%s: the editor's transaction is not the current one" % how,
              not (self.current() or "").startswith(EDITING), self.current())
        start = calls.get(id(editor), 0)
        self.picks()
        got = calls.get(id(editor), 0) - start
        check("%s: no pick reaches the closed editor, nothing of its is reported" % how,
              got == 0 and not reported, "%d call(s); reported: %s" % (got, reported[:3]))
        check("%s: the box's Placement and AttachmentSupport are as they were" % how,
              self.where() == where, (self.where(), where))
        check("%s: its transparency and its dependent's visibility are as before it opened"
              % how, self.looks() == looks, (self.looks(), looks))


def run():
    FreeCADGui.activateWorkbench("PartWorkbench")
    import AttachmentEditor.TaskAttachmentEditor as TAE
    instrument(TAE)
    FreeCAD.Console.AttachObserver(observe)
    r = Run()
    looks = r.looks()
    note("INFO before any editor: transparency %d, dependent visible %s" % looks)

    # the controls: an open editor is reached by a pick, and shows its TempoVis
    editor = r.open()
    if not check("editAttachment opens the editor", editor is not None and okCancel() is not None):
        return
    check("while it is open, the box shows at 70% and its dependent is hidden",
          r.looks() == (70, False), r.looks())
    check("while it is open, its transaction is the current one",
          r.current() == EDITING, r.current())
    FreeCADGui.Selection.clearSelection()
    start = calls.get(id(editor), 0)
    FreeCADGui.Selection.addSelection(r.doc.Name, r.anchor.Name, "Face2")
    settle()
    check("while it is open, a pick reaches it", calls.get(id(editor), 0) > start,
          calls.get(id(editor), 0) - start)
    press(QtWidgets.QDialogButtonBox.Cancel)
    r.letGo("after Cancel", editor, looks, r.where())

    editor = r.open()
    where = r.where()
    press(QtWidgets.QDialogButtonBox.Ok)
    r.letGo("after OK", editor, looks, r.where())
    where = r.where()

    # a macro closing the dialog
    editor = r.open()
    FreeCADGui.Control.closeDialog()
    settle()
    r.letGo("after a macro's Gui.Control.closeDialog()", editor, looks, where)

    # a command replacing the dialog: what Part_EditElements runs, edit(),
    # closes the open one. Called as the command calls it, without the
    # selection the command reads -- a pick would reach the open editor and
    # be taken as a reference before the replacement
    editor = r.open()
    import PartElements.TaskElements as TE
    TE.edit(r.holder)
    settle()
    replaced = okCancel() is not None and FreeCADGui.Control.activeDialog()
    check("Part_EditElements replaces the open editor with its own panel", bool(replaced))
    check("the replacing panel's transaction is the current one, as it opened it",
          r.current() == "Edit elements", r.current())
    press(QtWidgets.QDialogButtonBox.Cancel)   # the Elements panel's own Cancel
    r.letGo("after Part_EditElements replaced it", editor, looks, where)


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
