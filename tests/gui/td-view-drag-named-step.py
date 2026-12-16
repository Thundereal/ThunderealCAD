"""A drag of a TechDraw view is one named undo step, "Drag view" (register 329).

The user, 2026-12-10, on the stage: "dragging view does not have explicit
undo entry. should create a named transaction and close it after release."
A view's drag wrote its X/Y on every move (QGIView::itemChange) with no
step open, so the moves landed in no named step; the "Drag view" step the
release opens (dragFinished) found X/Y already written and opened nothing.
Every selected view moved with it wrote the same way. A projection group's
item, which writes only at the release, asked whether a step was open with
Document::getTransactionID(true) -- which, with none open, names the newest
undo step -- and so wrote into no step whenever the document had any undo
history.

A box's part view and a text annotation on a page, and a projection group
(AutoDistribute off) with a front and a top view. State only:
  - the part view dragged: one more undo step, named "Drag view", X/Y
    moved; one undo puts X/Y back exactly, one redo moves them again;
  - the part view and the annotation both selected, the part view dragged:
    both moved, one step; one undo puts both back; the selection cleared
    afterwards adds no step;
  - the projection group's top view dragged, with undo history before it:
    one "Drag view" step; undo puts it back;
  - a click on the part view without a move: no step, the document's
    modified flag as it was, X/Y as they were.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ViewDragNamedStep"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
VIEW_TYPES = (UT + 101, UT + 102, UT + 110, UT + 113, UT + 120)
STEPS = []
STATE = {}
L = QtCore.Qt.LeftButton


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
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


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def drag(name, dx_px=60, dy_px=-40, count=10):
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
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    g = page_view().scene().mouseGrabberItem()
    pos0 = it.scenePos()
    q = p
    for i in range(1, count + 1):
        q = QtCore.QPoint(p.x() + dx_px * i // count, p.y() + dy_px * i // count)
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L)
    note("INFO grabber %s (the item: %s), item moved %s -> %s, drag mode %s, interactive %s"
         % (g.type() - UT if g is not None else None, g is not None and ptr(g) == ptr(it),
            pos0, it.scenePos(), page_view().dragMode(), page_view().isInteractive()))
    mouse(QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton)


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


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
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
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 1.5
    view.X, view.Y = 70, 150
    anno = d.addObject("TechDraw::DrawViewAnnotation", "Anno")
    page.addView(anno)
    anno.Text = ["A NOTE ON THE PAGE"]
    anno.TextSize = 8
    anno.X, anno.Y = 70, 60
    group = d.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [box]
    group.ScaleType = "Custom"
    group.Scale = 1.0
    group.addProjection("Front")
    group.addProjection("Top")
    group.Anchor.Direction = FreeCAD.Vector(0, -1, 0)
    group.X, group.Y = 210, 100
    d.recompute()
    group.AutoDistribute = False
    # its own place: with AutoDistribute off an item stays where its X/Y say
    for o in group.Views:
        if o.Type == "Top":
            o.X, o.Y = 0, 50
    d.recompute()
    d.UndoMode = 1
    # a part view is pressed on its frame (or its label)
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


@step(5000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(1.0, 1.0)
    gv.centerOn(QtCore.QPointF(140 * REZ, -105 * REZ))
    doc().clearUndos()
    top = [o.Name for o in doc().Objects
           if o.isDerivedFrom("TechDraw::DrawProjGroupItem") and o.Type == "Top"]
    STATE["top"] = top[0] if top else None
    found = {n: view_item(n) is not None for n in ("View", "Anno", STATE["top"])}
    check("each view has its item on the page", all(found.values()), found)


def judge_drag(label, names, before, after, *, step_name="Drag view"):
    moved = [n for n in names if before["xy"][n] != after["xy"][n]]
    check("%s: %s moved" % (label, ", ".join(names)), len(moved) == len(names),
          "%s -> %s" % (before["xy"], after["xy"]))
    check("%s: one undo step, named '%s'" % (label, step_name),
          len(after["undo"]) == len(before["undo"]) + 1 and after["undo"][:1] == [step_name],
          "undo %d -> %d, newest %s" % (len(before["undo"]), len(after["undo"]),
                                        after["undo"][:2]))


# 1. one view
@step(500)
def drag_one():
    select_only([])
    STATE["b"] = snap(["View"])
    drag("View")


@step(1500)
def judge_one():
    STATE["a"] = snap(["View"])
    judge_drag("the part view dragged", ["View"], STATE["b"], STATE["a"])
    doc().undo()


@step(1500)
def judge_one_undo():
    check("one undo puts the part view's X/Y back exactly",
          xy("View") == STATE["b"]["xy"]["View"],
          "%s, was %s" % (xy("View"), STATE["b"]["xy"]["View"]))
    doc().redo()


@step(1500)
def judge_one_redo():
    check("one redo moves it again", xy("View") == STATE["a"]["xy"]["View"],
          "%s, dragged to %s" % (xy("View"), STATE["a"]["xy"]["View"]))


# 2. two selected, one dragged
@step(500)
def drag_two():
    select_only(["View", "Anno"])
    STATE["b"] = snap(["View", "Anno"])
    drag("View", dx_px=-50, dy_px=30)


@step(1500)
def judge_two():
    STATE["a"] = snap(["View", "Anno"])
    judge_drag("the part view and the annotation selected, the part view dragged",
               ["View", "Anno"], STATE["b"], STATE["a"])
    FreeCADGui.Selection.clearSelection()


@step(1500)
def judge_two_deselect():
    after = snap(["View", "Anno"])
    check("the selection cleared afterwards adds no step",
          after["undo"] == STATE["a"]["undo"],
          "undo %s -> %s" % (STATE["a"]["undo"][:2], after["undo"][:2]))
    doc().undo()


@step(1500)
def judge_two_undo():
    now = {n: xy(n) for n in ("View", "Anno")}
    check("one undo puts both back", now == STATE["b"]["xy"],
          "%s, were %s" % (now, STATE["b"]["xy"]))


# 3. a projection group item, with undo history before it
@step(500)
def drag_top():
    select_only([])
    # undo history of its own, whatever the drags above left
    d = doc()
    d.openTransaction("Edit the note")
    d.getObject("Anno").Text = ["THE NOTE, EDITED"]
    d.commitTransaction()
    STATE["b"] = snap([STATE["top"]])
    note("INFO undo history before the top view's drag: %s" % (STATE["b"]["undo"][:3],))
    drag(STATE["top"], dx_px=0, dy_px=-40)


@step(1500)
def judge_top():
    top = STATE["top"]
    STATE["a"] = snap([top])
    judge_drag("the projection group's top view dragged, with undo history",
               [top], STATE["b"], STATE["a"])
    if len(STATE["a"]["undo"]) > len(STATE["b"]["undo"]):
        doc().undo()


@step(1500)
def judge_top_undo():
    top = STATE["top"]
    check("one undo puts the top view back", xy(top) == STATE["b"]["xy"][top],
          "%s, was %s" % (xy(top), STATE["b"]["xy"][top]))


# 4. a click without a move
@step(500)
def click_one():
    select_only([])
    # saved, so "not modified" means something
    path = os.path.join(OUT, "click.FCStd")
    # the drags above left their views touched (X/Y)
    doc().recompute()
    doc().saveAs(path)
    # the Gui document's flag is cleared by its own save, not App's
    gdoc().save()
    note("INFO saved %s: exists %s, modified now %s, touched %s"
         % (path, os.path.exists(path), gdoc().Modified,
            [o.Name for o in doc().Objects if "Touched" in o.State]))


@step(1500)
def click_one_now():
    STATE["b"] = snap(["View"])
    check("saved: the document is not modified", not STATE["b"]["modified"],
          "touched %s" % [o.Name for o in doc().Objects if "Touched" in o.State])
    click("View")


@step(1500)
def judge_click():
    after = snap(["View"])
    check("a click without a move: no step, not modified, X/Y as they were",
          after == STATE["b"], "%s -> %s" % (STATE["b"], after))


def finish():
    GEN.SetBool("PageRendererVg", HAD)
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
