"""A box or lasso selection made inside an edit gives the view back as the
edit had it (366).

Std_BoxSelection, Std_BoxElementSelection and Std_LassoElementSelection
mark the view as editing while they wait for their corners and, ended,
marked it as not editing whatever it was before. Inside a sketch edit
that turned the edit's own mark off while the edit went on: Measure
distance came on in the middle of the sketch, and with the Gesture style
a drag turned the camera out of the sketch's plane.

Read here by what the user meets: Measure distance's enabled state (it is
enabled exactly when the view is not editing, and the document holds a
shape), and whether a left drag on empty space turns the camera with the
Gesture navigation style (it does not while the view is editing).

Claims:
  - in a sketch edit, after each command ended by Escape and, for the two
    box commands, by a finished box (dragged over empty space): Measure
    distance is still disabled, a Gesture drag does not turn the camera,
    and the edit is still on;
  - outside an edit, after each of them: Measure distance is enabled and
    a Gesture drag turns the camera, as before;
  - the edit left while a box is waiting, then Escape: nothing of the edit
    is given back -- Measure distance is enabled and a Gesture drag turns
    the camera;
  - a second view closed while a box waits in it: the first view is as it
    was (Measure distance enabled outside an edit) and the program goes on;
  - a sketch tool (Line) waiting for its first point: its cursor is the
    same before a box selection and after one ended by Escape.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "BoxKeepsEdit"
COMMANDS = ("Std_BoxSelection", "Std_BoxElementSelection", "Std_LassoElementSelection")
BOXES = ("Std_BoxSelection", "Std_BoxElementSelection")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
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


def escape():
    w = gl()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.6)


def press(local, move=None):
    """a left click, or a left drag by `move`, at a point of the 3D view;
    through the main window's QWindow, the way that reaches Coin"""
    # past the double-click interval since the last click
    settle(0.8)
    mw = FreeCADGui.getMainWindow()
    win = mw.windowHandle()
    p = gl().mapTo(mw, local)
    QtTest.QTest.mouseMove(win, p)
    settle(0.2)
    QtTest.QTest.mousePress(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
    settle(0.1)
    q = p
    if move is not None:
        for i in range(1, 11):
            q = p + move * i / 10
            QtTest.QTest.mouseMove(win, q)
            settle(0.03)
    QtTest.QTest.mouseRelease(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, q)
    settle(0.6)


def measure_enabled():
    return FreeCADGui.isCommandActive("Std_MeasureDistance")


def gesture_turns():
    """with the Gesture style, does a left drag on empty space turn the
    camera? The style and the camera put back after"""
    v = view3d()
    v.setNavigationType("Gui::GestureNavigationStyle")
    settle(0.3)
    before = v.getCameraOrientation()
    press(QtCore.QPoint(60, 60), QtCore.QPoint(120, 60))
    after = v.getCameraOrientation()
    v.setCameraOrientation(before)
    settle(0.2)
    v.setNavigationType("Gui::CADNavigationStyle")
    settle(0.3)
    return not after.isSame(before, 1e-6)


def arm(command):
    gl().setFocus()
    settle(0.2)
    FreeCADGui.runCommand(command)
    settle(0.5)


def end(how):
    if how == "Escape":
        escape()
    else:
        # a box over empty space, left to right: picks nothing
        press(QtCore.QPoint(40, 40), QtCore.QPoint(60, 40))


def cursor_of():
    """the view's cursor, as the viewer sets it (on the graphics view): its
    shape, and its picture for a drawn one"""
    c = view3d().graphicsView().cursor()
    shape = c.shape()
    key = None
    if shape == QtCore.Qt.BitmapCursor:
        img = c.pixmap().toImage()
        key = (img.width(), img.height(), bytes(img.constBits())[:4096] if img.width() else b"")
    return shape.name, c.hotSpot().toTuple(), key


def enter(sk):
    gdoc().setEdit(sk)
    settle(1.0)
    gl().setFocus()
    settle(0.3)


def leave():
    if in_edit():
        gdoc().resetEdit()
        settle(0.8)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 5, 0)), False)
        doc.recompute()
        settle(0.5)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        # the readings themselves, before anything: they tell the two apart
        out_measure, out_turns = measure_enabled(), gesture_turns()
        enter(sk)
        in_measure, in_turns = measure_enabled(), gesture_turns()
        if not check("the readings tell an edit from none: Measure distance and a Gesture "
                     "drag", out_measure and out_turns and not in_measure and not in_turns,
                     (out_measure, out_turns, in_measure, in_turns)):
            return

        # in a sketch edit, each command and each end
        for command in COMMANDS:
            for how in ("Escape", "a finished box") if command in BOXES else ("Escape",):
                leave()
                enter(sk)
                arm(command)
                end(how)
                m, t = measure_enabled(), gesture_turns()
                check("in a sketch edit, %s ended by %s: Measure distance still disabled, a "
                      "Gesture drag still does not turn, the edit on" % (command, how),
                      not m and not t and in_edit(), (m, t, in_edit()))

        # outside an edit, the same
        leave()
        for command in COMMANDS:
            for how in ("Escape", "a finished box") if command in BOXES else ("Escape",):
                arm(command)
                end(how)
                m, t = measure_enabled(), gesture_turns()
                check("outside an edit, %s ended by %s: Measure distance enabled, a Gesture "
                      "drag turns" % (command, how), m and t, (m, t))

        # the edit left while a box waits, then Escape
        enter(sk)
        arm("Std_BoxSelection")
        gdoc().resetEdit()
        settle(0.8)
        escape()
        m, t = measure_enabled(), gesture_turns()
        check("the edit left while a box waits, then Escape: nothing of the edit given back "
              "-- Measure distance enabled, a Gesture drag turns", m and t and not in_edit(),
              (m, t, in_edit()))

        # a second view closed while a box waits in it
        first = view3d()
        FreeCADGui.runCommand("Std_ViewCreate")
        settle(1.0)
        views = gdoc().mdiViewsOfType("Gui::View3DInventor")
        second = [v for v in views if v is not first]
        if check("a second view made", len(second) == 1, len(views)):
            second[0].graphicsView().viewport().setFocus()
            settle(0.2)
            FreeCADGui.runCommand("Std_BoxSelection")
            settle(0.5)
            second[0].close()
            settle(1.0)
            area = mw.findChild(QtWidgets.QMdiArea)
            for sub in area.subWindowList():
                if sub.widget() is not None and "BoxKeepsEdit" in sub.windowTitle():
                    area.setActiveSubWindow(sub)
            settle(0.5)
            m, t = measure_enabled(), gesture_turns()
            check("a second view closed while a box waits in it: the first as it was -- "
                  "Measure distance enabled, a Gesture drag turns", m and t, (m, t))

        # a sketch tool's cursor across a box selection ended by Escape
        enter(sk)
        FreeCADGui.runCommand("Sketcher_CreateLine")
        settle(0.6)
        mwin = mw.windowHandle()
        spot = gl().mapTo(mw, QtCore.QPoint(80, 80))
        QtTest.QTest.mouseMove(mwin, spot)
        settle(0.4)
        tool = cursor_of()
        arm("Std_BoxSelection")
        armed = cursor_of()
        escape()
        QtTest.QTest.mouseMove(mwin, spot + QtCore.QPoint(4, 4))
        settle(0.4)
        after = cursor_of()
        note("INFO cursors: the Line tool %s; a box waiting %s; after its Escape %s"
             % (tool[:2], armed[:2], after[:2]))
        check("the Line tool's cursor is the same before a box selection and after one ended "
              "by Escape", after == tool, (tool[:2], after[:2]))
        escape()
        escape()
        leave()
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            leave()
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
