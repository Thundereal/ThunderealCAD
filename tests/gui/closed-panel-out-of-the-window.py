"""A closed task panel is out of the main window before anything in it is deleted
(register 1236).

The user, 2026-12-26: "the test session just crashed. I was trying to set element color
for a partdesign box edge", and the day after: "could we have some general way to fix it
in a more general way". A closed panel is deleted a turn later and was a part of the main
window until then. What anything in it does as it goes can have the window's widgets
searched, and the search met the gap a deleted widget leaves in its parent.

A panel written in Python, as an add-on's is, with a label in a box of its own. As the
label is deleted all of the main window's widgets are searched. Closed by OK, by Cancel,
by Control.closeDialog() and with its document, the panel in the Tasks dock and in its
view. Each step is a turn of the event loop of its own: a closed panel is deleted only
then.
Claims: as soon as it is closed the panel is no part of the main window; it is not shown
as a window of its own; the search is made, as the panel is deleted, and the program is
still there; a form its script takes out as it closes can be shown again.

And the same of the boxes the Tasks panel shows while no dialog is open, which a
workbench puts there, cleared and replaced by others, with the keyboard in one of them;
and of the solver messages of an assembly in edit, as the edit ends.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
NAME = "ClosedPanelForm"
searched = []
kept = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def in_window():
    return len(Gui.getMainWindow().findChildren(QtWidgets.QWidget, NAME))


def anywhere():
    return [w for w in QtWidgets.QApplication.allWidgets() if w.objectName() == NAME]


def search(*_args):
    searched.append(len(Gui.getMainWindow().findChildren(QtWidgets.QWidget)))


class Shown(QtCore.QObject):
    """The windows shown while it listens"""

    def __init__(self):
        super().__init__()
        self.windows = []

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Show and isinstance(obj, QtWidgets.QWidget):
            if obj.isWindow():
                self.windows.append(obj.metaObject().className())
        return False


class Panel:
    def __init__(self, keep=False):
        self.keep = keep
        self.form = QtWidgets.QWidget()
        self.form.setObjectName(NAME)
        self.form.setWindowTitle("Closed panel")
        box = QtWidgets.QGroupBox("Inner", self.form)
        outer = QtWidgets.QVBoxLayout(self.form)
        self.edit = QtWidgets.QLineEdit(self.form)
        outer.addWidget(self.edit)
        outer.addWidget(box)
        inner = QtWidgets.QVBoxLayout(box)
        label = QtWidgets.QLabel("Goes first", box)
        inner.addWidget(label)
        inner.addWidget(QtWidgets.QLabel("Goes after it", box))
        if not keep:
            label.destroyed.connect(search)

    def end(self):
        if self.keep:
            self.form.setParent(None)
            kept.append(self.form)
        return True

    def accept(self):
        return self.end()

    def reject(self):
        return self.end()


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return True
    return False


def focused():
    w = QtWidgets.QApplication.focusWidget()
    return w.metaObject().className() if w is not None else None


def close_ways(where):
    ways = (
        ("OK", lambda: press(QtWidgets.QDialogButtonBox.Ok)),
        ("Cancel", lambda: press(QtWidgets.QDialogButtonBox.Cancel)),
        ("closeDialog()", lambda: Gui.Control.closeDialog()),
        ("its document", lambda: App.closeDocument("Panels")),
    )
    doc = App.newDocument("Panels")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    yield 400
    for how, go in ways:
        name = "%s, closed by %s" % (where, how)
        panel = Panel()
        Gui.Control.showDialog(panel)
        panel.edit.setFocus()
        yield 300
        check(name + ": precondition, the panel is up in the main window",
              panel.form.isVisible() and in_window() == 1, in_window())
        del panel
        del searched[:]
        listener = Shown()
        QtWidgets.QApplication.instance().installEventFilter(listener)
        go()
        note("INFO %s: the keyboard is with %s" % (name, focused()))
        check(name + ": it is no part of the main window any more", in_window() == 0, in_window())
        yield 400
        QtWidgets.QApplication.instance().removeEventFilter(listener)
        check(name + ": the window's widgets were searched as it was deleted",
              len(searched) == 1, searched)
        check(name + ": it is deleted", not anywhere(), len(anywhere()))
        check(name + ": and was no window of its own",
              not [c for c in listener.windows if "Task" in c or c == "QWidget"],
              listener.windows)


def content():
    """A form with a label that has the window searched as it is deleted"""
    form = QtWidgets.QWidget()
    form.setObjectName(NAME)
    outer = QtWidgets.QVBoxLayout(form)
    edit = QtWidgets.QLineEdit(form)
    outer.addWidget(edit)
    for text in ("Goes first", "Goes after it"):
        label = QtWidgets.QLabel(text, form)
        outer.addWidget(label)
        if text == "Goes first":
            label.destroyed.connect(search)
    return form, edit


class Watcher:
    """A box of the Tasks panel, as a workbench written in Python has them"""

    def __init__(self, form):
        self.title = "Watcher"
        self.widgets = [form]

    def shouldShow(self):
        return True


def watcher_boxes():
    doc = App.newDocument("Watchers")
    yield 400
    for how in ("cleared", "replaced"):
        name = "a watcher's box, " + how
        form, edit = content()
        Gui.Control.addTaskWatcher([Watcher(form)])
        yield 500
        check(name + ": precondition, it is shown in the main window",
              form.isVisible() and in_window() == 1, in_window())
        edit.setFocus()
        yield 100
        note("INFO %s: the keyboard was with %s" % (name, focused()))
        del form, edit
        del searched[:]
        listener = Shown()
        QtWidgets.QApplication.instance().installEventFilter(listener)
        if how == "cleared":
            Gui.Control.clearTaskWatcher()
        else:
            other = QtWidgets.QLabel("Another")
            Gui.Control.addTaskWatcher([Watcher(other)])
        check(name + ": it is no part of the main window any more", in_window() == 0, in_window())
        at = focused()
        check(name + ": the keyboard stays with the Tasks panel",
              at == "Gui::TaskView::TaskView", at)
        yield 500
        QtWidgets.QApplication.instance().removeEventFilter(listener)
        check(name + ": the window's widgets were searched as it was deleted",
              len(searched) == 1, searched)
        check(name + ": it is deleted", not anywhere(), len(anywhere()))
        check(name + ": and was no window of its own",
              not [c for c in listener.windows if "Task" in c or c == "QWidget"],
              listener.windows)
    check("the box put in its place is shown", other.isVisible())
    del other
    Gui.Control.clearTaskWatcher()
    yield 300
    App.closeDocument(doc.Name)


def solver_messages():
    found = lambda: [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
                     if w.metaObject().className() == "AssemblyGui::TaskAssemblyMessages"]
    Gui.activateWorkbench("AssemblyWorkbench")
    doc = App.newDocument("Solver")
    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    doc.recompute()
    yield 400
    gdoc = Gui.getDocument(doc.Name)
    for turn in (1, 2):
        name = "an assembly's messages (%d)" % turn
        gdoc.setEdit(asm.Name)
        yield 400
        check(name + ": precondition, shown", len(found()) == 1 and found()[0].isVisible(),
              len(found()))
        gdoc.resetEdit()
        check(name + ": no part of the main window as the edit has ended", not found(),
              len(found()))
        yield 400
    App.closeDocument(doc.Name)
    yield 200


def steps():
    for where, in_view in (("in the dock", False), ("in its view", True)):
        VIEW.SetBool("TaskPanelInView", in_view)
        yield 300
        yield from close_ways(where)
    VIEW.SetBool("TaskPanelInView", False)

    App.newDocument("Panels")
    yield 300
    Gui.Control.showDialog(Panel(keep=True))
    yield 300
    check("a form taken out: precondition, OK is there to press",
          press(QtWidgets.QDialogButtonBox.Ok))
    yield 400
    check("a form taken out as the panel closes is there", len(kept) == 1 and len(anywhere()) == 1,
          (len(kept), len(anywhere())))
    kept[0].show()
    yield 300
    check("and can be shown again", kept[0].isVisible())
    # It is this script's to delete, or the watchers' claims would find it
    kept.pop().deleteLater()
    App.closeDocument("Panels")
    yield 300
    check("and is gone, deleted by who took it", not anywhere(), len(anywhere()))
    yield from watcher_boxes()
    yield from solver_messages()


def finish():
    VIEW.RemBool("TaskPanelInView")
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


running = steps()


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(1500, step)
