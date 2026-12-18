"""The view area fits a small screen: no scroll bars on the MDI area, no view
cut off, and a tiled window still keeps a least size (register 492).

mini (489, a page cell on a 1280 x 720 screen): the MDI area kept scroll bars
and clipped the bottom cell. Every MDIView asked for 400 x 300 as its least
size, the view area too, and QMdiArea keeps a maximized sub-window at its
child's least and scrolls the rest: 1280 x 720 with the usual docks leaves
the area under 300 high (282 here), so the area always scrolled there and
the bottom 20 to 40 pixels were cut off.

Claims, a box's 3D view split in two cells, one above the other, the main
window 1280 wide:
  - at 1000 high, split: no scroll bar, both cells inside the area;
  - with room, the border between them dragged to leave the bottom cell
    5 under the minimum cell size: the drag stops there, the bottom cell
    keeps the minimum and both cells stay (the minimum still rules a border
    drag; a cell shares less only when the window is smaller than the
    split needs);
  - at 720 high: no scroll bar, the sub-window no taller than the area,
    both cells inside it;
  - grown to 1000 and shrunk to 720 again: the same;
  - the area as sub-windows, this one tiled (not maximized): the view asks
    a least of 200 x 150 and the sub-window holds it -- a tiled window does
    not collapse to its title bar (a guard: 400 x 300 before).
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
DOC = "SmallScreen492"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def mdi():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)


def area():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if shiboken6.isValid(w) and w.metaObject().className() == "Gui::ViewArea" \
                and w.isVisible():
            return w
    return None


def cells():
    res = []
    for button in area().findChildren(QtWidgets.QWidget, "ViewAreaMenuButton"):
        cell = button.parentWidget()
        if cell is not None and cell.isVisible():
            res.append(cell)
    return res


def send(widget, kind, where, button, buttons):
    local = widget.mapFromGlobal(where)
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(local), QtCore.QPointF(where), button, buttons,
                           QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


def border():
    """the border between the two cells: the widest splitter handle shown"""
    res = [h for h in area().findChildren(QtWidgets.QSplitterHandle)
           if h.isVisible() and h.width() > 0 and h.height() > 0]
    res.sort(key=lambda h: -h.width())
    return res[0] if res else None


def drag_border(dy):
    handle = border()
    start = handle.mapToGlobal(handle.rect().center())
    end = start + QtCore.QPoint(0, dy)
    send(handle, QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton,
         QtCore.Qt.LeftButton)
    for i in range(1, 6):
        send(handle, QtCore.QEvent.MouseMove, start + QtCore.QPoint(0, dy * i // 5),
             QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        settle(0.1)
    send(handle, QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton,
         QtCore.Qt.NoButton)
    settle(0.6)


def fits(tag):
    m = mdi()
    vp = m.viewport()
    sub = m.activeSubWindow()
    bars = (m.horizontalScrollBar().isVisible(), m.verticalScrollBar().isVisible())
    rects = [QtCore.QRect(c.mapTo(vp, QtCore.QPoint(0, 0)), c.size()) for c in cells()]
    inside = all(vp.rect().contains(r) for r in rects)
    detail = "viewport %dx%d, bars %s, sub-window %dx%d, cells %s" % (
        vp.width(), vp.height(), bars, sub.width(), sub.height(),
        ["%d,%d %dx%d" % (r.x(), r.y(), r.width(), r.height()) for r in rects])
    check("%s: no scroll bar on the MDI area" % tag, bars == (False, False), detail)
    check("%s: the sub-window no larger than the area" % tag,
          sub.height() <= vp.height() and sub.width() <= vp.width(), detail)
    check("%s: two cells, both inside the area" % tag, len(rects) == 2 and inside, detail)


def run():
    mw = FreeCADGui.getMainWindow()
    mode = mdi().viewMode()
    try:
        import Part  # noqa: F401

        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(1.0)
        mw.showNormal()
        mw.resize(1280, 1000)
        settle(1.0)
        FreeCADGui.runCommand("Std_ViewSplitDown")
        settle(1.5)
        fits("at 1280 x 1000, split")
        least = int(FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
                    .GetInt("MinimumCellSize", 200))
        bottom = max(cells(), key=lambda c: c.mapTo(area(), QtCore.QPoint(0, 0)).y())
        before = bottom.height()
        drag_border(before - (least - 5))
        heights = sorted(c.height() for c in cells())
        check("with room, the border dragged to leave the bottom cell %d: it stops at %d"
              % (least - 5, least),
              len(heights) == 2 and bottom.height() >= least - 1,
              "bottom cell %d before, %d after; cells %s" % (before, bottom.height(), heights))
        mw.resize(1280, 720)
        settle(1.0)
        fits("at 1280 x 720")
        mw.resize(1280, 1000)
        settle(1.0)
        fits("grown to 1000")
        mw.resize(1280, 720)
        settle(1.0)
        fits("shrunk to 720 again")

        m = mdi()
        m.setViewMode(QtWidgets.QMdiArea.SubWindowView)
        settle(0.5)
        sub = m.activeSubWindow()
        sub.showNormal()
        settle(0.5)
        inner = sub.widget()
        least, sub_least = inner.minimumSizeHint(), sub.minimumSizeHint()
        # the least a mouse resize and the tiling go by: the sub-window's
        # hint, which takes the view's (a resize() from code is not held to it)
        check("tiled: the view asks a least of 200 x 150, and the sub-window holds it",
              not sub.isMaximized() and least.width() >= 200 and least.height() >= 150
              and sub_least.width() >= least.width() and sub_least.height() >= least.height(),
              "maximized %s, the view's least %s, the sub-window's %s" % (
                  sub.isMaximized(), least.toTuple(), sub_least.toTuple()))
        sub.showMaximized()
        settle(0.3)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            mdi().setViewMode(mode)
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, mw.close)


QtCore.QTimer.singleShot(2000, run)
