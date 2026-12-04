"""A box's vertex is picked where a datum point sits on it, whichever of the
two the scene holds first.

The browser measured it (fcad-fb 2026-12-05, GuiServeDatumPickThroughBrowser
in 3 runs of 10): a datum point on a box's corner hits at the very point of
the box's vertex, and the ray pick, which orders its hits by depth only,
gives them in the order the scene holds the two objects. Where the datum came
first, a single pick ended at it -- the first hit of another object -- with
only the box's edge gathered, the edge hit a hair nearer the camera than the
vertex, and the click took the edge. A datum's line or point mark no longer
ends a single pick, as it never started one. The served scene held the
objects in the allocator's order (Gui::Document's view providers by
address), so the browser flipped from run to run; a view that exists while
the objects are made holds them in the order they are made, which is how
this test sets the order either way.

The edge takes a pick near the vertex only where its hit is nearer the
camera and the vertex more than 0.447 units (0.2 squared) from it; inside
that the vertex takes it from the edge, if the pick gets that far. So the
test looks at a corner one edge of which runs towards the camera, centred
and zoomed in to 0.2 mm a pixel, and puts the pointer one pixel up that
edge: the edge's hit under it is about 0.25 mm from the vertex and nearer.
(At a fitted 100 mm box a pixel is a millimetre, and no pixel falls inside.)
Measured on the desktop before the change (a 9x9 sweep around the vertex):
there the datum made first gave the edge, the box made first the vertex, with
UseNewRayPick off -- the single pick gathering the ray's whole sorted list,
as the browser's does -- and with it on (the default), the pick merging hit
by hit.

NOT covered: a datum line through the corner still depends on the scene's
order. Made before the box, it gives the box's edge there, before this change
and after it, in both pick modes (never the line itself); made after the box,
the vertex. That is an open item (fcad-fb notes 2026-12-05, "a datum line
through a corner"), not a claim here: the test prints what those two picks
took on an INFO line marked "order dependence, open", so the log shows the
day it changes.

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after; the
pointer one pixel up the edge from the vertex; UseNewRayPick off:
  - a datum point on the corner, made before the box (the datum first in the
    scene): the vertex, both;
  - the same, made after the box (the box first): the vertex, both;
  - a datum line across the view through the corner, made after the box:
    the vertex, both;
and with UseNewRayPick on, the datum point made first: the vertex, both.
In every case the scene holds the two in the order made, and the edge's
point under the pointer is within 0.447 of the vertex.
"""
import math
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
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
V = FreeCAD.Vector
S = {}
MM_PER_PX = 0.2
OPEN_LINE = ("order dependence, open: a datum line through a corner "
             "(fcad-fb notes 2026-12-05), not covered by the datum mark fix")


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
    return FreeCADGui.getDocument(S["doc"]).ActiveView


def doc():
    return FreeCAD.getDocument(S["doc"])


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


def is_vertex(text, vertex):
    # "Body.Box.Vertex5" preselected; "Body.Box.Vertex5" selected
    return ".Box." in ("." + text) and text.endswith("." + vertex)


def corners():
    return [V(x, y, z) for z in (0, 100) for y in (0, 100) for x in (0, 100)]


def choose_corner():
    """The corner one edge of which runs towards the camera: a neighbour of
    the corner nearest the camera, across the z axis. Chosen from the view
    direction alone, before any object is made."""
    direction = view().getViewDirection()
    near = min(corners(), key=lambda p: p.dot(direction))
    corner = V(near.x, near.y, 100 - near.z)
    return corner, near


def make_box():
    body = doc().addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    doc().recompute()
    pump(20)
    return box


def make_datum(kind, corner):
    if kind == "point":
        datum = doc().addObject("Part::DatumPoint", "Corner")
        datum.Placement.Base = corner
    else:
        # across the view: Part's datum line runs along its x, which the
        # camera's orientation turns to the screen's right
        datum = doc().addObject("Part::DatumLine", "CornerLine")
        datum.Placement = FreeCAD.Placement(corner, view().getCameraOrientation())
    doc().recompute()
    pump(20)
    return datum


def vertex_name(shape, point):
    for i, v in enumerate(shape.Vertexes):
        if v.Point.distanceToPoint(point) < 1e-7:
            return "Vertex%d" % (i + 1)
    raise RuntimeError("no vertex at %s" % point)


def scene_order(names):
    """The objects' order under the view's scene root, as their roots are
    found there (-1: not a direct child)."""
    root = view().getSceneGraph()
    order = {}
    for name in names:
        vobj = doc().getObject(name).ViewObject
        order[name] = root.findChild(vobj.RootNode) if vobj and vobj.RootNode else -1
    return order


def case(kind, datum_first, new_ray_pick=False):
    VIEW.SetBool("UseNewRayPick", new_ray_pick)
    n = len(S["docs"])
    S["doc"] = "PickCornerDatum%d" % n
    FreeCAD.newDocument(S["doc"])
    S["docs"].append(S["doc"])
    pump(30)
    view().setCameraType("Orthographic")
    view().viewIsometric()
    pump(30)
    corner, near = choose_corner()
    if datum_first:
        datum = make_datum(kind, corner)
        box = make_box()
    else:
        box = make_box()
        datum = make_datum(kind, corner)
    view().viewIsometric()
    view().fitAll()
    pump(30)
    # centred on the corner, MM_PER_PX millimetres a pixel
    cam = view().getCameraNode()
    direction = view().getViewDirection()
    position = corner - direction * 500.0
    cam.position.setValue(position.x, position.y, position.z)
    cam.focalDistance.setValue(500.0)
    cam.height.setValue(MM_PER_PX * view().getSize()[1])
    pump(60)
    vertex = vertex_name(box.Shape, corner)
    # one pixel from the vertex's up the edge towards the camera
    x0, y0 = view().getPointOnViewport(corner)
    x1, y1 = view().getPointOnViewport(near)
    length = math.hypot(x1 - x0, y1 - y0)
    x = round(x0 + (x1 - x0) / length)
    y = round(y0 + (y1 - y0) / length)
    # the edge's point under the pointer, in 3D, from the vertex: the
    # pointer's offset on the screen over the sine of the edge's angle to
    # the view direction
    edge = near - corner
    sine = edge.cross(direction).Length / edge.Length / direction.Length
    off = math.hypot(x - x0, y - y0) * cam.height.getValue() / view().getSize()[1] / sine
    check("the edge under the pointer is within 0.447 of the vertex", 0 < off < 0.2 ** 0.5,
          "%.3f, the vertex at (%.2f, %.2f)" % (off, x0, y0))
    order = scene_order(["Body", datum.Name])
    first = "the datum" if datum_first else "the box"
    name = "a datum %s on the corner, %s made first" % (kind, first)
    if new_ray_pick:
        name += ", UseNewRayPick on"
    note("INFO %s: corner %s (%s), the edge towards %s, pointer (%.1f, %.1f) in %s, scene order %s"
         % (name, corner, vertex, near, x, y, tuple(view().getSize()), order))
    check(name + ": the scene holds them in the order made",
          order[datum.Name] >= 0 and order["Body"] >= 0
          and (order[datum.Name] < order["Body"]) == datum_first, order)
    FreeCADGui.Selection.clearSelection()
    pump(10)
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    detail = "pre %s, sel %s" % (pre, sel)
    if kind == "line" and datum_first:
        note("INFO %s: picked %s (the vertex: %s) -- %s"
             % (name, detail, "yes" if is_vertex(pre, vertex) and len(sel) == 1
                and is_vertex(sel[0], vertex) else "no", OPEN_LINE))
        return
    check(name + ": the vertex is preselected", is_vertex(pre, vertex), detail)
    check(name + ": the click selects the vertex", len(sel) == 1 and is_vertex(sel[0], vertex), detail)


def start():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    S["docs"] = []
    note("INFO PickRadius %s" % VIEW.GetFloat("PickRadius", 5.0))


def point_datum_first():
    case("point", True)


def point_box_first():
    case("point", False)


def line_datum_first():
    case("line", True)


def line_box_first():
    case("line", False)


def point_datum_first_new_ray_pick():
    case("point", True, new_ray_pick=True)


def line_datum_first_new_ray_pick():
    case("line", True, new_ray_pick=True)


def finish():
    VIEW.RemBool("UseNewRayPick")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, point_datum_first, point_box_first, line_datum_first, line_box_first,
         point_datum_first_new_ray_pick, line_datum_first_new_ray_pick]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
