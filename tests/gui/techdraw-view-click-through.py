"""A click on a TechDraw view's empty inside goes through; its frame and its
label still pick it.

docs/HandsOnQueue.md entry 149 (the reporter, 2026-10-15 16:40): "right now
Techdraw view is opaque on picking, even they have transparent background.
Try make the pick ignore transparent background. but border should be
pickable". A view took a click anywhere inside its frame: Qt picks an item
by its shape, and a view's was its whole bounding rectangle.

A part view at 1:1 of two 20 mm boxes 40 mm apart: its frame spans both,
the gap between them is empty. Claims, with the frames off as a new page
has them (5bb09a4fe1) and again with them on:
  - a click in the gap selects nothing, 8 mm off the view's middle and,
    frames off, at the middle itself: with its frame hidden a part view
    took a click on its origin (an empty shape that was a point to Qt);
  - frames off, a click where the frame's top line and the label would be
    selects nothing; frames on, a click on the frame's top line, over the
    gap, selects the view, and so does one on the view's label;
  - a click on an edge selects that edge, as before;
  - entry 148 (the reporter, 16:38 and 16:47: edges and faces that light
    on hover and select nothing): with a diagonal dimension across the
    view, whose rectangle covers it all, a click on an edge away from the
    dimension's lines still selects the edge. A dimension took a press
    anywhere in its rectangle;
  - entry 155: a click through a picture's clear part selects the edge
    under it, one on its drawn part the picture; with the frames hidden a
    click where the frame's line was goes through;
  - entry 148, the last 10 of Front010's (the lines and arrows took the
    press and selected nothing, on a projection group's view): the
    reporter, 2026-10-16, "Dimension line will select dimension" -- with
    the setting Pick Points First off, a click on an extension line lying
    over an edge selects the dimension, on a part view and on a projection
    group's view; so does one on the dimension line away from the label,
    and one on the label;
  - register 442 (the user, 2026-12-12: points, then edges, then leader
    lines and arrows, then labels, then faces, "the order hold
    everywhere"): with the setting on, as by default, that click on the
    extension line over the edge selects the edge, and one on the same
    extension line where it runs clear of the box selects the dimension,
    on both views;
  - entry 204 (the user, 2026-10-21): frames hidden, an edge of a
    projection group's Front view selected: the Front's frame shows, the
    group's Right view's does not (a group has no frame of its own).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ViewClickThrough"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
HAD_PICK = GEN.GetBool("PickByKind", True)
VIEW_X, VIEW_Y = 140.0, 110.0
STEPS = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def at(mm_x, mm_y):
    """Viewport position of a point given in page mm."""
    return page_view().mapFromScene(QtCore.QPointF(mm_x * 10.0, -mm_y * 10.0))


def mouse(kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def click(pos):
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)


def selected():
    return [(s.ObjectName, list(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


def click_mm(x, y):
    FreeCADGui.Selection.clearSelection()
    click(at(x, y))
    QtWidgets.QApplication.processEvents()
    return selected()


@step(1000)
def make():
    import TechDrawGui  # the view providers
    GEN.SetBool("PageRendererVg", False)
    doc = FreeCAD.newDocument(DOC)
    left = doc.addObject("Part::Box", "Left")
    right = doc.addObject("Part::Box", "Right")
    for b in (left, right):
        b.Length = b.Width = b.Height = 20
    right.Placement.Base = FreeCAD.Vector(60, 0, 0)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [left, right]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X = VIEW_X
    view.Y = VIEW_Y
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(5000)
def zoom():
    v = page_view()
    if not check("the page has its view", v is not None):
        raise RuntimeError("no page view")
    v.scale(3.0, 3.0)
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))


@step(1500)
def clicks():
    page_view().grab().save(os.path.join(OUT, "view.png"))
    # the two boxes are 40 mm wide each side of the gap's middle, 20 high:
    # x from -40 to 40 about the view's place, the gap from -20 to 20
    # Frames off, as a new page has them since "TD: Show Frames off on a new
    # page" (5bb09a4fe1): the frame's line and the label are not drawn, and
    # a click where they would be goes through like one in the gap.
    page_gui = FreeCADGui.getDocument(DOC).getObject("Page")
    check("a new page has its frames off", not page_gui.ShowFrames, page_gui.ShowFrames)
    # The gap read 8 mm off the view's middle, and at the middle itself:
    # with the frame hidden a part view's shape was an empty path with one
    # element, a point at its origin, which Qt's hit test took for a point
    # to hit
    gap = click_mm(VIEW_X + 8.0, VIEW_Y)
    check("frames off: a click in the gap between the boxes selects nothing", gap == [], gap)
    centre = click_mm(VIEW_X, VIEW_Y)
    check("frames off: a click at the view's very centre selects nothing", centre == [], centre)
    line = [click_mm(VIEW_X + 8.0, VIEW_Y + dy) for dy in (10.2, 10.0, 10.5, 11.0)]
    check("frames off: a click where the frame's top line would be selects nothing",
          all(c == [] for c in line), line)
    label = [click_mm(VIEW_X, VIEW_Y - dy) for dy in (13.0, 12.0, 14.0, 15.0)]
    check("frames off: a click where the view's label would be selects nothing",
          all(c == [] for c in label), label)
    # The same three with the frames shown, which the rest of this script
    # assumes until it hides them again
    page_gui.ShowFrames = True
    for view in FreeCAD.getDocument(DOC).getObject("Page").Views:
        if hasattr(view, "requestPaint"):
            view.requestPaint()
    QtWidgets.QApplication.processEvents()
    gap = click_mm(VIEW_X + 8.0, VIEW_Y)
    check("frames on: a click in the gap between the boxes selects nothing", gap == [], gap)
    # the frame's top line, over the gap, a hair above the geometry
    frame = []
    for dy in (10.2, 10.0, 10.5, 11.0):
        frame = click_mm(VIEW_X + 8.0, VIEW_Y + dy)
        if frame:
            note("INFO the frame's line picked %.1f mm above the view's middle" % dy)
            FRAMES["view"] = dy
            break
    check("frames on: a click on the frame's top line selects the view",
          [n for n, _ in frame] == ["View"] and frame[0][1] in ([], [""]), frame)
    label = []
    for dy in (13.0, 12.0, 14.0, 15.0):
        label = click_mm(VIEW_X, VIEW_Y - dy)
        if label:
            note("INFO the label picked %.1f mm below the view's middle" % dy)
            break
    check("frames on: a click on the view's label selects the view",
          [n for n, _ in label] == ["View"], label)
    edge = []
    for dx in (0.0, 0.1, -0.1, 0.2):
        edge = click_mm(VIEW_X + 30.0 + dx, VIEW_Y + 10.0)
        if edge and edge[0][1] and edge[0][1][0].startswith("Edge"):
            break
    check("a click on an edge selects that edge",
          len(edge) == 1 and edge[0][0] == "View" and edge[0][1]
          and edge[0][1][0].startswith("Edge"), edge)


@step(500)
def dimension():
    """A distance from the left box's top left corner to the right box's
    bottom right one: its rectangle covers the whole view"""
    doc = FreeCAD.getDocument(DOC)
    view = doc.getObject("View")

    def nearest(x, y):
        best, name = None, None
        i = 0
        while True:
            try:
                p = view.getVertexByIndex(i).Point
            except Exception:
                break
            d = (p.x - x) ** 2 + (p.y - y) ** 2
            if best is None or d < best:
                best, name = d, "Vertex%d" % i
            i += 1
        return name

    a, b = nearest(-40.0, 10.0), nearest(40.0, -10.0)
    note("INFO the dimension between %s and %s" % (a, b))
    dim = doc.addObject("TechDraw::DrawViewDimension", "Diagonal")
    dim.Type = "Distance"
    dim.References2D = [(view, a), (view, b)]
    doc.getObject("Page").addView(dim)
    doc.recompute()


@step(3000)
def under_dimension():
    page_view().grab().save(os.path.join(OUT, "dimension.png"))
    # the left box's top edge, inside the dimension's rectangle, away from
    # its lines
    edge = []
    for dx in (0.0, 0.1, -0.1, 0.2):
        edge = click_mm(VIEW_X - 30.0 + dx, VIEW_Y + 10.0)
        if edge and edge[0][1] and edge[0][1][0].startswith("Edge"):
            break
    check("entry 148: under a dimension's rectangle a click on an edge selects the edge",
          len(edge) == 1 and edge[0][0] == "View" and edge[0][1]
          and edge[0][1][0].startswith("Edge"), edge)


def extensions(view, prefix):
    """Two horizontal distances between the view's outer corners on one side,
    one labelled 25 mm above the view and one 25 mm below: whichever side the
    corners are on, one of the two runs its extension lines along the whole
    outer sides. Returns the corners' x on the view, and the y middle."""
    doc = FreeCAD.getDocument(DOC)
    points = []
    i = 0
    while True:
        try:
            p = view.getVertexByIndex(i).Point
        except Exception:
            break
        points.append((p.x, p.y, "Vertex%d" % i))
        i += 1
    HALF[view.Name] = (max(p[1] for p in points) - min(p[1] for p in points)) / 2.0
    xmin = min(p[0] for p in points)
    xmax = max(p[0] for p in points)
    ymin = min(p[1] for p in points)
    ymax = max(p[1] for p in points)
    a = [n for x, y, n in points if abs(x - xmin) < 0.01 and abs(y - ymin) < 0.01][0]
    b = [n for x, y, n in points if abs(x - xmax) < 0.01 and abs(y - ymin) < 0.01][0]
    note("INFO %s: corners x %.2f to %.2f, y %.2f to %.2f; dimensions between %s and %s"
         % (view.Name, xmin, xmax, ymin, ymax, a, b))
    for name, dy in (("Up", 25.0), ("Down", -25.0)):
        dim = doc.addObject("TechDraw::DrawViewDimension", prefix + name)
        dim.Type = "DistanceX"
        dim.References2D = [(view, a), (view, b)]
        doc.getObject("Page").addView(dim)
        dim.X = 0.0
        dim.Y = dy
    doc.recompute()
    return xmin, (ymin + ymax) / 2.0


EXT = {}
# each view's half height in mm, from its corners
HALF = {}


def clear_of_edge(x, y_middle, half):
    """a click on the extension line along the view's outer side at x, where
    it runs past the box (7 mm beyond its top or its bottom edge, the page
    empty there but for the line): the selection, the first that is not
    empty"""
    sel = []
    for beyond in (half + 7.0, -(half + 7.0)):
        for dx in (0.0, 0.1, -0.1, 0.2, -0.2):
            sel = click_mm(x + dx, y_middle + beyond)
            if sel:
                note("INFO the extension line clear of the edge picked %+.1f mm from the middle,"
                     " %+.1f mm across" % (beyond, dx))
                return sel
    return sel


def edge_of(sel, view):
    return (len(sel) == 1 and sel[0][0] == view and bool(sel[0][1])
            and sel[0][1][0].startswith("Edge"))
# where the frames' top lines were found, above each view's middle, in mm
FRAMES = {}


@step(500)
def extension():
    doc = FreeCAD.getDocument(DOC)
    doc.removeObject("Diagonal")
    EXT["view"] = extensions(doc.getObject("View"), "Extension")


@step(3000)
def under_extension():
    page_view().grab().save(os.path.join(OUT, "extension.png"))
    # the left box's left side at its middle: an extension line lies on it
    x, y = EXT["view"]
    GEN.SetBool("PickByKind", False)
    line = click_mm(VIEW_X + x, VIEW_Y - y)
    GEN.SetBool("PickByKind", True)
    check("entry 148, Pick Points First off: a click on a dimension's extension line over an"
          " edge selects the dimension",
          len(line) == 1 and line[0][0].startswith("Extension") and line[0][1] in ([], [""]),
          line)
    line = click_mm(VIEW_X + x, VIEW_Y - y)
    check("register 442, Pick Points First on: a click on a dimension's extension line over an"
          " edge selects the edge", edge_of(line, "View"), line)
    line = clear_of_edge(VIEW_X + x, VIEW_Y - y, HALF["View"])
    check("register 442, Pick Points First on: a click on the extension line clear of the edge"
          " selects the dimension",
          len(line) == 1 and line[0][0].startswith("Extension") and line[0][1] in ([], [""]),
          line)
    # the dimension line under its label (set 25 mm above the view), 30 mm
    # to the left: looked for from 14 to 26 mm up, empty page in between
    line = []
    for dy in [14.0 + 0.25 * k for k in range(49)]:
        line = click_mm(VIEW_X - 30.0, VIEW_Y + dy)
        if line:
            note("INFO the dimension line picked %.1f mm above the view's middle" % dy)
            break
    check("entry 148: a click on the dimension line away from its label selects the dimension",
          [n for n, _ in line] == ["ExtensionUp"], line)
    label = []
    for dy in (25.0, 24.5, 25.5, 26.0):
        label = click_mm(VIEW_X, VIEW_Y + dy)
        if label:
            break
    check("entry 148: a click on the dimension's label selects the dimension",
          [n for n, _ in label] == ["ExtensionUp"], label)


GROUP_X, GROUP_Y = VIEW_X, VIEW_Y - 60.0


@step(500)
def group():
    """The same on a projection group's Front view, as on scanner.FCStd's
    Page009, whose dimensions hang off such a view"""
    doc = FreeCAD.getDocument(DOC)
    group = doc.addObject("TechDraw::DrawProjGroup", "Group")
    doc.getObject("Page").addView(group)
    group.Source = [doc.getObject("Left")]
    group.ScaleType = "Custom"
    group.Scale = 1.0
    group.addProjection("Front")
    # a second view, 50 mm right of the Front: its frame stays hidden while
    # the Front's edge is selected (entry 204). Placed by hand: laid out by
    # the group before either view had a size, both stood at its middle,
    # one on the other, and the second took the Front's clicks
    group.addProjection("Right")
    right = [v for v in group.Views if v.Type == "Right"][0]
    group.AutoDistribute = False
    right.X = 50.0
    right.Y = 0.0
    group.X = GROUP_X
    group.Y = GROUP_Y
    doc.recompute()


@step(3000)
def group_dimensions():
    # the view's lines come from a thread: none right after the recompute
    front = [v for v in FreeCAD.getDocument(DOC).getObject("Group").Views
             if v.Type == "Front"][0]
    EXT["group"] = (front.Name, front.X.Value, front.Y.Value) + extensions(front, "Group")


@step(3000)
def under_group_extension():
    v = page_view()
    v.centerOn(QtCore.QPointF(GROUP_X * 10.0, -GROUP_Y * 10.0))
    QtWidgets.QApplication.processEvents()
    v.grab().save(os.path.join(OUT, "group.png"))
    name, fx, fy, x, y = EXT["group"]
    GEN.SetBool("PickByKind", False)
    line = click_mm(GROUP_X + fx + x, GROUP_Y + fy - y)
    GEN.SetBool("PickByKind", True)
    check("entry 148, Pick Points First off: on a projection group's view, a click on a"
          " dimension's extension line over an edge selects the dimension",
          len(line) == 1 and line[0][0].startswith("Group") and line[0][0] != "Group"
          and line[0][1] in ([], [""]), line)
    line = click_mm(GROUP_X + fx + x, GROUP_Y + fy - y)
    check("register 442, Pick Points First on: on a projection group's view, a click on a"
          " dimension's extension line over an edge selects the edge", edge_of(line, name), line)
    line = clear_of_edge(GROUP_X + fx + x, GROUP_Y + fy - y, HALF[name])
    check("register 442, Pick Points First on: on a projection group's view, a click on the"
          " extension line clear of the edge selects the dimension",
          len(line) == 1 and line[0][0].startswith("Group") and line[0][0] != "Group"
          and line[0][1] in ([], [""]), line)


@step(500)
def drag_group():
    """The group filters its children's presses to drag itself by its views:
    that stays for its own views. The Front view's frame line, dragged 10 mm
    to the right, moves the group by that."""
    doc = FreeCAD.getDocument(DOC)
    group = doc.getObject("Group")
    name, fx, fy, x, y = EXT["group"]
    frame = None
    for dy in [8.0 + 0.25 * k for k in range(25)]:
        got = click_mm(GROUP_X + fx, GROUP_Y + fy + dy)
        if got and got[0][0] == name and got[0][1] in ([], [""]):
            frame = dy
            break
    note("INFO the Front's frame line %s mm above its middle" % frame)
    FRAMES["group"] = frame
    if frame is None:
        check("the group's Front view has a frame line to drag", False)
        return
    x0 = group.X.Value
    start = at(GROUP_X + fx, GROUP_Y + fy + frame)
    mouse(QtCore.QEvent.MouseMove, start)
    mouse(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mid = None
    for k in range(1, 11):
        pos = at(GROUP_X + fx + k, GROUP_Y + fy + frame)
        mouse(QtCore.QEvent.MouseMove, pos, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        QtWidgets.QApplication.processEvents()
        if k == 5:
            mid = group.X.Value
    # entry 154 (the reporter: under the backend's page layer a dragged
    # group's geometry stays behind until the release): the layer places a
    # part view's lines by its X and Y, and those of the group
    check("entry 154: the group's X follows the drag before the release",
          mid is not None and abs(mid - x0 - 5.0) < 1.0, (x0, mid))
    end = at(GROUP_X + fx + 10.0, GROUP_Y + fy + frame)
    mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    QtWidgets.QApplication.processEvents()
    check("a projection group's view dragged 10 mm moves the group about that",
          abs(group.X.Value - x0 - 10.0) < 1.0, (x0, group.X.Value))


@step(800)
def side_frame_line():
    """Where the group's Right view's frame line is, the frames still shown: a
    click there selects the Right view itself (entry 204)"""
    group = FreeCAD.getDocument(DOC).getObject("Group")
    tops = [v for v in group.Views if v.Type == "Right"]
    if not tops:
        check("the group has its Right view", False, [v.Type for v in group.Views])
        return
    top = tops[0]
    tx, ty = group.X.Value + top.X.Value, group.Y.Value + top.Y.Value
    v = page_view()
    v.centerOn(QtCore.QPointF(tx * 10.0, -ty * 10.0))
    QtWidgets.QApplication.processEvents()
    for dy in [4.0 + 0.25 * k for k in range(60)]:
        got = click_mm(tx, ty + dy)
        if got and got[0][0] == top.Name and got[0][1] in ([], [""]):
            FRAMES["top"] = (top.Name, top.X.Value, top.Y.Value, dy)
            break
    note("INFO the Right's frame line %s" % (FRAMES.get("top"),))
    check("the group's Right view has a frame line", "top" in FRAMES, FRAMES.get("top"))


@step(500)
def picture():
    """Entry 155 (the reporter, 2026-10-16: "every view. if any area is
    rendered transparency, then it should click through"; "anything non
    transparent, should register click"): a 40 mm picture, clear but for a
    10 mm square in its middle, over the right box"""
    doc = FreeCAD.getDocument(DOC)
    image = QtGui.QImage(400, 400, QtGui.QImage.Format_ARGB32)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    painter.fillRect(150, 150, 100, 100, QtGui.QColor(200, 30, 30))
    painter.end()
    path = os.path.join(OUT, "picture.png")
    image.save(path)
    pic = doc.addObject("TechDraw::DrawViewImage", "Picture")
    doc.getObject("Page").addView(pic)
    pic.ImageFile = path
    pic.X = VIEW_X + 30.0
    pic.Y = VIEW_Y
    doc.recompute()
    # over the part view, as ActiveView017 lies over Rear001
    FreeCADGui.getDocument(DOC).getObject("Picture").StackOrder = 5


@step(3000)
def through_picture():
    v = page_view()
    v.centerOn(QtCore.QPointF((VIEW_X + 30.0) * 10.0, -VIEW_Y * 10.0))
    QtWidgets.QApplication.processEvents()
    v.grab().save(os.path.join(OUT, "picture-page.png"))
    edge = []
    for dx in (6.0, 6.2, 5.8):
        edge = click_mm(VIEW_X + 30.0 + dx, VIEW_Y + 10.0)
        if edge and edge[0][1] and edge[0][1][0].startswith("Edge"):
            break
    check("entry 155: a click through a picture's clear part selects the edge under it",
          len(edge) == 1 and edge[0][0] == "View" and edge[0][1]
          and edge[0][1][0].startswith("Edge"), edge)
    solid = click_mm(VIEW_X + 30.0, VIEW_Y)
    check("entry 155: a click on the picture's drawn part selects the picture",
          [n for n, _ in solid] == ["Picture"], solid)


@step(500)
def hide_frames():
    FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = False
    # a view lays out its frame when it draws
    for view in FreeCAD.getDocument(DOC).getObject("Page").Views:
        if hasattr(view, "requestPaint"):
            view.requestPaint()


@step(1500)
def hidden_frame():
    v = page_view()
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    QtWidgets.QApplication.processEvents()
    v.grab().save(os.path.join(OUT, "frames-hidden.png"))
    # where the frame's top line was found, over the gap
    got = []
    for dy in (10.2, 10.0, 10.5, 11.0):
        got = click_mm(VIEW_X, VIEW_Y + dy)
        if got:
            break
    check("entry 155: with the frames hidden a click where the frame's line was goes through",
          got == [], got)


def raw_click_mm(x, y):
    """A click that keeps the selection as it is until it lands"""
    click(at(x, y))
    QtWidgets.QApplication.processEvents()
    return selected()


@step(300)
def select_an_edge():
    # entry 155, 11:22 and 11:24: "it still shows the frame if anything in
    # the view is selected. so once it's shown, it can be dragged"; "label
    # shows with frame. no hover. group frame"
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Edge1")


@step(800)
def frame_of_the_selected():
    page_view().grab().save(os.path.join(OUT, "frame-of-selected.png"))
    # where the frame's line was found with the frames shown: a miss would
    # clear the selection, and the frame with it
    got = raw_click_mm(VIEW_X, VIEW_Y + FRAMES.get("view", 10.5))
    check("entry 155: frames hidden, a view with something selected shows its frame,"
          " which a click takes", [n for n, _ in got] == ["View"] and got[0][1] in ([], [""]),
          got)


@step(300)
def select_in_the_group():
    name = EXT["group"][0]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, name, "Edge1")


@step(800)
def group_frame():
    name, fx, fy, x, y = EXT["group"]
    # where the group is now: dragged above
    group = FreeCAD.getDocument(DOC).getObject("Group")
    gx, gy = group.X.Value, group.Y.Value
    v = page_view()
    v.centerOn(QtCore.QPointF(gx * 10.0, -gy * 10.0))
    QtWidgets.QApplication.processEvents()
    v.grab().save(os.path.join(OUT, "group-frame-of-selected.png"))
    got = raw_click_mm(gx + fx, gy + fy + FRAMES.get("group", 11.0))
    check("entry 155: frames hidden, something of a projection group's view selected:"
          " its frame shows, which a click takes",
          bool(got) and got[0][0] == name and got[0][1] in ([], [""]), got)


@step(300)
def select_in_the_group_again():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, EXT["group"][0], "Edge1")


@step(800)
def other_group_view_frame():
    # entry 204 (the user, 2026-10-21): "when I select any geometry all views
    # under a projection group show their frames. I want only the the owner
    # view show its frame" -- a group has no frame of its own
    if "top" not in FRAMES:
        return
    name, tx, ty, dy = FRAMES["top"]
    group = FreeCAD.getDocument(DOC).getObject("Group")
    gx, gy = group.X.Value, group.Y.Value
    v = page_view()
    v.centerOn(QtCore.QPointF((gx + tx) * 10.0, -(gy + ty) * 10.0))
    QtWidgets.QApplication.processEvents()
    v.grab().save(os.path.join(OUT, "group-other-view-frame.png"))
    got = raw_click_mm(gx + tx, gy + ty + dy)
    # the hidden frame takes nothing: the view itself is not selected. What
    # lies near is picked as anywhere -- an edge of the view whose pick band
    # (602) reaches the place, at the page's zoom
    check("entry 204: frames hidden, the Front's edge selected: the group's Right view shows"
          " no frame (a click where its line was does not select the view)",
          not any(n == name and subs in ([], [""]) for n, subs in got), got)


# entry 192 (the reporter, 2026-10-20): "keep it everywhere, i.e. when frame
# is set to hidden, show it when any of its child is selected. but make
# deselection work properly" -- a view deselected in the page kept its frame
EMPTY_X, EMPTY_Y = VIEW_X - 80.0, VIEW_Y + 30.0


@step(300)
def select_edge_in_page():
    v = page_view()
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    QtWidgets.QApplication.processEvents()
    FreeCADGui.Selection.clearSelection()
    got = []
    for dx in (0.0, 0.1, -0.1, 0.2):
        got = raw_click_mm(VIEW_X - 30.0 + dx, VIEW_Y + 10.0)
        if got and got[0][1] and got[0][1][0].startswith("Edge"):
            break
    check("entry 192: an edge of the part view selected in the page",
          len(got) == 1 and got[0][0] == "View" and got[0][1]
          and got[0][1][0].startswith("Edge"), got)


@step(500)
def deselect_in_page():
    got = raw_click_mm(EMPTY_X, EMPTY_Y)
    check("entry 192: a click on the empty page deselects it", got == [], got)


@step(800)
def frame_gone_after_page_deselect():
    page_view().grab().save(os.path.join(OUT, "frame-after-page-deselect.png"))
    got = raw_click_mm(VIEW_X, VIEW_Y + FRAMES.get("view", 10.5))
    check("entry 192: deselected in the page, the part view's frame is gone"
          " (a click where its line was goes through)", got == [], got)


@step(300)
def deselect_in_tree():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Edge1")
    QtWidgets.QApplication.processEvents()
    FreeCADGui.Selection.clearSelection()


@step(800)
def frame_gone_after_tree_deselect():
    got = raw_click_mm(VIEW_X, VIEW_Y + FRAMES.get("view", 10.5))
    check("entry 192: deselected from the tree, the part view's frame is gone",
          got == [], got)


PICTURE = {}


@step(300)
def picture_frame_line():
    """Where the picture's frame line is, while it is selected: looked for
    above its top, reselected before each try (a miss deselects it)"""
    v = page_view()
    v.centerOn(QtCore.QPointF((VIEW_X + 30.0) * 10.0, -VIEW_Y * 10.0))
    QtWidgets.QApplication.processEvents()
    for dy in [19.0 + 0.25 * k for k in range(25)]:
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(DOC, "Picture")
        QtWidgets.QApplication.processEvents()
        got = raw_click_mm(VIEW_X + 30.0, VIEW_Y + dy)
        if [n for n, _ in got] == ["Picture"]:
            PICTURE["dy"] = dy
            break
    note("INFO the picture's frame line %s mm above its middle" % PICTURE.get("dy"))
    check("entry 192: frames hidden, the selected picture shows its frame, which a click takes",
          "dy" in PICTURE, PICTURE)


@step(300)
def select_picture_in_page():
    FreeCADGui.Selection.clearSelection()
    QtWidgets.QApplication.processEvents()
    got = raw_click_mm(VIEW_X + 30.0, VIEW_Y)
    check("entry 192: the picture selected in the page", [n for n, _ in got] == ["Picture"], got)


@step(500)
def deselect_picture_in_page():
    got = raw_click_mm(EMPTY_X, EMPTY_Y)
    check("entry 192: a click on the empty page deselects the picture", got == [], got)


@step(800)
def picture_frame_gone():
    page_view().grab().save(os.path.join(OUT, "picture-after-page-deselect.png"))
    if "dy" not in PICTURE:
        return
    got = raw_click_mm(VIEW_X + 30.0, VIEW_Y + PICTURE["dy"])
    check("entry 192: deselected in the page, the picture's frame is gone", got == [], got)


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    GEN.SetBool("PickByKind", HAD_PICK)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
