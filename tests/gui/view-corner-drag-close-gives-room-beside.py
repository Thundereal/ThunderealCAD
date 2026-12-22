# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view closed by a corner drag gives its room to one view only: the view
dragged from when it closes a neighbour, the view beside the handle when it
closes itself (register 434).

The user (2026-12-12): "when the handle is dragged to close any
neighbouring view, try only resize the view that owns the handle if
possible by extending to the closing view. when the drag closes its self,
then extend only the view just beside the handle if there is one. for
example, when drag left bottom handle right to close the view iteslf, try
extend only the view on its left." Until then the room of a view closed in
a row of three or more was shared by all the views left in the row.

Claims, the minimum 120, views A, B, C in a row (left to right, or top to
bottom):
  - B's bottom-left handle dragged right past B's minimum: B closes, A
    takes its room, C unchanged;
  - B's top-right handle dragged left: B closes, C takes its room, A
    unchanged;
  - one over the other, B's top-right handle dragged down: A (above) takes
    the room, C unchanged;
  - A's bottom-left handle dragged right (no view on its left): B takes
    the room, C unchanged;
  - C's bottom-left handle dragged left through B, past B's minimum: B
    closes, C takes its room, A unchanged; A's top-right handle dragged
    right through B: A takes it, C unchanged;
  - the left view and, on the right, two one over the other: the bottom
    right view's bottom-left handle dragged right, across its column,
    closes the whole column (since register 439, the user: "Its whole
    column"), the left view taking the area;
  - borders, the same rule (the user: "Border too; menu as today"): the
    border between A and B dragged right past B's minimum closes B, A takes
    its room, C unchanged; the border's right-click "Close left view" closes
    A, B takes its room, C unchanged. Close from a view's own menu, which
    has no side, shares the room as before (not claimed here).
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
DOC = "CornerGivesRoom"
Qt = QtCore.Qt
BORDER = 3
LEAST = 120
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


def row(command):
    """three views in a row: down to one, then the split command twice on
    the last view, so all three share one splitter"""
    while len(cells()) > 1:
        activate(cells()[0])
        FreeCADGui.runCommand("Std_ViewSplitClose")
        settle()
    for _ in range(2):
        last = max(cells(), key=lambda c: (place(c).left(), place(c).top()))
        activate(last)
        FreeCADGui.runCommand(command)
        settle(0.8)
    horiz = command == "Std_ViewSplitRight"
    return sorted(cells(), key=lambda c: place(c).left() if horiz else place(c).top())


def same(a, b):
    return near(a, b, 1)


def grew_into(r, before, gone):
    return same(r, before.united(gone))


def self_close(name, command, idx, top_right, heir_idx, other_idx):
    horiz = command == "Std_ViewSplitRight"
    views_ = row(command)
    if not check("%s: three views in a row" % name, len(views_) == 3, show(rects())):
        return
    places = [place(c) for c in views_]
    drag = Drag(zone(views_[idx], top_right)).to(*past(views_[idx], top_right, horiz))
    op = frames()[0]
    drag.release()
    after = rects()
    check("%s: closed, only the view beside the handle takes its room" % name,
          op == "close" and len(after) == 2
          and any(grew_into(r, places[heir_idx], places[idx]) for r in after)
          and any(same(r, places[other_idx]) for r in after),
          (op, show(places), show(after)))


def neighbour_close(name, src_idx, top_right, dst_idx, other_idx):
    views_ = row("Std_ViewSplitRight")
    if not check("%s: three views in a row" % name, len(views_) == 3, show(rects())):
        return
    places = [place(c) for c in views_]
    src, dst = views_[src_idx], views_[dst_idx]
    z = zone(src, top_right)
    start = z.mapToGlobal(z.rect().center())
    d = places[dst_idx]
    x = d.left() + 20 if d.left() < places[src_idx].left() else d.right() - 20
    target = area().mapToGlobal(QtCore.QPoint(x, d.top() + d.height() // 2))
    drag = Drag(z).to(target.x() - start.x(), 12 if top_right else -12)
    op = frames()[0]
    drag.release()
    after = rects()
    check("%s: the neighbour closed, only the view dragged from takes its room" % name,
          op == "join" and len(after) == 2
          and any(grew_into(r, places[src_idx], places[dst_idx]) for r in after)
          and any(same(r, places[other_idx]) for r in after),
          (op, show(places), show(after)))


def border_between(a, b):
    sp = a.parentWidget()
    while sp is not None and not isinstance(sp, QtWidgets.QSplitter):
        sp = sp.parentWidget()
    slot = b
    while slot is not None and slot.parentWidget() is not sp:
        slot = slot.parentWidget()
    return sp.handle(sp.indexOf(slot)) if sp is not None and slot is not None else None


def pick_from_menu(text):
    """the next popup menu: choose its action reading """
    def pick():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            QtCore.QTimer.singleShot(100, pick)
            return
        for act in menu.actions():
            if act.text() == text:
                menu.setActiveAction(act)
                QtWidgets.QApplication.sendEvent(
                    menu, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
                return
        menu.close()
    QtCore.QTimer.singleShot(300, pick)


def border_cases():
    views_ = row("Std_ViewSplitRight")
    if check("border drag: three views in a row", len(views_) == 3, show(rects())):
        places = [place(c) for c in views_]
        handle = border_between(views_[0], views_[1])
        drag = Drag(handle).to(places[1].width() - 20, 0)
        drag.release()
        after = rects()
        check("border drag: the border between A and B dragged past B's minimum closes B, A "
              "takes its room, C unchanged", len(after) == 2
              and any(grew_into(r, places[0], places[1]) for r in after)
              and any(same(r, places[2]) for r in after), (show(places), show(after)))
    views_ = row("Std_ViewSplitRight")
    if check("border menu: three views in a row", len(views_) == 3, show(rects())):
        places = [place(c) for c in views_]
        handle = border_between(views_[0], views_[1])
        pick_from_menu("Close left view")
        centre = handle.rect().center()
        QtWidgets.QApplication.sendEvent(handle, QtGui.QContextMenuEvent(
            QtGui.QContextMenuEvent.Mouse, centre, handle.mapToGlobal(centre)))
        settle(0.8)
        after = rects()
        check("border menu: Close left view on the border between A and B closes A, B takes "
              "its room, C unchanged", len(after) == 2
              and any(grew_into(r, places[1], places[0]) for r in after)
              and any(same(r, places[2]) for r in after), (show(places), show(after)))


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

        self_close("B's bottom-left handle right", "Std_ViewSplitRight", 1, False, 0, 2)
        self_close("B's top-right handle left", "Std_ViewSplitRight", 1, True, 2, 0)
        self_close("one over the other, B's top-right handle down", "Std_ViewSplitDown", 1,
                   True, 0, 2)
        self_close("A's bottom-left handle right, no view on its left", "Std_ViewSplitRight", 0,
                   False, 1, 2)
        neighbour_close("C's bottom-left handle left through B", 2, False, 1, 0)
        neighbour_close("A's top-right handle right through B", 0, True, 1, 2)
        border_cases()

        # nested: the left view cannot take the room of a view in the column
        left, right = two()
        activate(right)
        FreeCADGui.runCommand("Std_ViewSplitDown")
        settle(0.8)
        if check("nested: the left view, on the right two one over the other",
                 len(cells()) == 3, show(rects())):
            left = min(cells(), key=lambda c: place(c).left())
            column = sorted([c for c in cells() if c is not left], key=lambda c: place(c).top())
            places = [place(left)] + [place(c) for c in column]
            drag = Drag(zone(column[1], False)).to(*past(column[1], False, True))
            op = frames()[0]
            drag.release()
            after = rects()
            check("nested: dragged across its column, the bottom right view closes the whole "
                  "column, the left view taking the area (439)", op == "close"
                  and len(after) == 1
                  and same(after[0], places[0].united(places[1]).united(places[2])),
                  (op, show(places), show(after)))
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
