# SPDX-License-Identifier: LGPL-2.1-or-later
"""On a TechDraw page, how far from an edge, a vertex or a centre mark the
pointer still picks it is in screen pixels, at any zoom.

Register 602, the user: "there is a general picking problem in Techdraw, how
is the picking radius decided. It should be in pixels, so that zooming in can
allow finer picking". The pick band was fixed on the paper (EdgeFuzz, 10
units = 1 mm wide; MarkFuzz 5 units; a vertex its drawn dot): zoomed in, two
edges 0.3 mm apart stayed ambiguous however close one looked; zoomed out, the
band shrank under a pixel and an edge or a vertex could hardly be hit. Now
Mod/TechDraw/General/EdgePickRadius (edges and vertices) and MarkPickRadius
(centre marks), 5 pixels each as the 3D view's pick radius; a stored EdgeFuzz
or MarkFuzz is converted once.

Two straight edges 0.3 mm apart (a compound of two lines seen from the
front), and a cylinder seen from the top with its centre mark and a section
across it; frames shown, so vertices and marks show. Claims, the page drawn
by Qt and then by the page renderer, each by a pointer moved onto a viewport
pixel and a press there, as a hand does (offsets in whole viewport pixels;
Qt takes the pixel's square, so a claim "within 5" is made at 3 and one
"beyond" at 9 or more):
  - an old EdgeFuzz 10 and MarkFuzz 5, stored before the first page opens,
    are now EdgePickRadius 5 and MarkPickRadius 5, the old keys gone;
  - at the page's fit, a press on one edge picks one of the two (which one
    is the order's, register 442, where that is in);
  - zoomed in to 7 pixels a page unit (the edges 21 pixels apart): 3 pixels
    inside each edge picks that edge, the middle between them picks neither;
  - zoomed out to 0.05 pixels a unit (the edges in one pixel): 3 pixels off
    the edges picks an edge, 9 pixels off picks none;
  - zoomed out, 3 pixels off a vertex at the end of an edge picks a vertex;
  - zoomed out, 3 pixels off the centre mark picks the mark (a vertex of the
    top view), not the face round it; zoomed in, 3 pixels beside an arm of
    its cross picks it, 9 pixels beside picks the face;
  - in every row the hover named what the press picked;
  - the view's frame is the same at every zoom: the pick band is not in it;
    nor in the frame of the top view, which a section line across it sets
    (its edges are in a decoration).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PickRadiusPixels"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
UT = QtWidgets.QGraphicsItem.UserType
T_EDGE = UT + 103
T_DOT = UT + 105  # QGIVertex, and QGICMark, which keeps its type
T_BORDER = UT + 136
RENDER_KEYS = ("PageRendererVg", "PageRendererVgComposite")
HAD_BOOLS = {k: (GEN.GetBool(k, k == "PageRendererVgComposite"), k in GEN.GetBools())
             for k in RENDER_KEYS}
FLOAT_KEYS = ("EdgeFuzz", "MarkFuzz", "EdgePickRadius", "MarkPickRadius")
STATE = {"done": False}
#: viewport pixels a page unit, zoomed in and zoomed out
NEAR, FAR = 7.0, 0.05


def float_map():
    return dict((k, GEN.GetFloat(k)) for k in GEN.GetFloats())


HAD_FLOATS = float_map()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def renderer(on):
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def zoom(k, centre):
    """k viewport pixels a page unit, centred on a page point"""
    gv = page_view()
    gv.setTransform(QtGui.QTransform.fromScale(k, k))
    gv.centerOn(centre)
    settle(0.6)


def mouse(kind, pixel, button=Qt.NoButton, buttons=Qt.NoButton):
    gv = page_view()
    vp = gv.viewport()
    pos = QtCore.QPointF(pixel)
    ev = QtGui.QMouseEvent(kind, pos, QtCore.QPointF(vp.mapToGlobal(pixel)), button,
                           buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    try:
        return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "")
    except Exception:
        return ("", "")


def selected():
    out = []
    for s in FreeCADGui.Selection.getSelectionEx("", 0):
        for sub in s.SubElementNames or ("",):
            out.append((s.ObjectName, sub))
    return out


def press(pixel):
    """the pointer moved onto a viewport pixel from a little way off, then
    pressed and released there: (what the hover named, what was selected)"""
    FreeCADGui.Selection.clearSelection()
    leave()
    mouse(QtCore.QEvent.MouseMove, pixel + QtCore.QPoint(40, 40))
    settle(0.15)
    mouse(QtCore.QEvent.MouseMove, pixel)
    settle(0.3)
    hovered = preselected()
    mouse(QtCore.QEvent.MouseButtonPress, pixel, Qt.LeftButton, Qt.LeftButton)
    settle(0.1)
    mouse(QtCore.QEvent.MouseButtonRelease, pixel, Qt.LeftButton, Qt.NoButton)
    settle(0.4)
    picked = selected()
    FreeCADGui.Selection.clearSelection()
    return hovered, picked


def leave():
    """the pointer off the page, so that what the next move lands on is
    entered afresh (zoomed in on the cylinder, its face fills the view: no
    pixel of it is off every item)"""
    QtWidgets.QApplication.sendEvent(page_view().viewport(), QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.1)


def pixel_of(scene_pt):
    return page_view().mapFromScene(scene_pt)


def under(pixel):
    """the item types under a viewport pixel, topmost first, z in brackets"""
    return ["%d(%d)" % (it.type() - UT, it.zValue()) for it in page_view().items(pixel)][:8]


def items_of(kind):
    return [it for it in page_view().scene().items() if it.type() == kind and it.isVisible()]


def line_edges(view_centre):
    """the scene y of the two long horizontal edges, top first, and the scene
    x of their left end"""
    found = []
    for it in items_of(T_EDGE):
        r = it.sceneBoundingRect()
        c = r.center()
        if abs(c.x() - view_centre.x()) < 50 and r.width() > 300:
            found.append(c.y())
    found.sort()
    return found


def view_centre(view):
    return QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)


def frame_rect(centre):
    best = None
    for it in items_of(T_BORDER):
        r = it.sceneBoundingRect()
        d = (r.center() - centre).manhattanLength()
        if best is None or d < best[0]:
            best = (d, QtCore.QRectF(r))
    return best[1] if best else QtCore.QRectF()


def edge_name(sel, obj):
    return [s for o, s in sel if o == obj and s.startswith("Edge")]


def vertex_name(sel, obj):
    return [s for o, s in sel if o == obj and s.startswith("Vertex")]


def agrees(hovered, picked):
    """the hover named what the press picked: the same element, or neither an
    element of a view"""
    elems = [p for p in picked if p[1]]
    if not elems:
        return hovered[1] == "" or not hovered[1].startswith(("Edge", "Vertex", "Face"))
    return hovered in elems


def row(tag, name, pixel, want, hover_rows):
    """one press; want(picked) says whether it picked the right thing"""
    below = under(pixel)
    hovered, picked = press(pixel)
    ok = check("%s: %s" % (tag, name), want(picked),
               "picked %s, hover %s, under %s" % (picked, hovered, below))
    hover_rows.append((name, agrees(hovered, picked), hovered, picked))
    return ok


def converted_params():
    """the old keys as an older build stored them; the page not made yet"""
    for k in ("EdgePickRadius", "MarkPickRadius"):
        GEN.RemFloat(k)
    GEN.SetFloat("EdgeFuzz", 10.0)
    GEN.SetFloat("MarkFuzz", 5.0)


def make():
    doc = FreeCAD.newDocument(DOC)
    lines = doc.addObject("Part::Feature", "Lines")
    lines.Shape = Part.makeCompound([
        Part.makeLine(FreeCAD.Vector(-20, 0, 0.15), FreeCAD.Vector(20, 0, 0.15)),
        Part.makeLine(FreeCAD.Vector(-20, 0, -0.15), FreeCAD.Vector(20, 0, -0.15))])
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 40, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    front = doc.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [lines]
    front.Direction = (0.0, -1.0, 0.0)
    front.ScaleType = "Custom"
    front.Scale = 1.0
    front.X, front.Y = 70, 150
    # thin lines, 0.1 mm: the ink of the two does not meet at any zoom (a
    # line as drawn is always picked where it is drawn)
    front.ViewObject.LineWidth = 0.1
    top = doc.addObject("TechDraw::DrawViewPart", "Top")
    page.addView(top)
    top.Source = [cyl]
    top.Direction = (0.0, 0.0, 1.0)
    top.ScaleType = "Custom"
    top.Scale = 1.0
    top.X, top.Y = 200, 90
    doc.recompute()
    settle(4)
    top.ViewObject.ArcCenterMarks = True
    # thin, as the lines: a cross is picked where its ink is, and a thick
    # one's ink reaches past 9 px zoomed in; its arms long enough to stand
    # beside one well away from the other
    top.ViewObject.LineWidth = 0.1
    top.ViewObject.CenterScale = 6.0
    # a section across the top view, its line 25 mm off the centre clear of
    # the mark: the line reaches past the circle, so the top view's frame is
    # the section line's, which is edges in a decoration
    sec = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [cyl]
    sec.BaseView = top
    sec.ScaleType = "Custom"
    sec.Scale = 1.0
    sec.Direction = (0.0, 1.0, 0.0)
    sec.SectionNormal = (0.0, 1.0, 0.0)
    sec.SectionOrigin = FreeCAD.Vector(0, -25, 5)
    sec.X, sec.Y = 200, 20
    doc.recompute()
    settle(1)
    page.ViewObject.ShowFrames = True
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, page, front, top


def scenario(leg, on):
    doc, page, front, top = make()
    renderer(on)
    gv = page_view()
    if not check("%s: the page is shown" % leg, gv is not None):
        FreeCAD.closeDocument(doc.Name)
        return
    hover_rows = []
    fc = view_centre(front)

    # which edge is which: the view's geometry, +Y up
    zoom(1.0, fc)
    ys = line_edges(fc)
    heights = []
    for i in range(2):
        e = front.getEdgeByIndex(i)
        heights.append((e.Vertexes[0].Point.y, "Edge%d" % i))
    heights.sort()
    if not check("%s: the two edges are on the page" % leg, len(ys) == 2, (ys, heights)):
        FreeCAD.closeDocument(doc.Name)
        return
    top_y, bottom_y = ys
    upper, lower = heights[1][1], heights[0][1]
    note("INFO %s: %s at scene y %.2f and %s at %.2f, %.2f units apart"
         % (leg, upper, top_y, lower, bottom_y, bottom_y - top_y))
    tc = view_centre(top)

    def frame_rects():
        return frame_rect(fc), frame_rect(tc)

    frames = {"1 px a unit": frame_rects()}

    # at the page's fit: one of the two
    gv.resetTransform()
    gv.fitInView(gv.scene().sceneRect(), Qt.KeepAspectRatio)
    settle(0.6)
    k = gv.transform().m11()
    note("INFO %s: the fit is %.3f px a unit, the edges %.2f px apart"
         % (leg, k, (bottom_y - top_y) * k))
    row(leg, "at the fit, a press on an edge picks one of the two",
        pixel_of(QtCore.QPointF(fc.x(), top_y)),
        lambda p: len(edge_name(p, "Front")) == 1 and edge_name(p, "Front")[0] in (upper, lower),
        hover_rows)

    # zoomed in: 21 px apart
    mid = QtCore.QPointF(fc.x(), (top_y + bottom_y) / 2.0)
    zoom(NEAR, mid)
    frames["zoomed in"] = frame_rects()
    pt, pb = pixel_of(QtCore.QPointF(fc.x(), top_y)), pixel_of(QtCore.QPointF(fc.x(), bottom_y))
    note("INFO %s: zoomed in, the edges at viewport y %d and %d" % (leg, pt.y(), pb.y()))
    row(leg, "zoomed in, 3 px inside the upper edge picks it", pt + QtCore.QPoint(0, 3),
        lambda p: edge_name(p, "Front") == [upper], hover_rows)
    row(leg, "zoomed in, 3 px inside the lower edge picks it", pb + QtCore.QPoint(0, -3),
        lambda p: edge_name(p, "Front") == [lower], hover_rows)
    row(leg, "zoomed in, the middle between them (%d px from each) picks neither"
        % ((pb.y() - pt.y()) // 2), QtCore.QPoint(pt.x(), (pt.y() + pb.y()) // 2),
        lambda p: not edge_name(p, "Front"), hover_rows)

    # zoomed far out: the edges in one pixel
    zoom(FAR, fc)
    frames["zoomed out"] = frame_rects()
    pt = pixel_of(QtCore.QPointF(fc.x(), top_y))
    row(leg, "zoomed out, 3 px off the edges picks an edge", pt + QtCore.QPoint(0, -3),
        lambda p: len(edge_name(p, "Front")) == 1, hover_rows)
    row(leg, "zoomed out, 9 px off the edges picks none", pt + QtCore.QPoint(0, -9),
        lambda p: not edge_name(p, "Front"), hover_rows)
    left = None
    for it in items_of(T_DOT):
        p = it.scenePos()
        if abs(p.y() - top_y) < 1.0 and p.x() < fc.x() - 100 and (left is None or p.x() < left.x()):
            left = QtCore.QPointF(p)
            disc = it.boundingRect().width() * FAR
    if check("%s: the upper edge's left vertex is shown" % leg, left is not None):
        note("INFO %s: zoomed out, the vertex takes %.1f px across; under the press %s"
             % (leg, disc, under(pixel_of(left) + QtCore.QPoint(-3, -2))))
        row(leg, "zoomed out, 3 px off a vertex picks a vertex",
            pixel_of(left) + QtCore.QPoint(-3, -2),
            lambda p: len(vertex_name(p, "Front")) == 1, hover_rows)

    # the centre mark over the cylinder's face
    tc = view_centre(top)
    zoom(FAR, tc)
    c = pixel_of(tc)
    row(leg, "zoomed out, 3 px off the centre mark picks it, not the face",
        c + QtCore.QPoint(2, 2), lambda p: len(vertex_name(p, "Top")) == 1, hover_rows)
    zoom(NEAR, tc)
    c = pixel_of(tc)
    # beside the cross's right arm
    arm = None
    for it in items_of(T_DOT):
        if (it.scenePos() - tc).manhattanLength() < 1.0:
            # half the width it takes: the arm and its pick band
            arm = it.boundingRect().width() / 2.0
    if check("%s: the centre mark is shown" % leg, arm is not None):
        # three quarters along the arm, its pick band taken off (5 px on
        # the fix; 2.5 units on main, which only makes this nearer the end)
        along = int((arm * NEAR - 5.0) * 0.75)
        note("INFO %s: zoomed in, the mark reaches %.1f px from its centre; beside it at %d px"
             % (leg, arm * NEAR, along))
        row(leg, "zoomed in, 3 px beside the mark's arm picks it", c + QtCore.QPoint(along, -3),
            lambda p: len(vertex_name(p, "Top")) == 1, hover_rows)
        row(leg, "zoomed in, 9 px beside the mark's arm picks the face",
            c + QtCore.QPoint(along, -9),
            lambda p: not vertex_name(p, "Top") and any(s.startswith("Face") for o, s in p
                                                         if o == "Top"), hover_rows)

    for name, ok, hovered, picked in hover_rows:
        check("%s: the hover named what the press picked -- %s" % (leg, name), ok,
              "hover %s, picked %s" % (hovered, picked))

    # the frame, at each zoom and redrawn zoomed out
    zoom(FAR, fc)
    front.touch()
    top.touch()
    doc.recompute()
    settle(2)
    frames["redrawn zoomed out"] = frame_rects()
    for i, what in enumerate(("the front view's frame",
                              "the top view's frame, its section line in it")):
        first = frames["1 px a unit"][i]
        same = all(abs(r[i].left() - first.left()) < 0.01
                   and abs(r[i].right() - first.right()) < 0.01
                   and abs(r[i].top() - first.top()) < 0.01
                   and abs(r[i].bottom() - first.bottom()) < 0.01
                   for r in frames.values())
        check("%s: %s is the same at every zoom" % (leg, what), same and not first.isEmpty(),
              dict((k2, (round(r[i].left(), 2), round(r[i].top(), 2), round(r[i].width(), 2),
                         round(r[i].height(), 2))) for k2, r in frames.items()))
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(1)


def run():
    try:
        mw().showMaximized()
        settle(1)
        converted_params()
        scenario("drawn by Qt", False)
        now = float_map()
        check("a stored EdgeFuzz 10 and MarkFuzz 5 are EdgePickRadius 5 and MarkPickRadius 5",
              now.get("EdgePickRadius") == 5.0 and now.get("MarkPickRadius") == 5.0
              and "EdgeFuzz" not in now and "MarkFuzz" not in now,
              dict((k, now.get(k)) for k in FLOAT_KEYS))
        scenario("drawn by the page renderer", True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for k in RENDER_KEYS:
        value, there = HAD_BOOLS[k]
        if there:
            GEN.SetBool(k, value)
        else:
            GEN.RemBool(k)
    for k in FLOAT_KEYS:
        if k in HAD_FLOATS:
            GEN.SetFloat(k, HAD_FLOATS[k])
        else:
            GEN.RemFloat(k)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
