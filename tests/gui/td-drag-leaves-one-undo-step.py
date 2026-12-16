"""Every drag on a TechDraw page leaves exactly one named step to undo, and
a click that moves nothing leaves none.

The user, 2026-12-10, of a view dragged on a page: "dragging view does not
have explicit undo entry. should create a named transaction and close it
after release" (register 329), then "audit techdraw for similar problems",
and of the audit's finding that a document write outside one named
transaction is a defect of its own, the standing check: "yes, do the
check".

The rule: a drag is one gesture, so one undo step -- named, holding what
the drag changed -- whatever the item writes on the way; a press and
release with no move writes nothing. A drag that writes on every move with
no transaction leaves no step of its own (the views: QGIView::itemChange
writes X and Y live, and dragFinished then finds nothing to store); one
that opens a transaction on every move floods the list (a section line's
symbols, a detail's reference letter). Both are failures here.

One row per kind of drag (docs/DragAbort.md sec 6 lists the drags; a row
added there is added here): a 50 px drag released (past the start distance), then a click. Rows that
failed, each its own register entry:
  - an annotation and two views selected and dragged together, at
    5d2ab3d379 (329): moved, no step to undo. They pass from 30d8ef955f,
    which carries 329;
  - a section line's symbol and a detail's reference letter, still red at
    30d8ef955f (330): a drag leaves 11 steps, one per move, and a click
    with no move leaves one.
A leader is not dragged whole: DrawLeaderLine locks its position, and its
points are moved in its own edit, so it has no row.

A position a row moved without a step to undo is put back by hand before the
next row. The press point is found as td-view-drag-named-step.py finds it
(frames shown, the page view's own hit test, a view's frame line first), and
each row first claims the press reached the item it names -- a press that
lands elsewhere is a fault of the test, not a verdict on the drag.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DragUndoSteps"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
ANNO_X, ANNO_Y = 60.0, 60.0
EDGE = 65536 + 103
PART_VIEW = 65536 + 102
ANNOTATION = 65536 + 120
DATUM_LABEL = 65536 + 107
BALLOON_LABEL = 65536 + 141
CUSTOM_TEXT = 65536 + 130
SECTION_LINE = 65536 + 172
HIGHLIGHT = 65536 + 176
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def doc():
    return FreeCAD.getDocument(DOC)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind]


def to_view(scene_pt):
    return page_view().mapFromScene(scene_pt)


def centre(it):
    return it.sceneBoundingRect().center()


def at_scene(x, y):
    """the page's (x, y) in mm as a scene point"""
    return QtCore.QPointF(x * 10.0, -y * 10.0)


def part_view_at(x, y):
    p = at_scene(x, y)
    found = [it for it in items(PART_VIEW) if it.sceneBoundingRect().contains(p)]
    found.sort(key=lambda it: it.sceneBoundingRect().width())
    return found[0]


# Where each drag starts: on something the press takes for that drag


def ptr(it):
    import shiboken6

    return shiboken6.getCppPointer(it)[0]


def presses(p):
    """the item a press at scene point p goes to: the topmost selectable one
    the page view's own hit test finds there (a press's: the pixel around the
    point; the scene's exact-point query lands on vertex marks)
    -- lifted from td-view-drag-named-step.py"""
    gv = page_view()
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def own_point(item):
    """a point where a press goes to the item itself: on its frame's line
    first (a part view takes a press only there and on its label), then
    anywhere inside -- lifted from td-view-drag-named-step.py"""
    r = item.sceneBoundingRect()
    page_view().centerOn(r.center())
    QtWidgets.QApplication.processEvents()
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
    raise RuntimeError("no point of %d's frame where a press goes to it" % (item.type() - 65536))


def view_point():
    """where a press reaches the base view itself (its label or frame), as a
    user drags a view"""
    return own_point(part_view_at(VIEW_X, VIEW_Y))


def annotation_point():
    return own_point(items(ANNOTATION)[0])


def dimension_point():
    return centre(items(DATUM_LABEL)[0])


def balloon_point():
    return centre(items(BALLOON_LABEL)[0])


def section_line_point():
    sec = doc().getObject("Section")
    y = VIEW_Y + SCALE * (sec.SectionOrigin.y - 10.0)
    return at_scene(VIEW_X + 12.0, y)


def section_symbol_point():
    line = items(SECTION_LINE)[0]
    texts = [c for c in line.childItems() if c.type() == CUSTOM_TEXT]
    return centre(texts[0])


def highlight_point():
    hl = items(HIGHLIGHT)[0]
    shapes = [c for c in hl.childItems() if c.type() == EDGE]
    r = shapes[0].sceneBoundingRect()
    return QtCore.QPointF(r.center().x(), r.top())


def reference_point():
    hl = items(HIGHLIGHT)[0]
    texts = [c for c in hl.childItems() if c.type() == CUSTOM_TEXT]
    return centre(texts[0])


def rounded(v):
    if hasattr(v, "x") and hasattr(v, "y") and hasattr(v, "z"):
        return (round(v.x, 4), round(v.y, 4), round(v.z, 4))
    return round(float(v), 4)


def values():
    """what any of the drags writes, by name"""
    d = doc()
    out = {}
    for name in ("View", "Annotation", "Dim", "Balloon"):
        o = d.getObject(name)
        out[name + ".XY"] = (rounded(o.X), rounded(o.Y))
    out["Balloon.Origin"] = (rounded(d.getObject("Balloon").OriginX),
                             rounded(d.getObject("Balloon").OriginY))
    out["Section.Origin"] = rounded(d.getObject("Section").SectionOrigin)
    out["Detail.Anchor"] = rounded(d.getObject("Detail").AnchorPoint)
    sv = FreeCADGui.getDocument(DOC).getObject("Section")
    out["Section.Symbols"] = (rounded(sv.SymbolOffset1), rounded(sv.SymbolOffset2))
    for name in ("View", "Detail"):
        vp = FreeCADGui.getDocument(DOC).getObject(name)
        if hasattr(vp, "HighlightAdjust"):
            out[name + ".Reference"] = (rounded(vp.HighlightAdjust), rounded(vp.HighlightOffset))
    return out


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


L = QtCore.Qt.LeftButton


def gesture(where, drag, select=()):
    """press `where`, drag 50 px up when `drag`, release"""
    FreeCADGui.Selection.clearSelection()
    for name in select:
        FreeCADGui.Selection.addSelection(DOC, name)
    STATE["before"] = values()
    STATE["undo"] = list(doc().UndoNames)
    # the page centred on it: at the zoom most of the page is out of sight
    target = where()
    page_view().centerOn(target)
    QtWidgets.QApplication.processEvents()
    p = to_view(target)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    # what the press really went to
    grab = page_view().scene().mouseGrabberItem()
    was = grab.scenePos() if grab is not None else None
    last = p
    if drag:
        for i in range(1, 11):
            last = QtCore.QPoint(p.x(), p.y() - 5 * i)
            mouse(QtCore.QEvent.MouseMove, last, QtCore.Qt.NoButton, L)
    mouse(QtCore.QEvent.MouseButtonRelease, last, L, QtCore.Qt.NoButton)
    STATE["grab"] = grab.type() if grab is not None else None
    if grab is not None:
        now = grab.scenePos()
        note("INFO pressed on %d, moved %.1f px" % (
            grab.type() - 65536, (now - was).manhattanLength()))


def judge(name, keys, drag, reach=None):
    if reach is not None and not check(
            "%s %s: the press reached it" % (name, "dragged" if drag else "clicked"),
            STATE.get("grab") == reach, "took it: %s, wanted %s" % (STATE.get("grab"), reach)):
        return
    after = values()
    before = STATE["before"]
    undo = list(doc().UndoNames)
    added = len(undo) - len(STATE["undo"])
    changed = [k for k in keys if before[k] != after[k]]
    others = [k for k in before if k not in keys and before[k] != after[k]]
    detail = "steps added %d %s; changed %s; others changed %s" % (
        added, undo[:max(added, 0)][:4], [(k, before[k], after[k]) for k in changed], others)
    if drag:
        check("%s dragged and released: changed, and exactly one named step to undo" % name,
              len(changed) == len(keys) and added == 1 and bool(undo[0]), detail)
        if added == 1 and changed:
            # the step holds the drag: undone, all of it goes back
            doc().undo()
            back = values()
            check("%s: undoing the one step puts it all back" % name,
                  all(back[k] == before[k] for k in keys),
                  [(k, back[k]) for k in keys])
            doc().redo()
    else:
        check("%s clicked, not moved: nothing written, no step" % name,
              not changed and added == 0, detail)
    put_back(before, values())


def put_back(before, after):
    """a position a row moved and left no step to undo goes back by hand, so
    the next row starts from the page as made"""
    d = doc()
    moved = False
    for key in before:
        if before[key] != after[key] and key.endswith(".XY"):
            o = d.getObject(key[:-3])
            o.X, o.Y = before[key]
            moved = True
    if moved:
        d.recompute()
        QtWidgets.QApplication.processEvents()



CASES = [
    # name, where, keys written, selected first (a drag of several), the item
    # the press must reach
    ("a view", view_point, ["View.XY"], (), PART_VIEW),
    ("an annotation", annotation_point, ["Annotation.XY"], (), ANNOTATION),
    ("two views selected", view_point, ["View.XY", "Annotation.XY"], ("View", "Annotation"),
     PART_VIEW),
    ("a dimension's label", dimension_point, ["Dim.XY"], (), DATUM_LABEL),
    ("a balloon's label", balloon_point, ["Balloon.XY"], (), BALLOON_LABEL),
    ("a section line", section_line_point, ["Section.Origin"], (), None),
    ("a section line's symbol", section_symbol_point, ["Section.Symbols"], (), CUSTOM_TEXT),
    ("a detail's highlight", highlight_point, ["Detail.Anchor"], (), EDGE),
    ("a detail's reference letter", reference_point, None, (), CUSTOM_TEXT),
]


def step(delay_ms, fn, name):
    fn.__name__ = name
    STEPS.append((delay_ms, fn))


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
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = VIEW_X, VIEW_Y
    d.recompute()
    sec = d.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [box]
    sec.BaseView = view
    sec.ScaleType = "Custom"
    sec.Scale = SCALE
    sec.Direction = FreeCAD.Vector(0, 1, 0)
    sec.SectionNormal = FreeCAD.Vector(0, 1, 0)
    sec.SectionOrigin = FreeCAD.Vector(10, 14, 10)
    sec.SectionSymbol = "A"
    sec.X, sec.Y = 230, 110
    det = d.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(det)
    det.Source = [box]
    det.BaseView = view
    det.AnchorPoint = FreeCAD.Vector(-6, -6, 0)
    det.Radius = 3
    det.Reference = "B"
    det.ScaleType = "Custom"
    det.Scale = SCALE
    det.X, det.Y = 230, 40
    anno = d.addObject("TechDraw::DrawViewAnnotation", "Annotation")
    page.addView(anno)
    anno.Text = ["Annotation"]
    anno.X, anno.Y = ANNO_X, ANNO_Y
    dim = d.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(view, ["Vertex0", "Vertex1"])]
    page.addView(dim)
    balloon = d.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    balloon.OriginX, balloon.OriginY = 8, 8
    balloon.X, balloon.Y = 20, 20
    balloon.Text = "1"
    page.addView(balloon)
    d.recompute()
    d.UndoMode = 1
    # frames shown: a view is dragged by its frame or label, which hide when
    # frames are off and only come back on hover
    FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = True
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def ready(first=True):
    v = page_view()
    if not check("the page has its view", v is not None) if first else v is not None:
        raise RuntimeError("no page view")
    v.scale(3.0, 3.0)
    v.centerOn(at_scene(VIEW_X, VIEW_Y))
    doc().clearUndos()
    if not first:
        return
    check("every item to drag is drawn",
          items(SECTION_LINE) and items(HIGHLIGHT) and items(ANNOTATION)
          and items(DATUM_LABEL) and items(BALLOON_LABEL),
          [len(items(k)) for k in (SECTION_LINE, HIGHLIGHT, ANNOTATION, DATUM_LABEL,
                                   BALLOON_LABEL)])
    # the letter is the detail's: its drag writes the detail's view provider
    # (QGIHighlight::getFeatureViewProvider), never the base view's, whose
    # HighlightAdjust/Offset belong to no letter dragged here
    keys = [k for k in values() if k == "Detail.Reference"]
    for i, case in enumerate(CASES):
        if case[2] is None:
            CASES[i] = (case[0], case[1], keys, case[3], case[4])
    note("INFO reference letter written to %s" % keys)


step(1000, make, "make")
step(5000, ready, "ready")


def add_cases():
    for _i, (_name, _where, _keys, _select, _reach) in enumerate(CASES):
        for _drag in (True, False):
            def _go(where=_where, drag=_drag, select=_select):
                gesture(where, drag, select)

            # the keys as ready() left them: a row's may be known only then
            def _judge(i=_i, drag=_drag):
                judge(CASES[i][0], CASES[i][2] or [], drag, CASES[i][4])

            # held past startDragTime so a short move is a drag
            step(800, _go, "gesture %s %s" % (_name, _drag))
            step(2500, _judge, "judge %s %s" % (_name, _drag))


add_cases()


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
            # one row's failure is its own: the rows after it still run
            if fn.__name__ in ("make", "ready"):
                STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
