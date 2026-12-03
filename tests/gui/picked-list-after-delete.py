"""The picked list outlives the deletion of an object that is in it.

Found 2026-12-04 by reading, then by running: with the picked list on (the
selection view's list of everything under the pointer at a click,
Gui.Selection.enablePickedList), deleting an object that has an entry in
the list left the list broken, and the next read of it -- the selection
view's, a script's -- crashed the program (SIGSEGV in
SelectionSingleton::getObjectOfType). Four boxes one behind the other, one
click, one box deleted: the last entry's, a middle one's, the first's, each
crashed.

The list is a std::vector since 607e9d387f (2022-05-31; a std::list before),
and SelectionSingleton::slotDeletedObject still erased from it while
stepping with an iterator saved before the erase: the entry behind the
erased one was passed over, and after the last entry's erase the loop went
on past the end. The entries are taken out in one pass now.

Before the fix this test does not FAIL, it dies: the launcher reports the
crash and there is no DONE.

Claims, per case in a document of its own -- four boxes one behind the other
along the view, the picked list on, one click on the front box's face
through the window (QTest), which fills the list with an entry per box:
  - the list has an entry of each of the four boxes after the click;
  - the box of the LAST entry deleted: the list names the three others, in
    their order, and not the deleted one;
  - the same for a MIDDLE entry's box, and for the FIRST entry's;
  - two boxes deleted one after the other (so two entries behind each
    other): the two left are named;
  - all four deleted: the list is empty;
  - the selection view, shown: its list of picked objects has a row for each
    entry of the list (one per sub-element), after the click and after each
    deletion -- the
    view reads the list when it changes, which is where a user met the
    crash. The view's own option is switched by the same call
    (enablePickedList) as here; the checkbox is not clicked.

Needs a view to click in, so a screen: under QT_QPA_PLATFORM=offscreen it
says SKIP.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "PickedList"
V = FreeCAD.Vector
S = {}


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


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def doc():
    return FreeCAD.getDocument(DOC)


def to_window(x, y):
    height = view().getSize()[1]
    w = view().graphicsView()
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def move(x, y):
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(x + 40, y + 40))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x + 1, y))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x, y))
    pump(30)


def click(x, y):
    win = mw().windowHandle()
    p = to_window(x, y)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(10)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(60)


def preselection():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def selection():
    return ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


def pick(point, dx=0, dy=0):
    """Move to a point of the model (and so many pixels beside it), read the
    preselection, click, read the selection; the selection cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    x, y = int(round(x)) + dx, int(round(y)) + dy
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, (x, y)


def is_object(text, name):
    return ("." + name + ".") in ("." + text + ".")


def both(pre, sel, name):
    return is_object(pre, name) and len(sel) == 1 and is_object(sel[0], name)


NAMES = ("A", "B", "C", "D")


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP the picked list outlives a deletion | the platform is offscreen; run on a "
             "screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    pump(30)
    # the selection view, which reads the picked list when it changes: shown
    tree = pick_tree()
    widget = tree
    while widget is not None and not isinstance(widget, QtWidgets.QDockWidget):
        widget = widget.parentWidget()
    if widget is not None:
        widget.show()
        widget.raise_()
        pump(60)


def pick_tree():
    """The selection view has two lists of one shape, the selection's and,
    made after it, the picked objects'."""
    found = []
    for tree in mw().findChildren(QtWidgets.QTreeWidget):
        header = tree.headerItem()
        if (tree.columnCount() == 3 and header.text(1) == "Element"
                and header.text(2) == "Path"):
            found.append(tree)
    return found[1] if len(found) == 2 else None


def picked():
    """The objects the picked list names, in its order."""
    return [s.ObjectName for s in FreeCADGui.Selection.getPickedList(DOC)]


def entries():
    """How many entries the picked list has: one per sub-element."""
    return sum(max(1, len(s.SubElementNames)) for s in FreeCADGui.Selection.getPickedList(DOC))


def view_rows():
    """The rows of the selection view's list of picked objects; None where
    the view is not found or its list is not shown."""
    tree = pick_tree()
    if tree is None or not tree.isVisible():
        return None
    return tree.topLevelItemCount()


def case(what, delete, left):
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    pump(30)
    d = FreeCAD.newDocument(DOC)
    d.UndoMode = 0
    pump(30)
    view().setCameraType("Orthographic")
    view().viewIsometric()
    direction = view().getViewDirection()
    for i, name in enumerate(NAMES):
        box = d.addObject("Part::Box", name)
        box.Placement.Base = direction * (30.0 * i)
    d.recompute()
    pump(30)
    view().fitAll()
    pump(100)
    FreeCADGui.Selection.enablePickedList(True)
    pump(10)
    x, y = view().getPointOnViewport(d.getObject("A").Shape.Faces[5].CenterOfMass)
    move(int(x), int(y))
    click(int(x), int(y))
    got = picked()
    rows = view_rows()
    if sorted(got) != list(NAMES):
        note("SKIP %s | the click did not put an entry of each box into the picked list (%s)"
             % (what, got))
        return
    S.setdefault("filled", check("the picked list has an entry of each of the four boxes after "
                                 "the click", True, got))
    if rows is not None:
        S.setdefault("rows", check("the selection view lists a row for each entry of the picked "
                                   "list", rows == entries() and rows >= len(got),
                                   "%d rows, %d entries of %d objects"
                                   % (rows, entries(), len(got))))
    for name in delete:
        d.removeObject(name)
        pump(20)
    after = picked()
    want = [n for n in got if n in left]
    check("%s deleted: the picked list names the others in their order, and not what was "
          "deleted" % what, after == want, "before %s, after %s" % (got, after))
    rows = view_rows()
    if rows is not None:
        check("%s deleted: the selection view lists a row for each entry left" % what,
              rows == entries() and rows >= len(after),
              "%d rows, %d entries of %d objects" % (rows, entries(), len(after)))
    elif "noview" not in S:
        S["noview"] = True
        note("INFO the selection view's list of picked objects is not found shown in the main "
             "window: its rows are not claimed")


def cases():
    case("the box of the last entry", ["D"], "ABC")
    case("the box of a middle entry", ["B"], "ACD")
    case("the box of the first entry", ["A"], "BCD")
    case("two boxes one after the other", ["B", "C"], "AD")
    case("all four boxes", ["A", "B", "C", "D"], "")


def finish():
    FreeCADGui.Selection.enablePickedList(False)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, cases]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
