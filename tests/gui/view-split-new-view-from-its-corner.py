"""A corner drag puts the new view on the side of the corner it started from.

docs/SplitViews.md sec 5.4, register 404. The user: "How to drag the handle
to add a new view to the left. Regardless of dragging left down and top
right handle, I can only add new view to the right, not left" -- and, of
the rule offered, "yes, do the corner rule". The new view comes out of the
corner the drag started from:

  top right,   dragged left  -> the new view on the right (as before)
  top right,   dragged down  -> the new view on top
  bottom left, dragged right -> the new view on the left
  bottom left, dragged up    -> the new view at the bottom

Claims, on a document with a box, in a main window of 1400 x 900, the
minimum cell size 200, each by a real drag of the corner zone:
  side    - for each of the four: the preview's fresh frame is on that
            side, and after the release so is the new view's cell, the
            two cells tiling the one that was split with the border where
            the drag left it;
  kept    - the view that was there is the same view, with the camera it
            had; the new view has that camera, whichever side it is on;
  close   - the border dragged well into the new cell closes it, whichever
            side it is on, and leaves the view that was there alone in
            the place it had;
  nested  - in the left cell of two side by side, the same four: the new
            view on its side of that cell, the right cell where it was;
  saved   - a new view on the left, and one on top in the right cell,
            saved and opened again: the cells where they were, each with
            the camera its own view had (four cameras, one per view).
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
DOC = "NewViewFromItsCorner"
Qt = QtCore.Qt
BORDER = 3
LEAST = 200
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")

# corner, drag, the side the new view goes
CASES = (("top right", (-300, 12), "right"),
         ("top right", (-12, 200), "top"),
         ("bottom left", (300, -12), "left"),
         ("bottom left", (12, -200), "bottom"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def area():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if shiboken6.isValid(w) and w.metaObject().className() == "Gui::ViewArea" \
                and w.isVisible():
            return w
    return None


def place(widget):
    return QtCore.QRect(widget.mapTo(area(), QtCore.QPoint(0, 0)), widget.size())


def cells():
    """The cells on screen, left to right then top to bottom"""
    res = []
    for button in area().findChildren(QtWidgets.QWidget, "ViewAreaMenuButton"):
        cell = button.parentWidget()
        if cell is not None and cell.isVisible():
            res.append(cell)
    res.sort(key=lambda c: (place(c).left(), place(c).top()))
    return res


def show(rs):
    return ["%d,%d %dx%d" % (r.left(), r.top(), r.width(), r.height()) for r in rs]


def frames():
    for w in area().findChildren(QtWidgets.QWidget, "ViewAreaDragFrames"):
        if w.isVisible():
            return (w.property("operation"), list(w.property("frames") or []),
                    list(w.property("kinds") or []))
    return ("", [], [])


def zone(cell, top_right=True):
    zones = [w for w in cell.findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::ViewAreaZone" and w.parentWidget() is cell]
    zones.sort(key=lambda w: w.x())
    return zones[-1] if top_right else zones[0]


def send(widget, kind, where, button, buttons):
    local = widget.mapFromGlobal(where)
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(local), QtCore.QPointF(where), button, buttons,
                           Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


class Drag:
    def __init__(self, widget):
        self.widget = widget
        self.start = widget.mapToGlobal(widget.rect().center())
        send(widget, QtCore.QEvent.MouseButtonPress, self.start, Qt.LeftButton, Qt.LeftButton)
        self.last = self.start

    def to(self, dx, dy):
        self.last = self.start + QtCore.QPoint(dx, dy)
        send(self.widget, QtCore.QEvent.MouseMove, self.last, Qt.NoButton, Qt.LeftButton)
        settle(0.15)
        return self

    def release(self):
        send(self.widget, QtCore.QEvent.MouseButtonRelease, self.last, Qt.LeftButton,
             Qt.NoButton)
        settle(0.8)


def near(a, b, slack=4):
    return (abs(a.left() - b.left()) <= slack and abs(a.top() - b.top()) <= slack
            and abs(a.width() - b.width()) <= slack and abs(a.height() - b.height()) <= slack)


def camera_of(view):
    """Where the camera is and how it looks: its orientation and position
    (the aspect ratio follows the cell's size)"""
    keep = []
    for line in view.getCamera().splitlines():
        words = line.split()
        if words and words[0] in ("orientation", "position", "focalDistance"):
            keep.append(" ".join([words[0]] + ["%.4f" % float(w) for w in words[1:]]))
    return "; ".join(keep)


def views():
    """The document's 3D views, but one closed a moment ago"""
    res = []
    for v in FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor"):
        gv = None
        try:
            gv = v.graphicsView()
            if shiboken6.isValid(gv):
                res.append(v)
        except RuntimeError:
            pass
        finally:
            if gv is not None:
                shiboken6.invalidate(gv)  # see cell_of
    return res


def cell_of(view):
    gv = None
    try:
        gv = view.graphicsView()
        for c in cells():
            if c.isAncestorOf(gv):
                return c
    except RuntimeError:
        pass  # a view closed a moment ago, its widgets gone before it
    finally:
        # PySide keeps one wrapper per address: a view closed, and a new
        # one made at the same address, got the old, dead wrapper
        # ("already deleted"); dropped after each use, it is made afresh
        if gv is not None:
            shiboken6.invalidate(gv)
    return None


def side_of(new, old):
    """Where rectangle `new` is of rectangle `old`"""
    if new.right() < old.left():
        return "left"
    if new.left() > old.right():
        return "right"
    if new.bottom() < old.top():
        return "top"
    if new.top() > old.bottom():
        return "bottom"
    return "overlapping"


def frame_side(fr, kinds):
    if kinds != ["kept", "fresh"] or len(fr) != 2:
        return None
    return side_of(fr[1], fr[0])


def tiles(a, b, whole):
    """a and b fill `whole`, a border apart"""
    u = a.united(b)
    gap = (abs(a.right() - b.left()) - 1 if a.top() == b.top() else
           abs(a.bottom() - b.top()) - 1)
    gap2 = (abs(b.right() - a.left()) - 1 if a.top() == b.top() else
            abs(b.bottom() - a.top()) - 1)
    return near(u, whole, 1) and BORDER in (gap, gap2)


def split(cell, corner, delta, name):
    """Drag a corner zone of `cell`; (old view, new view, old rect, fresh frame, side)"""
    old = [v for v in views() if cell_of(v) is cell][0]
    was = place(cell)
    before = list(views())
    drag = Drag(zone(cell, corner == "top right")).to(*delta)
    op, fr, kinds = frames()
    preview = frame_side(fr, kinds) if op == "split" else None
    fresh = fr[1] if preview else None
    drag.release()
    new = [v for v in views() if all(v is not b for b in before)]
    return old, (new[0] if len(new) == 1 else None), was, fresh, preview


def close_new(new, old, old_place, name):
    """Drag the border between the two well into the new cell's room"""
    nc, oc = cell_of(new), cell_of(old)
    if nc is None or oc is None:
        return check(name + ": both cells there to close the new one", False)
    count = len(views()) - 1
    np_, op_ = place(nc), place(oc)
    s = side_of(np_, op_)
    handle = None
    for h in area().findChildren(QtWidgets.QSplitterHandle):
        if not h.isVisible() or h.width() <= 0 or h.height() <= 0:
            continue
        hp = place(h)
        if s in ("left", "right") and hp.height() > hp.width() \
                and hp.top() <= op_.top() + 2 and hp.bottom() >= op_.bottom() - 2 \
                and np_.left() - 6 <= hp.left() <= np_.right() + 6 \
                and op_.left() - 6 <= hp.left() <= op_.right() + 6:
            handle = h
        if s in ("top", "bottom") and hp.width() > hp.height() \
                and hp.left() <= op_.left() + 2 and hp.right() >= op_.right() - 2 \
                and np_.top() - 6 <= hp.top() <= np_.bottom() + 6 \
                and op_.top() - 6 <= hp.top() <= op_.bottom() + 6:
            handle = h
    if not check(name + ": the border between the two cells is there", handle is not None,
                 (s, show([np_, op_]))):
        return False
    far = {"left": (-(np_.width() + 40), 0), "right": (np_.width() + 40, 0),
           "top": (0, -(np_.height() + 40)), "bottom": (0, np_.height() + 40)}[s]
    drag = Drag(handle).to(*far)
    op, fr, kinds = frames()
    check(name + ": the border dragged into the new cell shows it going",
          op == "close" and kinds == ["kept", "going"] and len(fr) == 2
          and near(fr[1], np_, 1), (op, kinds, show(fr), show([np_])))
    drag.release()
    ok = check(name + ": released, the new cell is closed and the old view has its place",
               len(views()) == count and any(v is old for v in views())
               and all(v is not new for v in views()) and cell_of(old) is not None
               and near(place(cell_of(old)), old_place, 2),
               (len(views()), show([place(c) for c in cells()]), show([old_place])))
    return ok


def one_case(cell, corner, delta, want, name, camera, others):
    old, new, was, fresh, preview = split(cell, corner, delta, name)
    check(name + ": the preview's fresh frame is on the %s" % want, preview == want,
          (preview, show([fresh]) if fresh else None))
    if not check(name + ": released, one view more", new is not None,
                 (len(views()), len(cells()), [v.ID for v in views()])):
        return None
    nc, oc = cell_of(new), cell_of(old)
    if not check(name + ": both views in cells", nc is not None and oc is not None):
        return None
    check(name + ": the new view is on the %s" % want, side_of(place(nc), place(oc)) == want,
          (show([place(nc), place(oc)])))
    check(name + ": the two cells tile the one split", tiles(place(nc), place(oc), was),
          (show([place(nc), place(oc), was])))
    check(name + ": the new cell is where its frame was",
          fresh is not None and near(place(nc), fresh, 2),
          (show([place(nc)]), show([fresh]) if fresh else None))
    check(name + ": the view that was there keeps its camera", camera_of(old) == camera)
    check(name + ": the new view has that camera", camera_of(new) == camera)
    check(name + ": the other cells are where they were",
          all(any(near(place(c), o, 1) for c in cells()) for o in others),
          (show([place(c) for c in cells()]), show(others)))
    return old, new, was


def side_scenario(camera):
    for corner, delta, want in CASES:
        name = "side, %s dragged to the %s" % (corner, want)
        start = cells()[0]
        res = one_case(start, corner, delta, want, name, camera, [])
        if res is None:
            return False
        old, new, was = res
        if not close_new(new, old, was, "close, the new view on the %s" % want):
            return False
    return True


def nested_scenario(camera):
    # two cells side by side, by the gesture the rule leaves as it was
    first = cells()[0]
    old, right_view, _, _, _ = split(first, "top right", (-450, 12), "nested setup")
    if not check("nested: two cells side by side to start from", len(cells()) == 2,
                 show([place(c) for c in cells()])):
        return None
    right_place = place(cell_of(right_view))
    for corner, delta, want in CASES:
        name = "nested, the left cell's %s dragged to the %s" % (corner, want)
        d = (250 if delta[0] > 0 else -250, delta[1]) if abs(delta[0]) > abs(delta[1]) \
            else delta
        res = one_case(cell_of(old), corner, d, want, name, camera, [right_place])
        if res is None:
            return None
        o, new, was = res
        if not close_new(new, o, was, "nested close, the new view on the %s" % want):
            return None
    return right_view


def saved_scenario(right_view):
    left_view = [v for v in views() if v is not right_view][0]
    # a new view on the left of the left cell, one on top in the right cell
    _, new_left, _, _, _ = split(cell_of(left_view), "bottom left", (300, -12), "saved setup")
    _, new_top, _, _, _ = split(cell_of(right_view), "top right", (-12, 200), "saved setup")
    if not check("saved: four cells to save", len(cells()) == 4 and new_left and new_top,
                 show([place(c) for c in cells()])):
        return
    # each view a camera of its own, to tell them apart after the reopen
    for v, how in ((new_left, "viewTop"), (left_view, "viewFront"), (new_top, "viewRight"),
                   (right_view, "viewIsometric")):
        getattr(v, how)()
    settle(0.5)
    want = sorted((show([place(cell_of(v))])[0], camera_of(v))
                  for v in (new_left, left_view, new_top, right_view))
    path = os.path.join(OUT, DOC + ".FCStd")
    FreeCAD.getDocument(DOC).saveAs(path)
    FreeCAD.closeDocument(DOC)
    settle(1.0)
    FreeCAD.openDocument(path)
    settle(3.0)
    got = sorted((show([place(cell_of(v))])[0], camera_of(v)) for v in views()
                 if cell_of(v) is not None)
    check("saved: opened again, four cells where they were, each with its view's camera",
          len(got) == 4 and all(g[1] == w[1] and g[0] == w[0] for g, w in zip(got, want)),
          ([g[0] for g in got], [w[0] for w in want],
           [g[1] == w[1] for g, w in zip(got, want)]))


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        bottom = [d for d in mw.findChildren(QtWidgets.QDockWidget)
                  if d.isVisible() and not d.isFloating()
                  and mw.dockWidgetArea(d) == QtCore.Qt.BottomDockWidgetArea]
        if bottom:
            mw.resizeDocks(bottom, [1] * len(bottom), QtCore.Qt.Vertical)
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        OPEN_VIEW.SetInt("MinimumCellSize", LEAST)
        settle(1.5)
        # The side panels' width is not this test's matter (a fresh profile's
        # Combo View is wider since register 771): the window makes up for it
        short = 980 - place(cells()[0]).width() if len(cells()) == 1 else 0
        if short > 0:
            mw.resize(mw.width() + short, mw.height())
            settle(0.5)
        if not check("one cell, at least 900 x 460, to start from",
                     area() is not None and len(cells()) == 1
                     and place(cells()[0]).width() >= 900
                     and place(cells()[0]).height() >= 460,
                     show([place(c) for c in cells()]) if area() else None):
            return
        view = views()[0]
        view.viewIsometric()
        view.fitAll()
        settle(0.5)
        camera = camera_of(view)
        if side_scenario(camera):
            right_view = nested_scenario(camera)
            if right_view is not None:
                saved_scenario(right_view)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            OPEN_VIEW.RemInt("MinimumCellSize")
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
