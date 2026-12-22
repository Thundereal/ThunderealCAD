# SPDX-License-Identifier: LGPL-2.1-or-later
"""A corner handle's outward drag acts on the neighbour only (register 443).

The user (2026-12-12): "the handle can be dragged passing the immediate
neighbouring view and create a split in the view next to it. it shouldn't".
Their choice for the pointer past a neighbouring column: "Close the column",
as past a single neighbour; the view after it is never touched.

Claims, the minimum 120:
  - three columns, the middle one split top and bottom: the left view's
    top-right handle dragged past the middle column into the right view's
    middle: the frames say "join", the left view kept and both views of the
    middle column going, nothing fresh; released, the right view is as it
    was;
  - the same, dragged on to near the right view's far edge: the same;
  - the left view and a column of two: dragged into the column with room,
    a new view is carved from the view under the pointer, as before (429);
  - the left view and, on the right, one view over a row of two: dragged
    into the row's far view, past the view that touches the border: no new
    view is carved from the far view; the whole right side closes.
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
DOC = "DragStaysWithNeighbour"
Qt = QtCore.Qt
BORDER = 3
LEAST = 120
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HEARD = []


def listen(notifier, message, level):
    if "too small to split" in message:
        HEARD.append(message)


def note(msg):
    with open(RESULT, "a") as f:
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


def hints():
    for w in FreeCADGui.getMainWindow().statusBar().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::InputHintWidget":
            doc = QtGui.QTextDocument()
            doc.setHtml(w.property("text") or "")
            return " ".join(doc.toPlainText().split())
    return ""


def down_to_one():
    while len(cells()) > 1:
        activate(cells()[0])
        FreeCADGui.runCommand("Std_ViewSplitClose")
        settle()


def column_layout():
    """the left view, and on the right a column of two"""
    left, right = two()
    activate(right)
    FreeCADGui.runCommand("Std_ViewSplitDown")
    settle(0.8)
    left = min(cells(), key=lambda c: place(c).left())
    col = sorted([c for c in cells() if c is not left], key=lambda c: place(c).top())
    return left, col


def row_layout():
    """one view on top, and below it a row of two"""
    down_to_one()
    activate(cells()[0])
    FreeCADGui.runCommand("Std_ViewSplitDown")
    settle(0.8)
    bottom = max(cells(), key=lambda c: place(c).top())
    activate(bottom)
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(0.8)
    top = min(cells(), key=lambda c: place(c).top())
    row = sorted([c for c in cells() if c is not top], key=lambda c: place(c).left())
    return top, row


def drag_to(z, point):
    start = z.mapToGlobal(z.rect().center())
    target = area().mapToGlobal(point)
    return Drag(z).to(target.x() - start.x(), target.y() - start.y())


def three_columns():
    """three columns, the middle one split top and bottom"""
    left, right = two()
    activate(right)
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(0.8)
    mid = sorted(cells(), key=lambda c: place(c).left())[1]
    activate(mid)
    FreeCADGui.runCommand("Std_ViewSplitDown")
    settle(0.8)
    left = min(cells(), key=lambda c: place(c).left())
    far = max(cells(), key=lambda c: place(c).left())
    middle = sorted([c for c in cells() if c is not left and c is not far],
                    key=lambda c: place(c).top())
    return left, middle, far


def past_column(name, x_of_far):
    left, middle, far = three_columns()
    if not check("%s: three columns, the middle one split" % name, len(cells()) == 4,
                 show(rects())):
        return
    fp = place(far)
    m = place(middle[0])
    drag = drag_to(zone(left, True), QtCore.QPoint(x_of_far(fp), m.top() + 40))
    op, fr, kinds = frames()
    drag.release()
    check("%s: the middle column closes, nothing carved from the right view; released, the "
          "right view as it was" % name,
          op == "join" and kinds == ["kept", "going", "going"] and len(cells()) == 2
          and any(near(place(c), fp, 1) for c in cells()),
          (op, kinds, show(fr), show(rects()), show([fp])))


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

        past_column("into the right view's middle", lambda r: r.center().x())
        past_column("near the right view's far edge", lambda r: r.right() - 10)

        # into a column with room: carved from the view under the pointer
        left, col = column_layout()
        if check("the left view and a column of two", len(cells()) == 3, show(rects())):
            c = place(col[0])
            drag = drag_to(zone(left, True), QtCore.QPoint(c.left() + 150, c.top() + 40))
            op, fr, kinds = frames()
            drag.release()
            fresh = [r for r, k in zip(fr, kinds) if k == "fresh"]
            check("into the column with room: a new view carved from the top view of the "
                  "column, beside the border", op == "split" and len(fresh) == 1
                  and c.contains(fresh[0].center()) and len(cells()) == 4,
                  (op, kinds, show(fr), show([c]), show(rects())))

        # one view over a row of two on the right; the row's far view
        left, col = column_layout()
        activate(col[1])
        FreeCADGui.runCommand("Std_ViewSplitRight")
        settle(0.8)
        if check("the left view and, on the right, one view over a row of two",
                 len(cells()) == 4, show(rects())):
            left = min(cells(), key=lambda c: place(c).left())
            row = sorted([c for c in cells() if place(c).top() > place(left).top() + 50],
                         key=lambda c: place(c).left())
            far = place(row[-1])
            drag = drag_to(zone(left, True), QtCore.QPoint(far.center().x(), far.center().y()))
            op, fr, kinds = frames()
            fresh = [r for r, k in zip(fr, kinds) if k == "fresh"]
            drag.release()
            check("into the row's far view: nothing carved from it, the whole right side "
                  "closes", op == "join" and not fresh and kinds.count("going") == 3
                  and len(cells()) == 1,
                  (op, kinds, show(fr), show([far]), show(rects())))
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
