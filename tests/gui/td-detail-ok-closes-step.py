# SPDX-License-Identifier: LGPL-2.1-or-later
"""After OK in the Detail View panel no step of its stays open; what follows makes its own (676).

The panel is shown edit-like, and its "Create Detail View" step was still the active
one after OK (FreeCAD.getActiveTransaction(), seen auditing every TechDraw panel's OK
for 668's cause): whatever the user did next went into it -- no undo step of its own,
and an Undo of it took the detail away too.

A box's top view on a page, frames shown; the view selected and Detail View run, its
panel's OK pressed. Claims: no step is active after OK; the new detail then dragged on
the page makes a step of its own, "Drag view"; Undo takes only that: the detail is
back where it was, and still there.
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
DOC = "DetailOkCloses"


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
        if it.type() not in (UT + 101, UT + 102, UT + 110, UT + 113, UT + 120):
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
    d.UndoMode = 1
    box = d.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.X, v.Y = 80.0, 130.0
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = True
    pump(1.0)
    gv = page_view()
    gv.resetTransform()
    gv.fitInView(QtCore.QRectF(0, -2100, 2970, 2100), QtCore.Qt.KeepAspectRatio)
    pump(1.0)
    if FreeCAD.getActiveTransaction():
        FreeCAD.closeActiveTransaction()

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(d.Name, v.Name)
    FreeCADGui.runCommand("TechDraw_DetailView")
    pump(2.5)
    pressed = False
    for bb in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = bb.button(QtWidgets.QDialogButtonBox.Ok)
        if bb.isVisible() and b and b.isEnabled():
            b.click()
            pressed = True
            break
    pump(2.0)
    details = [o for o in d.Objects if o.TypeId == "TechDraw::DrawViewDetail"]
    if not check("Detail View, OK: a detail made", pressed and len(details) == 1,
                 (pressed, len(details))):
        return
    det = details[0]
    active = FreeCAD.getActiveTransaction()
    check("after OK no step is active", not active, active)
    if active:
        # what the user does next goes into it: shown, then the rest as it comes
        note("INFO the step left open: %r" % (active,))
    det.X, det.Y = 200.0, 130.0
    d.recompute()
    pump(1.5)
    FreeCADGui.Selection.clearSelection()
    pump(0.5)
    x0 = det.X.Value
    undo0 = list(d.UndoNames)
    note("INFO the undo list before the drag: %s" % undo0[:3])
    item = view_item(det)
    start = press_point(item) if item is not None else None
    if not check("the detail's frame on the page, where a press takes it", start is not None):
        return
    to = QtCore.QPoint(start.x() + (port(20.0, 0).x() - port(0, 0).x()), start.y())
    press_move(start, to)
    release(to)
    after = list(d.UndoNames)
    note("INFO the undo list after the drag: %s; the detail's X %.2f" % (after[:3], det.X.Value))
    check("the detail dragged 20 mm right: it moved", abs(det.X.Value - x0 - 20.0) <= 1.0,
          round(det.X.Value - x0, 2))
    check("the drag is a step of its own, Drag view", len(after) == len(undo0) + 1
          and after[0] == "Drag view", after[:3])
    d.undo()
    pump(1.0)
    still = [o for o in d.Objects if o.TypeId == "TechDraw::DrawViewDetail"]
    check("Undo takes only the drag: the detail back where it was, and still there",
          len(still) == 1 and abs(det.X.Value - x0) < 0.01,
          (len(still), round(det.X.Value, 2) if still else None))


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
