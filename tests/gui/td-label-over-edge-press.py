# SPDX-License-Identifier: LGPL-2.1-or-later
"""A press on a dimension's text lying on an edge (register 694).

A dimension's text placed across a part edge, at a small zoom: the Mac found a
press at the text's middle, 0.8 px off the edge's centreline, select the edge
when the pointer came there in one move from the text of another dimension it
had just dragged, and the dimension when it came from elsewhere. The ruling:
  (1) a press is decided by where it is: what a hover there gives, however
      the pointer arrived -- nothing carried over from the last preselection;
  (2) where a dimension's text and an edge are both directly under the
      pointer, the text: the edge is had anywhere along it, the text only in
      its box (631). A dimension's line crossing an edge stays the edge (677),
      and vertexes still come first (GuiTdPickByKind holds both).

Along the Mac's path (the tutorial's): a page, frames on, one view of a
100 x 60 x 52 box from the front at scale 1.5, the whole sheet shown at a zoom
forced to 1.976 px a mm (an A4 page fitted to 591 x 526, the Mac's), the same
on every platform. The view dragged by its frame line; then a height and a
width dimension, each by its command from two vertexes selected; the width's
text moved so that its box lies across the bottom edge, its middle 0.4 mm
below the edge's centreline. Claims:
  - the text's middle, the pointer come from an empty corner: the dimension is
    preselected, and a click selects it;
  - the same point, the pointer come in one move from the height's text just
    dragged and let go there: the same, both;
  - on the edge's centreline inside the text's box: the dimension, both;
  - on the edge along its length, clear of the text: the edge (control).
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
DOC = "LabelOverEdge"
UT = QtWidgets.QGraphicsItem.UserType
DATUM_LABEL = UT + 107
ZOOM = 0.1976          # 1.976 px a mm: the scene has 10 units a mm
SCALE = 1.5
BELOW = 0.4            # mm, the text's middle under the edge's centreline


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


def selected():
    return [(s.ObjectName, list(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx(DOC, 0)]


def scene_pt(x, y):
    """the scene point of (x, y) mm on the page, from the sheet's bottom left"""
    return QtCore.QPointF(x * 10.0, -y * 10.0)


def vp_pt(sp):
    return page_view().mapFromScene(sp)


def label_item(obj):
    """the QGIDatumLabel of the dimension \a obj: found by type and by the
    ancestry of the QGIView naming it (no parentItem()/childItems() walks)"""
    items = page_view().scene().items()
    owners = [it for it in items if it.data(0) == "QGIV" and it.data(1) == obj.Name]
    for it in items:
        if it.type() == DATUM_LABEL and any(o.isAncestorOf(it) for o in owners):
            return it
    return None


def vertex(view, x, y):
    i = 0
    while True:
        try:
            v = view.getVertexByIndex(i)
        except Exception:
            return None
        if v is None:
            return None
        if abs(v.Point.x - x) < 0.05 and abs(v.Point.y - y) < 0.05:
            return "Vertex%d" % i
        i += 1


def recompute(doc, view):
    doc.recompute()
    end = time.monotonic() + 30
    while view.waitingForResult() and time.monotonic() < end:
        settle(0.1)
    settle(0.5)


def drag_at(pos, dx, dy):
    """a press at \a pos (viewport), a move by (dx, dy) mm in steps, a release
    -- the pointer left where it was let go"""
    mouse(QtCore.QEvent.MouseMove, pos)
    settle(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    c = page_view().mapToScene(pos)
    for i in range(1, 11):
        p = vp_pt(QtCore.QPointF(c.x() + dx * 10.0 * i / 10, c.y() - dy * 10.0 * i / 10))
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        settle(0.05)
    end = vp_pt(QtCore.QPointF(c.x() + dx * 10.0, c.y() - dy * 10.0))
    mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    settle(0.5)
    return end


def frame_line(view, x, y0, top):
    """the height (page mm) above y0 at x where a click selects the view itself,
    not an element of it: its frame's top line, searched up to top"""
    y = y0
    while y < top:
        got = click(vp_pt(scene_pt(x, y)))
        if got == [(view.Name, [])] or got == [(view.Name, [""])]:
            return y
        y += 0.25
    return None


def dimension(doc, view, command, a, b):
    """two vertexes of view selected, then command: the dimension it made"""
    before = set(o.Name for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension"))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, a)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, b)
    FreeCADGui.runCommand(command)
    settle(1.5)
    recompute(doc, view)
    FreeCADGui.Selection.clearSelection()
    made = [o for o in doc.Objects
            if o.isDerivedFrom("TechDraw::DrawViewDimension") and o.Name not in before]
    return made[0] if made else None


def away(page):
    """the pointer to an empty corner of the sheet"""
    mouse(QtCore.QEvent.MouseMove, vp_pt(scene_pt(8.0, page.Template.Height.Value - 8.0)))
    settle(0.4)


def click(pos):
    FreeCADGui.Selection.clearSelection()
    mouse(QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    settle(0.3)
    got = selected()
    FreeCADGui.Selection.clearSelection()
    return got


def hover_then_click(name, pos, want, want_sub):
    """the pointer moved onto \a pos (from wherever it is), then a click there"""
    mouse(QtCore.QEvent.MouseMove, pos)
    settle(0.4)
    pre = preselected()
    ok = pre is not None and pre[0] == want and (pre[1].startswith(want_sub) if want_sub
                                                 else pre[1] == "")
    check("%s: %s is preselected" % (name, want + ("." + want_sub if want_sub else "")), ok, pre)
    got = click(pos)
    ok = len(got) == 1 and got[0][0] == want and (
        (len(got[0][1]) == 1 and got[0][1][0].startswith(want_sub)) if want_sub
        else got[0][1] in ([], [""]))
    check("%s: a click selects it" % name, ok, got)
    return pre, got


def drag_text(dim, dx, dy):
    """the dimension's text pressed at its middle, moved by (dx, dy) mm in
    steps, let go -- and the pointer left there, on the text"""
    return drag_at(vp_pt(label_item(dim).sceneBoundingRect().center()), dx, dy)


def run():
    try:
        import TechDrawGui  # noqa: F401
        GEN.SetBool("PageRendererVg", False)
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 100, 60, 52
        box.Placement.Base = FreeCAD.Vector(-50, -30, -26)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = FreeCAD.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(0, -1, 0)
        view.ScaleType = "Custom"
        view.Scale = SCALE
        view.X, view.Y = 120, 120
        recompute(doc, view)
        page.ViewObject.doubleClicked()
        settle(1.5)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        if not page.ViewObject.ShowFrames:
            FreeCADGui.runCommand("TechDraw_ToggleFrame")
            settle(0.5)
        check("the frames are on", page.ViewObject.ShowFrames)
        gv.resetTransform()
        gv.scale(ZOOM, ZOOM)
        gv.centerOn(scene_pt(page.Template.Width.Value / 2, page.Template.Height.Value / 2))
        settle(0.5)
        away(page)
        # the view dragged by its frame's top line, over the box's right
        x0, y0 = view.X.Value, view.Y.Value
        fx = x0 + 30.0
        fy = frame_line(view, fx, y0 + 26 * SCALE + 1.0, y0 + 26 * SCALE + 20.0)
        if not check("a click on the frame's top line selects the view", fy is not None):
            return
        drag_at(vp_pt(scene_pt(fx, fy)), -28.5, 15.0)
        recompute(doc, view)
        check("the view dragged by its frame moves with the pointer",
              abs(view.X.Value - x0 + 28.5) < 1.0 and abs(view.Y.Value - y0 - 15.0) < 1.0,
              (round(view.X.Value - x0, 1), round(view.Y.Value - y0, 1)))
        away(page)
        # the two dimensions, each by its command from two vertexes
        bl, br, tl = vertex(view, -50, -26), vertex(view, 50, -26), vertex(view, -50, 26)
        note("INFO the corners: %s" % ((bl, br, tl),))
        if not check("the box's corners are the view's vertexes", None not in (bl, br, tl)):
            return
        height = dimension(doc, view, "TechDraw_VerticalDimension", bl, tl)
        width = dimension(doc, view, "TechDraw_HorizontalDimension", bl, br)
        if not check("both dimensions made by their commands",
                     height is not None and width is not None, (height, width)):
            return
        # the bottom edge, in page mm and in the scene
        edge_y = view.Y.Value - 26 * SCALE
        edge_scene_y = scene_pt(0, edge_y).y()
        # the width's text across the bottom edge, its middle BELOW mm under it
        for _ in range(3):
            lab = label_item(width)
            if lab is None:
                break
            c = lab.sceneBoundingRect().center()
            off = (edge_scene_y + BELOW * 10.0 - c.y()) / 10.0
            if abs(off) < 0.02:
                break
            width.Y = float(width.Y) - off
            recompute(doc, view)
        lab = label_item(width)
        if not check("the width's text is drawn", lab is not None):
            return
        r = lab.sceneBoundingRect()
        note("INFO the width's text: %.2f mm above the edge to %.2f below, its middle %.2f "
             "below; the edge at y %.2f mm" % ((edge_scene_y - r.top()) / 10.0,
                                               (r.bottom() - edge_scene_y) / 10.0,
                                               (r.center().y() - edge_scene_y) / 10.0, edge_y))
        check("the width's text lies across the bottom edge",
              r.top() < edge_scene_y < r.bottom(), (r.top(), edge_scene_y, r.bottom()))
        middle = vp_pt(r.center())
        on_line = vp_pt(QtCore.QPointF(r.center().x(), edge_scene_y))

        # (1) the text's middle, come from an empty corner
        away(page)
        first = hover_then_click("the text's middle, from an empty corner", middle, width.Name, "")
        # (1) the same point, come in one move from the height's text just dragged
        hlab = label_item(height)
        if not check("the height's text is drawn", hlab is not None):
            return
        drag_text(height, -50 * SCALE - 10 - float(height.X), 0.0 - float(height.Y))
        recompute(doc, view)
        note("INFO the height's text dragged to %.1f, %.1f" % (float(height.X),
                                                              float(height.Y)))
        FreeCADGui.Selection.clearSelection()
        second = hover_then_click("the text's middle, come in one move from the height's text "
                                  "just let go", middle, width.Name, "")
        check("the press is decided where it is: the same both ways", first == second,
              (first, second))
        # (2) on the edge's centreline inside the text's box
        away(page)
        hover_then_click("on the edge's centreline inside the text's box", on_line, width.Name, "")
        # control: the edge along its length, clear of the text
        away(page)
        clear = vp_pt(scene_pt(view.X.Value + 35 * SCALE, edge_y))
        hover_then_click("on the edge, clear of the text", clear, "View", "Edge")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
