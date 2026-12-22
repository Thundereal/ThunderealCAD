# SPDX-License-Identifier: LGPL-2.1-or-later
"""A corner handle dragged past where its view would keep the minimum cell
size closes that view (register 419).

The user (2026-12-12), two views side by side: "I want the both handle of
the right split view to be able to close itself if dragged such that the
resize will make the view smaller than the minimum size. In other word,
the left bottom handle if dragged all the way to right, and left top
handle dragged to bottom." -- "Similar rule shall be able to close the
left split view if drag its handle as well". Their choices: shown as the
border's close is, red and crossed out, the view beside it taking its
room; dragged back, a split again; a view too small to split says so
first and closes past the same point; no undo, as a border's close.

Claims, two views side by side, the minimum 200:
  - the right view's bottom-left handle dragged all the way right, and its
    top-right handle dragged all the way down; the left view's top-right
    handle dragged all the way left, and its bottom-left handle dragged all
    the way up: while past the point, the frames say "close", one frame,
    over the dragged view, going; released, that view is closed and the
    other takes the area with its camera as it was;
  - past the point and dragged back: a split shown again, and released, a
    split made;
  - past the point, Escape: nothing closed;
  - three views, the right one split top and bottom: the bottom one's
    top-right handle dragged down closes it, the top one taking its room;
  - one view alone: dragged all the way, a split at the minimum, never a
    close;
  - a view too small to split: a short drag refuses and says why in the
    status bar only -- the report view stays closed, the view where it was
    under the cursor -- dragged on past the point, the close is shown, and
    released, the view is closed; released refused, nothing is said in the
    report view either (the user: a drag says it in the status bar only; a
    warning mid-drag opened the report view and took the drag away).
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
DOC = "CornerCloses"
Qt = QtCore.Qt
BORDER = 3
LEAST = 200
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

        # one view alone: never a close
        cell = cells()[0]
        drag = Drag(zone(cell, False)).to(*past(cell, False, True))
        op, fr, kinds = frames()
        check("one view alone, dragged all the way: a split, not a close",
              op == "split" and kinds[:1] != ["going"], (op, kinds))
        drag.release()
        check("... released, a split made", len(cells()) == 2, show(rects()))

        # the four handles the user named
        close_case("the right view's bottom-left handle, dragged right", "right", False, True)
        close_case("the right view's top-right handle, dragged down", "right", True, False)
        close_case("the left view's top-right handle, dragged left", "left", True, True)
        close_case("the left view's bottom-left handle, dragged up", "left", False, False)

        # dragged back: a split again
        left, right = two()
        drag = Drag(zone(right, False)).to(*past(right, False, True))
        shown = frames()[0]
        drag.to(place(right).width() // 2, -12)
        op, fr, kinds = frames()
        check("past the point and dragged back: a split shown again",
              shown == "close" and op == "split", (shown, op, kinds))
        drag.release()
        check("... released, a split made", len(cells()) == 3, show(rects()))

        # Escape: nothing closed
        left, right = two()
        drag = Drag(zone(right, False)).to(*past(right, False, True))
        shown = frames()[0]
        QtWidgets.QApplication.sendEvent(
            QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow(),
            QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        settle()
        drag.release()
        check("past the point, Escape: nothing closed", shown == "close" and len(cells()) == 2,
              (shown, show(rects())))

        # three views: the right one split top and bottom
        left, right = two()
        activate(right)
        FreeCADGui.runCommand("Std_ViewSplitDown")
        settle(0.8)
        if check("three views: the left one, the right one split top and bottom",
                 len(cells()) == 3, show(rects())):
            lower = max(cells(), key=lambda c: (place(c).left(), place(c).top()))
            upper_place = [place(c) for c in cells() if place(c).left() == place(lower).left()
                           and c is not lower][0]
            drag = Drag(zone(lower, True)).to(*past(lower, True, False))
            op = frames()[0]
            drag.release()
            check("nested: the bottom one's top-right handle dragged down closes it, the top "
                  "one taking its room", op == "close" and len(cells()) == 2
                  and any(place(c).height() > upper_place.height() + 50 for c in cells()),
                  (op, show(rects())))

        # a view too small to split: refused first, then the close -- the
        # refusal in the status bar only, the report view not opened, so the
        # cell stays where it is under the cursor and the drag goes on
        left, right = two()
        report = report_dock()
        if report is not None:
            report.hide()
        least = place(right).width() * 2 // 3
        OPEN_VIEW.SetInt("MinimumCellSize", least)
        settle()
        before = place(right)
        n = len(HEARD)
        drag = Drag(zone(right, False)).to(60, -12)
        first = frames()[0]
        bar = status()
        still = place(right)
        drag.to(place(right).width() - least // 3, -12)
        op, fr, kinds = frames()
        drag.release()
        check("too small to split: a short drag refuses and says why in the status bar only, "
              "the report view stays closed and the view where it was, and past the point the "
              "close is shown; released, the view is closed",
              first == "" and "too small to split" in bar and len(HEARD) == n
              and (report is None or not report.isVisible()) and still == before
              and op == "close" and len(cells()) == 1,
              (first, bar, HEARD[n:], report.isVisible() if report else None,
               show([before, still]), op, show(rects())))
        # released refused: nothing in the report view then either
        left, right = two()
        n = len(HEARD)
        drag = Drag(zone(right, False)).to(60, -12)
        drag.release()
        check("too small to split, released refused: nothing split, nothing said in the report "
              "view", len(cells()) == 2 and len(HEARD) == n, (show(rects()), HEARD[n:]))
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
