"""How far a press may move and still be a click is the same on every screen (1339).

The Gesture and the Maya-Gesture navigation styles hold a press until the
pointer has gone as far as a drag begins (QApplication's startDragDistance, or
View/GestureMoveThreshold), which is in points. They compared it with the way
in the view's own pixels: on a screen of 2x half the way turned the view, and a
hand's shake made a click into a turn.

The distance is set to 10 here. In each style, over a box: a press, a move of 8
points and the release leave the view as it is -- in the Gesture style the box
is selected by it -- and a move of 13 points turns it. In the Maya-Gesture
style the view is turned with Alt held. Then in the Gesture style the same with
GestureMoveThreshold 20: 17 points and 24.

The Gesture style asks Qt which buttons are down before it turns the view, so
its events go in through the main window, as the system's do: one sent to the
view's widget leaves Qt with none. Alt can not be held in a move sent that way,
and the Maya-Gesture style does not ask: its events are sent to the widget.

Registered twice, the second time with QT_SCALE_FACTOR=2.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point, view_ratio, view_widget  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetBool("UseSpinningAnimations", False)
DOC = "PressOrMove"
Qt = QtCore.Qt
E = QtCore.QEvent
DISTANCE = 10


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def send(kind, at, button, buttons, held):
    w = view_widget(view())
    if held == Qt.NoModifier:
        main = FreeCADGui.getMainWindow()
        there = main.mapFromGlobal(w.mapToGlobal(at))
        if kind == E.MouseMove:
            QtTest.QTest.mouseMove(main.windowHandle(), there)
        elif kind == E.MouseButtonPress:
            QtTest.QTest.mousePress(main.windowHandle(), button, held, there)
        else:
            QtTest.QTest.mouseRelease(main.windowHandle(), button, held, there)
        pump(0.0)
        return
    p = QtCore.QPointF(at)
    QtWidgets.QApplication.sendEvent(
        w, QtGui.QMouseEvent(kind, p, QtCore.QPointF(w.mapToGlobal(at)), button, buttons, held))
    pump(0.0)


def turned():
    return view().getCameraOrientation().Q


def press_move_release(points, held):
    """A press on the box's front, so many points of a move in steps of one,
    and the release: (how far the view turned, what is selected)"""
    view().viewFront()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    FreeCADGui.Selection.clearSelection()
    # past the double click's time, so that no press is held for one
    pump(1.2)
    at = view_point(view(), *view().getPointOnViewport(FreeCAD.Vector(5, 0, 5)))
    before = turned()
    send(E.MouseMove, at, Qt.NoButton, Qt.NoButton, held)
    pump(0.1)
    send(E.MouseButtonPress, at, Qt.LeftButton, Qt.LeftButton, held)
    for d in range(1, points + 1):
        at = QtCore.QPoint(at.x() + 1, at.y())
        send(E.MouseMove, at, Qt.NoButton, Qt.LeftButton, held)
    send(E.MouseButtonRelease, at, Qt.LeftButton, Qt.NoButton, held)
    pump(0.5)
    after = turned()
    picked = ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
              for s in FreeCADGui.Selection.getSelectionEx("", 0)]
    return max(abs(a - b) for a, b in zip(before, after)), picked


def style(name, held, under, over, selects):
    view().setNavigationType("Gui::" + name)
    pump(0.3)
    what = "%s, a drag begins at %d points" % (name, (under + over) // 2)
    turn, picked = press_move_release(under, held)
    check("%s: a press moved %d points leaves the view as it is" % (what, under),
          turn < 1e-6, turn)
    if selects:
        check("%s: ... and selects the box, as a click" % what,
              len(picked) == 1 and picked[0].startswith("Box."), picked)
    turn, picked = press_move_release(over, held)
    check("%s: a press moved %d points turns the view" % (what, over), turn > 1e-4, turn)
    if selects:
        check("%s: ... and selects nothing" % what, picked == [], picked)


def run():
    app = QtWidgets.QApplication.instance()
    had = app.startDragDistance()
    try:
        # read by a style as it is made
        app.setStartDragDistance(DISTANCE)
        FreeCADGui.getMainWindow().showNormal()
        FreeCADGui.getMainWindow().resize(1280, 800)
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = box.Height = 10
        doc.recompute()
        pump(1.0)
        note("INFO ratio %s, the distance was %d" % (view_ratio(view()), had))
        style("GestureNavigationStyle", Qt.NoModifier, 8, 13, True)
        style("MayaGestureNavigationStyle", Qt.AltModifier, 8, 13, False)
        VIEW.SetInt("GestureMoveThreshold", 20)
        style("GestureNavigationStyle", Qt.NoModifier, 17, 24, True)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    VIEW.RemInt("GestureMoveThreshold")
    app.setStartDragDistance(had)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
