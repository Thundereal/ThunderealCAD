"""A dragged TechDraw view snaps into line with another view (540).

The user, 2026-12-15, via notes: TechDraw snapping in this release, ported
from upstream's (45332a275c, 558659d117, ebd237ea9c): a view dragged on the
page snaps its X or Y to another view's when within the View Snapping
Factor (5 percent) of that view's size; Alt places freely; the preference
Snap View Alignment turns it off; symbols, balloons, leaders and weld
symbols never snap, nor a projection group's own views (they keep their
group's alignment); a position typed or set by a script never snaps
(upstream's "typed X/Y wins"); a drag of several selected views moves them
as they are. A drag is still one undo step, "Drag view", also with a
recompute pending.

Part views of a box, View (70, 150) and Other (190, 151) -- one millimetre
below View's line -- a symbol at (100, 52) and a projection group at (230,
80) whose Top view sits at (230, 130) on the page. State only:
  - Other dragged sideways: its Y lands on View's exactly (150), its X moved;
    one "Drag view" step; one undo puts both back exactly;
  - the same with Alt held: Y stays 151;
  - Snap View Alignment off: Y stays 151;
  - Other's Y set to 151 by a script: stays 151;
  - the symbol, dragged one millimetre off View's line: keeps its own Y;
  - the Top view dragged one millimetre: it moves the millimetre;
  - View and Other both selected, Other dragged: both moved by the drag;
  - Box changed, no recompute (one pending), Other dragged: snapped, one
    step;
  - Esc, and a right press, during a drag that has snapped Other (the
    drag abort, docs/DragAbort.md): X/Y and the drawn place as at the
    press -- not the snapped place --, nothing to undo, nothing touched,
    not modified; no menu. Each row recomputes and saves only once the
    views' makings have ended: one that ends after the save marks the
    document modified, which is no part of the drag (571);
  - two views in reach, View (line 150) and Late (line 152, added to the
    page last): the nearer wins -- Late with Other at 151.2, View with
    Other at 150.8 --, and at 151.0, a tie, the name first in order
    (Late). The nearer is once the view that entered the page first and
    once the one that entered last, so whichever order the page keeps its
    views in, one row has the nearer first and one has it second: the
    rule was the first in that order, which changed from run to run (559).

The symbol goes back to (100, 52) after its own row, off Other's row, so
that each later row has one view in reach.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SnapViews"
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


SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10">'
       '<rect x="0" y="0" width="20" height="10" fill="none" stroke="black"/></svg>')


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
    box_view(d, page, box, "View", 70, 150)
    box_view(d, page, box, "Other", 190, 151)
    sym = d.addObject("TechDraw::DrawViewSymbol", "Sym")
    page.addView(sym)
    sym.Symbol = SVG
    sym.X, sym.Y = 100, 52
    group = d.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [box]
    group.ScaleType = "Custom"
    group.Scale = 1.0
    group.addProjection("Front")
    group.addProjection("Top")
    group.Anchor.Direction = FreeCAD.Vector(0, -1, 0)
    group.X, group.Y = 230, 80
    d.recompute()
    group.AutoDistribute = False
    for o in group.Views:
        if o.Type == "Top":
            o.X, o.Y = 0, 50
    d.recompute()
    d.UndoMode = 1
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


@step(5000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(1.0, 1.0)
    gv.centerOn(QtCore.QPointF(150 * REZ, -120 * REZ))
    doc().clearUndos()
    top = [o.Name for o in doc().Objects
           if o.isDerivedFrom("TechDraw::DrawProjGroupItem") and o.Type == "Top"]
    STATE["top"] = top[0] if top else None
    found = {n: view_item(n) is not None for n in ("View", "Other", "Sym", STATE["top"])}
    check("each view has its item on the page", all(found.values()), found)


def put(name, x, y):
    o = doc().getObject(name)
    o.X, o.Y = x, y
    doc().recompute()


# 1. Other dragged sideways, one millimetre below View's line
@step(500)
def drag_snap():
    select_only([])
    STATE["b"] = snap(["View", "Other"])
    drag("Other", dx_px=-60, dy_px=0)


@step(1500)
def judge_snap():
    a = snap(["View", "Other"])
    STATE["a"] = a
    x0, y0 = STATE["b"]["xy"]["Other"]
    x1, y1 = a["xy"]["Other"]
    check("Other dragged near View's line: its Y lands on View's exactly, its X moved",
          y1 == a["xy"]["View"][1] and abs((x0 - x1) - 6.0) < 0.05, "%s -> %s" % ((x0, y0), (x1, y1)))
    check("one undo step, 'Drag view'",
          len(a["undo"]) == len(STATE["b"]["undo"]) + 1 and a["undo"][:1] == ["Drag view"],
          a["undo"][:2])
    doc().undo()


@step(1500)
def judge_snap_undo():
    check("one undo puts Other back exactly", xy("Other") == STATE["b"]["xy"]["Other"],
          "%s, was %s" % (xy("Other"), STATE["b"]["xy"]["Other"]))


# 1b. several views in reach: the nearest wins
@step(1000)
def add_late():
    select_only([])
    d = doc()
    box_view(d, d.getObject("Page"), d.getObject("Box"), "Late", 270, 152)
    d.recompute()


def scene_order():
    """View and Late as the page lists its items (the order the rule went by)"""
    items = page_view().scene().items()
    keys = {ptr(view_item(n)): n for n in ("View", "Late") if view_item(n) is not None}
    return [keys[ptr(i)] for i in items if ptr(i) in keys]


def drag_from(y):
    select_only([])
    put("Other", 190, y)
    STATE["b"] = snap(["View", "Late", "Other"])
    drag("Other", dx_px=-60, dy_px=0)


def judge_nearest(what, y, expect):
    a = snap(["View", "Late", "Other"])
    check("%s: Other dragged sideways from %.1f lands on %.0f" % (what, y, expect),
          a["xy"]["Other"][1] == expect,
          "%s, page order %s" % (a["xy"], scene_order()))
    if len(a["undo"]) > len(STATE["b"]["undo"]):
        doc().undo()


@step(2000)
def drag_late_nearer():
    note("INFO page order of View and Late: %s" % scene_order())
    drag_from(151.2)


@step(1500)
def judge_late_nearer():
    judge_nearest("Late 0.8 mm away, View 1.2 mm, Late added last", 151.2, 152.0)


@step(500)
def drag_view_nearer():
    drag_from(150.8)


@step(1500)
def judge_view_nearer():
    judge_nearest("View 0.8 mm away, Late 1.2 mm, View added first", 150.8, 150.0)


@step(500)
def drag_tie():
    drag_from(151.0)


@step(1500)
def judge_tie():
    judge_nearest("View and Late 1 mm away each: the name first in order, Late", 151.0, 152.0)
    # gone again, so that each later row has View alone in reach; Other back
    doc().removeObject("Late")
    put("Other", 190, 151)


# 2. Alt held
@step(500)
def drag_alt():
    select_only([])
    drag("Other", dx_px=-60, dy_px=0, mods=ALT)


@step(1500)
def judge_alt():
    check("with Alt held: Y stays 151", xy("Other")[1] == 151.0, xy("Other"))
    doc().undo()


# 3. the preference off
@step(1000)
def drag_pref_off():
    select_only([])
    GEN.SetBool("SnapViews", False)
    drag("Other", dx_px=-60, dy_px=0)


@step(1500)
def judge_pref_off():
    check("Snap View Alignment off: Y stays 151", xy("Other")[1] == 151.0, xy("Other"))
    GEN.SetBool("SnapViews", True)
    doc().undo()


# 4. set by a script
@step(1000)
def set_by_script():
    put("Other", 185, 151)


@step(1500)
def judge_script():
    check("Other's X/Y set by a script: Y stays 151", xy("Other") == (185.0, 151.0), xy("Other"))
    put("Other", 190, 151)


# 5. the symbol never snaps
@step(1000)
def drag_symbol():
    select_only([])
    put("Sym", 100, 151)
    STATE["b"] = snap(["Sym"])
    drag("Sym", dx_px=30, dy_px=0)


@step(1500)
def judge_symbol():
    check("a symbol dragged one millimetre off View's line keeps its own Y (151)",
          xy("Sym")[1] == 151.0 and xy("Sym")[0] != STATE["b"]["xy"]["Sym"][0], xy("Sym"))
    # off Other's row again: at 151 it is level with Other, in reach of
    # every later sideways drag of it
    put("Sym", 100, 52)


# 6. a projection group's own view keeps the group's rule
@step(500)
def drag_top():
    select_only([])
    STATE["b"] = snap([STATE["top"]])
    drag(STATE["top"], dx_px=0, dy_px=-10)


@step(1500)
def judge_top():
    t = STATE["top"]
    y0 = STATE["b"]["xy"][t][1]
    y1 = xy(t)[1]
    check("the projection group's Top view dragged one millimetre: it moves the millimetre",
          abs((y1 - y0) - 1.0) < 0.05, "%s -> %s" % (y0, y1))


# 7. two selected, one dragged: moved as they are
@step(500)
def drag_two():
    select_only(["View", "Other"])
    STATE["b"] = snap(["View", "Other"])
    drag("Other", dx_px=-60, dy_px=0)


@step(1500)
def judge_two():
    b, a = STATE["b"]["xy"], snap(["View", "Other"])["xy"]
    d = {n: (round(a[n][0] - b[n][0], 3), round(a[n][1] - b[n][1], 3)) for n in a}
    check("View and Other selected, Other dragged: both moved by the drag, not snapped",
          d["View"] == d["Other"] and d["View"][1] == 0.0 and abs(d["View"][0] + 6.0) < 0.05, d)
    FreeCADGui.Selection.clearSelection()
    doc().undo()


# 8. a recompute pending
@step(1000)
def drag_pending():
    select_only([])
    doc().getObject("Box").Length = 22
    STATE["pending"] = [o.Name for o in doc().Objects if "Touched" in o.State]
    STATE["b"] = snap(["View", "Other"])
    drag("Other", dx_px=-60, dy_px=0)


@step(1500)
def judge_pending():
    a = snap(["View", "Other"])
    check("with a recompute pending (%s): Other still snaps onto View's line"
          % ", ".join(STATE["pending"]), a["xy"]["Other"][1] == a["xy"]["View"][1], a["xy"])
    check("... in one 'Drag view' step",
          len(a["undo"]) == len(STATE["b"]["undo"]) + 1 and a["undo"][:1] == ["Drag view"],
          a["undo"][:2])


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


def makings_settled(quiet=0.3, most=20.0):
    """Until no part view is being made and none has drawn anew for `quiet`
    s, at most `most` s: the seconds it took, or None at the limit. A view
    is made on a thread after its recompute returns, and one that ends
    after a save marks the document modified -- rightly: it writes the new
    projection (571)"""
    views = [o for o in doc().Objects if o.isDerivedFrom("TechDraw::DrawViewPart")]

    def state():
        return tuple((o.Name, o.waitingForResult(), o.GeometryRevision) for o in views)

    t0 = time.time()
    last, since = state(), time.time()
    while time.time() - t0 < most:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)
        now = state()
        if now != last:
            last, since = now, time.time()
        elif not any(w for _, w, _ in now) and time.time() - since >= quiet:
            return time.time() - t0
    return None


def recompute_for_abort(how):
    """recomputed, and saved once every view's making has ended: the drag's
    abort is judged against a document that nothing else changes meanwhile"""
    select_only([])
    doc().recompute()
    took = makings_settled()
    check("%s row: the views' makings end before the save" % how, took is not None,
          "%.1f s" % took if took is not None else "still making after 20 s")


def abort_after_snap(how):
    """Other pressed, dragged sideways until it has snapped onto View's line,
    then Esc or a right press, more moves, the release"""
    path = os.path.join(OUT, DOC + ".FCStd")
    if not doc().FileName:
        doc().saveAs(path)
    gdoc().save()
    STATE["before"] = state_of("Other")
    it = view_item("Other")
    p = page_view().mapFromScene(press_point(it))
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    for i in range(1, 11):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() - 6 * i, p.y()), QtCore.Qt.NoButton, L)
    STATE["mid"] = (round(it.scenePos().y(), 1), round(view_item("View").scenePos().y(), 1))
    q = QtCore.QPoint(p.x() - 60, p.y())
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
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() - 6 * i, p.y()), QtCore.Qt.NoButton, L)
    mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(p.x() - 84, p.y()), L,
          QtCore.Qt.NoButton)


def judge_abort(how):
    before, after = STATE["before"], state_of("Other")
    check("%s after a snap: the drag had snapped Other onto View's line first" % how,
          STATE["mid"][0] == STATE["mid"][1], STATE["mid"])
    changed = [(k, before[k], after[k]) for k in before if before[k] != after[k]]
    check("%s after a snap aborts: X/Y and the drawn place as at the press, nothing to "
          "undo, nothing touched, not modified" % how, not changed, changed)
    if how == "right":
        check("no menu after the right button",
              QtWidgets.QApplication.activePopupWidget() is None
              and not STATE.pop("menu_shown", False))


# 9. Esc, then a right press, after a snap
@step(1000)
def recompute_before_esc():
    recompute_for_abort("Esc")


@step(300)
def esc_after_snap():
    abort_after_snap("Esc")


@step(1500)
def judge_esc_after_snap():
    judge_abort("Esc")


@step(1000)
def recompute_before_right():
    recompute_for_abort("right")


@step(300)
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
