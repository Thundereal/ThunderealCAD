"""What the smart Dimension tool makes of each pick (register 604): every
combination the separate dimension tools take, the tool takes too.

One script, one row per line of the audit table: GT_SMART_ROW names the
line. A plate and loose curves seen from above at 2:1 -- a slanted line L1
and a line L2 parallel to it, a circle C and a circle's arc A, an ellipse E
and an ellipse's arc E2, a B-spline S and a B-spline that is a quarter
circle SC; the plate gives a face and two horizontal edges.

The tool is started with the picks already made (the preselection), unless
the row says clicks. A mode is what the preview is: its type, Extent for an
extent dimension, ArcLength for an arc length, Chamfer for a chamfer's. M
(Next Tool Mode) gives the next; "H/V by mouse" is the preview turning
horizontal with the mouse above its points and vertical with it beside
them.
  05  L1: its length, the chamfer, then its extent.
  06  L1 + L2: their distance, H/V by mouse, then the extent. The plate's
      two horizontal edges: never horizontal (it would measure 0), vertical
      beside them.
  08  a vertex + L1: the distance, H/V by mouse.
  09  a vertex + C: the distance, H/V by mouse, then the extent.
  10  L1 + C: the distance, H/V by mouse, then the extent.
  11  C + A, E + E2: the distance, H/V by mouse, then the extent.
  12  C + E: the distance, H/V by mouse, then the extent.
  13  C: diameter, radius, extent. A: radius, diameter, arc length, extent.
  14  SC: the view draws it as the circle's arc it is, so as A -- radius,
      diameter, arc length, extent. Its model edge, a B-spline (3D): its
      radius, 5, M its diameter, then its extent.
  15  S: its length, then its extent.
  16  L1 + S, C + S: the distance, the App's closest distance to the
      spline, H/V by mouse, then the extent.
  17  a vertex + S: the distance, the App's closest distance, H/V by mouse.
  18  L1 + L2 + C: the extent, vertical by mouse beside it, horizontal
      above.
  19  a vertex + two edges: started so, nothing and a status message; a
      vertex + L1 previewed and C clicked: the click let go, the distance
      kept, a status message.
  21  the face clicked and then L1: the area kept, L1 let go, a status
      message; L1 clicked and then a click on the face: placed, no message.
  g   two vertexes + L1: nothing, a status message naming the picks.
  22  model geometry picked with the view (3D references): L1's model edge
      its length with H/V by mouse, M its extent; C's model edge its
      diameter, M its radius; the plate's model face its area; the curves'
      whole object their extent; a model vertex + L1's model edge their
      distance. Each with References3D and the right value.
Every row places one dimension at the end: one step, nothing left open,
and the page's: its view lists it, a second page's view does not (646).
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROW = os.environ.get("GT_SMART_ROW", "")
DOC = "SmartDimensionPicks"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HAD = GEN.GetBool("PageRendererVg", False)
VIEW_X, VIEW_Y, SCALE = 150.0, 110.0, 2.0
EDGE, FACE, LABEL = 65536 + 103, 65536 + 104, 65536 + 107
STEPS = []
STATE = {"placed": 0}
G = {}
ARC_MARK = "\u25e0"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms, rows=None):
    def deco(fn):
        STEPS.append((delay_ms, fn, rows))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def page_view():
    """the drawing of the page "Page", by its page: there is a second page,
    Other (646), and its drawing may be there too"""
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage":
            continue
        w = v.parentWidget()
        while w is not None and w.metaObject().className() != "TechDrawGui::MDIViewPage":
            w = w.parentWidget()
        if w is not None and w.objectName() == "Page":
            return v
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind and it.isVisible()]


def dims():
    return [o for o in doc().Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")]


def mode_of(d):
    if d.TypeId == "TechDraw::DrawViewDimExtent":
        return "Extent" + ("Y" if d.Type == "DistanceY" else "X")
    spec = d.FormatSpec
    if d.Arbitrary and spec.startswith(ARC_MARK):
        return "ArcLength"
    if spec.endswith("\u00b0") and " x" in spec:
        return d.Type + "Chamfer"
    return d.Type


def modes():
    """the preview: the dimensions made and not placed"""
    return [mode_of(d) for d in dims()[STATE["placed"]:]]


def action_label():
    """the status bar's message line (MainWindow::showMessage): named
    actionLabel once the status bar items have it, SB_ActionLabel before"""
    bar = FreeCADGui.getMainWindow().statusBar()
    return next((w for w in bar.findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def status():
    label = action_label()
    return label.text() if label is not None else "<no SB_ActionLabel>"


def clear_status():
    label = action_label()
    if label is not None:
        label.setText("")


# -- where things are

def to_scene(p):
    """a point of the view's geometry as Python gives it (getEdgeByIndex:
    unscaled, +Y up) on the page's scene"""
    sx, sy = G["map"]
    return QtCore.QPointF(VIEW_X * 10.0 + sx * p.x * SCALE * 10.0,
                          -VIEW_Y * 10.0 - sy * p.y * SCALE * 10.0)


def from_drawn(p):
    """a point as the page draws it (scaled, +Y down: getLinearPoints) as
    Python gives the geometry"""
    return FreeCAD.Vector(p.x / SCALE, -p.y / SCALE, 0)


def to_vp(p):
    return page_view().mapFromScene(to_scene(p))


def hits(vp, item):
    return any(h is item for h in page_view().items(vp))


def edge_item_at(vp):
    return next((h for h in page_view().items(vp) if h.type() == EDGE), None)


def index_geometry():
    """the view's edges and vertexes by what they are"""
    view = doc().getObject("View")
    found = {}
    lines = []
    i = 0
    while True:
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        name = "Edge%d" % i
        kind = type(e.Curve).__name__
        if kind in ("Line", "LineSegment"):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            lines.append((name, e, a, b))
        elif kind == "Circle":
            r = e.Curve.Radius
            if abs(r - 4) < 1e-3:
                found["C" if e.isClosed() else "A"] = (name, e)
            elif abs(r - 5) < 1e-3 and not e.isClosed():
                # the spline that is a quarter circle: the view makes it one
                found["SC"] = (name, e)
        elif kind == "Ellipse":
            found["E" if e.isClosed() else "E2"] = (name, e)
        elif kind == "BSplineCurve":
            found["S"] = (name, e)
        i += 1
    slanted = [t for t in lines if abs(t[2].x - t[3].x) > 1e-6 and abs(t[2].y - t[3].y) > 1e-6]
    level = [t for t in lines if abs(t[2].y - t[3].y) < 1e-6
             and abs(abs(t[2].x - t[3].x) - 30) < 1e-3]
    level.sort(key=lambda t: t[2].y)
    if len(slanted) >= 2 and "S" in found:
        # L2 the one nearer the spline, as in the model
        slanted.sort(key=lambda t: -t[1].distToShape(found["S"][1])[0])
        found["L1"] = slanted[0][0], slanted[0][1]
        found["L2"] = slanted[-1][0], slanted[-1][1]
    if len(level) >= 2:
        found["H1"] = level[0][0], level[0][1]
        found["H2"] = level[-1][0], level[-1][1]
    # a vertex: L2's right end, off L1 -- the model's (52, 14)
    if "L2" in found:
        end = max((x.Point for x in found["L2"][1].Vertexes), key=lambda p: p.x)
        j = 0
        while True:
            try:
                v = view.getVertexByIndex(j)
            except Exception:
                break
            if v is None:
                break
            if (v.Point - end).Length < 1e-3:
                found["v"] = ("Vertex%d" % j, v)
                break
            j += 1
    note("INFO geometry %s" % sorted((k, t[0]) for k, t in found.items()))
    return found


def place_mapping():
    """the view's geometry to the scene: the circle's centre where its item
    is drawn, checked on the ellipse's. An edge's box carries its pick band,
    in screen pixels and so as wide as the zoom makes it (602): the same on
    every side, it moves no centre and keeps a box's width less its height --
    nothing for the circle, 60 for the ellipse -- so the two are told by that
    and by being at least as big as drawn, never by their size"""
    c = G["C"][1].Curve.Center
    e = G["E"][1].Curve.Center
    rects = [it.sceneBoundingRect() for it in items(EDGE)]
    circ = [r for r in rects
            if abs(r.width() - r.height()) < 4 and r.width() > 80 * SCALE - 16]
    ell = [r for r in rects
           if abs(r.width() - r.height() - 60 * SCALE) < 16
           and r.width() > 120 * SCALE - 16 and r.height() > 60 * SCALE - 16]
    for sy in (1.0, -1.0):
        G["map"] = (1.0, sy)
        ok_c = any((r.center() - to_scene(c)).manhattanLength() < 6 for r in circ)
        ok_e = any((r.center() - to_scene(e)).manhattanLength() < 6 for r in ell)
        if ok_c and ok_e:
            return True
    note("INFO mapping: C at %s, E at %s; square items %s; ellipse items %s; edge items %s"
         % (c, e, [(r.center().x(), r.center().y(), r.width()) for r in circ],
            [(r.center().x(), r.center().y()) for r in ell],
            [(round(r.center().x()), round(r.center().y()), round(r.width()), round(r.height()))
             for r in rects]))
    return False


# -- the mouse and the keys

L, R = QtCore.Qt.LeftButton, QtCore.Qt.RightButton


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def move(p):
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)


def click(p, button=L):
    move(p)
    mouse(QtCore.QEvent.MouseButtonPress, p, button, button)
    mouse(QtCore.QEvent.MouseButtonRelease, p, button, QtCore.Qt.NoButton)


def key(k):
    page_view().setFocus()
    w = page_view()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))


def esc():
    key(QtCore.Qt.Key_Escape)


def empty_point():
    """paper, below the view"""
    return page_view().mapFromScene(QtCore.QPointF((VIEW_X - 60.0) * 10.0, -(VIEW_Y - 60.0) * 10.0))


def face_point():
    faces = sorted(items(FACE), key=lambda it: -it.sceneBoundingRect().width())
    plate = [it for it in faces if abs(it.sceneBoundingRect().width() - 300 * SCALE) < 16]
    r = (plate or faces)[0].sceneBoundingRect()
    return page_view().mapFromScene(
        QtCore.QPointF(r.left() + 0.8 * r.width(), r.top() + 0.7 * r.height()))


def on_edge(name):
    """a point on that edge, which its item takes"""
    e = G[name][1]
    a, b = e.ParameterRange
    for f in (0.5, 0.4, 0.6, 0.3, 0.7):
        p = to_vp(e.valueAt(a + (b - a) * f))
        it = edge_item_at(p)
        if it is not None:
            return p
    raise RuntimeError("no point on %s that its item takes" % name)


# -- the tool

def start_with(names, model=None):
    """the tool started with these picked: view edges and vertexes by key,
    or model elements (object, element) with the view"""
    esc()
    FreeCADGui.Selection.clearSelection()
    clear_status()
    for k in names:
        FreeCADGui.Selection.addSelection(DOC, "View", G[k][0])
    for obj, sub in (model or []):
        if sub:
            FreeCADGui.Selection.addSelection(DOC, obj, sub)
        else:
            FreeCADGui.Selection.addSelection(DOC, obj)
    if model:
        FreeCADGui.Selection.addSelection(DOC, "View")
    FreeCADGui.runCommand("TechDraw_Dimension")


def cycle(count):
    """the preview, then after each M"""
    seen = [modes()]
    for _ in range(count):
        key(QtCore.Qt.Key_M)
        seen.append(modes())
    return seen


def flat(seen):
    return [m[0] if len(m) == 1 else tuple(m) for m in seen]


def claim_cycle(name, count, want):
    seen = flat(cycle(count))
    check("%s: the modes M gives" % name, seen == want, seen)


def preview_points():
    d = dims()[-1]
    pts = d.getLinearPoints()
    return pts[0], pts[1]


def hv(name, want_x=True, want_y=True):
    """the preview turned horizontal above its points, vertical beside them,
    aligned off a corner; never horizontal where its points are one above
    the other (it would measure 0), never vertical where they are level"""
    if len(modes()) != 1:
        check("%s: a preview the mouse turns" % name, False, modes())
        return None
    p1, p2 = (from_drawn(p) for p in preview_points())
    want_x = want_x and abs(p1.x - p2.x) > 1e-6
    want_y = want_y and abs(p1.y - p2.y) > 1e-6
    note("INFO %s: its points %s %s" % (name, p1, p2))
    mid = (p1 + p2) * 0.5
    hi_x = max(p1.x, p2.x)
    hi_y = max(p1.y, p2.y)
    gap = 12.0
    above = FreeCAD.Vector(mid.x, hi_y + gap, 0)
    beside = FreeCAD.Vector(hi_x + gap, mid.y, 0)
    corner = FreeCAD.Vector(hi_x + gap, hi_y + gap, 0)
    first = modes()
    move(to_vp(above))
    got_above = modes()
    move(to_vp(beside))
    got_beside = modes()
    move(to_vp(corner))
    got_corner = modes()
    kind = first[0] if first else None
    extent = kind is not None and kind.startswith("Extent")
    if want_x:
        check("%s: above its points, horizontal" % name,
              got_above == (["ExtentX"] if extent else ["DistanceX"]), (first, got_above))
    else:
        check("%s: above its points, never horizontal (it would measure 0)" % name,
              got_above != ["DistanceX"] and len(got_above) == 1, (first, got_above))
    if want_y:
        check("%s: beside its points, vertical" % name,
              got_beside == (["ExtentY"] if extent else ["DistanceY"]), (first, got_beside))
    else:
        check("%s: beside its points, never vertical (it would measure 0)" % name,
              got_beside != ["DistanceY"] and len(got_beside) == 1, (first, got_beside))
    if not extent:
        check("%s: off a corner, aligned again" % name,
              got_corner == ["Distance"], (first, got_beside, got_corner))
    return got_corner


def refs3d(d):
    """how many model elements a dimension references"""
    return sum(len(subs) if subs else 1 for _obj, subs in d.References3D)


def value_of_preview():
    return dims()[-1].getRawValue()


def place(name, want):
    """a click on paper places the preview: one step, nothing open"""
    # an open step is listed on top already
    before = list(doc().UndoNames)[1 if doc().HasPendingTransaction else 0:]
    at = modes()
    click(empty_point())
    STATE["pending_place"] = (name, want, before, at)


def judge_place():
    name, want, before, at = STATE.pop("pending_place")
    made = dims()[STATE["placed"]:]
    got = [mode_of(d) for d in made]
    ok = check("%s: placed, a %s" % (name, want), got == [want], (at, got))
    check("%s: one step, nothing left open" % name,
          len(doc().UndoNames) == len(before) + 1 and not doc().HasPendingTransaction,
          (doc().UndoNames[:3], doc().HasPendingTransaction))
    # the step is the page's, the tool renaming it on the moves or not
    # (register 646): its view lists it, the other page's does not
    # Each page's view asked as it is shown: a view area shows one page at a
    # time, and the page shown last is shown again after
    step = doc().UndoNames[0] if doc().UndoNames else None
    gdoc = FreeCADGui.getDocument(DOC)
    if step:
        doc().getObject("Other").ViewObject.doubleClicked()
        QtWidgets.QApplication.processEvents()
        other_lists = gdoc.activeView().undoActions()
        doc().getObject("Page").ViewObject.doubleClicked()
        QtWidgets.QApplication.processEvents()
        page_lists = gdoc.activeView().undoActions()
        check("%s: the step is the page's -- its view lists it, the other page's not" % name,
              page_lists[:1] == [step] and step not in other_lists,
              (step, page_lists[:2], other_lists[:2]))
    STATE["placed"] = len(dims())
    return ok


# -- the document

@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    V = FreeCAD.Vector
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(30, 20, 2)
    edges = [Part.LineSegment(V(40, 0, 0), V(52, 8, 0)).toShape(),
             Part.LineSegment(V(40, 6, 0), V(52, 14, 0)).toShape(),
             Part.Circle(V(66, 6, 0), V(0, 0, 1), 4).toShape(),
             Part.ArcOfCircle(Part.Circle(V(80, 6, 0), V(0, 0, 1), 4),
                              0.0, math.radians(150)).toShape(),
             Part.Ellipse(V(66, 24, 0), 6, 3).toShape(),
             Part.ArcOfEllipse(Part.Ellipse(V(84, 24, 0), 6, 3),
                               0.0, math.radians(200)).toShape()]
    spline = Part.BSplineCurve()
    spline.interpolate([V(40, 20, 0), V(44, 27, 0), V(48, 21, 0), V(52, 26, 0)])
    edges.append(spline.toShape())
    quarter = Part.ArcOfCircle(Part.Circle(V(96, 8, 0), V(0, 0, 1), 5), 0.0, math.radians(90))
    edges.append(quarter.toBSpline().toShape())
    loose = d.addObject("Part::Feature", "Curves")
    loose.Shape = Part.makeCompound(edges)
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate, loose]
    view.Direction = V(0, 0, 1)
    view.XDirection = V(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = VIEW_X, VIEW_Y
    # a second page, its view open beside: a step of the first page's is
    # not listed there (register 646)
    other = d.addObject("TechDraw::DrawPage", "Other")
    other_template = d.addObject("TechDraw::DrawSVGTemplate", "OtherTemplate")
    other_template.Template = template.Template
    other.Template = other_template
    d.recompute()
    d.UndoMode = 1
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    # each page in a tab of its own, as GuiTdWaitForPage opens them: in the
    # split view area a page opened replaces the one shown, and on the stage
    # line the second never came up (646)
    OPEN_VIEW.SetString("DocViewTarget", "Tab")
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.getObject("Other").show()
    gdoc.getObject("Page").show()


@step(5000)
def ready():
    doc().getObject("Other").ViewObject.doubleClicked()
    QtWidgets.QApplication.processEvents()
    doc().getObject("Page").ViewObject.doubleClicked()
    QtWidgets.QApplication.processEvents()
    v = page_view()
    if not check("the page has its view", v is not None):
        raise RuntimeError("no page view")
    v.fitInView(QtCore.QRectF((VIEW_X - 110) * 10, -(VIEW_Y + 60) * 10, 2200, 1300),
                QtCore.Qt.KeepAspectRatio)
    G.update(index_geometry())
    need = ["L1", "L2", "C", "A", "E", "E2", "S", "SC", "H1", "H2", "v"]
    if not check("the view's geometry: every kind the rows pick",
                 all(k in G for k in need), [k for k in need if k not in G]):
        raise RuntimeError("geometry missing")
    if not check("the view's geometry placed on the page as its items are",
                 place_mapping(), G.get("map")):
        raise RuntimeError("no mapping")
    doc().clearUndos()
    check("the row is one of the table's", ROW in ROWS, ROW)


# -- the rows

def row(*names):
    return names


@step(800, row("05"))
def r05():
    start_with(["L1"])
    claim_cycle("05 L1", 3, ["Distance", "DistanceXChamfer", "ExtentX", "Distance"])
    place("05 L1", "Distance")


@step(800, row("06"))
def r06():
    start_with(["L1", "L2"])
    check("06 L1 + L2: their distance", modes() == ["Distance"], modes())
    hv("06 L1 + L2")
    claim_cycle("06 L1 + L2", 2, ["Distance", "ExtentX", "Distance"])
    start_with(["H1", "H2"])
    check("06 the plate's horizontal edges: their distance", modes() == ["Distance"], modes())
    check("06 the plate's horizontal edges: 20 apart",
          abs(value_of_preview() - 20.0) < 1e-6, value_of_preview())
    hv("06 the plate's horizontal edges", want_x=False)
    place("06 the plate's horizontal edges", "Distance")


def distance_row(tag, names, extent=True, value=None):
    start_with(names)
    name = "%s %s" % (tag, " + ".join(names))
    check("%s: their distance" % name, modes() == ["Distance"], modes())
    if value is not None and modes() == ["Distance"]:
        check("%s: the closest distance, %.6f" % (name, value),
              abs(value_of_preview() - value) < 1e-4, value_of_preview())
    hv(name)
    claim_cycle(name, 2, ["Distance", "ExtentX", "Distance"] if extent
                else ["Distance", "Distance", "Distance"])
    return name


@step(800, row("08"))
def r08():
    place(distance_row("08", ["v", "L1"], extent=False), "Distance")


@step(800, row("09"))
def r09():
    place(distance_row("09", ["v", "C"]), "Distance")


@step(800, row("10"))
def r10():
    place(distance_row("10", ["L1", "C"]), "Distance")


@step(800, row("11"))
def r11():
    distance_row("11", ["C", "A"])
    place(distance_row("11", ["E", "E2"]), "Distance")


@step(800, row("12"))
def r12():
    place(distance_row("12", ["C", "E"]), "Distance")


@step(800, row("13"))
def r13():
    start_with(["C"])
    claim_cycle("13 C", 3, ["Diameter", "Radius", "ExtentX", "Diameter"])
    start_with(["A"])
    claim_cycle("13 A", 4, ["Radius", "Diameter", "ArcLength", "ExtentX", "Radius"])
    check("13 A: the radius, 4", abs(value_of_preview() - 4.0) < 1e-4, value_of_preview())
    place("13 A", "Radius")


@step(800, row("14"))
def r14():
    start_with(["SC"])
    claim_cycle("14 SC", 4, ["Radius", "Diameter", "ArcLength", "ExtentX", "Radius"])
    check("14 SC: the radius, 5", abs(value_of_preview() - 5.0) < 0.05, value_of_preview())
    start_with([], model=[("Curves", "Edge8")])
    got = modes()
    check("14 SC's model edge: its radius", got == ["Radius"], got)
    if got == ["Radius"]:
        d = dims()[-1]
        check("14 SC's model edge: References3D", refs3d(d) == 1, d.References3D)
        check("14 SC's model edge: the radius, 5", abs(d.getRawValue() - 5.0) < 0.05,
              d.getRawValue())
        claim_cycle("14 SC's model edge", 3, ["Radius", "Diameter", "ExtentX", "Radius"])
    place("14 SC's model edge", "Radius")


@step(800, row("15"))
def r15():
    start_with(["S"])
    claim_cycle("15 S", 2, ["ArcLength", "ExtentX", "ArcLength"])
    place("15 S", "ArcLength")


def model_distance(a, b):
    return a.distToShape(b)[0]


def model_edges():
    """the Curves object's edges: L1, L2, C, A, E, E2, S, SC in that order"""
    return doc().getObject("Curves").Shape.Edges


@step(800, row("16"))
def r16():
    m = model_edges()
    distance_row("16", ["L1", "S"], value=model_distance(m[0], m[6]))
    place(distance_row("16", ["C", "S"], value=model_distance(m[2], m[6])), "Distance")


@step(800, row("17"))
def r17():
    m = model_edges()
    end = Part.Vertex(m[1].Vertexes[-1].Point)
    place(distance_row("17", ["v", "S"], extent=False, value=model_distance(end, m[6])),
          "Distance")


@step(800, row("18"))
def r18():
    start_with(["L1", "L2", "C"])
    check("18 L1 + L2 + C: their extent", modes() == ["ExtentX"], modes())
    if modes() == ["ExtentX"]:
        hv("18 L1 + L2 + C")
    place("18 L1 + L2 + C", modes()[0] if modes() else "ExtentX")


@step(800, row("19"))
def r19():
    start_with(["v", "L1", "C"])
    check("19 v + L1 + C: no dimension", modes() == [], modes())
    said = status()
    check("19 v + L1 + C: the status bar says why",
          said.startswith("Incorrect Selection") and "vertex" in said, said)
    start_with(["v", "L1"])
    check("19 v + L1: their distance", modes() == ["Distance"], modes())
    clear_status()
    click(on_edge("C"))
    said = status()
    check("19 C clicked: the distance kept", modes() == ["Distance"], modes())
    sel = [s for o in FreeCADGui.Selection.getSelectionEx() for s in o.SubElementNames]
    check("19 C clicked: let go of", G["C"][0] not in sel, sel)
    check("19 C clicked: the status bar says why",
          said.startswith("Incorrect Selection") and "vertex" in said, said)
    place("19 v + L1", "Distance")


@step(800, row("21"))
def r21():
    esc()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")
    click(face_point())
    STATE["after_face"] = modes()


@step(800, row("21"))
def r21b():
    check("21 the face clicked: an area", STATE["after_face"] == ["Area"], STATE["after_face"])
    clear_status()
    click(on_edge("L1"))
    said = status()
    check("21 then L1 clicked: the area kept", modes() == ["Area"], modes())
    sel = [s for o in FreeCADGui.Selection.getSelectionEx() for s in o.SubElementNames]
    check("21 then L1 clicked: let go of", G["L1"][0] not in sel, sel)
    check("21 then L1 clicked: the status bar says why",
          said.startswith("Incorrect Selection") and "face" in said, said)
    # L1 first, then a click inside the face places it: no message for that
    esc()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")
    click(on_edge("L1"))
    STATE["before"] = list(doc().UndoNames)


@step(800, row("21"))
def r21c():
    check("21 L1 clicked: its length", modes() == ["Distance"], modes())
    clear_status()
    click(face_point())
    said = status()
    sel = [s for o in FreeCADGui.Selection.getSelectionEx() for s in o.SubElementNames]
    # placed: one dimension more, nothing open -- the tool waits for picks
    check("21 then a click inside the face: placed",
          len(dims()) == STATE["placed"] + 1 and not doc().HasPendingTransaction,
          (modes(), len(dims()), sel))
    check("21 then a click inside the face: no refusal said", "Incorrect" not in said, said)
    STATE["placed"] = len(dims())
    STATE["pending_place"] = None


@step(800, row("g"))
def rg():
    end = G["L1"][1].Vertexes[0].Point
    view = doc().getObject("View")
    other = None
    j = 0
    while True:
        try:
            vx = view.getVertexByIndex(j)
        except Exception:
            break
        if vx is None:
            break
        if (vx.Point - end).Length < 1e-3:
            other = "Vertex%d" % j
            break
        j += 1
    G["v2"] = (other, None)
    start_with(["v", "v2", "L1"])
    check("g two vertexes + L1: no dimension", modes() == [], modes())
    said = status()
    check("g two vertexes + L1: the status bar names the picks",
          said.startswith("Incorrect Selection") and "2 vertexes" in said and "edge" in said,
          said)
    STATE["pending_place"] = None


@step(800, row("22"))
def r22():
    m = model_edges()
    start_with([], model=[("Curves", "Edge1")])
    got = modes()
    check("22 L1's model edge: its length", got == ["Distance"], got)
    if got == ["Distance"]:
        d = dims()[-1]
        check("22 L1's model edge: References3D", refs3d(d) == 1, d.References3D)
        check("22 L1's model edge: the length, %.6f" % m[0].Length,
              abs(d.getRawValue() - m[0].Length) < 1e-4, d.getRawValue())
        hv("22 L1's model edge")
        claim_cycle("22 L1's model edge", 2, ["Distance", "ExtentX", "Distance"])
    start_with([], model=[("Curves", "Edge3")])
    got = modes()
    check("22 C's model edge: its diameter", got == ["Diameter"], got)
    if got == ["Diameter"]:
        d = dims()[-1]
        check("22 C's model edge: References3D", refs3d(d) == 1, d.References3D)
        check("22 C's model edge: the diameter, 8", abs(d.getRawValue() - 8.0) < 1e-4,
              d.getRawValue())
        claim_cycle("22 C's model edge", 3, ["Diameter", "Radius", "ExtentX", "Diameter"])
    # the plate's top face: its area
    top = max(range(len(doc().getObject("Plate").Shape.Faces)),
              key=lambda k: doc().getObject("Plate").Shape.Faces[k].CenterOfMass.z)
    start_with([], model=[("Plate", "Face%d" % (top + 1))])
    got = modes()
    check("22 the plate's model face: its area", got == ["Area"], got)
    if got == ["Area"]:
        d = dims()[-1]
        check("22 the plate's model face: References3D", refs3d(d) == 1, d.References3D)
        check("22 the plate's model face: the area, 600", abs(d.getRawValue() - 600.0) < 1e-3,
              d.getRawValue())
    # the curves as a whole object: their extent
    start_with([], model=[("Curves", "")])
    got = modes()
    check("22 the curves' whole object: its extent", got == ["ExtentX"], got)
    vname = None
    shape = doc().getObject("Curves").Shape
    for k, vx in enumerate(shape.Vertexes):
        if (vx.Point - m[1].Vertexes[-1].Point).Length < 1e-6:
            vname = "Vertex%d" % (k + 1)
    start_with([], model=[("Curves", vname), ("Curves", "Edge1")])
    got = modes()
    check("22 a model vertex + L1's model edge: their distance", got == ["Distance"], got)
    if got == ["Distance"]:
        want = model_distance(Part.Vertex(m[1].Vertexes[-1].Point), m[0])
        d = dims()[-1]
        check("22 a model vertex + L1's model edge: References3D", refs3d(d) == 2,
              d.References3D)
        check("22 a model vertex + L1's model edge: the distance, %.6f" % want,
              abs(d.getRawValue() - want) < 1e-4, d.getRawValue())
        hv("22 a model vertex + L1's model edge")
    place("22 a model vertex + L1's model edge", modes()[0] if modes() else "Distance")


ROWS = sorted({r for _d, _f, rows in STEPS if rows for r in rows})


@step(1200)
def last():
    if STATE.get("pending_place"):
        judge_place()
    esc()
    check("at the end nothing is left open", not doc().HasPendingTransaction)


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    OPEN_VIEW.RemString("DocViewTarget")
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    while STEPS and STEPS[0][2] and ROW not in STEPS[0][2]:
        STEPS.pop(0)
    if not STEPS:
        finish()
        return
    delay, fn, _rows = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            try:
                esc()
            except Exception:
                pass
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
