# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view's frame line takes a click on it at any zoom; an edge's pick band
decides only the near misses (register 683).

Since 602 an edge is picked within a band of screen pixels, and zoomed out
that band reaches past a small view's frame line: GuiTechdrawViewClickThrough
on Windows found every click on a projection group's frame line taken by the
view's edge, so the view could not be dragged by its frame. 631's rule -- a
band never takes the pointer from what it is directly on -- now counts the
frame line as drawn.

A page with frames shown and one view of a 20 x 20 mm box, at a zoom forced
small (the frame line about 3 px from the box's top edge, inside the edge's
5 px band), the same on every platform:
  - the setup: the frame line is within the edge's band at this zoom;
  - a click on the frame line selects the view itself, not an edge;
  - a drag from the frame line moves the view;
  - a click between the edge and the frame line, off the frame's line and
    within the band, still takes the edge.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
UT = 65536
BORDER = UT + 136
DOC = "FrameLine"
state = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def mouse(kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def click(pos):
    FreeCADGui.Selection.clearSelection()
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    settle(0.3)
    return [(s.ObjectName, list(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx(DOC, 0)]


def frame_rect(view_obj):
    """the frame's rectangle in the viewport: the border item the view draws,
    found by its type among the scene's items (no walk of parents)"""
    gv = page_view()
    centre = QtCore.QPointF(view_obj.X.Value * 10.0, -view_obj.Y.Value * 10.0)
    best = None
    for it in gv.scene().items():
        if it.type() == BORDER and it.isVisible() and it.sceneBoundingRect().contains(centre):
            r = it.sceneBoundingRect()
            if best is None or r.width() < best.width():
                best = r
    if best is None:
        return None
    return QtCore.QRectF(gv.mapFromScene(best.topLeft()), gv.mapFromScene(best.bottomRight()))


def run():
    try:
        import TechDrawGui  # noqa: F401
        GEN.SetBool("PageRendererVg", False)
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 20, 20, 20
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = FreeCAD.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(0, 0, 1)
        view.X, view.Y = 140, 100
        doc.recompute()
        end = time.monotonic() + 30
        while view.waitingForResult() and time.monotonic() < end:
            settle(0.1)
        page.ViewObject.doubleClicked()
        settle(1.5)
        page.ViewObject.ShowFrames = True
        settle(0.5)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        # the zoom forced small, the same everywhere: the box's 20 mm in 60 px
        gv.resetTransform()
        gv.scale(0.3, 0.3)
        gv.centerOn(QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0))
        settle(0.5)
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(2, 2))
        settle(0.3)
        fr = frame_rect(view)
        top_edge = gv.mapFromScene(QtCore.QPointF(view.X.Value * 10.0,
                                                  -(view.Y.Value + 10.0) * 10.0)).y()
        if not check("the view's frame is drawn", fr is not None, fr):
            return
        gap = top_edge - fr.top()
        note("INFO frame top %.1f px, the box's top edge %.1f px: %.1f px apart"
             % (fr.top(), top_edge, gap))
        check("set up: the frame line is within the edge's 5 px band at this zoom",
              0 < gap < 5.0, gap)
        x = int(round(fr.center().x()))
        on_line = QtCore.QPoint(x, int(round(fr.top())))
        got = click(on_line)
        check("a click on the frame line selects the view, not an edge",
              got == [("View", [""])] or got == [("View", [])], got)
        # the drag from the frame line moves the view
        x0 = view.X.Value
        mouse(QtCore.QEvent.MouseMove, on_line)
        mouse(QtCore.QEvent.MouseButtonPress, on_line, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
        for k in range(1, 11):
            mouse(QtCore.QEvent.MouseMove, on_line + QtCore.QPoint(3 * k, 0), QtCore.Qt.NoButton,
                  QtCore.Qt.LeftButton)
            QtWidgets.QApplication.processEvents()
        mouse(QtCore.QEvent.MouseButtonRelease, on_line + QtCore.QPoint(30, 0),
              QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
        settle(0.5)
        check("a drag from the frame line moves the view",
              abs(view.X.Value - x0) > 5.0, (x0, view.X.Value))
        doc.undo()
        settle(0.5)
        # between the edge and the frame line, off the frame's ink: the edge's
        fr = frame_rect(view)
        top_edge = gv.mapFromScene(QtCore.QPointF(view.X.Value * 10.0,
                                                  -(view.Y.Value + 10.0) * 10.0)).y()
        between = QtCore.QPoint(int(round(fr.center().x())), int(round(top_edge - 1)))
        got = click(between)
        check("a click just off the frame line, within the edge's band, takes the edge",
              len(got) == 1 and got[0][0] == "View" and got[0][1][:1]
              and got[0][1][0].startswith("Edge"), got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
