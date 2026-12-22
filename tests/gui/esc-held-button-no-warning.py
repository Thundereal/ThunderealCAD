"""Escape in an edit with a mouse button held warns only where it would end
the edit.

ViewProvider's Escape handler ignores an Escape while a mouse button is held
(a Coin dragger can crash if the edit ends under it) and said "Please release
all mouse buttons before exiting editing". Since Escape ends no edit by
default (View/EscapeEndsEdit off; Shift+Esc, End edit, does), that warning
came for an Escape that would have ended nothing, and the Report view it
raised resized the 3D view in the middle of the drag (found 2026-12-09 by
tests/gui/drag-abort-navigation.py: the view went 866x311 -> 851x300).
Claims, in a sketch edit with the middle button held over the 3D view:
  - default settings, plain Escape: no warning, the docks and the 3D view
    keep their size, the edit stays;
  - View/EscapeEndsEdit on, plain Escape: the warning comes, the edit stays;
  - default settings, Shift+Esc (End edit): the warning comes, the edit
    stays.
The events go in through the main window's QWindow, where the pointer goes
in on every platform.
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

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscHeld"
VIEW = "User parameter:BaseApp/Preferences/View"
WARNING = "Please release all mouse buttons"
V = FreeCAD.Vector
Qt = QtCore.Qt
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def in_edit():
    return gdoc().getInEdit() is not None


def view3d():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0]


def gl():
    return view3d().graphicsView().viewport()


def win():
    """The main window's QWindow, where the pointer goes in"""
    return FreeCADGui.getMainWindow().windowHandle()


def inside(dx=0, dy=0):
    """A point over nothing: right of the vertical axis, below the line. Over
    the axis it is preselected, and an Escape puts that out and does no more"""
    g = gl().mapToGlobal(QtCore.QPoint(int(gl().width() * 0.4) + dx,
                                       int(gl().height() * 0.75) + dy))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def report():
    """The Report view's text, whether its dock shows or not"""
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return w.toPlainText()
    return None


def warnings():
    return (report() or "").count(WARNING)


def layout():
    """The docks shown and their sizes, the view area's and the 3D view's size"""
    mw = FreeCADGui.getMainWindow()
    out = []
    for d in sorted(mw.findChildren(QtWidgets.QDockWidget), key=lambda d: d.objectName()):
        out.append("%s %s %dx%d" % (d.objectName(), d.isVisible(), d.width(), d.height()))
    area = mw.findChild(QtWidgets.QMdiArea)
    out.append("area %dx%d" % (area.width(), area.height()) if area else "area None")
    out.append("view %dx%d" % (gl().width(), gl().height()))
    return out


def escape(shift=False):
    if shift:
        QtTest.QTest.keyClick(gl(), Qt.Key_Escape, Qt.ShiftModifier)
    else:
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                gl(), QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    settle(0.8)


def held_escape(shift=False):
    """Middle button down over the 3D view, a little pan, Escape, release"""
    start = inside()
    QtTest.QTest.mouseMove(win(), start)
    settle(0.3)
    QtTest.QTest.mousePress(win(), Qt.MiddleButton, Qt.NoModifier, start)
    settle(0.1)
    for i in range(1, 4):
        QtTest.QTest.mouseMove(win(), inside(5 * i, 3 * i))
        settle(0.05)
    held = QtWidgets.QApplication.mouseButtons() == Qt.MiddleButton
    under = FreeCADGui.Selection.getPreselection().ObjectName
    check("(nothing is under the pointer)", not under, under)
    escape(shift)
    QtTest.QTest.mouseRelease(win(), Qt.MiddleButton, Qt.NoModifier, inside(15, 9))
    settle(0.6)
    return held


def case(tag, shift, warn):
    if not in_edit():
        gdoc().setEdit(state["sketch"])
        settle(1.0)
    gl().setFocus()
    settle(0.3)
    w0, lay0 = warnings(), layout()
    held = held_escape(shift)
    check("%s: the middle button is held at the Escape" % tag, held)
    w1, lay1 = warnings(), layout()
    if warn:
        check("%s: the warning comes" % tag, w1 == w0 + 1, "%d -> %d" % (w0, w1))
    else:
        check("%s: no warning" % tag, w1 == w0, "%d -> %d" % (w0, w1))
        changed = [(a, b) for a, b in zip(lay0, lay1) if a != b]
        check("%s: the docks and the 3D view keep their size" % tag, lay0 == lay1, changed)
    check("%s: the edit stays" % tag, in_edit())


def run():
    try:
        import Part
        import Sketcher

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)), False)
        doc.recompute()
        state["sketch"] = sk
        settle(0.5)
        gdoc().setEdit(sk)
        settle(1.0)
        view3d().setNavigationType("Gui::CADNavigationStyle")
        view3d().viewTop()
        view3d().fitAll()
        settle(0.5)
        if not check("(the Report view is found)", report() is not None):
            return
        case("Escape, default settings", False, False)
        FreeCAD.ParamGet(VIEW).SetBool("EscapeEndsEdit", True)
        settle(0.3)
        case("Escape, EscapeEndsEdit on", False, True)
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        settle(0.3)
        case("Shift+Esc (End edit), default settings", True, True)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        if gdoc() and gdoc().getInEdit():
            gdoc().resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
