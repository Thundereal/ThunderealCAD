"""A drag's undo step carries the drag's own name, in another object's edit too.

Register 362 (mini's 358 gate, 2026-12-11): with dimension A in edit, a
section line's symbol or a detail's reference letter dragged on the page
left a step named "Edit A" -- the name A's edit books on every press and
release in the page (Gui::EditSteps) -- where a dimension's label and a
balloon dragged the same way leave "Drag Dimension" and "Drag Balloon".
notes' ruling: the step's name is the move's own, as the dimension and the
balloon give it.

A box's view on a page with a section, a detail, a balloon and dimensions
A and B (the page of td-edit-cancel-keeps-other-drag.py), EditSteps on
(View/EditStepEachChange, its default). Each drag is a real press, moves
and release on the page's viewport, 50 px up, with the event loop run
after the press as between a user's press and moves. Every row starts with
no edit and an empty undo list, makes one drag and reads the step's name.

  - no edit: the section's symbol leaves "Move section symbol", the
    detail's letter "Move detail view reference" (the names the drags give
    themselves);
  - dimension A in edit (started as a double click starts it): the same
    two names; B's label "Drag Dimension" and the balloon "Drag Balloon",
    as they do without an edit.
  - in its own edit (notes' ruling (b)): the section's symbol dragged
    with the section in edit, the detail's letter with the detail in edit,
    leave "Move section symbol" and "Move detail view reference" too; and
    that edit's Cancel still takes the move back.
The name a dimension's and a balloon's step gets in its own edit is
printed (INFO), not judged.

The user's sentence: an undo step for moving a section symbol or a detail
letter is named for the move, also while an edit is open.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DecorationDragStepName"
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


A = "dimension A's label"


# the name each drag gives its own step
NAMES = {
    "dimension B's label": "Drag Dimension",
    "the balloon": "Drag Balloon",
    "the section's symbol": "Move section symbol",
    "the detail's letter": "Move detail view reference",
}


def step_name(tag, editor, kind, start, judged=True):
    """`editor` in edit (None: no edit), `kind` dragged once: the name of
    the step it leaves"""
    clean(start)
    if editor and not check("%s: %s is in edit" % (tag, editor), open_edit(editor),
                            "in edit %s" % in_edit()):
        return
    where, keys = KINDS[kind]
    before = values()
    grabbed = drag(where)
    moved = changed(before, values())
    names = list(doc().UndoNames)
    note("INFO %s: %s pressed on %s, wrote %s; undo %s; in edit %s"
         % (tag, kind, grabbed, moved, names, in_edit()))
    if not judged:
        return
    if not check("%s: dragging %s writes what it is to" % (tag, kind),
                 set(moved) == set(keys), "wrote %s, expected %s" % (moved, keys)):
        return
    want = NAMES[kind]
    check("%s: dragging %s leaves one step, named %r" % (tag, kind, want),
          names == [want], "undo %s" % names)


def cancel_edit():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Cancel)
        if box.isVisible() and b is not None and b.isVisible():
            b.click()
            settle(1.5)
            return True
    return False


def own_cancel(tag, editor, kind, start):
    """`kind` dragged in its own edit, then the edit's Cancel: the move is
    taken back"""
    clean(start)
    if not check("%s: %s is in edit" % (tag, editor), open_edit(editor),
                 "in edit %s" % in_edit()):
        return
    where, keys = KINDS[kind]
    before = values()
    drag(where)
    moved = changed(before, values())
    if not check("%s: dragging %s writes what it is to" % (tag, kind),
                 set(moved) == set(keys), "wrote %s, expected %s" % (moved, keys)):
        return
    pressed = cancel_edit()
    after = values()
    check("%s: the edit's Cancel takes the move back" % tag,
          pressed and in_edit() is None and not changed(before, after),
          (pressed, in_edit(), changed(before, after)))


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
        sym, letter = "the section's symbol", "the detail's letter"
        step_name("no edit, symbol", None, sym, start)
        step_name("no edit, letter", None, letter, start)
        step_name("A in edit, symbol", "A", sym, start)
        step_name("A in edit, letter", "A", letter, start)
        step_name("A in edit, B's label", "A", "dimension B's label", start)
        step_name("A in edit, balloon", "A", "the balloon", start)
        # each kind in its own edit: printed, not judged
        step_name("own A", "A", A, start, judged=False)
        step_name("own balloon", "Balloon", "the balloon", start, judged=False)
        step_name("own section symbol", "Section", sym, start)
        step_name("own detail letter", "Detail", letter, start)
        own_cancel("own section symbol, Cancel", "Section", sym, start)
        own_cancel("own detail letter, Cancel", "Detail", letter, start)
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
