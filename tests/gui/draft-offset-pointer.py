"""Draft_Offset follows the pointer (769).

It did not (2026-12-21): with a wire selected, Draft_Offset drew no ghost
and took no offset however the pointer moved. Its mouse handler passes the
wire's Shape.Edges to draftgeoutils.geometry.findPerpendicular, which tells
a list of edges from a shape with isinstance(edges, list). Shape.Edges has
been a Part.ShapeList, not a list, since efc4d9bee2 (2026-08-22): the
function took it for a shape, asked it for .Edges, printed "Doesn't have
'Edges'" and answered None, so the command never had a direction.

One document, one three-point wire, top view. Draft_Offset is run on it,
the pointer is moved below its first segment with mouse events sent to the
window (no real cursor), and 2 is typed into the panel. Claims: the move
gives the command a direction; the wire is moved 2 below, in place (Copy
off).

Run through scripts/gui-test.sh (isolated configuration, external
timeout), or by hand as `Thundereal <this script>` with GT_OUT set.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(ms):
    end = time.time() + ms / 1000.0
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.ActiveDocument.ActiveView


def tb():
    return FreeCADGui.draftToolBar


def to_window(x, y):
    # a view point (origin bottom left) to main window coordinates
    width, height = view().getSize()
    viewport = view().graphicsView().viewport()
    r = viewport.devicePixelRatioF()  # the view's pixels are the screen's
    g = viewport.mapToGlobal(QtCore.QPoint(int(round(x / r)), int(round((height - 1 - y) / r))))
    return mw().mapFromGlobal(g)


def move_to(p):
    # mouse events to the window handle: the real cursor never moves
    x, y = view().getPointOnScreen(p)
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(x - 2, y))
    pump(30)
    QtTest.QTest.mouseMove(win, to_window(x, y))
    pump(60)


def type_into(field, text):
    field.setFocus()
    pump(20)
    field.selectAll()
    QtTest.QTest.keyClicks(field, str(text))
    pump(20)
    QtTest.QTest.keyClick(field, Qt.Key_Return)
    pump(80)


def fmt(v):
    return "(%.3f, %.3f, %.3f)" % (v.x, v.y, v.z)


def run():
    try:
        import Draft
        import draftutils.params as params

        FreeCADGui.activateWorkbench("DraftWorkbench")
        pump(400)
        doc = FreeCAD.newDocument("DraftOffsetPointer")
        pump(400)
        FreeCADGui.runCommand("Std_ViewTop")
        FreeCADGui.runCommand("Std_OrthographicCamera")
        cam = view().getCameraNode()
        cam.position.setValue(15, 20, 100)
        cam.height.setValue(80)
        pump(300)
        snapper = FreeCADGui.Snapper
        for name in snapper.snaps:
            snapper.toggle_snap(name, name in ("Lock", "Endpoint", "Midpoint", "Grid"))
        params.set_param("CopyMode", False)

        wire = Draft.make_wire([V(0, 10, 0), V(30, 10, 0), V(30, 30, 0)])
        doc.recompute()
        pump(300)
        note("INFO Shape.Edges is %s" % type(wire.Shape.Edges).__name__)

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, wire.Name)
        pump(100)
        FreeCADGui.runCommand("Draft_Offset")
        pump(400)
        cmd = FreeCAD.activeDraftCommand
        note("INFO command %s, Copy ticked %s" % (type(cmd).__name__ if cmd else None, tb().isCopy.isChecked()))
        if tb().isCopy.isChecked():
            tb().isCopy.setChecked(False)
        for p in ((15, 6, 0), (15.5, 5.5, 0), (16, 5, 0)):
            move_to(V(*p))
        dvec = getattr(cmd, "dvec", None)
        check("the pointer below the wire gives Draft_Offset a direction", dvec is not None, dvec)

        type_into(tb().radiusValue, 2)
        pump(400)
        doc.recompute()
        pump(200)
        pts = [v.Point for v in wire.Shape.Vertexes]
        first = pts[0] if pts else V(0, 0, 0)
        check("typing 2 moves the wire 2 below, in place",
              len(doc.Objects) == 1 and abs(first.y - 8) < 1e-6 and abs(first.x) < 1e-6,
              "objects %s, wire %s" % ([o.Name for o in doc.Objects], [fmt(p) for p in pts]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        if FreeCAD.activeDraftCommand:
            tb().escape()
            pump(200)
    except Exception:
        note("cleanup: " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(3000, run)
