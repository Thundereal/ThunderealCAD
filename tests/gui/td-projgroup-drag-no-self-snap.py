"""A projection group dragged by its front view follows the pointer (703).

Register 703, found by the manual's tutorial (Basic_TechDraw_Tutorial, the
front view dragged by its frame): with Snap View Alignment on, a group
dragged by its front view snapped into line with its own views. They move
with the group, so its X stuck at each move until the pointer had gone
past the snap window, then jumped, and the group ended short of the drop.
A view never snaps to its own group's views, nor a group's view to its
group; snapping to other views stays.

A box, a projection group of it at (170, 60), Front and Top (Top 50 above),
and a part view Other at (50, 150). Snap View Alignment on, its factor 5
percent. State only:
  - the group dragged by its front view, up 10 mm and 4 mm sideways in 20
    small moves: at each move past the group's own dead zone (5 px from
    the press, upstream's: a smaller move is no drag yet) the group is
    where the pointer has taken it (0.3 mm), and at the release at the drop (0.2 mm: the pointer's
    own place, measured from its pixels); its views keep their places in
    it;
  - control: the group put at (170, 120) and dragged by its front view to
    0.6 mm above Other's line: its Y lands on Other's exactly (150), its X
    moved with the pointer.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ProjGroupNoSelfSnap"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
HAD_SNAP = GEN.GetBool("SnapViews", True)
HAD_FACTOR = GEN.GetFloat("SnapLimitFactor", 0.05)
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
STEPS = []
STATE = {}
L = QtCore.Qt.LeftButton


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def ptr(it):
    return shiboken6.getCppPointer(it)[0]


def group_xy():
    g = doc().getObject("Group")
    return (g.X.Value, g.Y.Value)


def items_xy():
    return {o.Type: (round(o.X.Value, 6), round(o.Y.Value, 6))
            for o in doc().getObject("Group").Views}


def front_item():
    """the page's part view item of the group's Front: at the group's place"""
    g = doc().getObject("Group")
    want = QtCore.QPointF(g.X.Value * REZ, -g.Y.Value * REZ)
    best = None
    for it in page_view().scene().items():
        if it.type() != UT + 102:
            continue
        d = it.scenePos() - want
        dist = abs(d.x()) + abs(d.y())
        if dist < 1.0 and (best is None or best[0] > dist):
            best = (dist, it)
    return best[1] if best else None


def presses(p):
    """the topmost selectable item the page view finds at scene point p"""
    gv = page_view()
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def press_point(item):
    """a point on the item's frame line where a press goes to the item"""
    r = item.sceneBoundingRect()
    n = 24
    inset = 4.0   # the bounding rect is the frame's, 2 units out
    cands = []
    for i in range(1, n):
        x = r.left() + r.width() * i / n
        y = r.top() + r.height() * i / n
        cands += [QtCore.QPointF(x, r.top() + inset), QtCore.QPointF(x, r.bottom() - inset),
                  QtCore.QPointF(r.left() + inset, y), QtCore.QPointF(r.right() - inset, y)]
    for p in cands:
        hit = presses(p)
        if hit is not None and ptr(hit) == ptr(item):
            return p
    return None


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def drag_front(dx_px, dy_px, count):
    """press on the front view's frame line, move in count steps, release.
    Returns, per move, the page mm the pointer has gone and the group's
    place, and the pointer's mm at the release"""
    it = front_item()
    if it is None:
        raise RuntimeError("no item for the group's front view")
    sp = press_point(it)
    if sp is None:
        raise RuntimeError("no point on the front view's frame where a press goes to it")
    gv = page_view()
    p = gv.mapFromScene(sp)
    s0 = gv.mapToScene(p)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    g = gv.scene().mouseGrabberItem()
    note("INFO pressed at scene %s, the grabber the front view: %s"
         % ((round(sp.x(), 1), round(sp.y(), 1)), g is not None and ptr(g) == ptr(it)))
    moves = []
    q = p
    for i in range(1, count + 1):
        q = QtCore.QPoint(p.x() + dx_px * i // count, p.y() + dy_px * i // count)
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L)
        d = gv.mapToScene(q) - s0
        moves.append(((d.x() / REZ, -d.y() / REZ), group_xy(), (q - p).manhattanLength()))
    mouse(QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton)
    d = gv.mapToScene(q) - s0
    return moves, (d.x() / REZ, -d.y() / REZ)


def box_view(d, page, box, name, x, y):
    v = d.addObject("TechDraw::DrawViewPart", name)
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.ScaleType = "Custom"
    v.Scale = 1.5
    v.X, v.Y = x, y
    return v


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    GEN.SetBool("SnapViews", True)
    GEN.SetFloat("SnapLimitFactor", 0.05)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    box_view(d, page, box, "Other", 50, 150)
    group = d.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [box]
    group.ScaleType = "Custom"
    group.Scale = 1.0
    group.addProjection("Front")
    group.addProjection("Top")
    group.Anchor.Direction = FreeCAD.Vector(0, -1, 0)
    group.X, group.Y = 170, 60
    d.recompute()
    group.AutoDistribute = False
    for o in group.Views:
        if o.Type == "Top":
            o.X, o.Y = 0, 50
    d.recompute()
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


@step(5000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(0.5, 0.5)
    gv.centerOn(QtCore.QPointF(150 * REZ, -110 * REZ))
    check("the group's front view has its item on the page", front_item() is not None)


# 1. dragged by its front view, up and a little sideways in small moves
@step(500)
def drag_up():
    STATE["start"] = group_xy()
    STATE["items"] = items_xy()
    STATE["moves"], STATE["drop"] = drag_front(20, -50, 20)


@step(1500)
def judge_up():
    x0, y0 = STATE["start"]
    # the group takes no move within 5 px of the press (QGIProjGroup)
    judged = [(i, m, g) for i, (m, g, px) in enumerate(STATE["moves"]) if px > 5]
    late = [(i + 1, (round(m[0], 2), round(m[1], 2)),
             (round(g[0] - x0, 2), round(g[1] - y0, 2)))
            for i, m, g in judged
            if abs(g[0] - x0 - m[0]) > 0.3 or abs(g[1] - y0 - m[1]) > 0.3]
    check("dragged by its front view, the group is where each move takes it",
          len(judged) >= 15 and not late,
          "%d of %d moves past 5 px off (move, pointer mm, group mm): %s"
          % (len(late), len(judged), late[:6]))
    gx, gy = group_xy()
    dx, dy = STATE["drop"]
    check("at the release the group is at the drop (0.2 mm)",
          abs(gx - x0 - dx) <= 0.2 and abs(gy - y0 - dy) <= 0.2,
          "moved %s, the pointer %s" % ((round(gx - x0, 2), round(gy - y0, 2)),
                                        (round(dx, 2), round(dy, 2))))
    check("its views keep their places in the group", items_xy() == STATE["items"],
          (STATE["items"], items_xy()))


# 2. control: dragged to 0.6 mm above Other's line, it snaps onto it
@step(500)
def put_near():
    g = doc().getObject("Group")
    g.X, g.Y = 170, 120
    doc().recompute()


@step(1500)
def drag_near():
    x0, y0 = group_xy()
    STATE["start"] = (x0, y0)
    gv = page_view()
    # up to 150.6 mm, in viewport pixels at this zoom
    per_mm = gv.transform().m22() * REZ
    dy_px = -int(round((150.6 - y0) * per_mm))
    STATE["moves"], STATE["drop"] = drag_front(10, dy_px, 20)


@step(1500)
def judge_near():
    x0, y0 = STATE["start"]
    gx, gy = group_xy()
    dx, dy = STATE["drop"]
    check("control: dropped %.2f mm off Other's line, the group's Y lands on it (150)"
          % (y0 + dy - 150.0),
          abs(y0 + dy - 150.0) > 0.2 and abs(gy - 150.0) < 0.01,
          "group %s, the drop %s" % ((round(gx, 3), round(gy, 3)),
                                     (round(x0 + dx, 2), round(y0 + dy, 2))))
    check("control: its X moved with the pointer (0.5 mm)", abs(gx - x0 - dx) <= 0.5,
          "moved %.2f, the pointer %.2f" % (gx - x0, dx))


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    GEN.SetBool("SnapViews", HAD_SNAP)
    GEN.SetFloat("SnapLimitFactor", HAD_FACTOR)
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
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            try:
                mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(5, 5), L,
                      QtCore.Qt.NoButton)
            except Exception:
                pass
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
