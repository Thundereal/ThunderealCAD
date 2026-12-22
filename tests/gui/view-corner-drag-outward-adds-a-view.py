# SPDX-License-Identifier: LGPL-2.1-or-later
"""A corner handle dragged out of its view, into the view beside it, adds a
new view there, carved from that neighbour (register 429).

The user (2026-12-12), two views side by side: "I want the left bottom
handle of the right split be able to add a split to its left by dragging
the handle to left. right now draging to left only close the left split."
Their choice: a new view appears between the two, taken out of the view
dragged into, its border under the cursor; dragged on past where that view
would be smaller than the minimum, it turns into closing it (red, crossed
out) -- the same past-the-minimum rule as inside a view; for every handle
dragged out into a neighbour.

Claims, the minimum 120 (two views one over the other in the test's window
are under 300 tall):
  - two views side by side, the right view's bottom-left handle dragged
    left into the left view: the frames say "split", the left view kept
    and a fresh one on its right, the border under the cursor; released,
    three views, the new one between, the right view where it was, the
    new one looking as the right view does (a copy of the view dragged
    from);
  - the same, dragged on past where the left view would keep the minimum:
    the left view's close is shown (the join: the right view framed over
    both, the left one going); released, one view;
  - the mirror cases: the left view's top-right handle dragged right into
    the right view (the new view on the right view's left); two views one
    over the other, the bottom view's top-right handle dragged up (the new
    view at the top view's bottom), the top view's bottom-left handle
    dragged down (the new view at the bottom view's top);
  - out and Escape: nothing made;
  - out and back inside: no split of the neighbour on release;
  - a neighbour split itself (the right side split top and bottom): the
    left view's top-right handle dragged right into the top-right view
    carves the new view out of that one;
  - a neighbour too small to split: the forbidden cursor and the reason in
    the status bar, nothing in the report view; released, nothing made.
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
DOC = "CornerOutward"
Qt = QtCore.Qt
BORDER = 3
LEAST = 120  # two views one over the other each have room for two of it
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HEARD = []


def listen(notifier, message, level):
    if "too small to split" in message:
        HEARD.append(message)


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


def two():
    """back to two views side by side, the left one first"""
    while len(cells()) > 1:
        activate(cells()[0])
        FreeCADGui.runCommand("Std_ViewSplitClose")
        settle()
    activate(cells()[0])
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(0.8)
    return cells()


def activate(cell):
    for v in views():
        c = cell_of(v)
        if c is not None and place(c) == place(cell):
            FreeCADGui.getMainWindow().setActiveWindow(v)
            settle(0.1)
            return v
    return None


def past(cell, top_right, horiz):
    """the drag from the handle to past the point: the view's extent less a
    third of the minimum, along the axis, the way that shrinks the view"""
    p = place(cell)
    if top_right:
        return (-(p.width() - LEAST // 3), 12) if horiz else (-12, p.height() - LEAST // 3)
    return (p.width() - LEAST // 3, -12) if horiz else (12, -(p.height() - LEAST // 3))


def close_case(name, which, top_right, horiz):
    left, right = two()
    if not check("%s: two views side by side" % name, len(cells()) == 2, show(rects())):
        return
    goes, stays = (right, left) if which == "right" else (left, right)
    stays_view = activate(stays)
    camera = camera_of(stays_view) if stays_view else None
    goes_place = place(goes)
    drag = Drag(zone(goes, top_right)).to(*past(goes, top_right, horiz))
    op, fr, kinds = frames()
    check("%s: past the point, the close is shown over the dragged view" % name,
          op == "close" and kinds == ["going"] and len(fr) == 1 and near(fr[0], goes_place),
          (op, kinds, show(fr), show([goes_place])))
    drag.release()
    after = views()
    check("%s: released, that view is closed, the other takes the area" % name,
          len(cells()) == 1 and len(after) == 1, (show(rects()), len(after)))
    if after and camera is not None:
        check("%s: ... with its camera as it was" % name, camera_of(after[0]) == camera,
              (camera, camera_of(after[0])))


def rects():
    return [place(c) for c in cells()]


def report_dock():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if "Report" in d.windowTitle():
            return d
    return None


def status():
    bar = FreeCADGui.getMainWindow().statusBar()
    return " | ".join(w.text() for w in bar.findChildren(QtWidgets.QLabel)
                      if w.isVisible() and w.text())


def side_by_side():
    return two()


def stacked():
    """back to two views one over the other"""
    while len(cells()) > 1:
        activate(cells()[0])
        FreeCADGui.runCommand("Std_ViewSplitClose")
        settle()
    activate(cells()[0])
    FreeCADGui.runCommand("Std_ViewSplitDown")
    settle(0.8)
    return sorted(cells(), key=lambda c: place(c).top())


def into(src, top_right, dst, depth, horiz):
    """drag from `src`'s handle to `depth` pixels inside `dst`, measured from
    the border the two share, along the axis"""
    z = zone(src, top_right)
    start = z.mapToGlobal(z.rect().center())
    d = place(dst)
    s = place(src)
    if horiz:
        x = d.right() - depth if d.left() < s.left() else d.left() + depth
        target = area().mapToGlobal(QtCore.QPoint(x, d.top() + d.height() // 2))
        # the other way a little, inward, so the cursor leaves by the side meant
        return Drag(z).to(target.x() - start.x(), 12 if top_right else -12)
    y = d.bottom() - depth if d.top() < s.top() else d.top() + depth
    target = area().mapToGlobal(QtCore.QPoint(d.left() + d.width() // 2, y))
    return Drag(z).to(-12 if top_right else 12, target.y() - start.y())


def outward_case(name, arrange, src_i, top_right, dst_i, horiz, want_side):
    views_ = arrange()
    if not check("%s: two views" % name, len(cells()) == 2, show(rects())):
        return
    src, dst = views_[src_i], views_[dst_i]
    src_place, dst_place = place(src), place(dst)
    src_view = activate(src)
    camera = camera_of(src_view) if src_view else None
    depth = (dst_place.width() if horiz else dst_place.height()) // 2
    drag = into(src, top_right, dst, depth, horiz)
    op, fr, kinds = frames()
    ok = check("%s: in the neighbour, a split of it is shown, the new view on the %s" % (
        name, want_side), op == "split" and frame_side(fr, kinds) == want_side
        and len(fr) == 2 and near(fr[0].united(fr[1]), dst_place, 1),
        (op, kinds, show(fr), show([dst_place])))
    if ok:
        cursor = area().mapFromGlobal(drag.last)
        border = (fr[1].left() if want_side == "right" else fr[1].right()) if horiz else \
            (fr[1].top() if want_side == "bottom" else fr[1].bottom())
        at = cursor.x() if horiz else cursor.y()
        check("%s: ... the border under the cursor" % name, abs(border - at) <= BORDER + 2,
              (border, at))
    drag.release()
    check("%s: released, three views, the view dragged from where it was" % name,
          len(cells()) == 3 and any(near(place(c), src_place, 1) for c in cells()),
          (show(rects()), show([src_place])))
    if camera is not None and len(cells()) == 3:
        between = [c for c in cells() if not near(place(c), src_place, 1)]
        between.sort(key=lambda c: abs((place(c).center() - src_place.center()).manhattanLength()))
        v = activate(between[0])
        check("%s: ... the new view, next to it, a copy of the view dragged from" % name,
              v is not None and camera_of(v) == camera,
              (camera, camera_of(v) if v else None))


def run():
    FreeCAD.Console.AttachObserver(listen)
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
                     show(rects()) if area() else None):
            return
        views()[0].viewIsometric()

        # the user's case, and its mirrors
        outward_case("right view, bottom-left handle left", side_by_side, 1, False, 0, True,
                     "right")
        outward_case("left view, top-right handle right", side_by_side, 0, True, 1, True,
                     "left")
        outward_case("bottom view, top-right handle up", stacked, 1, True, 0, False,
                     "bottom")
        outward_case("top view, bottom-left handle down", stacked, 0, False, 1, False,
                     "top")

        # past the neighbour's minimum: its close
        left, right = two()
        left_place = place(left)
        drag = into(right, False, left, left_place.width() - LEAST // 3, True)
        op, fr, kinds = frames()
        drag.release()
        check("past the neighbour's minimum: its close is shown, and released, one view",
              op == "join" and kinds == ["kept", "going"] and len(cells()) == 1,
              (op, kinds, show(rects())))

        # out, Escape: nothing made
        left, right = two()
        drag = into(right, False, left, place(left).width() // 2, True)
        shown = frames()[0]
        QtWidgets.QApplication.sendEvent(
            QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow(),
            QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        settle()
        drag.release()
        check("out and Escape: nothing made", shown == "split" and len(cells()) == 2,
              (shown, show(rects())))

        # out and back inside: the neighbour is not split
        left, right = two()
        left_place = place(left)
        drag = into(right, False, left, place(left).width() // 2, True)
        shown = frames()[0]
        drag.to(30, -12)
        drag.release()
        check("out and back inside: the neighbour is not split",
              shown == "split" and any(near(place(c), left_place, 1) for c in cells()),
              (shown, show(rects()), show([left_place])))

        # a neighbour split itself: the view under the cursor is carved
        left, right = two()
        activate(right)
        FreeCADGui.runCommand("Std_ViewSplitDown")
        settle(0.8)
        if check("nested: the left view, the right side split top and bottom",
                 len(cells()) == 3, show(rects())):
            left = min(cells(), key=lambda c: place(c).left())
            upper = min([c for c in cells() if c is not left], key=lambda c: place(c).top())
            upper_place = place(upper)
            z = zone(left, True)
            start = z.mapToGlobal(z.rect().center())
            target = area().mapToGlobal(QtCore.QPoint(upper_place.left() + 260,
                                                      upper_place.top() + 40))
            drag = Drag(z).to(target.x() - start.x(), target.y() - start.y())
            op, fr, kinds = frames()
            drag.release()
            check("nested: the left view's top-right handle dragged into the top-right view "
                  "carves the new view out of that one",
                  op == "split" and frame_side(fr, kinds) == "left"
                  and len(fr) == 2 and near(fr[0].united(fr[1]), upper_place, 1)
                  and len(cells()) == 4, (op, kinds, show(fr), show(rects())))

        # a neighbour too small to split: refused, in the status bar only
        left, right = two()
        report = report_dock()
        if report is not None:
            report.hide()
        OPEN_VIEW.SetInt("MinimumCellSize", place(left).width() * 2 // 3)
        settle()
        n = len(HEARD)
        drag = into(right, False, left, place(left).width() // 4, True)
        op = frames()[0]
        cursor = zone(right, False).cursor().shape()
        bar = status()
        drag.release()
        check("a neighbour too small to split: the forbidden cursor and the reason in the "
              "status bar, nothing in the report view; released, nothing made",
              op == "" and cursor == Qt.ForbiddenCursor and "too small to split" in bar
              and len(HEARD) == n and len(cells()) == 2
              and (report is None or not report.isVisible()),
              (op, str(cursor), bar, HEARD[n:], show(rects())))
        OPEN_VIEW.SetInt("MinimumCellSize", LEAST)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.Console.DetachObserver(listen)
        try:
            OPEN_VIEW.RemInt("MinimumCellSize")
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
