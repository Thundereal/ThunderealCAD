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
and zoomed in to 0.2 mm a point, and puts the pointer one point up that
edge: the edge's hit under it is about 0.25 mm from the vertex and nearer.
(At a fitted 100 mm box a point is a millimetre, and no point falls inside.)
Measured on the desktop before the change (a 9x9 sweep around the vertex):
there the datum made first gave the edge, the box made first the vertex, with
UseNewRayPick off -- the single pick gathering the ray's whole sorted list,
as the browser's does -- and with it on (the default), the pick merging hit
by hit.

A datum line through the corner, made before the box, gave the edge after
that too, in both modes: the choice among the hits (postProcessPickedList)
ended its search at the line -- another object after the first hit, the
edge -- before the vertex behind it at the very same depth. A datum's line
or point mark no longer ends that search either. Where a datum line lies
elsewhere it keeps what it had, claimed here in both creation orders: a line
crossing the box's edge mid-span a millimetre behind it leaves the edge; a
line in front of a face is the line; and a line in front of the edge near
the corner, ten points up it, outside the vertex's pick radius, is the line
(within the radius a datum line gives way to the vertex, which
GuiPickVertexOverDatum claims). On Linux (occt, 2026-12-05) main gave the
edge for the datum line made after the box too, in both modes -- not traced
there; it passes after the change.

Known limit, not opened by this change: while an object is in edit, any
other object a single pick meets ends it (getPickedInfo()'s exclusive-edit
branch) -- the same dependence on the scene's child order this change removes
for a datum. Not measured here. The branch for an unselectable object is not
reached by one with Selectable false: its selection root is Unpickable, and
the ray pick does not enter it at all (SoFCSelectionRoot::rayPick). Measured
(dwin, 2026-12-05, three runs): an unselectable datum point on the corner,
made before the box and after it, and before it with UseNewRayPick on --
the vertex every time. The test prints those (INFO); it claims nothing there.

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after; the
pointer one point up the edge from the vertex; UseNewRayPick off:
  - a datum point on the corner, made before the box (the datum first in the
    scene): the vertex, both;
  - the same, made after the box (the box first): the vertex, both;
  - a datum line across the view through the corner, made before the box and
    after it: the vertex, both;
  - a datum point and a datum line both on the corner, made before the box
    (two yielding hits in a row ahead of the vertex): the vertex, both;
and with UseNewRayPick on, the datum point and the datum line made first:
the vertex, both. In every case the scene holds them in the order made,
and the edge's point under the pointer is within 0.447 of the vertex.
And, made before the box and after it, the pointer on the line:
  - a datum line crossing the edge mid-span behind it: the edge, both;
  - a datum line in front of a face: the line, both;
  - a datum line in front of the edge near the corner, the pointer more than
    one and a half pick radii from the vertex (claimed): the line, both.
"""
import math
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_ratio, view_to_window  # noqa: E402

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
V = FreeCAD.Vector
S = {}
MM_PER_POINT = 0.2  # of the pointer's: on a screen of 2x two of the view's pixels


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
    return view_to_window(view(), x, y)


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


def make_datum(kind, corner, name=None):
    if kind == "point":
        datum = doc().addObject("Part::DatumPoint", name or "Corner")
        datum.Placement.Base = corner
    else:
        # across the view: Part's datum line runs along its x, which the
        # camera's orientation turns to the screen's right
        datum = doc().addObject("Part::DatumLine", name or "CornerLine")
        datum.Placement = FreeCAD.Placement(corner, view().getCameraOrientation())
    doc().recompute()
    pump(20)
    return datum


def centre_on(point):
    """The camera centred on the point, MM_PER_POINT millimetres a point."""
    cam = view().getCameraNode()
    direction = view().getViewDirection()
    position = point - direction * 500.0
    cam.position.setValue(position.x, position.y, position.z)
    cam.focalDistance.setValue(500.0)
    cam.height.setValue(MM_PER_POINT * view().getSize()[1] / view_ratio(view()))
    pump(60)
    return cam, direction


def new_doc(new_ray_pick):
    VIEW.SetBool("UseNewRayPick", new_ray_pick)
    S["doc"] = "PickCornerDatum%d" % len(S["docs"])
    FreeCAD.newDocument(S["doc"])
    S["docs"].append(S["doc"])
    pump(30)
    view().setCameraType("Orthographic")
    view().viewIsometric()
    pump(30)


def element_name(shape, kind, point):
    """The box's face or edge through the point, by its name."""
    items = shape.Faces if kind == "Face" else shape.Edges
    for i, item in enumerate(items):
        if item.distToShape(Part.Vertex(point))[0] < 1e-7:
            return "%s%d" % (kind, i + 1)
    raise RuntimeError("no %s at %s" % (kind, point))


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


def case(kind, datum_first, new_ray_pick=False, selectable=True):
    """kind: "point", "line", or "point+line" (both, the point made first).
    selectable False: the datums are made unselectable, and the pick is
    measured only (INFO), not claimed -- a known limit, see the header."""
    new_doc(new_ray_pick)
    corner, near = choose_corner()
    kinds = kind.split("+")
    datums = []
    if not datum_first:
        box = make_box()
    for k in kinds:
        datums.append(make_datum(k, corner))
    if datum_first:
        box = make_box()
    if not selectable:
        for d in datums:
            d.ViewObject.Selectable = False
        pump(20)
    view().viewIsometric()
    view().fitAll()
    pump(30)
    cam, direction = centre_on(corner)
    vertex = vertex_name(box.Shape, corner)
    # one point from the vertex's up the edge towards the camera
    ratio = view_ratio(view())
    x0, y0 = view().getPointOnViewport(corner)
    x1, y1 = view().getPointOnViewport(near)
    length = math.hypot(x1 - x0, y1 - y0)
    x = round(x0 + ratio * (x1 - x0) / length)
    y = round(y0 + ratio * (y1 - y0) / length)
    # the edge's point under the pointer, in 3D, from the vertex: the
    # pointer's offset on the screen over the sine of the edge's angle to
    # the view direction
    edge = near - corner
    sine = edge.cross(direction).Length / edge.Length / direction.Length
    off = math.hypot(x - x0, y - y0) * cam.height.getValue() / view().getSize()[1] / sine
    check("the edge under the pointer is within 0.447 of the vertex", 0 < off < 0.2 ** 0.5,
          "%.3f, the vertex at (%.2f, %.2f)" % (off, x0, y0))
    order = scene_order(["Body"] + [d.Name for d in datums])
    first = "the datum" if datum_first else "the box"
    if len(kinds) > 1:
        name = "a datum point and a datum line on the corner, the datums made first"
    else:
        name = "a datum %s on the corner, %s made first" % (kind, first)
    if not selectable:
        name = "an unselectable" + name[1:]
    if new_ray_pick:
        name += ", UseNewRayPick on"
    note("INFO %s: corner %s (%s), the edge towards %s, pointer (%.1f, %.1f) in %s, scene order %s"
         % (name, corner, vertex, near, x, y, tuple(view().getSize()), order))
    check(name + ": the scene holds them in the order made",
          order["Body"] >= 0
          and all(order[d.Name] >= 0 and (order[d.Name] < order["Body"]) == datum_first
                  for d in datums)
          and all(order[a.Name] < order[b.Name] for a, b in zip(datums, datums[1:])), order)
    FreeCADGui.Selection.clearSelection()
    pump(10)
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    detail = "pre %s, sel %s" % (pre, sel)
    if not selectable:
        # measured, not claimed: the known limit in the header
        got = "the vertex" if len(sel) == 1 and is_vertex(sel[0], vertex) else "NOT the vertex"
        note("INFO %s: %s (%s)" % (name, got, detail))
        return
    check(name + ": the vertex is preselected", is_vertex(pre, vertex), detail)
    check(name + ": the click selects the vertex", len(sel) == 1 and is_vertex(sel[0], vertex), detail)


def is_box_element(text, element):
    return ".Box." in ("." + text) and text.endswith("." + element)


def is_object(text, name):
    return text.split(".")[0] == name


def line_case(where, datum_first):
    """A datum line elsewhere than on the vertex, which a datum line after
    the first hit no longer hides from the pick and must not take from it
    either: crossing the box's edge mid-span a hair behind it (the edge),
    in front of a face (the line), in front of the edge near the corner but
    outside the vertex's pick radius (the line)."""
    new_doc(False)
    corner, near = choose_corner()
    direction = view().getViewDirection()
    unit = near - corner
    unit.normalize()
    sine = unit.cross(direction).Length / direction.Length
    if where == "mid-edge":
        target = corner + unit * 50.0
        base = target + direction * 1.0  # behind the edge
        centre = target
    elif where == "face":
        target = V(corner.x, 50.0, 50.0)
        base = target - direction * 5.0  # in front of the face
        centre = target
    else:
        # ten points up the edge, in front of it
        target = corner + unit * (10 * MM_PER_POINT / sine)
        base = target - direction * 5.0
        centre = corner
    names = {"mid-edge": "EdgeLine", "face": "FaceLine", "near-corner": "NearLine"}
    if datum_first:
        datum = make_datum("line", base, names[where])
        box = make_box()
    else:
        box = make_box()
        datum = make_datum("line", base, names[where])
    view().viewIsometric()
    view().fitAll()
    pump(30)
    centre_on(centre)
    x0, y0 = view().getPointOnViewport(target)
    x, y = round(x0), round(y0)
    vx, vy = view().getPointOnViewport(corner)
    order = scene_order(["Body", datum.Name])
    first = "the datum" if datum_first else "the box"
    if where == "mid-edge":
        name = "a datum line crossing the edge mid-span behind it, %s made first" % first
        expect = element_name(box.Shape, "Edge", target)
        want = "the edge %s" % expect
    elif where == "face":
        name = "a datum line in front of a face, %s made first" % first
        expect = None
        want = "the line (in front of %s)" % element_name(box.Shape, "Face", target)
    else:
        name = "a datum line in front of the edge near the corner, %s made first" % first
        expect = None
        want = "the line"
    note("INFO %s: target %s, pointer (%d, %d), the vertex at (%.1f, %.1f), scene order %s"
         % (name, target, x, y, vx, vy, order))
    check(name + ": the scene holds them in the order made",
          order[datum.Name] >= 0 and order["Body"] >= 0
          and (order[datum.Name] < order["Body"]) == datum_first, order)
    if where == "near-corner":
        radius = VIEW.GetFloat("PickRadius", 5.0)
        check(name + ": the pointer is outside the vertex's pick radius",
              math.hypot(x - vx, y - vy) / view_ratio(view()) > 1.5 * radius,
              "%.1f points" % (math.hypot(x - vx, y - vy) / view_ratio(view())))
    FreeCADGui.Selection.clearSelection()
    pump(10)
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    detail = "pre %s, sel %s" % (pre, sel)
    if expect:
        ok_pre = is_box_element(pre, expect)
        ok_sel = len(sel) == 1 and is_box_element(sel[0], expect)
    else:
        ok_pre = is_object(pre, datum.Name)
        ok_sel = len(sel) == 1 and is_object(sel[0], datum.Name)
    check(name + ": %s is preselected" % want, ok_pre, detail)
    check(name + ": the click selects %s" % want, ok_sel, detail)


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


def point_and_line_datum_first():
    case("point+line", True)


def unselectable_point_datum_first():
    case("point", True, selectable=False)


def unselectable_point_box_first():
    case("point", False, selectable=False)


def unselectable_point_datum_first_new_ray_pick():
    case("point", True, new_ray_pick=True, selectable=False)


def line_mid_edge_datum_first():
    line_case("mid-edge", True)


def line_mid_edge_box_first():
    line_case("mid-edge", False)


def line_face_datum_first():
    line_case("face", True)


def line_face_box_first():
    line_case("face", False)


def line_near_corner_datum_first():
    line_case("near-corner", True)


def line_near_corner_box_first():
    line_case("near-corner", False)


def finish():
    VIEW.RemBool("UseNewRayPick")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, point_datum_first, point_box_first, line_datum_first, line_box_first,
         point_datum_first_new_ray_pick, line_datum_first_new_ray_pick,
         line_mid_edge_datum_first, line_mid_edge_box_first,
         line_face_datum_first, line_face_box_first,
         line_near_corner_datum_first, line_near_corner_box_first,
         point_and_line_datum_first,
         unselectable_point_datum_first, unselectable_point_box_first,
         unselectable_point_datum_first_new_ray_pick]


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
