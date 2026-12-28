"""A datum point of PartDesign is seen and picked through a solid.

The user, 2026-12-03, asked whether PartDesign's datums are to be drawn
through solids as an origin's are: "Yes datum point through solid".

Measured before the change (2026-12-03, a PartDesign::Point inside its
body's 100 box, isometric): nothing of the point was seen with the box in
front, and a move and a click on its place gave the box's face at every pixel
from 8 left of it to 8 right, and 8 below to 8 above; with the box hidden they
gave the point within the pick radius of its place. The point's marker hung
under a plain separator: drawn by the depth of the scene, and not among what
a pick that has ended on a face asks again. It is hung a second time now as
an origin's lines are, drawn through what is in front and picked through it.

Its hit is a vertex's to the pick, so the pick radius holds for it through a
face as without one. A datum line, plane and coordinate system of PartDesign
follow it since 2026-12-04, all four by the view parameter DatumShowThrough
(on by default): pd-datums-through-a-solid.py; here they are INFO lines.

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after; what is
seen read from the view's picture:
  - the point inside its body's box, at a place looked for per camera, the
    one farthest from the box's edges as drawn: showing it changes the
    picture at its place, the box in front;
  - on its place the point is preselected and selected, not the face;
  - it is picked through the face everywhere within 3 points of its place, in a
    row and in a column, and no farther than a point beyond where it is
    picked with the box hidden;
  - 12 points off its place the box's face is picked (these two only where
    no edge of the box is drawn within the pick radius of the pixels used;
    else they SKIP with the numbers);
  - the point hidden: the face is picked on its place; its body hidden, the
    point's own visibility on: nothing is picked there and showing or hiding
    the point changes nothing in the picture;
  - the point behind a vertex of the box along the view: the box's vertex;
    behind the middle of an edge of the box: the edge -- a solid's own
    vertex or edge in front has the pick;
  - the first four under a perspective camera.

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
DOC = "PDPointThrough"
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


NAME = "BodyPoint"
REACH = 7


def sweep(point, name):
    """The places on the row and on the column through a point's pixel, a point
    of the screen apart,
    REACH each way, where a move and a click both give the named object."""
    row = [d for d in range(-REACH, REACH + 1) if both(*pick(point, d, 0)[:2], name)]
    column = [d for d in range(-REACH, REACH + 1) if both(*pick(point, 0, d)[:2], name)]
    return row, column


def show_box(shown):
    doc().getObject("Box").ViewObject.Visibility = shown
    pump(60)


def show_point(shown):
    doc().getObject(NAME).ViewObject.Visibility = shown
    pump(60)


def picture(name):
    """The view's picture, at the view's own size."""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.clearPreselection()
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(5, 5))
    pump(60)
    size = view().getSize()
    path = os.path.join(OUT, name + ".png")
    view().saveImage(path, size[0], size[1], "Current")
    return QtGui.QImage(path)


def differing(a, b, point, reach=8):
    """How many pixels within reach of a point's pixel differ between two
    pictures by more than 24 in a channel."""
    x, y = view().getPointOnViewport(point)
    x, y = int(round(x)), a.height() - 1 - int(round(y))
    count = 0
    for i in range(x - reach, x + reach + 1):
        for j in range(y - reach, y + reach + 1):
            if not (0 <= i < a.width() and 0 <= j < a.height()):
                continue
            p, q = QtGui.QColor(a.pixel(i, j)), QtGui.QColor(b.pixel(i, j))
            if max(abs(p.red() - q.red()), abs(p.green() - q.green()),
                   abs(p.blue() - q.blue())) > 24:
                count += 1
    return count


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a datum point of PartDesign is seen and picked through a solid | the "
             "platform is offscreen: no render engine draws there, and the pick goes along "
             "paths it keeps; run on a screen (xvfb is one)")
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
    box.Placement.Base = V(-40, -65, -50)
    d.recompute()
    S["at"] = V(22, 15, 8)
    point = body.newObject("PartDesign::Point", NAME)
    point.Placement.Base = S["at"]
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


def place(tag):
    """Where the point is put: an edge of the box drawn within the pick
    radius of the pointer takes the pick from the point behind the face,
    rightly, and how near one runs to a fixed place depends on the size of
    the view (on a view 401 high Edge6 was drawn within the radius of pixels
    of the sweep; macOS 2026-12-04). So the place is looked for: of a grid of
    points 30 behind the box's top face along the view, the one whose pixel
    is farthest from every edge of the box as drawn. Answers how far."""
    box = doc().getObject("Box").Shape.BoundBox
    best = None
    for i in range(1, 10):
        for j in range(1, 10):
            p = V(box.XMin + box.XLength * i / 10.0, box.YMin + box.YLength * j / 10.0,
                  box.ZMax) + S["dir"] * 30.0
            x, y = view().getPointOnViewport(p)
            room = off_the_box(int(round(x)), int(round(y)))
            if best is None or room[0] > best[0][0]:
                best = (room, p, (int(round(x)), int(round(y))))
    room, at, pixel = best
    S["at"] = at
    doc().getObject(NAME).Placement.Base = at
    doc().recompute()
    pump(60)
    note("INFO " + tag + "the point is put at %s, pixel %s; the nearest edge of the box, %s, is "
         "drawn %.1f points from it" % (at, pixel, room[1], room[0]))
    return room


def claims(tag, kind):
    room = place(tag)
    at = S["at"]
    radius = VIEW.GetFloat("PickRadius", 5.0)
    shown = picture("shown-" + kind)
    show_point(False)
    hidden = picture("hidden-" + kind)
    show_point(True)
    n = differing(shown, hidden, at)
    check(tag + "the point inside its body's box: showing it changes the picture at its "
          "place, the box in front", n >= 9, "%d pixels differ within 8 of its place" % n)
    pre, sel, pos = pick(at)
    detail = "pre %s, sel %s at %s" % (pre, sel, pos)
    check(tag + "the point behind the box's face: on its place the point is preselected",
          is_object(pre, NAME), detail)
    check(tag + "the point behind the box's face: the click on its place selects the point",
          len(sel) == 1 and is_object(sel[0], NAME), detail)
    # the sweep's farthest pixel, and the radius round it, clear of the edges
    if room[0] <= REACH + radius + 1.0:
        note("SKIP " + tag + "the pixels the point is picked on through the box's face | %s of "
             "the box is drawn %.1f points from the point's place, within %.1f (the sweep's %d, "
             "the pick radius and 1)" % (room[1], room[0], REACH + radius + 1.0, REACH))
    else:
        through = sweep(at, NAME)
        show_box(False)
        bare = sweep(at, NAME)
        show_box(True)
        note("INFO " + tag + "the point is picked at %d places of the row through its place and "
             "%d of the column, the box hidden (%s, %s)" % (len(bare[0]), len(bare[1]),
                                                           bare[0], bare[1]))
        # The edge of the radius is not claimed to the pixel: on Linux the
        # column was 4 below to 3 above with the box in front and 3 below to 4
        # above with it hidden (2026-12-03), why is not known.
        near = list(range(-3, 4))
        wide = [[d for d in got if not any(abs(d - b) <= 1 for b in bare[i])]
                for i, got in enumerate(through)]
        check(tag + "the point is picked through the box's face everywhere within 3 points of its "
              "place, and no farther than a point beyond where it is picked with the box hidden",
              all(d in through[0] and d in through[1] for d in near) and wide == [[], []],
              "in front %s, hidden %s" % (through, bare))
    # 12 points each way is 17 off; the radius round that clear of the edges
    if room[0] <= 17.0 + radius + 1.0:
        note("SKIP " + tag + "12 points off the point's place the box's face is picked | %s of "
             "the box is drawn %.1f points from the point's place, within %.1f"
             % (room[1], room[0], 17.0 + radius + 1.0))
    else:
        pre, sel, pos = pick(at, 12, -12)
        check(tag + "12 points off the point's place the box's face is picked",
              ".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0] and ".Box." in sel[0],
              "pre %s, sel %s at %s" % (pre, sel, pos))


def not_shown():
    at = S["at"]
    show_point(False)
    pre, sel, pos = pick(at)
    check("the point hidden: the box's face is picked on its place",
          ".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0] and ".Box." in sel[0],
          "pre %s, sel %s at %s" % (pre, sel, pos))
    show_point(True)
    body = doc().getObject("Body")
    body.ViewObject.Visibility = False
    pump(60)
    try:
        pre, sel, pos = pick(at)
        check("the point's body hidden: nothing is picked on its place",
              pre == "" and sel == [], "pre %s, sel %s at %s" % (pre, sel, pos))
        with_point = picture("body-hidden-point-on")
        show_point(False)
        without = picture("body-hidden-point-off")
        show_point(True)
        n = differing(with_point, without, at)
        check("the point's body hidden: showing or hiding the point changes nothing in the "
              "picture at its place", n == 0, "%d pixels differ within 8 of its place" % n)
    finally:
        body.ViewObject.Visibility = True
        pump(60)


def behind_a_vertex():
    """The point behind the box's vertex nearest the camera."""
    box = doc().getObject("Box")
    point = doc().getObject(NAME)
    near = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(S["dir"]))
    index = [i for i, v in enumerate(box.Shape.Vertexes) if v.Point.distanceToPoint(near) < 1e-7][0]
    vertex = "Vertex%d" % (index + 1)
    point.Placement.Base = near + S["dir"] * 30.0
    doc().recompute()
    pump(60)
    try:
        show_box(False)
        pre, sel, pos = pick(near)
        show_box(True)
        if not both(pre, sel, NAME):
            note("SKIP the point behind a vertex of the box | with the box hidden the point is "
                 "not what is picked at the vertex's pixel (pre %s, sel %s at %s)" % (pre, sel, pos))
            return
        pre, sel, pos = pick(near)
        check("the point behind a vertex of the box: the vertex is picked",
              pre.endswith(vertex) and ".Box." in pre and len(sel) == 1 and sel[0].endswith(vertex),
              "pre %s, sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
    finally:
        point.Placement.Base = S["at"]
        doc().recompute()
        pump(30)


def behind_an_edge():
    """The point behind the middle of an edge of the box that runs to the
    vertex nearest the camera: a solid's own edge in front has the pick."""
    box = doc().getObject("Box")
    point = doc().getObject(NAME)
    near = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(S["dir"]))
    index, edge = [(i, e) for i, e in enumerate(box.Shape.Edges)
                   if min(v.Point.distanceToPoint(near) for v in e.Vertexes) < 1e-7][0]
    name = "Edge%d" % (index + 1)
    middle = (edge.Vertexes[0].Point + edge.Vertexes[1].Point) * 0.5
    point.Placement.Base = middle + S["dir"] * 30.0
    doc().recompute()
    pump(60)
    try:
        show_box(False)
        pre, sel, pos = pick(middle)
        show_box(True)
        if not both(pre, sel, NAME):
            note("SKIP the point behind an edge of the box | with the box hidden the point is "
                 "not what is picked at the edge's pixel (pre %s, sel %s at %s)" % (pre, sel, pos))
            return
        pre, sel, pos = pick(middle)
        check("the point behind an edge of the box: the edge is picked",
              pre.endswith(name) and ".Box." in pre and len(sel) == 1 and sel[0].endswith(name),
              "pre %s, sel %s at %s; the edge %s" % (pre, sel, pos, name))
    finally:
        point.Placement.Base = S["at"]
        doc().recompute()
        pump(30)


def others():
    """Not claimed here: the other datums of PartDesign behind the box's face."""
    body = doc().getObject("Body")
    made = []
    try:
        for kind, at in (("Line", V(-15, 22, 10)), ("Plane", V(10, -20, -10)),
                         ("CoordinateSystem", V(-22, -15, -10))):
            o = body.newObject("PartDesign::" + kind, "Other" + kind)
            o.Placement.Base = at
            made.append(o.Name)
            doc().recompute()
            pump(60)
            pre, sel, pos = pick(at)
            note("INFO a datum %s of PartDesign behind the box's face (claimed by "
                 "pd-datums-through-a-solid.py): pre %s, sel %s at %s" % (kind, pre, sel, pos))
            o.ViewObject.Visibility = False
    finally:
        for name in made:
            doc().removeObject(name)
        doc().recompute()
        pump(30)


def orthographic():
    camera("Orthographic")
    claims("", "orthographic")
    not_shown()
    behind_a_vertex()
    behind_an_edge()


def perspective():
    camera("Perspective")
    claims("under a perspective camera: ", "perspective")
    # last: an object taken out of the body ends the pick through a face for
    # every datum of it, an origin's too (found 2026-12-03, reported)
    camera("Orthographic")
    others()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, orthographic, perspective]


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
