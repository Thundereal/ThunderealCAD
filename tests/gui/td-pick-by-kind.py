# SPDX-License-Identifier: LGPL-2.1-or-later
"""On a TechDraw page, what the pointer highlights and picks follows the
user's order: a point, then an edge, then a leader line or arrow, then a
label, then a face; the nearest of one kind.

Register 442, the user: "for techdraw preselection highlight, make
point/vertex the highest priority, then edge, then lead lines/arrow, then
labels, then face", and "for techdraw picking, make that new behavior a
setting, default on. the order hold everywhere, cosmetic and center count
as points, nearest for same kind". Mod/TechDraw/General/PickByKind, read
live. Off, the item drawn on top takes the pointer, as before.

A box seen from the front, the page's frames shown (so its vertices show), and a
cylinder seen from the top with its centre mark; three dimensions of the
box: DimX (the bottom edge's length) with its label inside the box, its
dimension line crossing the box from the left edge to the right; DimV (the
right edge's height) with its label over the top right corner; DimL (the
left edge's height) with its label lying across the top edge.

The pick radius is the user's, 5 pixels (602): at the rows' zoom 3.6 mm
of paper, more than DimL's label is high. What the pointer is directly on
-- a label's box, an arrow head, a line's or a point's ink -- comes before
what only has it within its pick band (631); the order then picks among
those.

Claims, with the page renderer off and then on, the setting on unless said
-- by a pointer moved over the page and a press there, as a hand does (a
point is aimed at with a pixel whose square, as Qt hovers it, meets the
point's shape: a centre mark's thin cross can miss the pixel its centre
rounds to):
  - a vertex on an edge (the cylinder's seam point on its circle): the
    vertex;
  - an edge over a face: the edge;
  - a dimension's line and arrow crossing an edge: the edge (the dimension
    was picked before: it is drawn on top);
  - on a dimension's arrow head, a vertex's pick band over it: the
    dimension (631);
  - a label over a face: the label;
  - the cylinder's centre mark over its face: the mark (a point);
  - a face with nothing nearer: the face;
  - a label over a vertex, the setting off: the label, as before; switched
    on with the page open: the vertex;
  - DimL's label pressed where it lies over the top edge: the label is
    selected (694: the edge is had anywhere along it, the label only in its
    box), and a press does not move it; the same edge pressed clear of the
    label: the edge; pressed on its body beside the edge, off the edge's ink
    though within its pick band, and dragged: the label moves;
  - DimL's label dragged by the pointer across a vertex: it keeps moving
    with the pointer to the end;
  - every item of the page takes the hover and the buttons it took at the
    start after all the presses, and after a press on the template's text
    that opens a dialog and the dialog closed;
  - the wheel zooms with the pointer resting on the label over the vertex,
    which was hovered with the setting off (the label lit) and the setting
    then switched on without a move: after the zoom, with no move, the
    vertex is lit. The vertex is put at the view's centre first: the zoom
    keeps the centre in place when the real pointer, which a test leaves
    alone, is not over the view, so the vertex stays under the resting
    pointer -- checked: it is among the items of the pointer's pixel after
    the zoom. The zoom picks again where the pointer is; without that
    the label stays lit, also by Qt's own replay of the last move, which
    goes by what is drawn on top. A spot where the vertex lies under a label
    is used, not one where it lies over an edge: there the topmost item is
    the vertex already, and the row could not fail.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
#: the row's zoom: the whole A4 sheet (2970 scene units) in 424 pixels
ZOOM = 0.14
V = FreeCAD.Vector
UT = QtWidgets.QGraphicsItem.UserType
T_EDGE, T_FACE, T_DOT, T_ARROW, T_LABEL = UT + 103, UT + 104, UT + 105, UT + 109, UT + 107
counts = {"pass": 0, "fail": 0}
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def close_dialogs():
    """a dialog shown is noted and closed, so the run goes on: a modal one
    would otherwise hold it (the watchdog calls this every 300 ms)"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible() and w.isModal():
            STATE.setdefault("dialogs", []).append(w.metaObject().className())
            w.reject()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        d = it.scenePos() - want
        if it.type() == UT + 102 and abs(d.x()) + abs(d.y()) < 1.0:  # QGIViewPart
            return it
    return None


def at(view, x, y):
    """a point of the page, x and y millimetres (Y up) from a view's middle"""
    return view_item(view).mapToScene(QtCore.QPointF(x * 10.0, -y * 10.0))


def nearest(kind, scene_pt):
    """the scene position of the item of a type nearest a page point; read at
    once, no item kept"""
    best = None
    for it in page_view().scene().items():
        if it.type() != kind or not it.isVisible():
            continue
        p = it.sceneBoundingRect().center() if kind == T_LABEL else it.scenePos()
        d = (p - scene_pt).manhattanLength()
        if best is None or d < best[0]:
            best = (d, QtCore.QPointF(p), QtCore.QRectF(it.sceneBoundingRect()))
    return best


def mouse(kind, scene_pt, button=Qt.NoButton, buttons=Qt.NoButton):
    gv = page_view()
    vp = gv.viewport()
    pos = QtCore.QPointF(gv.mapFromScene(scene_pt))
    ev = QtGui.QMouseEvent(kind, pos, QtCore.QPointF(vp.mapToGlobal(pos.toPoint())), button,
                           buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def hover(scene_pt):
    """the pointer onto a page point, from a little way off as a hand moves"""
    mouse(QtCore.QEvent.MouseMove, scene_pt + QtCore.QPointF(60, 60))
    settle(0.15)
    mouse(QtCore.QEvent.MouseMove, scene_pt)
    settle(0.3)


def press_release(scene_pt):
    hover(scene_pt)
    mouse(QtCore.QEvent.MouseButtonPress, scene_pt, Qt.LeftButton, Qt.LeftButton)
    settle(0.1)
    mouse(QtCore.QEvent.MouseButtonRelease, scene_pt, Qt.LeftButton, Qt.NoButton)
    settle(0.5)


def drag(path):
    """pressed at the first page point, moved through the others, released at
    the last"""
    hover(path[0])
    mouse(QtCore.QEvent.MouseButtonPress, path[0], Qt.LeftButton, Qt.LeftButton)
    settle(0.1)
    for a, b in zip(path, path[1:]):
        for i in range(1, 7):
            mouse(QtCore.QEvent.MouseMove, a + (b - a) * (i / 6.0), Qt.NoButton, Qt.LeftButton)
            settle(0.03)
    mouse(QtCore.QEvent.MouseButtonRelease, path[-1], Qt.LeftButton, Qt.NoButton)
    settle(0.8)


def delivered(a, b):
    """the move, x and y mm (Y up), from page point a to page point b as the pointer makes
    it: each event goes to a whole pixel of the viewport"""
    gv = page_view()
    pa = gv.mapToScene(gv.mapFromScene(a))
    pb = gv.mapToScene(gv.mapFromScene(b))
    return ((pb.x() - pa.x()) / 10.0, -(pb.y() - pa.y()) / 10.0)


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    try:
        return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "")
    except Exception:
        return ("", "")


def selected():
    out = []
    for s in FreeCADGui.Selection.getSelectionEx("", 0):
        out.append((s.ObjectName, tuple(s.SubElementNames)))
    return out


def under(scene_pt):
    """what the page has under a page point, topmost first, as text"""
    gv = page_view()
    return ["%d%s" % (it.type() - UT, "" if it.isVisible() else "h")
            for it in gv.items(gv.mapFromScene(scene_pt))][:10]


def aim(scene_pt):
    """a page point for the pointer over the point item (vertex dot or centre
    mark) at scene_pt, as a hand lands on it: Qt hovers the items meeting the
    pointer's one-pixel square, and a centre mark's thin cross can miss the
    square of the pixel its centre rounds to (when the centre lies past the
    middle of that pixel both ways). The rounded pixel when its square meets
    the item's shape, else the nearest of the 8 around it that does."""
    gv = page_view()
    shape = None
    best = None
    for it in gv.scene().items():
        if it.type() == T_DOT and it.isVisible():
            d = (it.scenePos() - scene_pt).manhattanLength()
            if best is None or d < best:
                best, shape = d, it.mapToScene(it.shape())
    if shape is None:
        return scene_pt
    p = gv.mapFromScene(scene_pt)
    found = None
    for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
        q = p + QtCore.QPoint(dx, dy)
        if shape.intersects(gv.mapToScene(QtCore.QRect(q, QtCore.QSize(1, 1))).boundingRect()):
            found = q
            break
    if found is None:
        return scene_pt
    inv = gv.viewportTransform().inverted()[0]
    return inv.map(QtCore.QPointF(found) + QtCore.QPointF(0.25, 0.25))


def free_spot(rect, owner, line_y):
    """a page point on a label's body, two pixels or more off the edge it
    lies across (its line at scene y line_y), where the pointer finds the
    label: hovered, `owner` is lit. Every spot of the label lies within the
    edge's pick band at the rows' zoom (5 px, 3.6 mm); the label's own box
    comes first there (631). Searched over its rectangle from the top; None
    when there is none"""
    clear = 2.0 / ZOOM
    for fy in [i / 20.0 for i in range(1, 20)]:
        for fx in (0.5, 0.35, 0.65, 0.2, 0.8):
            pt = QtCore.QPointF(rect.left() + rect.width() * fx, rect.top() + rect.height() * fy)
            if abs(pt.y() - line_y) < clear:
                continue
            kinds = [int(k.rstrip("h")) for k in under(pt)]
            if not (T_LABEL - UT in kinds or 130 in kinds):
                continue
            hover(pt)
            if preselected()[0] == owner:
                return pt
    return None


def takers():
    """per item type, how many items take hover, and how many take the left
    button: what the steering switches off and must give back"""
    out = {}
    for it in page_view().scene().items():
        t = it.type() - UT
        h, b = out.get(t, (0, 0))
        out[t] = (h + int(it.acceptHoverEvents()),
                  b + int(bool(it.acceptedMouseButtons() & Qt.LeftButton)))
    return out


def make():
    doc = FreeCAD.newDocument("PickByKind")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 8, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_LandscapeTD.svg")
    page.Template = tpl
    front = doc.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [box]
    front.Direction = V(0, -1, 0)
    front.ScaleType = "Custom"
    front.Scale = 2.0
    front.X, front.Y = 90, 140
    top = doc.addObject("TechDraw::DrawViewPart", "Top")
    page.addView(top)
    top.Source = [cyl]
    top.Direction = V(0, 0, 1)
    top.ScaleType = "Custom"
    top.Scale = 2.0
    top.X, top.Y = 210, 140
    doc.recompute()
    t = time.time()
    while time.time() - t < 60:
        settle(0.5)
        if all(not v.waitingForResult() and v.getVisibleEdges() for v in (front, top)):
            break
    # the box's edges by where they lie, in the view's coordinates
    edges = {}
    for i in range(len(front.getVisibleEdges())):
        e = front.getEdgeByIndex(i)
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.y - b.y) < 1e-6:
            edges["bottom" if a.y < 0 else "top"] = i
        elif abs(a.x - b.x) < 1e-6:
            edges["left" if a.x < 0 else "right"] = i
    STATE["edges"] = edges
    dims = {}
    for name, kind, edge, xy in (("DimX", "DistanceX", "bottom", (0.0, -3.0)),
                                 ("DimV", "DistanceY", "right", (40.0, 10.0)),
                                 ("DimL", "DistanceY", "left", (-20.0, 10.0))):
        d = doc.addObject("TechDraw::DrawViewDimension", name)
        d.Type = kind
        d.References2D = [(front, "Edge%d" % edges[edge])]
        page.addView(d)
        d.X, d.Y = xy
        dims[name] = d
    top.ViewObject.ArcCenterMarks = True
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    # frames shown: every view shows its vertices and centre marks
    page.ViewObject.ShowFrames = True
    doc.recompute()
    settle(1.5)
    # the row's own zoom, the whole sheet in 424 pixels, centred: the page
    # opens fitted to its window, so its zoom -- and the pixels the pointer
    # lands on -- followed the view's size (stage 18's narrower view failed
    # a drag by 0.64 mm, a pixel being 0.7 mm there)
    gv = page_view()
    gv.resetTransform()
    gv.scale(ZOOM, ZOOM)
    gv.centerOn(QtCore.QPointF(1485.0, -1050.0))
    settle(0.5)
    note("INFO the page view %dx%d, zoom %.3f" % (gv.viewport().width(),
                                                gv.viewport().height(), gv.transform().m11()))
    return doc, page, front, top, dims


def renderer(on):
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVg", on)
    settle(1.5)


def leg(tag, doc, page, front, top, dims):
    GEN.SetBool("PickByKind", True)
    dims["DimL"].X, dims["DimL"].Y = -20.0, 10.0
    doc.recompute()
    settle(1.0)
    FreeCADGui.Selection.clearSelection()
    settle(0.3)
    edges = STATE["edges"]
    before = takers()

    def row(name, pt, want, detail_more=""):
        hover(pt)
        pre = preselected()
        ok = pre[0] == want[0] and pre[1].startswith(want[1])
        check("%s: %s" % (tag, name), ok, "preselected %s, under %s%s" % (
            pre, under(pt), detail_more))

    # a vertex on an edge: the cylinder's seam point on its circle
    dot = nearest(T_DOT, at(top, 16, 0))
    row("a vertex on an edge is picked before the edge", aim(dot[1]), ("Top", "Vertex"))
    # an edge over a face: the top edge's middle
    row("an edge over a face is picked before the face", at(front, 0, 10),
        ("Front", "Edge%d" % edges["top"]))
    # a dimension's line and arrow crossing the left edge: at DimX's left arrow
    arrow = nearest(T_ARROW, at(front, -40, -3))
    row("a dimension's line and arrow crossing an edge: the edge",
        arrow[1] + QtCore.QPointF(2.0, 0.0), ("Front", "Edge%d" % edges["left"]))
    # on DimX's arrow head itself, clear of the edge's ink, with a vertex's
    # pick band over it: the arrow (631)
    head = arrow[2].center()
    row("on a dimension's arrow head within a vertex's pick band: the dimension",
        head, ("DimX", ""), ", the head %s" % arrow[2])
    # a label over a face: DimX's label, inside the box
    lab = nearest(T_LABEL, at(front, 0, -3))
    row("a label over a face is picked before the face", lab[1], ("DimX", ""))
    # the cylinder's centre mark over its face
    centre = view_item(top).mapToScene(QtCore.QPointF(0, 0))
    row("a centre mark over its face is picked as a point", aim(centre), ("Top", "Vertex"))
    # a face with nothing nearer
    row("a face with nothing nearer is picked", at(top, -6.0, 6.0), ("Top", "Face"))

    # a label over a vertex: the setting off, the label; on, live, the vertex
    corner = aim(nearest(T_DOT, at(front, 40, 10))[1])
    GEN.SetBool("PickByKind", False)
    settle(0.3)
    row("the setting off: a label over a vertex is picked, as before", corner, ("DimV", ""))
    GEN.SetBool("PickByKind", True)
    settle(0.3)
    row("switched on with the page open: the vertex under the label", corner,
        ("Front", "Vertex"))

    # DimL's label lies across the top edge: pressed on the overlap, the
    # label (694)
    lab = nearest(T_LABEL, at(front, -20, 10))
    was = (dims["DimL"].X, dims["DimL"].Y)
    on_edge = QtCore.QPointF(lab[1].x(), at(front, -20, 10).y())
    FreeCADGui.Selection.clearSelection()
    press_release(on_edge)
    sel = selected()
    check("%s: a label pressed where it lies over an edge: the label is selected (694)" % tag,
          sel == [("DimL", ())] and (dims["DimL"].X, dims["DimL"].Y) == was,
          "selected %s, under %s, label at %s" % (sel, under(on_edge),
                                                  (dims["DimL"].X, dims["DimL"].Y)))
    # the same edge pressed clear of the label: the edge (control)
    clear = at(front, 0, 10)
    FreeCADGui.Selection.clearSelection()
    press_release(clear)
    sel = selected()
    check("%s: the same edge pressed clear of the label: the edge is selected" % tag,
          not lab[2].contains(clear) and ("Front", ("Edge%d" % edges["top"],)) in sel,
          "selected %s, under %s, the label %s" % (sel, under(clear), lab[2]))
    # pressed beside the edge, where nothing before a label lies under the
    # pointer, and dragged: the label moves
    beside = free_spot(lab[2], "DimL", at(front, -20, 10).y())
    if not check("%s: the label has a spot clear of the edge and the dimension's lines" % tag,
                 beside is not None, "label %s" % lab[2]):
        return
    FreeCADGui.Selection.clearSelection()
    pressed_on = under(beside)
    want = delivered(beside, beside + QtCore.QPointF(40.0, -20.0))
    drag([beside, beside + QtCore.QPointF(40.0, -20.0)])
    now = (dims["DimL"].X, dims["DimL"].Y)
    moved = (now[0] - was[0], now[1] - was[1])
    check("%s: pressed beside the edge and dragged, the label moves" % tag,
          abs(moved[0] - want[0]) < 0.25 and abs(moved[1] - want[1]) < 0.25,
          "moved %s mm, the pointer %s mm, under the press %s" % (moved, want, pressed_on))

    # dragged across a vertex: it keeps moving to the end
    dims["DimL"].X, dims["DimL"].Y = -20.0, 10.0
    doc.recompute()
    settle(1.0)
    lab = nearest(T_LABEL, at(front, -20, 10))
    beside = free_spot(lab[2], "DimL", at(front, -20, 10).y())
    vertex = nearest(T_DOT, at(front, -40, 10))[1]
    end = vertex + (vertex - beside) * 0.5
    FreeCADGui.Selection.clearSelection()
    drag([beside, vertex, end])
    now = (dims["DimL"].X, dims["DimL"].Y)
    want = delivered(beside, end)
    moved = (now[0] + 20.0, now[1] - 10.0)
    check("%s: a label dragged across a vertex keeps moving with the pointer" % tag,
          abs(moved[0] - want[0]) < 0.25 and abs(moved[1] - want[1]) < 0.25,
          "moved %s mm, the pointer %s mm" % (moved, want))

    # a press on the template's text opens its dialog (closed by the watchdog)
    FreeCADGui.Selection.clearSelection()
    STATE["dialogs"] = []
    field = None
    for it in page_view().scene().items():
        if it.type() == UT + 160 and it.isVisible():  # TemplateTextField
            # its clickable rectangle, a child of its own
            for c in it.childItems():
                if c.type() == 3:  # QGraphicsRectItem
                    field = QtCore.QPointF(c.sceneBoundingRect().center())
            if field is not None:
                break
    if field is not None:
        press_release(field)
        settle(1.5)
    after = takers()
    check("%s: after the presses and a dialog, every item takes hover and the buttons "
          "as at the start" % tag, after == before and field is not None,
          "dialogs %s, under the field %s, changed %s" % (
              STATE.get("dialogs"), under(field) if field is not None else None, sorted(
              (t, before.get(t), after.get(t)) for t in set(before) | set(after)
              if before.get(t) != after.get(t))))
    FreeCADGui.Selection.clearSelection()
    settle(0.3)

    # the wheel at rest: the label over the vertex lit with the setting off,
    # switched on with no move, zoomed with no move: the vertex is lit
    corner = nearest(T_DOT, at(front, 40, 10))[1]
    GEN.SetBool("PickByKind", False)
    settle(0.3)
    gv = page_view()
    # the zoom keeps the view's centre where it is when the real pointer is
    # not over the view (Qt's anchor under the mouse reads the real pointer,
    # which a test leaves alone): the vertex goes to the centre, so it stays
    # under the resting pointer through the zoom
    centre_was = gv.mapToScene(gv.viewport().rect().center())
    gv.centerOn(corner)
    settle(0.3)
    rest = aim(corner)
    pos = QtCore.QPointF(gv.mapFromScene(rest))
    hover(rest)
    lit_off = preselected()
    GEN.SetBool("PickByKind", True)
    settle(0.3)
    scale = gv.transform().m11()
    wheel(pos, 120)
    zoomed = gv.transform().m11()
    lit = preselected()
    rests_on = gv.mapToScene(pos.toPoint())
    # the vertex is still under the resting pointer: among the items of its
    # pixel (the zoom moves the page by up to a pixel or two under it)
    stays = any(it.type() == T_DOT and (it.scenePos() - corner).manhattanLength() < 1.0
                for it in gv.items(pos.toPoint()))
    # how far off the pointer is then, and how far the vertex reaches, in points
    # of the screen
    seen = gv.viewportTransform().map(QtCore.QPointF(corner))
    off = QtCore.QLineF(seen, QtCore.QPointF(pos.toPoint()) + QtCore.QPointF(0.5, 0.5)).length()
    dots = [it for it in gv.scene().items()
            if it.type() == T_DOT and (it.scenePos() - corner).manhattanLength() < 1.0]
    reach = max(it.mapToScene(it.shape()).boundingRect().width() for it in dots) / 2.0 * zoomed
    note("INFO %s: after the zoom the pointer is %.2f px from the vertex, which reaches %.2f px"
         % (tag, off, reach))
    check("%s: zoomed by the wheel with the pointer at rest on a label over a vertex: "
          "the vertex" % tag,
          lit_off[0] == "DimV" and zoomed > scale * 1.01 and stays and lit[0] == "Front"
          and lit[1].startswith("Vertex"),
          "lit before %s, after %s; zoom %.3f -> %.3f; the vertex under the pointer %s; the "
          "pointer on page %s, the vertex %s, under %s" % (lit_off, lit, scale, zoomed, stays, (round(rests_on.x(), 1),
                        round(rests_on.y(), 1)), (round(corner.x(), 1), round(corner.y(), 1)),
                        under(rests_on)))
    wheel(pos, -120)
    gv.centerOn(centre_was)
    mouse(QtCore.QEvent.MouseMove, pos_scene_off(gv))
    settle(0.3)


def wheel(pos, delta):
    """one wheel notch at a viewport point, the pointer not moved"""
    gv = page_view()
    vp = gv.viewport()
    ev = QtGui.QWheelEvent(pos, QtCore.QPointF(vp.mapToGlobal(pos.toPoint())),
                           QtCore.QPoint(0, 0), QtCore.QPoint(0, delta), Qt.NoButton,
                           Qt.NoModifier, Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(vp, ev)
    settle(0.6)


def pos_scene_off(gv):
    """a page point at the viewport's corner, to take the pointer off the views"""
    return gv.mapToScene(QtCore.QPoint(3, 3))


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_dialogs)
    watchdog.start(300)
    STATE["watchdog"] = watchdog
    had = (GEN.GetBool("PickByKind", True), GEN.GetBool("PageRendererVg", False),
           GEN.GetBool("PageRendererVgComposite", True))
    try:
        # a view the sheet is larger than, at the zoom the claims are made at: in a
        # window that takes in all of it the page cannot be moved to have a vertex
        # in the middle, and the wheel then moves the vertex from under the pointer
        window = FreeCADGui.getMainWindow()
        window.showNormal()
        window.resize(1280, 800)
        settle(0.5)
        doc, page, front, top, dims = make()
        for on in (False, True):
            renderer(on)
            leg("renderer %s" % ("on" if on else "off"), doc, page, front, top, dims)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    GEN.SetBool("PickByKind", had[0])
    GEN.SetBool("PageRendererVg", had[1])
    GEN.SetBool("PageRendererVgComposite", had[2])
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
