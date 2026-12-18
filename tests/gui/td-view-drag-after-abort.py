# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view dragged after another view's drag was aborted moves as far as it is dragged (674).

Qt keeps where each item it moves stood when its move began, from the first move to
the release, which is where it forgets them; Gui::DragAbort takes an aborted drag's
release, so after Esc Qt went on keeping the aborted item's place, never added the
next item it was asked to move, and moved that one from (0, 0) -- found for a section
line's end mark (669); a view's drag aborted (QGIView::abortDrag) is the same.

A page with two views of a box, side by side. The left view dragged and the drag
aborted with Esc: it is back where it was. Then the right view dragged 30 mm right --
the same drag moving it 10 mm right first, with no abort before it, to show the drag
itself does what it says.
Claims: the right view moved 30 mm right, give or take 1, and not up or down; the
left view did not move.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
import shiboken6

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ViewDragAfterAbort"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(s):
    end = time.time() + s
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def mouse(kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = page_view().viewport()
    QtWidgets.QApplication.sendEvent(vp, QtGui.QMouseEvent(
        kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)), button, buttons,
        QtCore.Qt.NoModifier))


def press_move(start, end, steps=8):
    mouse(QtCore.QEvent.MouseMove, start)
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    pump(0.05)
    for k in range(1, steps + 1):
        p = QtCore.QPoint(start.x() + (end.x() - start.x()) * k // steps,
                          start.y() + (end.y() - start.y()) * k // steps)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        pump(0.05)
    pump(0.3)


def release(at):
    mouse(QtCore.QEvent.MouseButtonRelease, at, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(1.5)


UT = QtWidgets.QGraphicsItem.UserType


def view_item(obj):
    """the part view's Qt item, by where the object says it is"""
    want = QtCore.QPointF(obj.X.Value * 10.0, -obj.Y.Value * 10.0)
    best = None
    for it in page_view().scene().items():
        if it.type() != UT + 102:
            continue
        d = it.scenePos() - want
        dist = abs(d.x()) + abs(d.y())
        if dist < 1.0 and (best is None or best[0] > dist):
            best = (dist, it)
    return best[1] if best else None


def press_point(item):
    """a viewport point where a press goes to the view itself (its frame), not to an
    edge in it: the page view's own hit test, the topmost selectable item"""
    gv = page_view()
    r = item.sceneBoundingRect()
    ptr = shiboken6.getCppPointer(item)[0]
    n = 24
    for i in range(1, n):
        for p in (QtCore.QPointF(r.left() + r.width() * i / n, r.top() + 4.0),
                  QtCore.QPointF(r.left() + 4.0, r.top() + r.height() * i / n)):
            for hit in gv.items(gv.mapFromScene(p)):
                if hit.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                    if shiboken6.getCppPointer(hit)[0] == ptr:
                        return gv.mapFromScene(p)
                    break
    return None


def port(x, y):
    """page mm from the sheet's bottom left, in the viewport"""
    return page_view().mapFromScene(QtCore.QPointF(x * 10.0, -y * 10.0))


def run():
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    views = []
    for name, x in (("Left", 90.0), ("Right", 200.0)):
        v = d.addObject("TechDraw::DrawViewPart", name)
        page.addView(v)
        v.Source = [box]
        v.Direction = FreeCAD.Vector(0, 0, 1)
        v.X, v.Y = x, 120.0
        views.append(v)
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    # frames shown: a press on a view's frame is a press on the view
    FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = True
    pump(1.0)
    gv = page_view()
    gv.resetTransform()
    gv.fitInView(QtCore.QRectF(0, -2100, 2970, 2100), QtCore.Qt.KeepAspectRatio)
    pump(1.0)
    left, right = views
    l0 = (left.X.Value, left.Y.Value)
    r0 = (right.X.Value, right.Y.Value)

    # first, no abort before it: the right view dragged 10 mm right -- what a drag
    # does here
    start = press_point(view_item(right))
    to = QtCore.QPoint(start.x() + (port(10.0, 0).x() - port(0, 0).x()), start.y())
    press_move(start, to)
    release(to)
    note("INFO with no abort before it, the right view moved by (%.2f, %.2f) mm" % (
        right.X.Value - r0[0], right.Y.Value - r0[1]))
    check("with no abort before it, a drag of the right view moves it 10 mm right",
          abs(right.X.Value - r0[0] - 10.0) <= 1.0, round(right.X.Value - r0[0], 2))
    r0 = (right.X.Value, right.Y.Value)
    FreeCADGui.Selection.clearSelection()
    pump(0.5)

    # the left view: a drag aborted with Esc; pressed on its box's edge (the box's
    # 10 mm square drawn round its middle: its top edge 5 mm above)
    start = press_point(view_item(left))
    to = QtCore.QPoint(start.x() + 60, start.y() + 40)
    press_move(start, to)
    QtWidgets.QApplication.sendEvent(page_view().viewport(), QtGui.QKeyEvent(
        QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    pump(0.3)
    release(to)
    check("the left view's drag aborted with Esc: it is back where it was",
          abs(left.X.Value - l0[0]) < 0.01 and abs(left.Y.Value - l0[1]) < 0.01,
          (round(left.X.Value, 2), round(left.Y.Value, 2)))

    # the right view dragged 30 mm right
    start = press_point(view_item(right))
    to = QtCore.QPoint(start.x() + (port(30.0, 0).x() - port(0, 0).x()), start.y())
    press_move(start, to)
    release(to)
    dx, dy = right.X.Value - r0[0], right.Y.Value - r0[1]
    note("INFO the right view moved by (%.2f, %.2f) mm" % (dx, dy))
    check("then the right view dragged 30 mm right: it moved 30 mm right, within 1",
          abs(dx - 30.0) <= 1.0, round(dx, 2))
    check("... and not up or down", abs(dy) <= 1.0, round(dy, 2))
    check("the left view stayed", abs(left.X.Value - l0[0]) < 0.01
          and abs(left.Y.Value - l0[1]) < 0.01, (round(left.X.Value, 2), round(left.Y.Value, 2)))


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, go)
