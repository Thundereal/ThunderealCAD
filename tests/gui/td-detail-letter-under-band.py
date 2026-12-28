# SPDX-License-Identifier: LGPL-2.1-or-later
"""A press on a detail's reference letter takes the letter, not a dimension's
line that only passes near it (register 1279).

An edge, a line and an arrow are picked within a band of screen pixels (602),
and 631's rule keeps a band from what the pointer is directly on. The letter
beside a detail's circle was outside the order that rule works in: with the
pointer on it the page counted as empty there, and a dimension's line 5 px
away or nearer took the hover and the press. The smaller the page is shown the
more of the letter was lost: at half a pixel to the unit, a press in its
middle, 3.4 px clear of the line, took the dimension.

A page with a view, a detail of it and a dimension whose line runs through the
letter's box beside its middle, at zooms forced small, the same everywhere:
  - on the letter's middle the hover and the press both take the letter;
  - on the dimension's own ink inside the letter's box, both the dimension;
  - on the circle's line the press still takes the circle;
  - the letter dragged onto the view's outline: with an edge's ink under its
    middle the edge takes both, as it is drawn over the letter; with an edge or
    a corner only near it, the letter takes both.
"""
import math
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
EDGE, DIMENSION, DATUM_LABEL = UT + 103, UT + 106, UT + 107
VERTEX = UT + 105
CUSTOM_TEXT, DIM_LINES, HIGHLIGHT = UT + 130, UT + 175, UT + 176
NAMES = {EDGE: "an edge or the circle", VERTEX: "a corner", DIMENSION: "the dimension",
         DATUM_LABEL: "the dimension", CUSTOM_TEXT: "the letter"}
DOC = "LetterBand"
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
LEFT, NONE = QtCore.Qt.LeftButton, QtCore.Qt.NoButton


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


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind]


def highlight():
    """the detail's: the base view keeps one for each of its details"""
    return items(HIGHLIGHT)[0]


def letter():
    return [c for c in highlight().childItems() if c.type() == CUSTOM_TEXT][0]


def middle():
    return letter().sceneBoundingRect().center()


def mouse(kind, pos, button=NONE, buttons=NONE):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def zoom_to(zoom, where):
    gv = page_view()
    gv.resetTransform()
    gv.scale(zoom, zoom)
    gv.centerOn(where)
    # the bands follow the zoom once it has settled
    settle(0.4)


def close_up():
    """a zoom for a look from near: the letter, and the line beside it, take a
    third of the view at most, whatever its size, and at 2 a band, 5 px, is
    well short of the 6 units between them"""
    r = page_view().viewport().rect()
    box = letter().sceneBoundingRect()
    zoom = min(20.0, r.width() / 3.0 / box.width(), r.height() / 3.0 / box.height())
    if zoom < 2.0:
        raise RuntimeError("the view is too small, %d x %d" % (r.width(), r.height()))
    return zoom


def away():
    """a corner of the view off the letter: from the letter to the letter is
    no move onto it, and a small view shown close may be all letter"""
    gv = page_view()
    r = gv.viewport().rect()
    box = letter().sceneBoundingRect()
    for x in (2, r.right() - 2):
        for y in (2, r.bottom() - 2):
            if not box.contains(gv.mapToScene(QtCore.QPoint(x, y))):
                return QtCore.QPoint(x, y)
    raise RuntimeError("the letter covers the view, %d x %d" % (r.width(), r.height()))


def hovered(where):
    """what lights up with the pointer at a scene point: the object and the
    element of it the preselection names"""
    gv = page_view()
    mouse(QtCore.QEvent.MouseMove, away())
    settle(0.1)
    FreeCADGui.Selection.clearPreselection()
    pos = gv.mapFromScene(where)
    mouse(QtCore.QEvent.MouseMove, pos)
    settle(0.2)
    pre = FreeCADGui.Selection.getPreselection()
    if not pre.ObjectName:
        return ("", "")
    return (pre.ObjectName, (list(pre.SubElementNames) or [""])[0])


def pressed(where):
    """the item a press at a scene point goes to; released where it was"""
    gv = page_view()
    FreeCADGui.Selection.clearSelection()
    pos = gv.mapFromScene(where)
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, LEFT, LEFT)
    took = gv.scene().mouseGrabberItem()
    kind = took.type() if took is not None else None
    mouse(QtCore.QEvent.MouseButtonRelease, pos, LEFT, NONE)
    settle(0.2)
    return NAMES.get(kind, kind)


def corner_reach(corner):
    """how far a corner's own dot reaches, close up where its band is a sliver"""
    zoom_to(close_up(), corner)
    dots = [it for it in items(VERTEX)
            if QtCore.QLineF(it.scenePos(), corner).length() < 1.0]
    return dots[0].sceneBoundingRect().width() / 2.0 if dots else None


def drag_letter_to(where):
    """the letter's middle to a scene point, by the mouse: taken at its left
    side, clear of the edge its middle may lie on"""
    zoom_to(1.0, where)
    gv = page_view()
    side = QtCore.QPointF(8.0, 0.0)
    a, b = gv.mapFromScene(middle() - side), gv.mapFromScene(where - side)
    mouse(QtCore.QEvent.MouseMove, a)
    mouse(QtCore.QEvent.MouseButtonPress, a, LEFT, LEFT)
    settle(0.6)
    for i in range(1, 11):
        mouse(QtCore.QEvent.MouseMove, a + (b - a) * i / 10.0, NONE, LEFT)
        QtWidgets.QApplication.processEvents()
    mouse(QtCore.QEvent.MouseButtonRelease, b, LEFT, NONE)
    settle(0.6)
    d = middle() - where
    return check("set up: the letter dragged to %.0f, %.0f" % (where.x(), where.y()),
                 abs(d.x()) < 1.5 and abs(d.y()) < 1.5, (d.x(), d.y()))


def wait_for(*views):
    end = time.monotonic() + 30
    while any(v.waitingForResult() for v in views) and time.monotonic() < end:
        settle(0.1)
    settle(1.0)


def letter_beside_the_line(clear):
    """the detail moved up or down until its letter's middle is `clear` units
    off the dimension's horizontal line: where the letter and the line lie
    follows the fonts, so both are measured, close up"""
    doc = FreeCAD.getDocument(DOC)
    m = middle()
    zoom_to(close_up(), m)
    lines = [it for it in items(DIM_LINES) if it.isVisible()]
    r = lines[0].sceneBoundingRect()
    hits = []
    for i in range(int(r.top() * 10), int(r.bottom() * 10) + 1):
        p = QtCore.QPointF(m.x(), i / 10.0)
        if any(it.shape().contains(it.mapFromScene(p)) for it in lines):
            hits.append(i / 10.0)
    if not hits:
        return check("set up: the dimension has a line across the letter's column", False,
                     (m.x(), m.y(), r.left(), r.top(), r.right(), r.bottom()))
    # ten units to the millimetre of the page, whose y goes up
    up = (m.y() - ((hits[0] + hits[-1]) / 2.0 + clear)) / 10.0 / SCALE
    note("INFO the letter's middle at y %.1f, the line %.1f .. %.1f; the anchor %.2f mm up"
         % (m.y(), hits[0], hits[-1], up))
    a = doc.Detail.AnchorPoint
    doc.Detail.AnchorPoint = FreeCAD.Vector(a.x, a.y + up, a.z)
    doc.recompute()
    wait_for(doc.View, doc.Detail)
    return True


def ink_beside_the_middle():
    """where the dimension's line, as drawn, crosses the letter's box: looked
    for along the box's two axes at a zoom that makes its band a sliver"""
    m = middle()
    zoom_to(close_up(), m)
    lines = [it for it in items(DIM_LINES) if it.isVisible()]
    r = letter().sceneBoundingRect()
    best = None
    for dx, dy, half in ((1, 0, r.width() / 2.0), (0, 1, r.height() / 2.0)):
        hits = []
        for i in range(-int(half * 10), int(half * 10) + 1):
            p = QtCore.QPointF(m.x() + dx * i / 10.0, m.y() + dy * i / 10.0)
            if any(it.shape().contains(it.mapFromScene(p)) for it in lines):
                hits.append(i / 10.0)
        if hits:
            at = (hits[0] + hits[-1]) / 2.0
            if best is None or abs(at) < abs(best[0]):
                best = (at, QtCore.QPointF(m.x() + dx * at, m.y() + dy * at))
    return best


def make():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = VIEW_X, VIEW_Y
    doc.recompute()
    det = doc.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(det)
    det.Source = [box]
    det.BaseView = view
    det.AnchorPoint = FreeCAD.Vector(-6, -6, 0)
    det.Radius = 3
    det.Reference = "B"
    det.ScaleType = "Custom"
    det.Scale = SCALE
    det.X, det.Y = 230, 40
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(view, ["Vertex0", "Vertex1"])]
    page.addView(dim)
    doc.recompute()
    wait_for(view, det)
    page.ViewObject.show()
    settle(2.0)


def run():
    try:
        import TechDrawGui  # noqa: F401
        GEN.SetBool("PageRendererVg", False)
        make()
        if not check("the page is shown", page_view() is not None):
            return
        if not check("the letter and the dimension are drawn",
                     len(items(HIGHLIGHT)) == 1 and items(DIMENSION) and items(DIM_LINES)):
            return
        if not letter_beside_the_line(6.2):
            return
        found = ink_beside_the_middle()
        if not check("set up: the dimension's line crosses the letter's box, 5 to 7.3 units "
                     "from its middle, so clear of it and within its 5 px band at both zooms",
                     found is not None and 5.0 < abs(found[0]) < 7.3, found and found[0]):
            return
        ink = found[1]
        m = middle()
        # what the letter and the dimension light up as: said here, not taken
        # from a hover, which would carry an empty one along
        letter_lights, dim_lights = ("Detail", ""), ("Dim", "")
        zoom_to(close_up(), m)
        close = [hovered(m), hovered(ink)]
        if not check("set up: close up, the letter and the dimension light up as two things",
                     close == [letter_lights, dim_lights], close):
            return
        for zoom in (0.5, 0.68):
            zoom_to(zoom, m)
            tag = "at %s px a unit, " % zoom
            off = abs(found[0]) * zoom
            got = hovered(m)
            check(tag + "the pointer on the letter's middle: the letter lights up, not the "
                  "dimension whose line is %.1f px away" % off, got == letter_lights, got)
            got = pressed(m)
            check(tag + "pressed there: the letter takes the press", got == "the letter", got)
            got = hovered(ink)
            check(tag + "on the dimension's own line inside the letter's box: the dimension "
                  "lights up", got == dim_lights, got)
            got = pressed(ink)
            check(tag + "pressed there: the dimension takes the press",
                  got == "the dimension", got)
        # the circle's own line, at its far side from the letter
        zoom_to(0.68, m)
        ring = [c for c in highlight().childItems() if c.type() == EDGE][0].sceneBoundingRect()
        far = QtCore.QPointF(ring.center().x(),
                             ring.top() if m.y() > ring.center().y() else ring.bottom())
        # the box has the pen's width around the line
        far.setY(far.y() + (2.0 if far.y() < ring.center().y() else -2.0))
        got = pressed(far)
        check("pressed on the circle's line: the circle takes the press",
              got == "an edge or the circle", got)
        # onto the view's right edge, 20 mm from its middle at this scale, away
        # from the dimension
        right, top = VIEW_X * 10.0 + 200.0, -(VIEW_Y * 10.0 + 200.0)
        reach = corner_reach(QtCore.QPointF(right, top))
        if not check("set up: the view's corner is drawn", reach is not None):
            return
        # past the corner's own dot, in its band, which is 10 units at 0.5
        beside = (reach + 3.0) / math.sqrt(2.0)
        note("INFO the corner's dot reaches %.1f units" % reach)
        for what, where, wins in (
                ("an edge's ink under it", QtCore.QPointF(right, top + 120.0),
                 "an edge or the circle"),
                ("an edge 7 units beside its middle", QtCore.QPointF(right - 7.0, top + 120.0),
                 "the letter"),
                ("a corner's dot 3 units beside its middle",
                 QtCore.QPointF(right - beside, top + beside),
                 "the letter")):
            if not drag_letter_to(where):
                continue
            zoom_to(close_up(), QtCore.QPointF(right - 400.0, top + 200.0))
            zoom_to(0.5, where)
            near = {it.type() for it in page_view().items(page_view().mapFromScene(where))}
            check("the letter with %s: that is within reach" % what,
                  (VERTEX if "corner" in what else EDGE) in near, sorted(near))
            lit, took = hovered(where), pressed(where)
            note("INFO the letter with %s: lights %s, the press takes %s" % (what, lit, took))
            check("the letter with %s: what lights up is what the press takes" % what,
                  (lit == letter_lights) == (took == "the letter"), (lit, took))
            check("the letter with %s: %s takes the press" % (what, wins), took == wins, took)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
