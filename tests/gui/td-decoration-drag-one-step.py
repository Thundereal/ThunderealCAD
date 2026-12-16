"""A drag of a section line's symbol or of a detail's reference letter is one
named undo step, and Esc or another mouse button aborts it (register 330).

Both wrote their offsets into the view provider on every mouse move, each
move its own step (an AutoTransaction per move), so one drag flooded the
undo list; the symbols' steps were named "Move section line", and a click
left a step too. Not being written only at the release, neither drag was
aborted (docs/DragAbort.md sec 6: "The section line's symbols and the
highlight's reference letter write their offsets on every move; they are
not aborted yet").

On a base view at 2:1 with a section and a detail of it, for the section's
first symbol and for the detail's reference letter: dragged 10 mm, then
  - Esc (its shortcut override taken);
  - the right button, with a context menu sent as the press brings one;
  - the middle button, which would pan the page;
each followed by more moves and the left button's release: the offsets
and the drawn place as at the press, nothing to undo, the page not panned,
no menu. Then a drag released: exactly one step, rightly named, the
offsets changed; one undo puts them back exactly. Then a click: no step.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DecorationDragOneStep"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
EDGE, TEXT, SECTION_LINE, HIGHLIGHT = 65536 + 103, 65536 + 130, 65536 + 172, 65536 + 176
STEPS = []
STATE = {}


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


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


class Recomputes:
    def __init__(self):
        self.count = 0

    def slotBeforeRecomputeDocument(self, d):
        if d.Name == DOC:
            self.count += 1


RECOMPUTES = Recomputes()


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind]


def rect_of(it):
    r = it.sceneBoundingRect()
    return (round(r.x(), 1), round(r.y(), 1), round(r.width(), 1), round(r.height(), 1))


def to_view(scene_pt):
    return page_view().mapFromScene(scene_pt)


def texts(parent_kind):
    """the text items of the one item of that kind, left to right"""
    parent = items(parent_kind)[0]
    found = [c for c in parent.childItems() if c.type() == TEXT and c.isVisible()
             and not c.sceneBoundingRect().isEmpty()]
    found.sort(key=lambda c: c.sceneBoundingRect().center().x())
    return found


def symbol_item():
    return texts(SECTION_LINE)[0]


def letter_item():
    return texts(HIGHLIGHT)[0]


def text_point(item_fn):
    def where():
        it = item_fn()
        p = to_view(it.sceneBoundingRect().center())
        hit = None
        for h in page_view().items(p):
            if h.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                hit = h
                break
        note("INFO pressing at %s: first selectable there type %s, the text's flags %s"
             % ((p.x(), p.y()), hit.type() - 65536 if hit is not None else None,
                it.flags().value))
        return p
    return where


def offsets():
    vs = FreeCADGui.getDocument(DOC).getObject("Section")
    vv = FreeCADGui.getDocument(DOC).getObject("Detail")
    return {
        "symbols": (tuple(round(x, 6) for x in vs.SymbolOffset1),
                    tuple(round(x, 6) for x in vs.SymbolOffset2)),
        "letter": (round(vv.HighlightAdjust, 6), round(vv.HighlightOffset, 6)),
    }


def snapshot():
    d = doc()
    snap = offsets()
    snap.update({
        "undo": list(d.UndoNames),
        "touched": sorted(o.Name for o in d.Objects if "Touched" in o.State),
        "symbol drawn": rect_of(symbol_item()),
        "letter drawn": rect_of(letter_item()),
        "scroll": (page_view().horizontalScrollBar().value(),
                   page_view().verticalScrollBar().value()),
    })
    return snap


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def moves(p, start, count, buttons):
    for i in range(start, start + count):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x(), p.y() - 5 * i), QtCore.Qt.NoButton,
              buttons)


L, R, M = QtCore.Qt.LeftButton, QtCore.Qt.RightButton, QtCore.Qt.MiddleButton


def esc():
    """as the shortcut map sends it: the override, then the key, to the
    widget with the focus. Answers whether the override was taken."""
    w = QtWidgets.QApplication.focusWidget() or page_view()
    over = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape,
                           QtCore.Qt.NoModifier)
    over.ignore()
    QtWidgets.QApplication.sendEvent(w, over)
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    return over.isAccepted(), w.metaObject().className()


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()


def gesture(where, how):
    """press `where` with the left button, drag 10 mm up, abort `how` (or
    none), go on moving, release the left button"""
    STATE["before"] = snapshot()
    RECOMPUTES.count = 0
    p = where()
    if how == "click":
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
        mouse(QtCore.QEvent.MouseButtonRelease, p, L, QtCore.Qt.NoButton)
        STATE["how"] = how
        return
    STATE["p"] = p
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    moves(p, 1, 10, L)
    STATE["moved"] = snapshot()
    STATE["how"] = how
    STATE["extra"] = ""
    if how == "Esc":
        taken, widget = esc()
        STATE["extra"] = "Esc to %s, override taken %s" % (widget, taken)
        STATE["override"] = taken
    elif how in ("right", "middle"):
        b = R if how == "right" else M
        q = QtCore.QPoint(p.x(), p.y() - 50)
        mouse(QtCore.QEvent.MouseButtonPress, q, b, L | b)
        if how == "right":
            # where nothing takes it a menu opens with a loop of its own: closed
            # again, so a failure is reported rather than waited on
            QtCore.QTimer.singleShot(400, close_popup)
            menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, q,
                                           page_view().viewport().mapToGlobal(q))
            QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)
        moves(p, 11, 4, L | b)
        mouse(QtCore.QEvent.MouseButtonRelease, q, b, L)
    if how:
        moves(p, 15, 4, L)
    last = QtCore.QPoint(p.x(), p.y() - 5 * (18 if how else 10))
    mouse(QtCore.QEvent.MouseButtonRelease, last, L, QtCore.Qt.NoButton)


def judge(name, prop, undo_name):
    before, after = STATE["before"], snapshot()
    how = STATE["how"]
    drawn = "symbol drawn" if prop == "symbols" else "letter drawn"
    if how == "click":
        check("%s: a click leaves no step" % name, after["undo"] == before["undo"],
              "undo %s -> %s" % (before["undo"][:2], after["undo"][:2]))
    elif not check("%s: the drag moved it before the %s" % (name, how or "release"),
                   STATE["moved"][drawn] != before[drawn],
                   "%s -> %s" % (before[drawn], STATE["moved"][drawn])):
        pass
    elif how:
        changed = [k for k in before if before[k] != after[k]]
        check("%s: %s aborts -- the offsets and the drawn place as at the press, nothing "
              "to undo, not panned" % (name, how), not changed,
              "changed %s; %s" % ([(k, before[k], after[k]) for k in changed], STATE["extra"]))
        if how == "Esc":
            check("%s: Esc's shortcut override is taken" % name, STATE.get("override"),
                  STATE["extra"])
        if how == "right":
            check("%s: no menu after the right button" % name,
                  QtWidgets.QApplication.activePopupWidget() is None
                  and not STATE.pop("menu_shown", False))
    else:
        moved = before[prop] != after[prop]
        new = len(after["undo"]) - len(before["undo"])
        check("%s: a drag released leaves exactly one step, '%s', the offsets moved"
              % (name, undo_name),
              moved and new == 1 and after["undo"][:1] == [undo_name],
              "%s -> %s; %d new steps, newest %s" % (before[prop], after[prop], new,
                                                     after["undo"][:3]))
        STATE["released"] = (before, after)
        if new >= 1:
            doc().undo()
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()


def judge_undo(name, prop):
    if "released" not in STATE:
        check("%s: one undo puts the offsets back exactly" % name, False,
              "no released drag to undo")
        return
    before, _ = STATE.pop("released")
    now = offsets()[prop]
    check("%s: one undo puts the offsets back exactly" % name, now == before[prop],
          "%s, were %s" % (now, before[prop]))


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
    det.ScaleType = "Custom"
    det.Scale = SCALE
    det.X, det.Y = 230, 40
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Section").SectionLineMarks = True
    d.UndoMode = 1
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(5000)
def zoom():
    v = page_view()
    if not check("the page has its view", v is not None):
        raise RuntimeError("no page view")
    v.scale(3.0, 3.0)
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    doc().clearUndos()
    FreeCAD.addDocumentObserver(RECOMPUTES)
    check("a section line, its marks and a highlight are drawn",
          items(SECTION_LINE) and items(HIGHLIGHT)
          and len([c for c in items(SECTION_LINE)[0].childItems() if c.type() == EDGE]) >= 2,
          (len(items(SECTION_LINE)), len(items(HIGHLIGHT))))
    note("INFO startDragDistance %d, startDragTime %d"
         % (QtWidgets.QApplication.startDragDistance(), QtWidgets.QApplication.startDragTime()))


CASES = [
    ("the section's symbol", text_point(symbol_item), "symbols", "Move section symbol"),
    ("the detail's reference letter", text_point(letter_item), "letter",
     "Move detail view reference"),
]
for _name, _where, _prop, _undo in CASES:
    for _how in ("Esc", "right", "middle", None, "click"):
        def _go(where=_where, how=_how):
            gesture(where, how)

        def _judge(name=_name, prop=_prop, undo=_undo):
            judge(name, prop, undo)

        _go.__name__ = "drag %s %s" % (_name, _how)
        _judge.__name__ = "judge %s %s" % (_name, _how)
        STEPS.append((800, _go))
        STEPS.append((2500, _judge))
        if _how is None:
            def _undone(name=_name, prop=_prop):
                judge_undo(name, prop)
            _undone.__name__ = "undo %s" % _name
            STEPS.append((1500, _undone))


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    try:
        FreeCAD.removeDocumentObserver(RECOMPUTES)
    except Exception:
        pass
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
            # a button left held would leave the next run's events taken
            try:
                mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(5, 5), L,
                      QtCore.Qt.NoButton)
            except Exception:
                pass
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
