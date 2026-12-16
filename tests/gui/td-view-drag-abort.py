"""Esc, or another mouse button, aborts a drag of a TechDraw view (register 328).

docs/DragAbort.md sec 6, TechDraw rows 1-3: views and items whose X/Y is
written live. The user hit it on the stage: a view drag could be aborted
neither by Esc nor by another mouse button. The rule (sec 1): while the drag
is on, Esc or a press of another button puts the dragged thing back exactly
as at the press -- data and picture, nothing in the undo list, no new
recompute mark, the document not modified -- and the rest of the gesture
does nothing: the release, the moves, a context menu, a pan. A release
with nothing pressed in between commits as before: one "Drag view" step
(register 329).

A leader is not here: a press on it does not drag it (QGILeaderLine).

On a page with frames shown: a box's part view, a text annotation, and a
projection group (AutoDistribute off) with
a front and a top view. Rows:
  - the part view;
  - the part view and the annotation selected, the part view dragged;
  - the projection group's top view;
  - the part view touched before the press, Esc only: still touched after.
Each row, from a saved document: dragged, then
  - Esc (its shortcut override taken);
  - the right button, with the context menu its press brings;
  - the middle button, which would pan the page;
each followed by more moves and the left button's release: X/Y and the
drawn place of every moved view as at the press, the undo list as it was,
nothing touched, the document not modified, the page not panned, no
menu. Then a drag released: moved, one "Drag view" step.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ViewDragAbort"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
VIEW_TYPES = (UT + 101, UT + 102, UT + 110, UT + 113, UT + 120)
STEPS = []
STATE = {}
L, R, M = QtCore.Qt.LeftButton, QtCore.Qt.RightButton, QtCore.Qt.MiddleButton


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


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
    o = doc().getObject(name)
    x, y = o.X.Value, o.Y.Value
    if o.isDerivedFrom("TechDraw::DrawProjGroupItem"):
        for p in o.InList:
            if p.isDerivedFrom("TechDraw::DrawProjGroup"):
                x, y = x + p.X.Value, y + p.Y.Value
    return QtCore.QPointF(x * REZ, -y * REZ)


def view_item(name):
    o = doc().getObject(name)
    if o.isDerivedFrom("TechDraw::DrawProjGroupItem"):
        # its group's part view child: the front at the group's origin, the
        # top off it. Found by the group, not by X/Y: the group places its
        # items itself on a recompute (seen: the top drawn 4 mm off its Y)
        groups = [it for it in page_view().scene().items() if it.type() == UT + 113]
        if len(groups) != 1:
            return None
        kids = [c for c in groups[0].childItems() if c.type() == UT + 102]
        at_origin = [c for c in kids if abs(c.pos().x()) + abs(c.pos().y()) < 1.0]
        off = [c for c in kids if abs(c.pos().x()) + abs(c.pos().y()) >= 1.0]
        pick = at_origin if o.Type == "Front" else off
        return pick[0] if len(pick) == 1 else None
    want = scene_origin(name)
    kinds = VIEW_TYPES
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
    one the page view's own hit test finds there"""
    gv = page_view()
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def press_point(item):
    """a point where a press goes to the item: on its frame's line first,
    then anywhere inside"""
    r = item.sceneBoundingRect()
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
    return None


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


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


def select_only(names):
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc().getObject(n))


def save():
    """recomputed and saved: not modified, nothing touched"""
    doc().recompute()
    path = os.path.join(OUT, DOC + ".FCStd")
    if not doc().FileName:
        doc().saveAs(path)
    # the Gui document's flag is cleared by its own save, not App's
    gdoc().save()


def placed(name):
    """the view's item, or why there is none"""
    it = view_item(name)
    if it is None:
        o = doc().getObject(name)
        raise RuntimeError("no item for %s: X/Y %s, looked at %s; part view items at %s"
                           % (name, xy(name), scene_origin(name),
                              [(round(i.scenePos().x(), 1), round(i.scenePos().y(), 1))
                               for i in page_view().scene().items() if i.type() == UT + 102]))
    return it


def snapshot(names):
    gv = page_view()
    return {
        "xy": {n: xy(n) for n in names},
        "drawn": {n: (round(placed(n).scenePos().x(), 1),
                      round(placed(n).scenePos().y(), 1)) for n in names},
        "undo": list(doc().UndoNames),
        "touched": sorted(o.Name for o in doc().Objects if "Touched" in o.State),
        "modified": gdoc().Modified,
        "scroll": (gv.horizontalScrollBar().value(), gv.verticalScrollBar().value()),
    }


def gesture(row, how):
    """press the row's dragged view, drag it, abort `how` (or none), go on
    moving, release the left button"""
    name, others = row[1], row[2]
    names = [name] + others
    select_only(others + [name] if others else [])
    save()
    if len(row) > 3 and row[3] == "touched":
        doc().getObject(name).touch()
    STATE["before"] = snapshot(names)
    STATE["names"] = names
    it = view_item(name)
    sp = press_point(it)
    if sp is None:
        raise RuntimeError("no point on %s where a press goes to it" % name)
    p = page_view().mapFromScene(sp)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    for i in range(1, 11):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() + 6 * i, p.y() - 4 * i),
              QtCore.Qt.NoButton, L)
    STATE["moved"] = snapshot(names)["drawn"]
    STATE["how"] = how
    STATE["extra"] = ""
    q = QtCore.QPoint(p.x() + 60, p.y() - 40)
    if how == "Esc":
        taken, widget = esc()
        STATE["extra"] = "Esc to %s, override taken %s" % (widget, taken)
        STATE["override"] = taken
    elif how in ("right", "middle"):
        b = R if how == "right" else M
        mouse(QtCore.QEvent.MouseButtonPress, q, b, L | b)
        if how == "right":
            # where nothing takes it a menu opens with a loop of its own:
            # closed again, so a failure is reported rather than waited on
            QtCore.QTimer.singleShot(400, close_popup)
            menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, q,
                                           page_view().viewport().mapToGlobal(q))
            QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)
        for i in range(11, 15):
            mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() + 6 * i, p.y() - 4 * i),
                  QtCore.Qt.NoButton, L | b)
        mouse(QtCore.QEvent.MouseButtonRelease, q, b, L)
    if how:
        for i in range(15, 19):
            mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() + 6 * i, p.y() - 4 * i),
                  QtCore.Qt.NoButton, L)
        q = QtCore.QPoint(p.x() + 6 * 18, p.y() - 4 * 18)
    mouse(QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton)


def judge(row):
    label = row[0]
    before, after = STATE["before"], snapshot(STATE["names"])
    how = STATE["how"]
    really = STATE["moved"] != before["drawn"]
    if not check("%s: the drag moved it before the %s" % (label, how or "release"), really,
                 "%s -> %s" % (before["drawn"], STATE["moved"])):
        return
    if how and len(row) > 3:
        check("%s: still touched after the %s" % (label, how),
              row[1] in before["touched"] and row[1] in after["touched"],
              "touched %s -> %s" % (before["touched"], after["touched"]))
    if how:
        changed = [k for k in before if before[k] != after[k]]
        check("%s: %s aborts -- X/Y and the drawn place as at the press, nothing to undo, "
              "nothing touched, not modified, not panned" % (label, how),
              not changed,
              "changed %s; %s" % ([(k, before[k], after[k]) for k in changed], STATE["extra"]))
        if how == "Esc":
            check("%s: Esc's shortcut override is taken" % label, STATE.get("override"),
                  STATE["extra"])
        if how == "right":
            check("%s: no menu after the right button" % label,
                  QtWidgets.QApplication.activePopupWidget() is None
                  and not STATE.pop("menu_shown", False))
    else:
        moved = all(before["xy"][n] != after["xy"][n] for n in STATE["names"])
        check("%s: a release commits -- moved, one step 'Drag view' to undo" % label,
              moved and len(after["undo"]) == len(before["undo"]) + 1
              and after["undo"][:1] == ["Drag view"],
              "%s -> %s; undo %s" % (before["xy"], after["xy"], after["undo"][:2]))
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()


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
    for o in group.Views:
        if o.Type == "Top":
            o.X, o.Y = 0, 50
    d.recompute()
    d.UndoMode = 1
    # a part view is pressed on its frame (or its label)
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.centerOn(QtCore.QPointF(140 * REZ, -105 * REZ))
    doc().clearUndos()
    top = [o.Name for o in doc().Objects
           if o.isDerivedFrom("TechDraw::DrawProjGroupItem") and o.Type == "Top"]
    STATE["top"] = top[0] if top else None
    found = {n: view_item(n) is not None for n in ("View", "Anno", STATE["top"])}
    check("each view has its item on the page", all(found.values()), found)
    note("INFO startDragDistance %d" % QtWidgets.QApplication.startDragDistance())


STEPS.append((1000, make))
STEPS.append((5000, ready))


def rows():
    return [
        ("the part view", "View", []),
        ("the part view with the annotation selected", "View", ["Anno"]),
        ("the projection group's top view", STATE["top"], []),
        # a recompute mark there before the press is the view's state: it stays
        ("the part view, touched before the press", "View", [], "touched"),
    ]


GESTURES = [("Esc", "right", "middle", None)] * 3 + [("Esc",)]
for _i, _hows in enumerate(GESTURES):
    for _how in _hows:
        def _go(i=_i, how=_how):
            gesture(rows()[i], how)

        def _judge(i=_i):
            judge(rows()[i])

        _go.__name__ = "drag row %d %s" % (_i, _how)
        _judge.__name__ = "judge row %d %s" % (_i, _how)
        STEPS.append((800, _go))
        STEPS.append((2000, _judge))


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
