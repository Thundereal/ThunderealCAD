"""Cancel of an edit takes back the edit's own drag, and no drag of another
object of the page.

Register 358 (mini's D report, 2026-12-11): with dimension A in edit, B's
label dragged on the page, Cancel in A's panel took B's drag back too -- the
page is the view A's edit runs in, so every press and release on it counted
as A's (EditStepScope), and the step B's drag opened was listed among A's
steps. notes' ruling: a drag of another object during an edit does not
belong to the edit; the edited object's own drag does. One defect class,
five drags: a dimension's label, a view, a balloon, a section line's
symbol, a detail's reference letter.

A box's view on a page with a section, a detail, a balloon and dimensions
A (above the view) and B (below), EditSteps on (View/EditStepEachChange,
its default). Each drag is a real press, moves and release on the page's
viewport, 50 px up, with the event loop run after the press as between a
user's press and moves. Every row starts with no edit and an empty undo
list.

Another object's drag, dimension A in edit (started as a double click
starts it), then Cancel in A's panel:
  - B's label; B's then A's; A's then B's;
  - the view, the balloon, the section's symbol, the detail's letter.
After Cancel: A is out of edit; A's own drag, where there was one, is taken
back; what the other drag wrote stays; one step is in the undo list; and
one undo puts what the drag wrote back -- the step that stayed is that
drag's. Where A's step is under the other's (A's then B's), Cancel takes
A's back from the log as a step of its own (Gui::Document::undoOwnSteps,
as it does for any step of another's over an edit's), so the list is that
step over the two drags'.

The edited object's own drag, Cancel taking it back (each kind whose own
edit has a panel: a part view has none, so the view's row drags the
detail, a view, in the detail's edit): dimension A's label in A's edit,
the balloon in its edit, the section's symbol in the section's edit, the
detail's letter and the detail view itself in the detail's edit. After
Cancel: out of edit, what the drag wrote back as before it, the undo list
empty.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EditCancelOtherDrag"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
UT = QtWidgets.QGraphicsItem.UserType
EDGE = UT + 103
PART_VIEW = UT + 102
DATUM_LABEL = UT + 107
BALLOON_LABEL = UT + 141
CUSTOM_TEXT = UT + 130
SECTION_LINE = UT + 172
HIGHLIGHT = UT + 176

state = {"done": False}
# the step each drag of another object made, by its kind (register 362)
STEP_NAMES = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def doc():
    return FreeCAD.getDocument(DOC)


def in_edit():
    vp = FreeCADGui.getDocument(DOC).getInEdit()
    return vp.Object.Name if vp is not None else None


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind]


def centre(it):
    return it.sceneBoundingRect().center()


def at_scene(x, y):
    """the page's (x, y) in mm as a scene point"""
    return QtCore.QPointF(x * 10.0, -y * 10.0)


def ptr(it):
    import shiboken6

    return shiboken6.getCppPointer(it)[0]


def presses(p):
    """the item a press at scene point p goes to: the topmost selectable one
    the page view's own hit test finds there -- lifted from
    td-drag-leaves-one-undo-step.py"""
    gv = page_view()
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def own_point(item):
    """a point where a press goes to the view itself: its frame's line
    first, then anywhere inside -- lifted from td-drag-leaves-one-undo-step.py"""
    r = item.sceneBoundingRect()
    page_view().centerOn(r.center())
    QtWidgets.QApplication.processEvents()
    n = 24
    inset = 4.0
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
    raise RuntimeError("no point of %d's frame where a press goes to it" % (item.type() - UT))


def part_view_at(x, y):
    p = at_scene(x, y)
    found = [it for it in items(PART_VIEW) if it.sceneBoundingRect().contains(p)]
    found.sort(key=lambda it: it.sceneBoundingRect().width())
    return found[0]


def dimension_point(name):
    """A's label is the upper one, B's the lower"""
    labels = sorted(items(DATUM_LABEL), key=lambda it: centre(it).y())
    if len(labels) != 2:
        raise RuntimeError("expected two dimension labels, found %d" % len(labels))
    return centre(labels[0] if name == "A" else labels[-1])


def view_point():
    return own_point(part_view_at(VIEW_X, VIEW_Y))


def detail_view_point():
    d = doc().getObject("Detail")
    return own_point(part_view_at(float(d.X), float(d.Y)))


def balloon_point():
    return centre(items(BALLOON_LABEL)[0])


def section_symbol_point():
    line = items(SECTION_LINE)[0]
    texts = [c for c in line.childItems() if c.type() == CUSTOM_TEXT]
    return centre(texts[0])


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
    for name in ("View", "A", "B", "Balloon", "Detail"):
        o = d.getObject(name)
        out[name + ".XY"] = (rounded(o.X), rounded(o.Y))
    sv = FreeCADGui.getDocument(DOC).getObject("Section")
    out["Section.Symbols"] = (rounded(sv.SymbolOffset1), rounded(sv.SymbolOffset2))
    dv = FreeCADGui.getDocument(DOC).getObject("Detail")
    out["Detail.Reference"] = (rounded(dv.HighlightAdjust), rounded(dv.HighlightOffset))
    return out


def changed(before, after):
    return sorted(k for k in after if after[k] != before.get(k))


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


L = QtCore.Qt.LeftButton


def drag(where):
    """press where, run the event loop, 50 px up in ten moves, release; the
    item the press went to, by its type"""
    FreeCADGui.Selection.clearSelection()
    target = where()
    page_view().centerOn(target)
    QtWidgets.QApplication.processEvents()
    target = where()
    p = page_view().mapFromScene(target)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    grab = page_view().scene().mouseGrabberItem()
    settle(0.3)
    last = p
    for i in range(1, 11):
        last = QtCore.QPoint(p.x(), p.y() - 5 * i)
        mouse(QtCore.QEvent.MouseMove, last, QtCore.Qt.NoButton, L)
    mouse(QtCore.QEvent.MouseButtonRelease, last, L, QtCore.Qt.NoButton)
    settle(1)
    return grab.type() - UT if grab is not None else None


def cancel_panel():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Cancel):
            box.button(QtWidgets.QDialogButtonBox.Cancel).click()
            settle(1.5)
            return True
    return False


def clean(start):
    """No edit, everything where it started, an empty undo list"""
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(0.5)
    d = doc()
    if d.HasPendingTransaction:
        d.commitTransaction()
    for name in ("View", "A", "B", "Balloon", "Detail"):
        o = d.getObject(name)
        o.X, o.Y = start[name + ".XY"]
    sv = FreeCADGui.getDocument(DOC).getObject("Section")
    sv.SymbolOffset1 = FreeCAD.Vector(*start["Section.Symbols"][0])
    sv.SymbolOffset2 = FreeCAD.Vector(*start["Section.Symbols"][1])
    dv = FreeCADGui.getDocument(DOC).getObject("Detail")
    dv.HighlightAdjust, dv.HighlightOffset = start["Detail.Reference"]
    d.recompute()
    d.clearUndos()
    settle(1)
    now = values()
    if now != start:
        note("INFO clean left %s off where they started" % changed(start, now))


def open_edit(name):
    # as a double click on it starts it
    doc().getObject(name).ViewObject.doubleClicked()
    settle(2)
    return in_edit() == name


# where each kind is pressed, and the keys its drag writes
KINDS = {
    "dimension B's label": (lambda: dimension_point("B"), ["B.XY"]),
    "dimension A's label": (lambda: dimension_point("A"), ["A.XY"]),
    "the view": (view_point, ["View.XY"]),
    "the balloon": (balloon_point, ["Balloon.XY"]),
    "the section's symbol": (section_symbol_point, ["Section.Symbols"]),
    "the detail's letter": (reference_point, ["Detail.Reference"]),
    "the detail view": (detail_view_point, ["Detail.XY"]),
}


def drag_kind(tag, kind):
    where, keys = KINDS[kind]
    before = values()
    grabbed = drag(where)
    after = values()
    moved = changed(before, after)
    names = list(doc().UndoNames)
    note("INFO %s: %s pressed on %s, wrote %s; undo %s" % (tag, kind, grabbed, moved, names))
    STEP_NAMES.setdefault(kind, names[0] if names else None)
    ok = check("%s: dragging %s writes what it is to" % (tag, kind),
               set(moved) == set(keys), "wrote %s, expected %s" % (moved, keys))
    return ok, before, after


A = "dimension A's label"


def other_row(tag, order, start):
    """A in edit, the kinds in `order` dragged, Cancel: A's own taken back,
    the others' kept with one step"""
    clean(start)
    if not check("%s: A is in edit" % tag, open_edit("A"), "in edit %s" % in_edit()):
        return
    dragged = {}
    for kind in order:
        ok, before, after = drag_kind(tag, kind)
        if not ok:
            return
        dragged[kind] = (before, after)
    held = list(doc().UndoNames)
    note("INFO %s: before Cancel, undo %s" % (tag, held))
    if not check("%s: Cancel clicked" % tag, cancel_panel()):
        return
    now = values()
    names = list(doc().UndoNames)
    note("INFO %s: after Cancel, undo %s; off the start %s" % (tag, names, changed(start, now)))
    check("%s: A is out of edit" % tag, in_edit() is None, "in edit %s" % in_edit())
    if A in order:
        check("%s: A's own drag is taken back" % tag, now["A.XY"] == start["A.XY"],
              "A %s, it started at %s" % (now["A.XY"], start["A.XY"]))
    others = [k for k in order if k != A]
    for kind in others:
        keys = KINDS[kind][1]
        after = dragged[kind][1]
        check("%s: what dragging %s wrote stays" % (tag, kind),
              all(now[k] == after[k] for k in keys),
              "; ".join("%s %s, dragged to %s, started %s" % (k, now[k], after[k], start[k])
                        for k in keys))
    if A in order and order.index(A) < max(order.index(k) for k in others):
        # A's step is under another's: Cancel takes A's back from the log,
        # as a step of its own (Gui::Document::undoOwnSteps), the steps
        # under it kept
        check("%s: the undo list is Cancel's step over the drags' -- A's taken back "
              "from the log, the other drag's kept" % tag,
              len(names) == len(held) + 1 and names[0].startswith("Undo ")
              and names[1:] == held, "undo %s, before Cancel %s" % (names, held))
        return
    if not check("%s: one step stays in the undo list, the other drag's" % tag,
                 len(names) == len(others), "undo %s" % names):
        return
    kind = others[-1]
    keys = KINDS[kind][1]
    a_now = now["A.XY"]
    doc().undo()
    settle(1)
    back = values()
    check("%s: that step is %s's -- undone, it is back where it started, A untouched"
          % (tag, kind), all(back[k] == start[k] for k in keys) and back["A.XY"] == a_now,
          "; ".join("%s %s (started %s)" % (k, back[k], start[k]) for k in keys)
          + "; A %s (was %s)" % (back["A.XY"], a_now))


def own_row(tag, editor, kind, start):
    """`editor` in edit, its own `kind` dragged, Cancel: taken back"""
    clean(start)
    if not check("%s: %s is in edit" % (tag, editor), open_edit(editor),
                 "in edit %s" % in_edit()):
        return
    ok, before, after = drag_kind(tag, kind)
    if not ok:
        return
    if not check("%s: Cancel clicked" % tag, cancel_panel()):
        return
    now = values()
    names = list(doc().UndoNames)
    note("INFO %s: after Cancel, undo %s; off the start %s" % (tag, names, changed(start, now)))
    check("%s: %s is out of edit" % (tag, editor), in_edit() is None, "in edit %s" % in_edit())
    keys = KINDS[kind][1]
    check("%s: the edit's own drag of %s is taken back" % (tag, kind),
          all(now[k] == start[k] for k in keys),
          "; ".join("%s %s, dragged to %s, started %s" % (k, now[k], after[k], start[k])
                    for k in keys))
    check("%s: the undo list is empty" % tag, names == [], "undo %s" % names)


def make():
    import TechDrawGui  # noqa: F401  the view providers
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
    sec.SectionSymbol = "S"
    sec.X, sec.Y = 230, 110
    det = d.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(det)
    det.Source = [box]
    det.BaseView = view
    det.AnchorPoint = FreeCAD.Vector(-6, -6, 0)
    det.Radius = 3
    det.Reference = "R"
    det.ScaleType = "Custom"
    det.Scale = SCALE
    det.X, det.Y = 230, 40
    for name, y in (("A", 30.0), ("B", -30.0)):
        dim = d.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = "DistanceX"
        dim.References2D = [(view, ["Vertex0", "Vertex1"])]
        page.addView(dim)
        dim.X, dim.Y = 0.0, y
    balloon = d.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    balloon.OriginX, balloon.OriginY = 8, 8
    balloon.X, balloon.Y = 20, 20
    balloon.Text = "1"
    page.addView(balloon)
    d.recompute()
    d.UndoMode = 1
    # frames shown: a view is dragged by its frame or label
    FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = True
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    settle(5)
    v = page_view()
    if v is None:
        return False
    v.scale(3.0, 3.0)
    v.centerOn(at_scene(VIEW_X, VIEW_Y))
    settle(1)
    d.clearUndos()
    return True


def run():
    try:
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        note("INFO EditStepEachChange %s, PerViewEdit %s" % (
            view.GetBool("EditStepEachChange", True), view.GetBool("PerViewEdit", False)))
        if not check("the page view is up", make()):
            return
        check("every item to drag is drawn",
              len(items(DATUM_LABEL)) == 2 and items(BALLOON_LABEL) and items(SECTION_LINE)
              and items(HIGHLIGHT),
              [len(items(k)) for k in (DATUM_LABEL, BALLOON_LABEL, SECTION_LINE, HIGHLIGHT)])
        start = values()
        note("INFO start %s" % start)
        B = "dimension B's label"
        other_row("B only", (B,), start)
        other_row("B then A", (B, A), start)
        other_row("A then B", (A, B), start)
        other_row("view", ("the view",), start)
        other_row("balloon", ("the balloon",), start)
        other_row("section symbol", ("the section's symbol",), start)
        other_row("detail letter", ("the detail's letter",), start)
        # register 362, recorded and not judged: the names of the undo steps
        # a section-symbol drag and a detail-letter drag get while A is in edit
        note("NOTE 362 step names, A in edit: the section's symbol %r, the detail's letter %r"
             % (STEP_NAMES.get("the section's symbol"), STEP_NAMES.get("the detail's letter")))
        own_row("own A", "A", A, start)
        own_row("own balloon", "Balloon", "the balloon", start)
        own_row("own section symbol", "Section", "the section's symbol", start)
        own_row("own detail letter", "Detail", "the detail's letter", start)
        own_row("own detail view", "Detail", "the detail view", start)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
