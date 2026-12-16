"""A press inside a view's task panel keeps that view the active one.

Two 3D views a1 and a2 of one document in two cells of a view area, with
View/TaskPanelInView on. A Python panel is shown for a1 and hosted in a1's
cell. Then, in each case:
  - work in a2: a click into its picture, so the keyboard focus is there;
  - go to the tree, or to the property view, which takes the focus out of
    the view area -- the area's window still remembers a2 as its child
    with the focus;
  - make a1 the active view WITHOUT a click into it (MainWindow.
    setActiveWindow, as a script, the tree's view sync or the window menu
    does it);
  - press something in a1's panel that takes no keyboard focus.
Claimed after the press: a1 is still the active view and its dialog was
not deactivated.

The presses: the host's own "send to the combo view" button (then also:
the Tasks tab shows the dialog, it was not left behind the watchers' page),
the host's title bar, and a tool button and a label in the panel.

Found on macOS (2026-11-30): such a press made a2 active. The widgets
pressed take no focus, so Qt gave the focus to the first ancestor that
does -- the QMdiSubWindow holding the view area -- which handed it back to
the child it last had, a2's view; ViewArea::onFocusChanged followed it
into a2's cell, and the task view then deactivated a1's dialog and showed
the watchers' page. It needs only that sequence, so it can be run on any
platform.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout), or by hand as `FreeCAD <this script>` with GT_OUT set.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "HostPress"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
TASKS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TaskView")
Control = FreeCADGui.Control
QTest = QtTest.QTest
LEFT = QtCore.Qt.LeftButton
state = {"views": {}, "panel": None, "done": False}
# A widget fetched through a wrapper that is then dropped is taken for
# deleted by the binding: the hosts looked at are held here
KEEP = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=200):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        QtCore.QCoreApplication.processEvents()


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def views3d():
    return FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")


def widget_of(name):
    w = state["views"][name].graphicsView()
    while w is not None and cls(w) != "Gui::View3DInventor":
        w = w.parentWidget()
    return w


def cell_of(name):
    w = widget_of(name)
    while w is not None and cls(w) != "Gui::ViewAreaCell":
        w = w.parentWidget()
    return w


def active():
    """Which of the views is the active one, by name"""
    view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
    for name, known in state["views"].items():
        if view is not None and (view is known or view == known):
            return name
    return repr(view)


def focus_in():
    """Which view's widget holds the keyboard focus, by name"""
    f = QtWidgets.QApplication.focusWidget()
    for name in state["views"]:
        w = widget_of(name)
        if f is not None and w is not None and (f == w or w.isAncestorOf(f)):
            return name
    return cls(f) if f is not None else None


def task_view():
    for w in mw().findChildren(QtWidgets.QWidget):
        try:
            if cls(w) == "Gui::TaskView::TaskView":
                return w
        except RuntimeError:
            pass
    return None


def shown():
    stack = task_view().findChild(QtWidgets.QStackedWidget)
    return "dialog" if cls(stack.currentWidget()) == "Gui::TaskView::TaskPage" else "watchers"


def host():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) == "Gui::TaskView::TaskPanelHost" and not w.isHidden():
                KEEP.append(w)
                return w
        except RuntimeError:
            pass
    return None


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("press")
        self.label = QtWidgets.QLabel("a line of the panel", self.form)
        self.edit = QtWidgets.QLineEdit(self.form)
        self.tool = QtWidgets.QToolButton(self.form)
        self.tool.setText("tool")
        self.tool.setFocusPolicy(QtCore.Qt.NoFocus)
        layout = QtWidgets.QVBoxLayout(self.form)
        for w in (self.label, self.edit, self.tool):
            layout.addWidget(w)
        self.calls = []

    def panelActivated(self):
        self.calls.append("activate")

    def panelDeactivated(self):
        self.calls.append("deactivate")

    def accept(self):
        return True

    def reject(self):
        return True


def close_any():
    for _ in range(4):
        if not Control.activeDialog():
            break
        Control.closeDialog()
        settle(100)


def in_view():
    VIEW.SetBool("TaskPanelInView", True)
    Control.applyPlaceToViews()
    settle(300)


def to_tree():
    for w in mw().findChildren(QtWidgets.QTreeWidget):
        if w.isVisible() and "TreeWidget" in cls(w):
            w.setFocus()
            return
    raise RuntimeError("no tree")


def to_properties():
    for w in mw().findChildren(QtWidgets.QTreeView):
        if w.isVisible() and "PropertyEditor" in cls(w):
            w.setFocus()
            return
    raise RuntimeError("no property view")


def press_to_combo():
    b = host().findChild(QtWidgets.QAbstractButton, "taskPanelHostToCombo")
    QTest.mouseClick(b, LEFT)
    return "the host's button that sends it to the combo view"


def press_header():
    h = host().findChild(QtWidgets.QWidget, "taskPanelHostHeader")
    # the title bar's left end, clear of its buttons
    QTest.mouseClick(h, LEFT, QtCore.Qt.NoModifier, QtCore.QPoint(6, h.height() // 2))
    return "the host's title bar"


def press_tool():
    QTest.mouseClick(state["panel"].tool, LEFT)
    return "a tool button in the panel that takes no focus"


def press_label():
    QTest.mouseClick(state["panel"].label, LEFT)
    return "a label in the panel"


def case(leave, how, press):
    close_any()
    del KEEP[:]
    in_view()
    mw().setActiveWindow(state["views"]["a1"])
    settle(300)
    state["panel"] = Panel()
    Control.showDialog(state["panel"])
    settle(400)
    if host() is None:
        check("%s: the panel is hosted in a1" % how, False)
        return
    # work in a2: a click into its picture, so the focus is there
    a2 = state["views"]["a2"].graphicsView().viewport()
    QTest.mouseClick(a2, LEFT, QtCore.Qt.NoModifier, QtCore.QPoint(8, 8))
    settle(300)
    FreeCADGui.Selection.clearSelection()
    leave()
    settle(300)
    mw().setActiveWindow(state["views"]["a1"])
    settle(400)
    if not (active() == "a1" and focus_in() not in ("a1", "a2")):
        note("NOTE %s: the sequence did not come about (active %s, focus in %s); not claimed"
             % (how, active(), focus_in()))
        return
    before = list(state["panel"].calls)
    what = press()
    settle(500)
    tag = "%s, %s" % (how, what)
    check("%s: a1 is still the active view" % tag, active() == "a1", active())
    check("%s: and its dialog was not deactivated" % tag,
          "deactivate" not in state["panel"].calls[len(before):],
          (before, state["panel"].calls))
    if press is press_to_combo:
        check("%s: the Tasks tab shows the dialog" % tag, shown() == "dialog", shown())


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        VIEW.SetInt("RenderCache", 3)
        VIEW.SetBool("PerViewEdit", True)
        VIEW.SetBool("ShowNaviCube", False)
        TASKS.SetBool("TaskPanelAllowConcurrent", False)
        mw().showMaximized()
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle()
        mw().setActiveWindow(views3d()[0])
        FreeCADGui.runCommand("Std_ViewCreate")
        settle(500)
        v = views3d()
        if len(v) != 2:
            note("ABORT %d views" % len(v))
            return
        state["views"] = {"a1": v[0], "a2": v[1]}
        if cell_of("a1") is None or cell_of("a1") == cell_of("a2"):
            note("ABORT the two views are not two cells")
            return
        for leave, how in ((to_tree, "from a2 to the tree, a1 made active"),
                           (to_properties, "from a2 to the property view, a1 made active")):
            for press in (press_to_combo, press_header, press_tool, press_label):
                case(leave, how, press)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        close_any()
        VIEW.SetBool("TaskPanelInView", False)
        Control.applyPlaceToViews()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
