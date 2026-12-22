# SPDX-License-Identifier: LGPL-2.1-or-later
"""While a corner handle is dragged, the status bar says what letting go
will do, and the cursor shows it (register 433).

The user (2026-12-12), choosing from a list of ways to make the split drag
more intuitive: "Status-bar hint while dragging" -- the status bar says
what letting go will do ('Release to split this view' / 'to add a view
here' / 'to close <view>') and that Esc cancels -- and "Cursor shows the
action" -- a left-right or up-down split cursor while splitting, a
distinct close cursor past the minimum, the forbidden cursor when refused.
The hints go to the status bar's hint area only (their rule for a drag:
never the report view, never a pop-up).

Claims, the minimum 120, two views side by side:
  - just pressed, nothing yet: the crosshair, and a hint to drag into the
    view to split it or into the view beside to add one, Esc to cancel;
  - the right view's bottom-left handle dragged right: the left-right
    split cursor, "split this view";
  - on past the minimum: the close cursor (a drawn one), "close" and the
    view's name;
  - dragged left into the left view: the split cursor, "add a view";
  - on past the left view's minimum: the close cursor, "close" and that
    view's name;
  - Escape: the crosshair, and the hint area as it was before the drag;
  - one over the other, the bottom view's top-right handle dragged down:
    the up-down split cursor;
  - a view too small to split: the forbidden cursor, the hint says nothing
    is made; released, the hint area as it was before.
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
DOC = "CornerHints"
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


def hints():
    """the status bar's hint area, by its class (the status bar names its
    items its own way)"""
    for w in FreeCADGui.getMainWindow().statusBar().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::InputHintWidget":
            return w.property("text")
    return None


def plain(html):
    doc = QtGui.QTextDocument()
    doc.setHtml(html or "")
    return " ".join(doc.toPlainText().split())


def cursor_of(cell, top_right):
    return zone(cell, top_right).cursor().shape()


def escape():
    QtWidgets.QApplication.sendEvent(
        QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow(),
        QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    settle()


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

        left, right = two()
        before = hints()
        check("the status bar has a hint area", before is not None, before)
        z = zone(right, False)
        drag = Drag(z).to(2, -2)
        said = plain(hints())
        check("just pressed: the crosshair, a hint to drag, Esc to cancel",
              z.cursor().shape() == Qt.CrossCursor and "split" in said
              and "add a view" in said and "cancel" in said, (str(z.cursor().shape()), said))
        drag.to(200, -12)
        said = plain(hints())
        check("dragged into the view: the left-right split cursor, 'split this view'",
              z.cursor().shape() == Qt.SplitHCursor and "split this view" in said
              and "cancel" in said, (str(z.cursor().shape()), said))
        drag.to(place(right).width() - LEAST // 3, -12)
        said = plain(hints())
        check("on past the minimum: the close cursor, 'close' and the view's name",
              frames()[0] == "close" and z.cursor().shape() == Qt.BitmapCursor
              and "close" in said and DOC in said, (str(z.cursor().shape()), said))
        drag.to(-(place(left).width() // 2), -12)
        said = plain(hints())
        check("dragged into the left view: the split cursor, 'add a view'",
              frames()[0] == "split" and z.cursor().shape() == Qt.SplitHCursor
              and "add a view" in said, (frames()[0], str(z.cursor().shape()), said))
        drag.to(-(place(left).width() - 20), -12)
        said = plain(hints())
        check("on past the left view's minimum: the close cursor, 'close' and its name",
              frames()[0] == "join" and z.cursor().shape() == Qt.BitmapCursor
              and "close" in said and DOC in said, (frames()[0], str(z.cursor().shape()), said))
        escape()
        drag.release()
        check("Escape: the crosshair, the hint area as before the drag",
              z.cursor().shape() == Qt.CrossCursor and hints() == before and len(cells()) == 2,
              (str(z.cursor().shape()), plain(hints()), plain(before)))

        # one over the other: the up-down split cursor
        while len(cells()) > 1:
            activate(cells()[0])
            FreeCADGui.runCommand("Std_ViewSplitClose")
            settle()
        activate(cells()[0])
        FreeCADGui.runCommand("Std_ViewSplitDown")
        settle(0.8)
        lower = max(cells(), key=lambda c: place(c).top())
        z = zone(lower, True)
        drag = Drag(z).to(-12, 140)
        shape = z.cursor().shape()
        said = plain(hints())
        escape()
        drag.release()
        check("one over the other, dragged down into the view: the up-down split cursor",
              shape == Qt.SplitVCursor and "split this view" in said, (str(shape), said))

        # too small to split
        left, right = two()
        before = hints()
        OPEN_VIEW.SetInt("MinimumCellSize", place(right).width() * 2 // 3)
        settle()
        z = zone(right, False)
        drag = Drag(z).to(60, -12)
        shape = z.cursor().shape()
        said = plain(hints())
        drag.release()
        check("too small to split: the forbidden cursor, the hint says nothing is made; "
              "released, the hint area as before", shape == Qt.ForbiddenCursor
              and "nothing" in said and hints() == before and len(cells()) == 2,
              (str(shape), said, plain(hints())))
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
