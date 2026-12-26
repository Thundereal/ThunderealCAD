"""A colour bar is laid out at its view's right edge, and stays in sight beside
a panel laid over its view.

Register 768. A result's colour bar sits at the right edge of the 3D view.
A task panel shown in the overlaid dock on the right -- the FEM result's own
panel, for one -- is laid over that edge, and the bar went under it: it
looked as if the result had no colour scale. The navigation cube already
moves out of the way of what covers it (docs/HandsOnQueue.md entry 76); the
colour bars now do the same.

Register 827. Under the renderer the bar was never laid out for its view:
Coin lays it out as it draws it, and the renderer's capture of the
foreground never draws, so the bar stayed where it was made, five units
right of the middle -- the middle of a wide view (a Mac's, 2.6 times as wide
as tall). Laid out, its labels end at the view's right edge. Coin's own
drawing reused the labels' width measured at the first height after a
resize, where the labels are as wide in pixels and so not in the camera's
units. And the bar ran under a panel laid along the view's bottom.

GT_RENDER_TYPE picks the drawing: unset, the platform's renderer; "Legacy",
Coin alone. Both lay the bar out the same. The navigation cube is off: in
a short view it stands over the bar's top, which is how the bar is found.

Claims, on a FEM result pipeline coloured by a field:
  - the bar's labels end at the view's right edge, whole (827);
  - so after the view is made shorter, and taller again, with nothing else
    changed (827); and back within a pixel of where it was first (836);
  - the pipeline's panel opened and closed, with no panel over the view: the
    bar in the very same columns each time (836: the panel sets the bar's
    range again, the same labels, and the bar was measured again where it was
    laid out, its labels' box snapped to other pixels there);
  - with every panel overlaid (View > Overlay), the same, and the bar ends
    above a panel laid along the view's bottom (827);
  - with the pipeline's panel open in the overlay on the right, the bar is
    drawn whole to the left of the panel (768);
  - with the panel closed, the bar is back where it was.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_RENDER_TYPE") or ""
DOC = "ColorBarClear"
STEPS = []
STATE = {}
# Laid out, the labels' box ends 0.05 of the camera's units times the
# view's width-to-height ratio short of its right edge, 0.5% of the view's
# width, and their ink about 11 px short of their box. Measured on Windows,
# under the renderer and Coin alike: the ink ends 15 to 17 px short in
# 860x586, 860x330 and 1280x800 views. Allowed: 2% of the view's width, 24
# px at least. The bar where it was made, they ended 55 px short in the
# 860x586 view, 198 in the 860x330 one, about 490 in a Mac's 1920x737.
EDGE_PART = 0.02
EDGE_LEAST = 24
# The labels' ink as wide as it was first measured, within this: a label
# cut off by the view's edge is narrower. Measured: 49 to 54 px against a
# first 52; cut off by the edge, 40
WHOLE_SLACK = 6
# Within the labels, no run of blank columns is this wide; past them, one is
LABEL_GAP = 12


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def widgets():
    """The main window's widgets still alive: one the walk meets may be gone by
    the time it is asked anything (a closing panel's, deleted under the walk),
    and asking it raised"""
    for w in mw().findChildren(QtWidgets.QWidget):
        try:
            w.isVisible()
        except RuntimeError:
            continue
        yield w


def view_rect():
    """The 3D view's rectangle in the main window"""
    for w in widgets():
        if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible():
            return QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())
    return None


def view_at_rest(limit_ms=12000):
    """The view's rectangle once it and the bar in it stand where they stood
    half a second before. A window may still be taking its size when the
    first frame is drawn: on a Mac the bar was first measured in a view that
    was not at its size yet, and "where it was first" was a place it never
    had again (942)"""
    had, waited = None, 0
    while waited < limit_ms:
        view = view_rect()
        now = (view, bar_box(view) if view is not None else None)
        if now[1] is not None and now == had:
            break
        had = now
        settle(500)
        waited += 500
    note("INFO the view at rest after %d ms: %s, bar %s" % (waited, now[0], now[1]))
    return now[0]


def right_panel_left(view):
    """Where the task panel laid over the view's right side begins, in the
    main window: its boxes and its buttons, which is what covers the view --
    an overlaid dock is see-through around them. None with nothing there"""
    best = None
    for w in widgets():
        if not w.isVisible() or not (w.metaObject().className() == "Gui::TaskView::TaskBox"
                                     or isinstance(w, QtWidgets.QDialogButtonBox)):
            continue
        r = QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())
        if r.intersects(view) and r.center().x() > view.center().x():
            best = r.left() if best is None else min(best, r.left())
    return best


def right_panel_edge(view):
    """Where an overlaid dock laid along the view's right side begins, in
    the main window -- the task view's, empty or not: the bars keep clear of
    it (768). None with none there"""
    best = None
    for w in widgets():
        if not w.isVisible() or w.metaObject().className() != "Gui::OverlayTabWidget":
            continue
        r = QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size()).intersected(view)
        if (not r.isEmpty() and r.width() * 2 < view.width() and r.center().x() > view.center().x()
                and r.height() * 2 > view.height()):
            best = r.left() if best is None else min(best, r.left())
    return best


def bottom_panel_top(view):
    """Where a panel laid along the view's bottom begins, in the main window:
    an overlaid dock's tab widget across most of the view's width, its top
    in the view's lower half. None with nothing there"""
    best = None
    for w in widgets():
        if not w.isVisible() or w.metaObject().className() != "Gui::OverlayTabWidget":
            continue
        r = QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size()).intersected(view)
        if r.width() * 2 >= view.width() and r.top() > view.center().y():
            best = r.top() if best is None else min(best, r.top())
    return best


def saturated(c):
    return max(c) - min(c) > 150


# The most a colour may change from one row to the next and still be the
# bar's gradient: its steepest step is about 25 a channel. Something
# saturated drawn right against the bar -- a result's red fill reaching
# just below it -- is a jump of 200 or more, and ends the bar's run there
STEP = 80


def bar_box(view, img=None):
    """The colour bar drawn in the view, in the main window: the columns
    with a tall run of saturated colour, red near its top and blue near its
    bottom, and that run's rows. (left, right, top, bottom), or None. A run
    is smooth: a jump of more than STEP from the row above starts another"""
    img = img or per_point(mw().grab().toImage())
    cols, tops, bottoms = [], [], []
    top, bottom = view.top() + 10, view.bottom() - 10
    for x in range(view.left(), view.right()):
        run, best, first, last, start, span = 0, 0, None, None, 0, None
        for y in range(top, bottom):
            p = QtGui.QColor(img.pixel(x, y))
            c = (p.red(), p.green(), p.blue())
            if saturated(c):
                if run and max(abs(a - b) for a, b in zip(c, last)) > STEP:
                    run = 0
                if run == 0:
                    first, start = c, y
                run += 1
                last = c
                if run > best:
                    best = run
                    span = (first, last, start, y)
            else:
                run = 0
        if best >= min(120, 0.4 * view.height()):
            head, tail, y0, y1 = span
            if head[0] > 200 and head[2] < 90 and tail[2] > 200 and tail[0] < 90:
                cols.append(x)
                tops.append(y0)
                bottoms.append(y1)
    if not cols:
        return None
    return (cols[0], cols[-1], min(tops), max(bottoms))


def labels_ink(view, box, img):
    """The columns right of the bar where its labels are drawn, in the
    middle half of the bar's height (clear of the axis cross below): a
    pixel unlike its row's background, the colour most of the row right of
    the bar has. The labels are the ink next to the bar, up to a gap wider
    than LABEL_GAP: what lies beyond is something else. (first, last), or
    None"""
    left, right, top, bottom = box
    h = bottom - top
    rows = range(top + h // 4, bottom - h // 4, 2)
    ground = {}
    for y in rows:
        seen = {}
        for x in range(right + 2, view.right() + 1):
            c = QtGui.QColor(img.pixel(x, y))
            key = (c.red() // 8, c.green() // 8, c.blue() // 8)
            seen[key] = seen.get(key, 0) + 1
        k = max(seen, key=seen.get)
        ground[y] = (k[0] * 8 + 4, k[1] * 8 + 4, k[2] * 8 + 4)
    first = last = None
    for x in range(right + 2, view.right() + 1):
        if last is not None and x - last > LABEL_GAP:
            break
        if first is None and x - right > 3 * LABEL_GAP:
            break
        for y in rows:
            p = QtGui.QColor(img.pixel(x, y))
            q = ground[y]
            if max(abs(p.red() - q[0]), abs(p.green() - q[1]), abs(p.blue() - q[2])) > 60:
                if first is None:
                    first = x
                last = x
                break
    return None if first is None else (first, last)


def at_edge(what, view, edge=None, where="the view's right edge"):
    """Claim the bar's labels end at the view's right edge -- or at \\a edge,
    a panel's -- whole"""
    img = per_point(mw().grab().toImage())
    box = bar_box(view, img)
    if box is None:
        img.save(os.path.join(OUT, "no-bar-%d.png" % len(os.listdir(OUT))))
    if not check("%s, a colour bar is drawn" % what, box is not None, "view %s" % view):
        return None
    ink = labels_ink(view, box, img)
    if not check("%s, its labels are drawn right of it" % what, ink is not None,
                 "bar %s" % (box,)):
        return None
    gap = (view.right() if edge is None else edge - 1) - ink[1]
    allowed = max(EDGE_LEAST, int(EDGE_PART * view.width()))
    wide = ink[1] - box[1]
    whole = STATE.setdefault("labels", wide)
    check("%s, the colour bar's labels end at %s" % (what, where),
          0 <= gap <= allowed,
          "labels end %d px short (%d allowed), bar %s, view %d..%d (%dx%d)"
          % (gap, allowed, box, view.left(), view.right(), view.width(), view.height()))
    check("%s, the labels are whole" % what, wide >= whole - WHOLE_SLACK,
          "%d px from the bar's right side to their end, first %d" % (wide, whole))
    return box


@step(1500)
def a_coloured_result():
    from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
    from vtkmodules.vtkCommonDataModel import VTK_HEXAHEDRON, vtkUnstructuredGrid
    note("INFO render type %s" % (KIND or "the platform's default"))
    doc = FreeCAD.newDocument(DOC)
    grid = vtkUnstructuredGrid()
    points = vtkPoints()
    corners = [(0, 0, 0), (100, 0, 0), (100, 40, 0), (0, 40, 0),
               (0, 0, 20), (100, 0, 20), (100, 40, 20), (0, 40, 20)]
    for p in corners:
        points.InsertNextPoint(*p)
    grid.SetPoints(points)
    grid.InsertNextCell(VTK_HEXAHEDRON, 8, list(range(8)))
    field = vtkDoubleArray()
    field.SetName("Temperature")
    for p in corners:
        field.InsertNextValue(p[0])
    grid.GetPointData().AddArray(field)
    pipeline = doc.addObject("Fem::FemPostPipeline", "Result")
    pipeline.Data = grid
    doc.recompute()
    pipeline.ViewObject.DisplayMode = "Surface"
    pipeline.ViewObject.Field = "Temperature"
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1500)
    STATE.update(doc=doc, pipeline=pipeline)
    view = view_at_rest()
    if not check("a result coloured by a field, in a 3D view", view is not None):
        return
    STATE["view"] = view
    STATE["first"] = at_edge("with no panel over the view", view)


@step(500)
def resized():
    """The view made shorter, then taller again: nothing in the scene
    changes, so only a layout for the view's size moves the bar"""
    if "view" not in STATE:
        return
    m = mw()
    maximized = m.isMaximized()
    geo = m.geometry()
    if maximized:
        m.showNormal()
        settle(500)
    m.setGeometry(geo.x(), geo.y(), geo.width(), int(geo.height() * 0.75))
    settle(2000)
    view = view_rect()
    if check("the view is made shorter", view is not None
             and view.height() < STATE["view"].height() - 100,
             "%s -> %s" % (STATE["view"], view)):
        at_edge("the view made shorter (%dx%d)" % (view.width(), view.height()), view)
    if maximized:
        m.showMaximized()
    else:
        m.setGeometry(geo)
    settle(2000)
    view = view_rect()
    if check("the view is made taller again", view is not None
             and view.height() >= STATE["view"].height() - 2,
             "%s -> %s" % (STATE["view"], view)):
        box = at_edge("the view made taller again (%dx%d)" % (view.width(), view.height()), view)
        first = STATE.get("first")
        if box and view.size() != STATE["view"].size() and not STATE.get("again"):
            # The window came back with a larger view than it began with, as on
            # a Mac: the bar's place is another there. Once more, from this one
            note("INFO the view is %s now, it was %s: made shorter and taller once more"
                 % (view, STATE["view"]))
            STATE.update(view=view, first=box, again=True)
            resized()
            return
        if box and first:
            check("... the bar within a pixel of where it was first",
                  abs(box[0] - first[0]) <= 1 and abs(box[1] - first[1]) <= 1,
                  "bar %s, first %s" % (box, first))


@step(500)
def relabelled():
    """The pipeline's panel opened and closed three times, the panels docked:
    each sets the bar's range again, with the same labels"""
    if "view" not in STATE:
        return
    view = view_rect()
    home = bar_box(view)
    if not check("before the panel, a colour bar is drawn", home is not None):
        return
    for turn in range(1, 4):
        FreeCADGui.activeDocument().setEdit(STATE["pipeline"].Name)
        settle(1500)
        FreeCADGui.Control.closeDialog()
        settle(1500)
        now = view_rect()
        if now != view:
            note("INFO the view changed with the panel: %s -> %s" % (view, now))
        box = bar_box(now)
        check("the panel opened and closed (%d), the same labels: the colour bar in the very "
              "same columns" % turn, box is not None and box[:2] == home[:2],
              "bar %s, before %s" % (box, home))


@step(500)
def the_panel_open():
    if "view" not in STATE:
        return
    # every panel overlaid, as View > Overlay > Toggle overlay for all does:
    # the task view is laid over the 3D view's right side, not beside it
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(2500)
    STATE["overlaid"] = True
    view = view_rect()
    STATE["view"] = view
    edge = right_panel_edge(view)
    if edge is None:
        box = at_edge("every panel overlaid", view)
    else:
        box = at_edge("every panel overlaid", view, edge, "the panel along the view's right side")
    STATE["home"] = box
    under = bottom_panel_top(view)
    if under is None:
        note("INFO no panel is laid along the view's bottom here")
    elif box:
        check("every panel overlaid, the colour bar ends above the panel along the view's bottom",
              box[3] < under, "bar rows %d..%d, the panel from y %d" % (box[2], box[3], under))
    FreeCADGui.activeDocument().setEdit(STATE["pipeline"].Name)
    settle(2500)
    if view_rect() != view:
        note("INFO the view moved with the panel open: %s -> %s" % (view, view_rect()))
    panel = right_panel_left(view)
    if not check("the result's panel is open in the overlay over the view's right side",
                 bool(FreeCADGui.Control.activeDialog()) and panel is not None,
                 "panel from x %s, view %d..%d" % (panel, view.left(), view.right())):
        return
    img = per_point(mw().grab().toImage())
    box = bar_box(view, img)
    if box is None:
        img.save(os.path.join(OUT, "panel-open.png"))
    check("with the panel open, the colour bar is drawn whole to its left",
          box is not None and box[1] < panel,
          "bar %s, panel from x %d" % (box, panel))


@step(500)
def the_panel_closed():
    if "view" not in STATE:
        return
    FreeCADGui.Control.closeDialog()
    settle(2000)
    view = STATE["view"]
    box = bar_box(view)
    home = STATE.get("home")
    check("with the panel closed, the colour bar is back where it was",
          box is not None and home is not None and box[:2] == home[:2],
          "bar %s, before the panel %s" % (box, home))


def finish():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    if STATE.get("overlaid"):
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1500)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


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
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


if KIND:
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", KIND)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
advance()
