# SPDX-License-Identifier: LGPL-2.1-or-later
"""A vertex wins where its pick band overlaps the edge the pointer is on, at
any zoom (register 677).

batch M's GuiTdCosmeticPointMode aimed at a highlighted vertex's rim, about
5 px from its centre: inside the vertex's band (602), and on the edge that
ends there, which won -- the point landed 1.75 mm off the vertex. The ruling:
points before edges, where their bands overlap.

A page, frames hidden, one view of a 20 x 20 mm box seen from the front, at a
zoom forced small (the same on every platform). For a corner vertex of the
view:
  - the pointer 3 px from the vertex along the edge that ends there -- on the
    edge's ink, within the vertex's band: the vertex is preselected;
  - a click there selects the vertex;
  - the pointer at the middle of that edge, far from any vertex: the edge.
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
DOC = "VertexBand"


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


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "") \
        if pre and pre.ObjectName else None


def at_mm(view, x, y):
    """viewport position of a point of the view, in mm from its centre"""
    return page_view().mapFromScene(QtCore.QPointF((view.X.Value + x) * 10.0,
                                                   -(view.Y.Value + y) * 10.0))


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
        view.Direction = FreeCAD.Vector(0, -1, 0)
        view.X, view.Y = 140, 100
        doc.recompute()
        end = time.monotonic() + 30
        while view.waitingForResult() and time.monotonic() < end:
            settle(0.1)
        page.ViewObject.doubleClicked()
        settle(1.5)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        gv.resetTransform()
        gv.scale(0.3, 0.3)
        gv.centerOn(QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0))
        settle(0.5)
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(2, 2))
        settle(0.3)
        # the view's top left corner is a vertex, and its top edge ends there
        corner = at_mm(view, -10.0, 10.0)
        along = QtCore.QPoint(corner.x() + 3, corner.y())
        mouse(QtCore.QEvent.MouseMove, along)
        settle(0.4)
        pre = preselected()
        note("INFO 3 px from the corner along the top edge: %s" % (pre,))
        check("3 px from a vertex, on the edge that ends there: the vertex is preselected",
              pre is not None and pre[1].startswith("Vertex"), pre)
        FreeCADGui.Selection.clearSelection()
        mouse(QtCore.QEvent.MouseButtonPress, along, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
        mouse(QtCore.QEvent.MouseButtonRelease, along, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
        settle(0.3)
        got = [s for o in FreeCADGui.Selection.getSelectionEx(DOC) for s in o.SubElementNames]
        check("... a click there selects the vertex", len(got) == 1 and got[0].startswith("Vertex"),
              got)
        middle = at_mm(view, 0.0, 10.0)
        mouse(QtCore.QEvent.MouseMove, middle)
        settle(0.4)
        pre = preselected()
        check("the middle of the edge, far from its vertexes: the edge",
              pre is not None and pre[1].startswith("Edge"), pre)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
