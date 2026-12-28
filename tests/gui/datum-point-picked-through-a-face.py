"""A datum point is picked within the pick radius, through a solid too.

The user, 2026-12-03, told that a datum's line can be picked through a face
(datum-picked-through-a-face.py) and a datum point cannot: "Yes support
datume point picking too". And 2026-12-04, asked what radius it should have:
"Agree point pock radius" -- the view's pick radius (PickRadius, 5 pixels by
default), no option of its own.

An origin's point and a datum point of Part (App::Point, one view provider)
are drawn through whatever is in front of them, as a blue mark 2 to 3 pixels
wide. The mark was a sphere, hit by the ray itself: picked on its 2 to 3
pixels and nowhere else, with a face in front (since 2026-12-03) or without.
It answers the pick as a vertex does now (SoFCDatumPointMark): its centre
within the pick radius of the pointer is a hit, with a point's detail, so
every rule for a vertex holds for it.

What was agreed with it, told to the user as side effects and accepted:
(a) a face within the radius of a SHOWN datum point behind it picks the
point; (b) an origin's point takes the pick from its own axes within the
radius; (c) a datum point in a face's plane takes the pick from that face
within the radius. A solid's own vertex or edge in front still has the pick,
and a solid's vertex within the radius has it wherever that vertex can be
picked without the datums (GuiPickVertexOverDatum's rule for a datum's lines).

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after. Where a
claim needs pixels clear of the box's edges as drawn and the view leaves
none, it SKIPs with its numbers. Distances are in points of the screen, as the
pick radius is (1339): one pixel each on a screen of 1x, two on one of 2x:
  - the body's origin point alone shown, inside the box: on its mark the
    point is preselected and selected, not the face in front;
  - in a row and a column through the mark: picked everywhere within 3 points
    of it, with the box in front and with the box hidden; 7 and 8 points
    off it is not -- the face in front, nothing with the box hidden (the
    points 4 to 6 off, the edge of the radius, are not claimed);
  - the same for a datum point of Part behind the box's top face, at a
    place looked for, clear of the box's edges;
  - that point hidden: the face is picked on its place and 2 points off;
  - with PickRadius 9: picked 7 points off, not 11 and 12 off;
  - an origin's point and its X axis, behind the face: 3 points along the
    axis the point, 9 along it the axis;
  - a datum point of Part in the plane of the box's top face, seen: 3
    points off it the point, 9 off the face;
  - a datum point of Part with a datum line of Part through it (a point on
    a line), behind the box's top face at a place looked for: on the mark
    the point, 8, 11 and 14 points along the line the line;
  - a datum point of Part behind a vertex of the box along the view: the
    box's vertex -- the pick through a face is entered only where the pick
    has ended on a face;
  - a datum point gives way to a model's vertex as a datum's lines do: on a
    vertex of the box, and in front of it with the vertex a little behind
    along the view, the vertex is picked; in front of the middle of an edge
    (an edge is not in that rule) and with nothing behind it, the point;
  - the first with HiddenLineSelectionOnTop off, and the first three and the
    point on a line under a perspective camera.

Not claimed here, and written as INFO: a datum point of PartDesign
(PartDesign::Point). It is drawn and picked through a solid since
2026-12-03, by its own test (pd-datum-point-through-a-solid.py).

Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it says
SKIP.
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
from window_picture import view_ratio, view_to_window  # noqa: E402

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "DatumPointPick"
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


def pick(point, dx=0, dy=0):
    """Move to a point of the model (and so many points of the screen beside
    it), read the preselection, click, read the selection; the selection
    cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    x = int(round(x + dx * view_ratio(view())))
    y = int(round(y + dy * view_ratio(view())))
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


def show_box(shown):
    doc().getObject("Box").ViewObject.Visibility = shown
    pump(60)


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a datum point is picked through a face | the platform is offscreen: no "
             "render engine draws there, and the pick goes along paths it keeps; run on a "
             "screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        dock.hide()
    pump(30)
    d = FreeCAD.newDocument(DOC)
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    # the origin's pixel is then far from every edge of the box as drawn in
    # the isometric view (21 of the model's units; at (-40, -65, -50) it was
    # 3.5, 9 pixels on a view 459 high)
    box.Placement.Base = V(-75, -85, -45)
    d.recompute()
    body.Origin.ViewObject.Visibility = True
    for feature in body.Origin.OriginFeatures:
        feature.ViewObject.Visibility = feature.Role == "Origin"
    S["origin"] = [f for f in body.Origin.OriginFeatures if f.Role == "Origin"][0].Name
    # a datum point of Part, not in the body, inside the box
    S["at"] = V(15, -22, 12)
    point = d.addObject("Part::DatumPoint", "PartPoint")
    point.Placement.Base = S["at"]
    # a datum point of PartDesign, in the body, inside the box
    S["pdAt"] = V(10, 5, 8)
    pd = body.newObject("PartDesign::Point", "BodyPoint")
    pd.Placement.Base = S["pdAt"]
    d.recompute()
    pump(30)


def camera(kind):
    view().setCameraType(kind)
    pump(30)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    FreeCADGui.Selection.clearSelection()
    S["dir"] = view().getViewDirection()
    size = view().getSize()
    note("INFO %s camera, view %dx%d, PickRadius %s" % (kind, size[0], size[1],
                                                        VIEW.GetFloat("PickRadius", 5.0)))


def off_the_box(x, y):
    """How far a pixel is from the nearest edge of the box as drawn, in points
    of the screen, and which edge that is. Every edge counts, a hidden one
    too: which of them could take a pick is not worked out here."""
    best = None
    for i, edge in enumerate(doc().getObject("Box").Shape.Edges):
        ax, ay = view().getPointOnViewport(edge.Vertexes[0].Point)
        bx, by = view().getPointOnViewport(edge.Vertexes[1].Point)
        ux, uy = bx - ax, by - ay
        length = ux * ux + uy * uy
        t = 0.0 if length == 0 else max(0.0, min(1.0, ((x - ax) * ux + (y - ay) * uy) / length))
        d = ((ax + t * ux - x) ** 2 + (ay + t * uy - y) ** 2) ** 0.5 / view_ratio(view())
        if best is None or d < best[0]:
            best = (d, "Edge%d" % (i + 1))
    return best


INSIDE = (-3, -2, -1, 0, 1, 2, 3)
OUTSIDE = (-8, -7, 7, 8)


def got(point, name, offsets, column=False):
    """Of some places on the row (or column) through a point's pixel, the
    ones where a move and a click both give the named object; and what the
    others gave."""
    hit, other = [], []
    for d in offsets:
        pre, sel, pos = pick(point, 0 if column else d, d if column else 0)
        if both(pre, sel, name):
            hit.append(d)
        else:
            other.append((d, pre, sel))
    return hit, other


def is_face(pre, sel):
    return ".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0] and ".Box." in sel[0]


def room_at(point):
    x, y = view().getPointOnViewport(point)
    return off_the_box(int(round(x)), int(round(y)))


def clear_place(depth=30.0):
    """Of a grid of points behind the box's top face along the view, the one
    whose pixel is farthest from every edge of the box as drawn."""
    box = doc().getObject("Box").Shape.BoundBox
    best = None
    for i in range(1, 10):
        for j in range(1, 10):
            p = V(box.XMin + box.XLength * i / 10.0, box.YMin + box.YLength * j / 10.0,
                  box.ZMax) + S["dir"] * depth
            room = room_at(p)
            if best is None or room[0] > best[0][0]:
                best = (room, p)
    return best[1], best[0]


def radius_claims(tag, what, name, point):
    radius = VIEW.GetFloat("PickRadius", 5.0)
    room = room_at(point)
    need = max(abs(d) for d in OUTSIDE) + radius + 1.0
    note("INFO " + tag + what + " at pixel %s; the nearest edge of the box, %s, is drawn %.1f "
         "points from it" % (tuple(int(round(c)) for c in view().getPointOnViewport(point)),
                             room[1], room[0]))
    if room[0] <= need:
        note("SKIP " + tag + what + ": the pixels it is picked on | %s of the box is drawn %.1f "
             "points from its place, within %.1f (8, the pick radius and 1)" % (room[1], room[0], need))
        return
    for column in (False, True):
        line = "column" if column else "row"
        hit, other = got(point, name, INSIDE, column)
        check(tag + what + " behind the box's face: picked everywhere within 3 points of its mark, "
              "in a " + line, hit == list(INSIDE), "picked at %s, else %s" % (hit, other))
        hit, other = got(point, name, OUTSIDE, column)
        check(tag + what + " behind the box's face: 7 and 8 points off its mark the box's face "
              "is picked, in a " + line,
              hit == [] and all(is_face(o[1], o[2]) for o in other), "picked at %s, else %s" % (hit, other))
    show_box(False)
    try:
        for column in (False, True):
            line = "column" if column else "row"
            hit, other = got(point, name, INSIDE, column)
            check(tag + what + ", the box hidden: picked everywhere within 3 points of its mark, in "
                  "a " + line, hit == list(INSIDE), "picked at %s, else %s" % (hit, other))
            hit, other = got(point, name, OUTSIDE, column)
            check(tag + what + ", the box hidden: 7 and 8 points off its mark nothing is picked, "
                  "in a " + line, hit == [] and all(o[1] == "" and o[2] == [] for o in other),
                  "picked at %s, else %s" % (hit, other))
    finally:
        show_box(True)


def on_mark(tag, what, name, point):
    pre, sel, pos = pick(point)
    detail = "pre %s, sel %s at %s" % (pre, sel, pos)
    check(tag + what + " behind the box's face: on its mark the point is preselected",
          is_object(pre, name), detail)
    check(tag + what + " behind the box's face: the click on its mark selects the point",
          len(sel) == 1 and is_object(sel[0], name), detail)


def place_part_point():
    at, room = clear_place()
    S["at"] = at
    doc().getObject("PartPoint").Placement.Base = at
    doc().recompute()
    pump(60)


def points(tag):
    place_part_point()
    on_mark(tag, "the body's origin point", S["origin"], V(0, 0, 0))
    radius_claims(tag, "the body's origin point", S["origin"], V(0, 0, 0))
    on_mark(tag, "a datum point of Part", "PartPoint", S["at"])
    radius_claims(tag, "a datum point of Part", "PartPoint", S["at"])
    pre, sel, pos = pick(S["pdAt"])
    note("INFO " + tag + "a datum point of PartDesign behind the box's face (claimed by "
         "pd-datum-point-through-a-solid.py): pre %s, sel %s at %s" % (pre, sel, pos))


def merged():
    VIEW.SetBool("HiddenLineSelectionOnTop", False)
    pump(30)
    try:
        tag = "with HiddenLineSelectionOnTop off: "
        on_mark(tag, "the body's origin point", S["origin"], V(0, 0, 0))
        on_mark(tag, "a datum point of Part", "PartPoint", S["at"])
    finally:
        VIEW.SetBool("HiddenLineSelectionOnTop", True)
        pump(30)


def hidden_point():
    """A hidden datum point takes no pick, on its place or within the radius."""
    point = doc().getObject("PartPoint")
    point.ViewObject.Visibility = False
    pump(60)
    try:
        seen = [pick(S["at"], d, 0)[:2] for d in (0, 2, -2)]
        check("a datum point of Part hidden: the box's face is picked on its place and 2 points "
              "off it", all(is_face(pre, sel) for pre, sel in seen), seen)
    finally:
        point.ViewObject.Visibility = True
        pump(60)


def wider_radius():
    """The radius is the view's: with PickRadius 9."""
    room = room_at(S["at"])
    if room[0] <= 12 + 9.0 + 1.0:
        note("SKIP with PickRadius 9 | %s of the box is drawn %.1f points from the point's "
             "place, within 22 (12, the radius and 1)" % (room[1], room[0]))
        return
    before = VIEW.GetFloat("PickRadius", 5.0)
    VIEW.SetFloat("PickRadius", 9.0)
    pump(60)
    try:
        hit, other = got(S["at"], "PartPoint", (-7, 0, 7))
        check("with PickRadius 9, a datum point of Part behind the box's face is picked 7 points "
              "off its mark", hit == [-7, 0, 7], "picked at %s, else %s" % (hit, other))
        hit, other = got(S["at"], "PartPoint", (-12, -11, 11, 12))
        check("with PickRadius 9, 11 and 12 points off its mark the box's face is picked",
              hit == [] and all(is_face(o[1], o[2]) for o in other),
              "picked at %s, else %s" % (hit, other))
    finally:
        VIEW.SetFloat("PickRadius", before)
        pump(60)
    hit, other = got(S["at"], "PartPoint", (7,))
    check("with PickRadius %s again, 7 points off its mark the box's face is picked" % before,
          hit == [] and all(is_face(o[1], o[2]) for o in other), "picked at %s, else %s" % (hit, other))


def own_axis():
    """An origin's point and its X axis, behind the box's face."""
    axis = [f for f in doc().getObject("Body").Origin.OriginFeatures if f.Role == "X_Axis"][0]
    axis.ViewObject.Visibility = True
    pump(60)
    try:
        ox, oy = view().getPointOnViewport(V(0, 0, 0))
        ax, ay = view().getPointOnViewport(V(10, 0, 0))
        length = ((ax - ox) ** 2 + (ay - oy) ** 2) ** 0.5
        along = lambda points: V(10.0 * points * view_ratio(view()) / length, 0, 0)
        near = min(room_at(along(3))[0], room_at(along(9))[0])
        if near <= VIEW.GetFloat("PickRadius", 5.0) + 3.0:
            note("SKIP an origin's point and its X axis | an edge of the box is drawn %.1f "
                 "points from the pixels used" % near)
            return
        pre, sel, pos = pick(along(3))
        check("an origin's point and its X axis behind the box's face: 3 points along the axis "
              "the point is picked", both(pre, sel, S["origin"]), "pre %s, sel %s at %s" % (pre, sel, pos))
        pre, sel, pos = pick(along(9))
        check("an origin's point and its X axis behind the box's face: 9 points along the axis "
              "the axis is picked", both(pre, sel, axis.Name), "pre %s, sel %s at %s" % (pre, sel, pos))
    finally:
        axis.ViewObject.Visibility = False
        pump(60)


def on_a_face():
    """A datum point of Part in the plane of the box's top face, seen."""
    at, room = clear_place(0.0)
    if room[0] <= 9 + VIEW.GetFloat("PickRadius", 5.0) + 1.0:
        note("SKIP a datum point in a face's plane | %s of the box is drawn %.1f points from "
             "its place" % (room[1], room[0]))
        return
    point = doc().addObject("Part::DatumPoint", "FacePoint")
    point.Placement.Base = at
    doc().recompute()
    pump(60)
    try:
        hit, other = got(at, "FacePoint", (-3, 0, 3))
        check("a datum point of Part in the plane of the box's top face: picked on its mark and "
              "3 points off it", hit == [-3, 0, 3], "picked at %s, else %s" % (hit, other))
        hit, other = got(at, "FacePoint", (-9, 9))
        check("a datum point of Part in the plane of the box's top face: 9 points off it the "
              "face is picked", hit == [] and all(is_face(o[1], o[2]) for o in other),
              "picked at %s, else %s" % (hit, other))
    finally:
        doc().removeObject("FacePoint")
        doc().recompute()
        pump(30)


def gives_way():
    """A datum point gives way to a model's vertex, as a datum's lines do:
    where the pick without the datums is a vertex, the vertex has it; where
    it is anything else, the datum point keeps it."""
    box = doc().getObject("Box")
    near = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(S["dir"]))
    index = [i for i, v in enumerate(box.Shape.Vertexes) if v.Point.distanceToPoint(near) < 1e-7][0]
    vertex = "Vertex%d" % (index + 1)
    is_vertex = lambda pre, sel: (pre.endswith(vertex) and ".Box." in pre and len(sel) == 1
                                  and sel[0].endswith(vertex))
    point = doc().addObject("Part::DatumPoint", "RulePoint")

    def put(at):
        point.Placement.Base = at
        doc().recompute()
        pump(60)

    try:
        put(near)
        pre, sel, pos = pick(near)
        check("a datum point of Part on a vertex of the box: the vertex is picked",
              is_vertex(pre, sel), "pre %s, sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
        put(near - S["dir"] * 5.0)
        pre, sel, pos = pick(near)
        check("a datum point of Part in front of a vertex of the box, the vertex a little behind "
              "it along the view: the vertex is picked", is_vertex(pre, sel),
              "pre %s, sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
        # an edge is not in the rule: in front of it the point has the pick
        edge = [e for e in box.Shape.Edges
                if min(v.Point.distanceToPoint(near) for v in e.Vertexes) < 1e-7][0]
        middle = (edge.Vertexes[0].Point + edge.Vertexes[1].Point) * 0.5
        put(middle - S["dir"] * 5.0)
        pre, sel, pos = pick(middle)
        check("a datum point of Part in front of the middle of an edge of the box: the point is "
              "picked", both(pre, sel, "RulePoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
        # nothing behind it: beside the box
        bound = box.Shape.BoundBox
        # to the right of the box on the screen of the isometric view
        beside = V(bound.XMax + 40.0, bound.YMax + 40.0, bound.ZMin)
        room = room_at(beside)
        put(beside)
        point.ViewObject.Visibility = False
        pump(60)
        empty = pick(beside, 3, 0)
        point.ViewObject.Visibility = True
        pump(60)
        if room[0] <= VIEW.GetFloat("PickRadius", 5.0) + 4.0 or empty[0] != "":
            note("SKIP a datum point of Part over nothing | the place beside the box is not empty "
                 "(%s of the box %.1f points from it; without the point pre %r)"
                 % (room[1], room[0], empty[0]))
        else:
            pre, sel, pos = pick(beside, 3, 0)
            check("a datum point of Part with nothing behind it: 3 points off its mark the point "
                  "is picked", both(pre, sel, "RulePoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
    finally:
        doc().removeObject("RulePoint")
        doc().recompute()
        pump(30)
    # not claimed: a datum point of PartDesign on the vertex (the rule is the
    # App datum point's)
    pd = doc().getObject("BodyPoint")
    pd.Placement.Base = near
    doc().recompute()
    pump(60)
    pre, sel, pos = pick(near)
    note("INFO a datum point of PartDesign on a vertex of the box (not in the rule): pre %s, "
         "sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
    pd.Placement.Base = S["pdAt"]
    doc().recompute()
    pump(30)


# the line is drawn from its placement towards the screen's right only
ALONG = (8, 11, 14)


def on_a_line(tag):
    """A datum point of Part with a datum line of Part across the screen
    through it, both behind the box's top face.

    Where: an edge of the box drawn within the pick radius of the pointer
    takes the pick from the line, rightly, and how near one runs depends on
    the size of the view (with the point of the claims above, on a view 401
    high, an edge was 4.1 pixels from the pointer 14 pixels along the line;
    macOS 2026-12-03). So the place is looked for: of a grid of points 30
    behind the top face along the view, the one whose pixel and the pixels
    along the line from it are farthest from every edge of the box as drawn.
    """
    clear = VIEW.GetFloat("PickRadius", 5.0) + 3.0
    box = doc().getObject("Box").Shape.BoundBox
    best = None
    for i in range(1, 10):
        for j in range(1, 10):
            p = V(box.XMin + box.XLength * i / 10.0, box.YMin + box.YLength * j / 10.0,
                  box.ZMax) + S["dir"] * 30.0
            x, y = view().getPointOnViewport(p)
            x, y = int(round(x)), int(round(y))
            room = min(off_the_box(x + d * view_ratio(view()), y)[0] for d in (0,) + ALONG)
            if best is None or room > best[0]:
                best = (room, p, (x, y))
    room, at, pixel = best
    note("INFO " + tag + "a datum point on a datum line: put at %s, pixel %s; the nearest edge "
         "of the box is drawn %.1f points from the pixels used" % (at, pixel, room))
    # Alone with its line: the datum point of the claims before is put by
    # the same search, and on a view 401 high both came to one pixel -- the
    # earlier point, shown, had the pick (macOS 2026-12-04). It is hidden for
    # this step, and so is the origin's point, which is not far.
    shown = [o for o in (doc().getObject("PartPoint"), doc().getObject(S["origin"]))
             if o is not None and o.ViewObject.Visibility]
    for o in shown:
        o.ViewObject.Visibility = False
    pump(60)
    point = doc().addObject("Part::DatumPoint", "LinePoint")
    point.Placement.Base = at
    line = doc().addObject("Part::DatumLine", "PartLine")
    line.Placement = FreeCAD.Placement(at, view().getCameraOrientation())
    doc().recompute()
    pump(60)
    try:
        pre, sel, pos = pick(at)
        check(tag + "a datum point on a datum line, behind the box's face: on the mark the "
              "point is picked", both(pre, sel, point.Name), "pre %s, sel %s at %s" % (pre, sel, pos))
        got = []
        for d in ALONG:
            near = off_the_box(pixel[0] + d * view_ratio(view()), pixel[1])
            if near[0] <= clear:
                note("SKIP " + tag + "a datum point on a datum line: %d points along the line | "
                     "%s of the box is drawn %.1f points from there, within %.1f (the pick "
                     "radius and 3)" % (d, near[1], near[0], clear))
                continue
            got.append((d, "%.1f points from %s" % near) + pick(at, d, 0)[:2])
        check(tag + "a datum point on a datum line, behind the box's face: along the line away "
              "from the mark the line is picked", bool(got) and all(both(g[2], g[3], line.Name)
                                                                    for g in got),
              got or "no distance along the line is clear of the box's edges")
    finally:
        doc().removeObject(line.Name)
        doc().removeObject(point.Name)
        for o in shown:
            o.ViewObject.Visibility = True
        doc().recompute()
        pump(30)


def behind_a_vertex():
    """A datum point of Part behind the box's vertex nearest the camera."""
    box = doc().getObject("Box")
    near = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(S["dir"]))
    index = [i for i, v in enumerate(box.Shape.Vertexes) if v.Point.distanceToPoint(near) < 1e-7][0]
    vertex = "Vertex%d" % (index + 1)
    hidden = doc().addObject("Part::DatumPoint", "HiddenPoint")
    hidden.Placement.Base = near + S["dir"] * 30.0
    doc().recompute()
    pump(60)
    try:
        show_box(False)
        pre, sel, pos = pick(near)
        show_box(True)
        if not both(pre, sel, "HiddenPoint"):
            note("SKIP a datum point behind a vertex of the box | with the box hidden the point "
                 "is not what is picked at the vertex's pixel (pre %s, sel %s at %s)" % (pre, sel, pos))
            return
        pre, sel, pos = pick(near)
        check("a datum point behind a vertex of the box: the vertex is picked",
              pre.endswith(vertex) and ".Box." in pre and len(sel) == 1 and sel[0].endswith(vertex),
              "pre %s, sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
    finally:
        doc().removeObject(hidden.Name)
        doc().recompute()
        pump(30)


def orthographic():
    camera("Orthographic")
    points("")
    mw().grab().save(os.path.join(OUT, "points-orthographic.png"))


def perspective():
    camera("Perspective")
    points("under a perspective camera: ")
    on_a_line("under a perspective camera: ")


def orthographic_rest():
    camera("Orthographic")
    place_part_point()
    merged()
    hidden_point()
    wider_radius()
    own_axis()
    on_a_line("")
    behind_a_vertex()
    on_a_face()
    gives_way()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, orthographic, orthographic_rest, perspective]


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
