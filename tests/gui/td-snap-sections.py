"""A dragged section view snaps onto the line from its base view (540).

A port of upstream's section snapping (e852052df8): a section view dragged
on the arrows' side of its base view lands with its section origin on the
line through the base view's section origin along the arrows, when within
the View Snapping Factor of the base view's size along that line; on the
other side, or with Alt held, it moves as dragged. Esc and a right press
put it back at the press (docs/DragAbort.md); a release is one "Drag view"
step.

A box 20 mm a side, its top view View at (150, 120), scale 1.5; Section of
it, normal +X (arrows to the left), origin (10, 15, 10): its line on View
runs level, 7.5 mm above View's centre, and Section's own section origin
sits 7.5 mm below Section's centre, so on the line Section's Y is 135.
State only:
  - Section at (80, 136), dragged sideways: its Y lands on 135; from
    (80, 134): the same -- the line, from either side;
  - the same with Alt held: Y as dragged;
  - Section at (220, 136), right of View, the arrows' back: as dragged;
  - Esc, and a right press, after a snap: X/Y and the drawn place as at
    the press, nothing to undo;
  - a release: one "Drag view" step.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SnapSections"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
HAD_SNAP = GEN.GetBool("SnapViews", True)
HAD_FACTOR = GEN.GetFloat("SnapLimitFactor", 0.05)
ALT = QtCore.Qt.AltModifier
NOMOD = QtCore.Qt.NoModifier
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
VIEW_TYPES = (UT + 101, UT + 102, UT + 108, UT + 110, UT + 113, UT + 120, UT + 121)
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


def xy(name):
    o = doc().getObject(name)
    return (round(o.X.Value, 6), round(o.Y.Value, 6))


def scene_origin(name):
    """where the object's view item sits on the scene: its X/Y, plus its
    group's for a projection group item"""
    o = doc().getObject(name)
    x, y = o.X.Value, o.Y.Value
    if o.isDerivedFrom("TechDraw::DrawProjGroupItem"):
        g = o.InList[0] if o.InList else None
        for p in o.InList:
            if p.isDerivedFrom("TechDraw::DrawProjGroup"):
                g = p
        x, y = x + g.X.Value, y + g.Y.Value
    return QtCore.QPointF(x * REZ, -y * REZ)


def view_item(name):
    """the page's item for the view: a view item at the object's place"""
    want = scene_origin(name)
    kinds = VIEW_TYPES
    if doc().getObject(name).isDerivedFrom("TechDraw::DrawProjGroupItem"):
        kinds = (UT + 102,)   # a part view, not its group
    best = None
    for it in page_view().scene().items():
        if it.type() not in kinds:
            continue
        d = it.scenePos() - want
        dist = abs(d.x()) + abs(d.y())
        if dist < 1.0 and (best is None or best[0] > dist):
            best = (dist, it)
    return best[1] if best else None


def presses(p):
    """the item a press at scene point p goes to: the topmost selectable
    one the page view finds there"""
    gv = page_view()
    # the view's own hit test, a press's: the pixel around the point
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def press_point(item):
    """a point where a press goes to the item itself: on its frame's line
    first (a part view takes a press only there and on its label), then
    anywhere inside"""
    r = item.sceneBoundingRect()
    n = 24
    inset = 4.0   # the bounding rect is the frame's, 2 units out
    cands = []
    for i in range(1, n):
        x = r.left() + r.width() * i / n
        y = r.top() + r.height() * i / n
        cands += [QtCore.QPointF(x, r.top() + inset), QtCore.QPointF(x, r.bottom() - inset),
                  QtCore.QPointF(r.left() + inset, y), QtCore.QPointF(r.right() - inset, y)]
    for i in range(1, n):
        for j in range(1, n):
            cands.append(QtCore.QPointF(r.left() + r.width() * i / n,
                                        r.top() + r.height() * j / n))
    for p in cands:
        hit = presses(p)
        if hit is not None and ptr(hit) == ptr(item):
            return p
    return None


def mouse(kind, pos, button, buttons, mods=QtCore.Qt.NoModifier):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, mods)
    QtWidgets.QApplication.sendEvent(vp, ev)


def drag(name, dx_px=60, dy_px=-40, count=10, mods=QtCore.Qt.NoModifier):
    """press on the view, move in steps, release"""
    it = view_item(name)
    if it is None:
        raise RuntimeError("no item for %s" % name)
    sp = press_point(it)
    if sp is None:
        r = it.sceneBoundingRect()
        seen = {}
        for i in range(1, 12):
            for q in (QtCore.QPointF(r.left() + r.width() * i / 12, r.top() + 4),
                      QtCore.QPointF(r.left() + 4, r.top() + r.height() * i / 12)):
                h = presses(q)
                k = (h.type() - UT) if h is not None else None
                seen[k] = seen.get(k, 0) + 1
        raise RuntimeError("no point on %s where a press goes to it; item type %d, rect %s, "
                           "on its frame a press goes to %s"
                           % (name, it.type() - UT, r, seen))
    p = page_view().mapFromScene(sp)
    note("INFO %s pressed at scene %s" % (name, (round(sp.x(), 1), round(sp.y(), 1))))
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L, mods)
    g = page_view().scene().mouseGrabberItem()
    pos0 = it.scenePos()
    q = p
    for i in range(1, count + 1):
        q = QtCore.QPoint(p.x() + dx_px * i // count, p.y() + dy_px * i // count)
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L, mods)
    note("INFO grabber %s (the item: %s), item moved %s -> %s, drag mode %s, interactive %s"
         % (g.type() - UT if g is not None else None, g is not None and ptr(g) == ptr(it),
            pos0, it.scenePos(), page_view().dragMode(), page_view().isInteractive()))
    mouse(QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton, mods)


def click(name):
    it = view_item(name)
    sp = press_point(it)
    p = page_view().mapFromScene(sp)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    mouse(QtCore.QEvent.MouseButtonRelease, p, L, QtCore.Qt.NoButton)


def snap(names):
    return {"xy": {n: xy(n) for n in names}, "undo": list(doc().UndoNames),
            "modified": gdoc().Modified}


def select_only(names):
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc().getObject(n))


def esc():
    """as the shortcut map sends it: the override, then the key, to the
    widget with the focus"""
    w = QtWidgets.QApplication.focusWidget() or page_view()
    over = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape,
                           QtCore.Qt.NoModifier)
    over.ignore()
    QtWidgets.QApplication.sendEvent(w, over)
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()



def state_of(name):
    """X/Y, where it is drawn, the undo list, what is touched, the flag"""
    it = view_item(name)
    drawn = (round(it.scenePos().x(), 1), round(it.scenePos().y(), 1)) if it else None
    return {"xy": xy(name), "drawn": drawn, "undo": list(doc().UndoNames),
            "touched": sorted(o.Name for o in doc().Objects if "Touched" in o.State),
            "modified": gdoc().Modified}


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    GEN.SetBool("SnapViews", True)
    GEN.SetFloat("SnapLimitFactor", 0.05)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.ScaleType = "Custom"
    v.Scale = 1.5
    v.X, v.Y = 150, 120
    s = d.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(s)
    s.BaseView = v
    s.Source = [box]
    s.SectionNormal = FreeCAD.Vector(1, 0, 0)
    s.Direction = FreeCAD.Vector(1, 0, 0)
    s.SectionOrigin = FreeCAD.Vector(10, 15, 10)
    s.ScaleType = "Custom"
    s.Scale = 1.5
    s.X, s.Y = 80, 136
    d.recompute()
    d.UndoMode = 1
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


@step(6000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(1.0, 1.0)
    gv.centerOn(QtCore.QPointF(150 * REZ, -125 * REZ))
    doc().clearUndos()
    found = {n: view_item(n) is not None for n in ("View", "Section")}
    check("each view has its item on the page", all(found.values()), found)


def put(name, x, y):
    o = doc().getObject(name)
    o.X, o.Y = x, y
    doc().recompute()


@step(500)
def drag_above():
    select_only([])
    STATE["b"] = snap(["Section"])
    drag("Section", dx_px=-40, dy_px=0)


@step(1500)
def judge_above():
    a = snap(["Section"])
    STATE["line"] = a["xy"]["Section"][1]
    note("INFO from Y 136 the section lands at %s" % (a["xy"]["Section"],))
    check("from 1 mm above: Section's Y lands on the line (135)",
          STATE["line"] == 135.0, a["xy"]["Section"])
    check("... in one 'Drag view' step",
          len(a["undo"]) == len(STATE["b"]["undo"]) + 1 and a["undo"][:1] == ["Drag view"],
          a["undo"][:2])
    put("Section", 80, 134)


@step(1000)
def drag_below():
    select_only([])
    STATE["from"] = xy("Section")
    drag("Section", dx_px=-40, dy_px=0)


@step(1500)
def judge_below():
    y = xy("Section")[1]
    check("from the other side of the line (%s): the same Y" % (STATE["from"],),
          y == STATE["line"], "%s, line %s" % (y, STATE["line"]))
    put("Section", 80, 136)


@step(1000)
def drag_alt():
    select_only([])
    drag("Section", dx_px=-40, dy_px=0, mods=ALT)


@step(1500)
def judge_alt():
    check("with Alt held: Y as dragged (136)", xy("Section")[1] == 136.0, xy("Section"))
    put("Section", 220, 136)


@step(1000)
def drag_back():
    select_only([])
    drag("Section", dx_px=40, dy_px=0)


@step(1500)
def judge_back():
    check("right of View, behind the arrows: Y as dragged (136)",
          xy("Section")[1] == 136.0, xy("Section"))
    put("Section", 80, 136)


def abort_after_snap(how):
    select_only([])
    doc().recompute()
    path = os.path.join(OUT, DOC + ".FCStd")
    if not doc().FileName:
        doc().saveAs(path)
    gdoc().save()
    STATE["before"] = state_of("Section")
    it = view_item("Section")
    p = page_view().mapFromScene(press_point(it))
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    for i in range(1, 11):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() - 4 * i, p.y()), QtCore.Qt.NoButton, L)
    STATE["mid"] = round(-it.scenePos().y() / REZ, 3)
    q = QtCore.QPoint(p.x() - 40, p.y())
    if how == "Esc":
        esc()
    else:
        R = QtCore.Qt.RightButton
        mouse(QtCore.QEvent.MouseButtonPress, q, R, L | R)
        QtCore.QTimer.singleShot(400, close_popup)
        menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, q,
                                       page_view().viewport().mapToGlobal(q))
        QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)
        mouse(QtCore.QEvent.MouseButtonRelease, q, R, L)
    for i in range(11, 15):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() - 4 * i, p.y()), QtCore.Qt.NoButton, L)
    mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(p.x() - 56, p.y()), L,
          QtCore.Qt.NoButton)


def judge_abort(how):
    before, after = STATE["before"], state_of("Section")
    check("%s after a snap: the drag had snapped Section onto the line first" % how,
          abs(STATE["mid"] - STATE["line"]) < 0.01, (STATE["mid"], STATE["line"]))
    changed = [(k, before[k], after[k]) for k in before if before[k] != after[k]]
    check("%s after a snap aborts: X/Y and the drawn place as at the press, nothing to "
          "undo, nothing touched, not modified" % how, not changed, changed)
    if how == "right":
        check("no menu after the right button",
              QtWidgets.QApplication.activePopupWidget() is None
              and not STATE.pop("menu_shown", False))


@step(1000)
def esc_after_snap():
    abort_after_snap("Esc")


@step(1500)
def judge_esc_after_snap():
    judge_abort("Esc")


@step(1000)
def right_after_snap():
    abort_after_snap("right")


@step(1500)
def judge_right_after_snap():
    judge_abort("right")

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
