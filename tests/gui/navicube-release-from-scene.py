"""A drag that began in the scene keeps its release over the navigation cube
(register 693, its release half).

What the highlight shows is what a click does, and a press is decided by
where it lands. NaviCubeImplementation::mouseReleased acted on any left
release over a cube face, wherever the press had begun: a box selection
dragged from the scene and let go over the cube turned the view, and the
cube kept the release, so the box never ended; an orbit let go there snapped
to the face's view.

Claims, on a box seen isometric, the cube's top face as the place let go:
  - (control) the cube is shown, the view's middle clear of it;
  - a box selection dragged from the scene's lower left onto the cube's top
    face: the camera does not turn, and the box ends -- the box under it is
    selected, a click after that selects normally;
  - a Gesture orbit (a left drag on empty space) let go over the cube's top
    face: the release adds no turn -- the camera is where the last move had
    it -- and the drag is over: a move after it turns nothing;
  - (control) a press and a release on the cube's top face turn the view.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import cube_box, in_view_clear_of_cube  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CubeRelease"
V = FreeCAD.Vector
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


def view3d():
    return FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")[0]


def gl():
    return view3d().graphicsView().viewport()


def win():
    return FreeCADGui.getMainWindow().windowHandle()


def to_window(p):
    """A viewport point (x, y), origin top left, in the main window's
    coordinates"""
    g = gl().mapToGlobal(QtCore.QPoint(int(p[0]), int(p[1])))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def orientation():
    return view3d().getCameraOrientation()


def turned(a, b):
    """Whether two camera orientations differ by more than a hair (q and -q
    are the same turn)"""
    dot = abs(sum(x * y for x, y in zip(a.Q, b.Q)))
    return dot < 1.0 - 1e-6


def escape():
    """Escape to the view: ends a box selection still waiting"""
    from PySide import QtGui

    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            gl(), QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.6)


def drag(a, b, steps=20, at_last=None):
    """A left press at viewport point a, moves to b, at_last() called after
    the last move, the release at b"""
    settle(0.8)  # past the double-click interval
    QtTest.QTest.mouseMove(win(), to_window(a))
    settle(0.2)
    QtTest.QTest.mousePress(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, to_window(a))
    settle(0.1)
    for i in range(1, steps + 1):
        p = (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        QtTest.QTest.mouseMove(win(), to_window(p))
        settle(0.03)
    settle(0.3)
    got = at_last() if at_last else None
    QtTest.QTest.mouseRelease(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, to_window(b))
    settle(0.8)
    return got


def click(p):
    drag(p, p, steps=1)


def selected():
    return [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx("*")]


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(1.0)
        view3d().viewIsometric()
        view3d().fitAll()
        # the box small in the middle, room round it
        view3d().getCameraNode().scaleHeight(3.0)
        settle(1.0)
        gl().setFocus()
        sq = cube_box(view3d())
        mid = (gl().width() // 2, gl().height() // 2)
        if not check("(control) the cube is shown, the view's middle clear of it",
                     sq is not None and in_view_clear_of_cube(view3d(), [mid])[0],
                     (mid, sq)):
            finish()
            return
        size = sq[2] - sq[0]
        # the top face, seen isometric: above the corner at the cube's middle
        top = ((sq[0] + sq[2]) // 2, (sq[1] + sq[3]) // 2 - int(0.22 * size))
        start = (40, gl().height() - 40)
        note("INFO the view %dx%d, the cube's square %s, its top face at %s, drags from %s"
             % (gl().width(), gl().height(), sq, top, start))
        home = orientation()

        # a box selection from the scene, let go over the cube
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.runCommand("Std_BoxSelection")
        settle(0.5)
        drag(start, top)
        after = orientation()
        check("a box selection let go over the cube's top face: the camera does not turn",
              not turned(home, after), (home.Q, after.Q))
        check("and the box ends: the box under it is selected", selected() == ["Box"],
              selected())
        escape()  # a box the release did not reach would still wait
        FreeCADGui.Selection.clearSelection()
        view3d().setCameraOrientation(home)
        settle(0.5)
        click(mid)
        check("(and a click after it selects normally: the box at the view's middle)",
              selected() == ["Box"], selected())
        FreeCADGui.Selection.clearSelection()
        settle(0.3)

        # a Gesture orbit from empty space, let go over the cube
        view3d().setNavigationType("Gui::GestureNavigationStyle")
        settle(0.3)
        last = drag(start, top, at_last=orientation)
        after = orientation()
        check("a Gesture orbit let go over the cube's top face: (control) the drag turned "
              "the camera", turned(home, last), (home.Q, last.Q))
        check("the release adds no turn: the camera is where the last move had it",
              not turned(last, after), (last.Q, after.Q))
        QtTest.QTest.mouseMove(win(), to_window(mid))
        settle(0.5)
        moved = orientation()
        check("and the drag is over: a move after it turns nothing", not turned(after, moved),
              (after.Q, moved.Q))
        view3d().setNavigationType("Gui::CADNavigationStyle")
        view3d().setCameraOrientation(home)
        settle(0.5)

        # a click on the face is the cube's
        click(top)
        settle(1.5)  # the view's turn is animated
        check("(control) a press and a release on the cube's top face turn the view",
              turned(home, orientation()), (home.Q, orientation().Q))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
