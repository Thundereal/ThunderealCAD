"""A press soon after a click, but elsewhere, is a press, not a double click.

NavigationStyle::processClickEvent() held a button-1 press made within the
double-click interval of the last one until its release -- the second
press of a double click, kept from a dialog it may open (issue #0002433).
It asked the time alone: a press anywhere in the view within the interval
was held, and the drag it started never began. On an Intel Mac whose
session had a 1400 ms interval (Qt's usual is 500; the session's setting,
its cause not found) every sketch drag begun within 1.4 s of the last
click did nothing: GuiSketchUndoDuringDrag, GuiSketchArcLabels and
GuiSketchDragArcConic failed there, and passed with the interval set to
400 ms. A double click is now also near the first press, as Qt asks of
one (QStyleHints::mouseDoubleClickDistance).

Measured with the interval set to 1400 ms here, whatever the box's:

  - in a sketch, a click on nothing, then at once a press on a line's end
    far from it and a drag: the end moves;
  - outside an edit, in the default (CAD) style, a click, then at once a
    press elsewhere: the scene graph has the press when it is made, not
    held to its release (a dragger's drag starts on it);
  - the controls: two presses at one spot within the interval are still a
    double click -- the second is held to its release in the 3D view, and
    in a sketch a double click on an edge selects its wire.

Clicks are real press / move / release events on the viewport, the sketch's
element preselected through Gui.Selection as sketch-undo-during-drag.py
does. Scored against the tree before the fix: see the commit message.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_pointf  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "NaviDoubleClick"
INTERVAL = 1400
# Line A (GeoId 0) and line B (GeoId 1) joined end to end: a wire. Line C
# (GeoId 2) apart; its start is Vertex5.
A = ((0.0, 0.0), (20.0, 0.0))
B = ((20.0, 0.0), (20.0, 20.0))
C = ((-30.0, 20.0), (-30.0, 0.0))
C_TO = (-24.0, 26.0)
NOTHING = (-30.0, -25.0)
state = {"done": False, "events": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.0):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def viewport():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        name = w.metaObject().className()
        if ("Quarter" in name or "View3DInventorViewer" in name) and w.isVisible():
            return w
    return None


def mouse(w, typ, world, button, buttons):
    view = FreeCADGui.getDocument(DOC).ActiveView
    p = view.getPointOnViewport(FreeCAD.Vector(world[0], world[1], 0))
    p = view_pointf(view, *p)
    QtWidgets.QApplication.sendEvent(
        w, QtGui.QMouseEvent(typ, p, w.mapToGlobal(p), button, buttons,
                             QtCore.Qt.NoModifier))
    settle()


L, N = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
E = QtCore.QEvent


def press(w, world):
    mouse(w, E.MouseButtonPress, world, L, L)


def release(w, world):
    mouse(w, E.MouseButtonRelease, world, L, N)


def click(w, world):
    press(w, world)
    release(w, world)


def selected():
    sel = FreeCADGui.Selection.getSelectionEx(DOC)
    return sorted(n for s in sel for n in s.SubElementNames)


def on_button(info):
    # the scene graph's own view of button 1: when each press and release
    # reached it
    if info.get("Button") == "BUTTON1":
        state["events"].append((info.get("State"), time.monotonic()))


def run():
    try:
        import Part
        import Sketcher

        app = QtWidgets.QApplication.instance()
        hints = QtGui.QGuiApplication.styleHints()
        note("INFO the box's double-click interval %d ms, distance %d px; set to %d ms here"
             % (app.doubleClickInterval(), hints.mouseDoubleClickDistance(), INTERVAL))
        state["interval"] = app.doubleClickInterval()
        app.setDoubleClickInterval(INTERVAL)

        V = FreeCAD.Vector
        FreeCADGui.getMainWindow().showMaximized()
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for a, b in (A, B, C):
            sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
        sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
        doc.recompute()
        FreeCADGui.getDocument(DOC).setEdit(sk)
        view = FreeCADGui.getDocument(DOC).ActiveView
        view.viewTop()
        state["sk"] = sk
        QtCore.QTimer.singleShot(1500, in_sketch)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


def in_sketch():
    try:
        sk = state["sk"]
        view = FreeCADGui.getDocument(DOC).ActiveView
        cam = view.getCameraNode()
        cam.position.setValue(-5.0, 0.0, cam.position.getValue()[2])
        cam.height.setValue(90.0)
        settle(1.0)
        w = viewport()
        if not check("the viewer widget is found", w is not None):
            finish()
            return

        # A click on nothing, then at once a drag of line C's start
        FreeCADGui.Selection.clearPreselection()
        settle(INTERVAL / 1000.0 + 0.2)
        began = time.monotonic()
        click(w, NOTHING)
        FreeCADGui.Selection.setPreselection(sk, "Vertex5")
        press(w, C[0])
        mid = ((C[0][0] + C_TO[0]) / 2, (C[0][1] + C_TO[1]) / 2)
        mouse(w, E.MouseMove, mid, N, L)
        mouse(w, E.MouseMove, C_TO, N, L)
        release(w, C_TO)
        within = time.monotonic() - began
        settle(0.5)
        FreeCADGui.Selection.clearPreselection()
        p = sk.Geometry[2].StartPoint
        check("a press far from a click just made starts a drag: the end moves",
              abs(p.x - C_TO[0]) < 1.0 and abs(p.y - C_TO[1]) < 1.0,
              "(%.3f, %.3f), want %s; the drag began %.2f s after the click, within %d ms"
              % (p.x, p.y, C_TO, within, INTERVAL))

        # The control: a double click on an edge selects its wire
        FreeCADGui.Selection.clearSelection()
        settle(INTERVAL / 1000.0 + 0.2)
        at = (10.0, 0.0)
        for _ in range(2):
            FreeCADGui.Selection.setPreselection(sk, "Edge1")
            click(w, at)
        settle(0.3)
        got = selected()
        check("two clicks at one spot within the interval are a double click: the wire",
              got == ["Edge1", "Edge2"], got)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.getDocument(DOC).resetEdit()
        settle(1.0)
        QtCore.QTimer.singleShot(500, outside)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


def outside():
    try:
        view = FreeCADGui.getDocument(DOC).ActiveView
        view.viewTop()
        settle(0.5)
        w = viewport()
        cb = view.addEventCallback("SoMouseButtonEvent", on_button)
        try:
            # A click, then at once a press elsewhere: had by the scene graph
            # when it is made
            settle(INTERVAL / 1000.0 + 0.2)
            click(w, NOTHING)
            state["events"] = []
            press(w, (25.0, 25.0))
            pressed = time.monotonic()
            settle(0.4)
            had = [t for s, t in state["events"] if s == "DOWN"]
            release(w, (25.0, 25.0))
            check("outside an edit, a press far from a click just made reaches the scene "
                  "graph when it is made",
                  bool(had) and had[0] - pressed < 0.2,
                  "presses seen %s s after it, before its release"
                  % [round(t - pressed, 2) for t in had])

            # The control: the second press at one spot is held to its release
            settle(INTERVAL / 1000.0 + 0.2)
            click(w, NOTHING)
            state["events"] = []
            press(w, NOTHING)
            settle(0.4)
            before = [s for s, _ in state["events"]]
            release(w, NOTHING)
            after = [s for s, _ in state["events"]]
            check("and a second press at the same spot within the interval is still held "
                  "to its release, as a double click's",
                  before == [] and "DOWN" in after, "before the release %s, after %s"
                  % (before, after))
        finally:
            view.removeEventCallback("SoMouseButtonEvent", cb)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if "interval" in state:
        QtWidgets.QApplication.instance().setDoubleClickInterval(state["interval"])
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
