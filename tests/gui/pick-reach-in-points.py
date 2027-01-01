"""A pick reaches as far under the hand on every screen (register 1339).

View/PickRadius was taken as the screen's own pixels: on a screen of 2x, where
a point has two of them, the pointer reached half as far. Measured on a Mac
with the setting as it comes, 5, the pointer moved a point at a time across an
edge: picked at 10 places at 1x and at 6 at 2x; a vertex 10 and 5; a datum
point 10 and 4. Now the setting is in points and a view multiplies it by the
ratio of the screen it is on.

A Part box and a PartDesign datum point, seen from the front. Claims, the
pointer moved through the main window a whole point at a time, so that they
are the same at any ratio:
  1. an edge, a vertex and a datum point are preselected as far as 5 points to
     either side, a point more or less;
  2. a click selects an edge 4 points off, and not 7 points off;
  3. with PickRadius 9, set with the view open, the edge as far as 9; back at 5
     as far as 5;
  4. the draggers' picks reach as far: the event action's radius is the
     setting times the ratio;
  5. a script's own radius is in the view's pixels, as ever: getObjectInfo()
     with 5 finds the edge 3 pixels off and not 8 pixels off; without one it
     reaches as the pointer does; the viewer gives back the radius it is set;
  6. of a short edge, 18 points long, the vertices take the pointer within 2
     points of its ends -- how near is set in the model's units, not by the
     radius -- and the edge in its middle: a wider reach does not take the
     vertex where the edge is taken on a screen of 1x;
  7. in a sketch, a line and a point of it are preselected as far.

Registered twice, the second time with QT_SCALE_FACTOR=2.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_ratio, view_to_window  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetBool("CornerCoordSystem", False)
DOC = "PickReach"
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def preselected():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def until(done, most=0.5):
    """Until it is so, `most` seconds at the longest"""
    end = time.monotonic() + most
    while not done() and time.monotonic() < end:
        pump(1)


def under(at, want=""):
    """What is preselected with the pointer at a point of the main window, come
    to from well off it; `want`, or anything, is waited for. A pick follows the
    one before after 0.1 s at the earliest (View/PreSelectionDelay), and so does
    the end of what was lit: that is waited for first"""
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, QtCore.QPoint(at.x() + 70, at.y() + 70))
    pump(4)
    until(lambda: not preselected())
    QtTest.QTest.mouseMove(win, at)
    until(lambda: preselected() and want.lower() in preselected().lower())
    return preselected()


def places(at, way, reach):
    """The points of the window from the one that shows `at`, `way` a step"""
    c = view_to_window(view(), *view().getPointOnViewport(at))
    return [QtCore.QPoint(c.x() + d * way[0], c.y() + d * way[1])
            for d in range(-reach, reach + 1)]


def width(at, way, want, reach=16):
    """At how many points in a row across `at` the pointer has `want` lit"""
    # in a sketch being edited an element is preselected as "edge1"
    hits = [want.lower() in under(p, want).lower() for p in places(at, way, reach)]
    if True not in hits:
        return 0, hits
    first, last = hits.index(True), len(hits) - 1 - hits[::-1].index(True)
    return last - first + 1 if all(hits[first:last + 1]) else -1, "".join(
        "x" if h else "." for h in hits)


def reaches(name, at, way, want, radius):
    got, seen = width(at, way, want)
    # as far as the radius to either side: at a whole point the end of it, and
    # the place itself, may fall to one side or the other
    check("%s is preselected as far as %g points to either side" % (name, radius),
          2 * radius - 1 <= got <= 2 * radius + 2, "at %s points in a row: %s" % (got, seen))


def click(at):
    under(at)
    QtTest.QTest.mouseClick(mw().windowHandle(), Qt.LeftButton, Qt.NoModifier, at)
    pump(30)
    got = ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
           for s in FreeCADGui.Selection.getSelectionEx("", 0)]
    FreeCADGui.Selection.clearSelection()
    pump(20)
    return got


def scale(points_per_mm, centre):
    """The view from the front, so many points of it to the millimetre"""
    cam = view().getCameraNode()
    height = view().getSize()[1] / view_ratio(view())
    cam.height.setValue(height / points_per_mm)
    p = cam.position.getValue()
    cam.position.setValue(centre.x, p[1], centre.z)
    pump(40)


def model():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 40
    body = doc.addObject("PartDesign::Body", "Body")
    point = body.newObject("PartDesign::Point", "DatumPoint")
    point.Placement.Base = V(-30, 0, 20)
    # a vertex with no edge at it, which would share the pointer with it
    alone = doc.addObject("Part::Feature", "Alone")
    alone.Shape = Part.Vertex(V(-30, 0, 40))
    # an edge of 3 mm on the front, 18 points long at 6 to the millimetre
    small = doc.addObject("Part::Feature", "Small")
    small.Shape = Part.makeLine(V(-20, 0, 45), V(-17, 0, 45))
    doc.recompute()
    view().viewFront()
    view().setCameraType("Orthographic")
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(80)
    scale(6.0, V(0, 0, 30))
    return doc


def in_the_view(ratio):
    edge, across = V(40, 0, 20), (1, 0)
    reaches("an edge", edge, across, "Box.Edge", 5)
    reaches("a vertex", V(-30, 0, 40), across, "Alone.Vertex", 5)
    reaches("a datum point", V(-30, 0, 20), across, "DatumPoint", 5)

    c = view_to_window(view(), *view().getPointOnViewport(edge))
    near_by, off = (click(QtCore.QPoint(c.x() + d, c.y())) for d in (4, 7))
    check("a click selects the edge 4 points off, and not 7 points off",
          len(near_by) == 1 and near_by[0].startswith("Box.") and ".Edge" in near_by[0]
          and off == [], (near_by, off))

    VIEW.SetFloat("PickRadius", 9.0)
    pump(30)
    reaches("with PickRadius 9 the edge", edge, across, "Box.Edge", 9)
    VIEW.SetFloat("PickRadius", 5.0)
    pump(30)
    reaches("with PickRadius 5 again the edge", edge, across, "Box.Edge", 5)

    viewer = view().getViewer()
    action = viewer.getSoEventManager().getHandleEventAction()
    check("what is dragged is picked as far: the event action's radius",
          abs(action.getPickRadius() - 5.0 * ratio) < 1e-3,
          "%s at a ratio of %s" % (action.getPickRadius(), ratio))

    x, y = view().getPointOnViewport(edge)
    by_script = [view().getObjectInfo((x + d, y), 5.0) for d in (3, 8)]
    check("a script's own radius is in the view's pixels: 5 finds the edge 3 off, not 8 off",
          by_script[0] is not None and by_script[1] is None, by_script)
    plain = [view().getObjectInfo((int(x + d * ratio), y)) for d in (4, 7)]
    check("without one a script reaches as the pointer: 4 points off, and not 7 points off",
          plain[0] is not None and plain[1] is None, plain)
    was = viewer.getPickRadius()
    viewer.setPickRadius(was)
    check("the viewer gives back the radius it was set", viewer.getPickRadius() == was == 5.0,
          (was, viewer.getPickRadius()))


def in_order():
    """The vertices of a short edge and the edge between them"""
    a, b = (view_to_window(view(), *view().getPointOnViewport(p))
            for p in (V(-20, 0, 45), V(-17, 0, 45)))
    long = b.x() - a.x()
    seen = [under(QtCore.QPoint(a.x() + d, a.y())) for d in range(long + 1)]
    short = "".join("v" if ".Vertex" in s else "e" if ".Edge" in s else "." for s in seen)
    note("INFO along the short edge, %d points: %s" % (long, short))
    middle = long // 2
    check("of a short edge the vertices take the pointer within 2 points of its ends",
          set(short[:3] + short[-3:]) == {"v"}, short)
    check("... and the edge takes it in the middle, three points of it at the least",
          set(short[middle - 1:middle + 2]) == {"e"}, short)


def in_a_sketch(doc):
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = FreeCAD.Placement(V(0, 0, 0), FreeCAD.Rotation(V(1, 0, 0), 90))
    sketch.addGeometry(Part.LineSegment(V(-10, 33.3, 0), V(-10, -13.3, 0)), False)
    doc.recompute()
    doc.getObject("Box").ViewObject.Visibility = False
    FreeCAD.ParamGet(
        "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("ShowGrid", False)
    FreeCADGui.getDocument(DOC).setEdit(sketch)
    pump(100)
    view().viewFront()
    pump(60)
    scale(6.0, V(0, 0, 20))
    reaches("a sketch's line", V(-10, 0, 12), (1, 0), "Edge1", 5)
    got, seen = width(V(-10, 0, 33.3), (0, 1), "Vertex1")
    note("INFO a sketch's point: %s points in a row: %s" % (got, seen))
    # its mark is picked too, which is as wide as the marks are set
    check("a sketch's point is preselected as far as 5 points to either side, at the least",
          got >= 9, "at %s points in a row: %s" % (got, seen))
    FreeCADGui.getDocument(DOC).resetEdit()
    pump(40)


def run():
    try:
        mw().showNormal()
        mw().resize(1280, 800)
        pump(50)
        doc = model()
        ratio = view_ratio(view())
        note("INFO ratio %s, view %s" % (ratio, view().getSize()))
        in_the_view(ratio)
        in_order()
        in_a_sketch(doc)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    VIEW.RemFloat("PickRadius")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
