# SPDX-License-Identifier: LGPL-2.1-or-later
"""On a TechDraw page, every line item is picked within the same few screen
pixels as an edge, at any zoom.

Register 602, the follow-up: the user asked about picking in general
("there is a general picking problem in Techdraw, how is the picking radius
decided. It should be in pixels"). 602 put a view's edges and vertices,
and everything built on an edge -- dimension and balloon lines, section
lines, a detail's highlight -- on a band in screen pixels
(Mod/TechDraw/General/EdgePickRadius, 5). Left out were a leader's line,
a 1-pixel hairline, and every arrow head, picked on its own area on the
paper and nothing round it.

A box seen from the front (40 x 30 mm), and on it: a horizontal leader
with an arrow, a length dimension above it, a balloon with a horizontal
leader, a section line across it and a detail's circle. For each line item
a point P on its line and a direction off it clear of anything else of the
same object; a press at P, zoomed in, says what a press on the item picks.
Claims, the page drawn by Qt and then by the page renderer, each by a
pointer moved onto a viewport pixel and a press there (offsets in whole
viewport pixels: Qt takes the pixel's square, so "within 5" is claimed at
3 and "beyond" at 9):
  - zoomed in (7 pixels a page unit) and zoomed out (0.2 pixels a unit),
    3 pixels off each line picks what a press on it picks, and 9 pixels off
    does not: the leader's line, the dimension's line, the balloon's line,
    the section line and the detail's circle;
  - zoomed in, 3 pixels beside an arrow head (the leader's, the
    dimension's), level with its middle, picks what a press on its line
    picks, and 9 pixels beside does not;
  - a press on the balloon's line, until 602 picked by its label alone,
    selects the balloon, and a drag from there moves nothing; a Ctrl press
    there takes the selected balloon away;
  - in every row the hover named what the press picked (but for the
    section line and the detail's circle, which are not hovered yet:
    register 608).
On 936a4f6c02 (602 as first pushed) the leader, arrow and balloon rows
fail; the rest pass there, 602 having moved them.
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
DOC = "PickRadiusLineItems"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
UT = QtWidgets.QGraphicsItem.UserType
T_EDGE = UT + 103
T_DIM = UT + 106
T_ARROW = UT + 109
T_BALLOON = UT + 140
T_PRIM = UT + 170
T_SECTION_LINE = UT + 172
T_DIM_LINES = UT + 175
T_HIGHLIGHT = UT + 176
T_LEADER = UT + 232
RENDER_KEYS = ("PageRendererVg", "PageRendererVgComposite")
HAD_BOOLS = {k: (GEN.GetBool(k, k == "PageRendererVgComposite"), k in GEN.GetBools())
             for k in RENDER_KEYS}
STATE = {"done": False, "keep": []}
#: viewport pixels a page unit, zoomed in and zoomed out
NEAR, FAR = 7.0, 0.2
VIEW_X, VIEW_Y = 120.0, 120.0
#: a section line and a detail's circle are picked but not hovered: the
#: hover is register 608's (dell), not this one's
NO_HOVER = ("the section line", "the detail's circle")
DETAIL_R = 5.0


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


def mouse(kind, pixel, button=Qt.NoButton, buttons=Qt.NoButton, mods=Qt.NoModifier):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pixel), QtCore.QPointF(vp.mapToGlobal(pixel)),
                           button, buttons, mods)
    QtWidgets.QApplication.sendEvent(vp, ev)


def leave():
    QtWidgets.QApplication.sendEvent(page_view().viewport(), QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.1)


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


def pixel_of(scene_pt):
    return page_view().mapFromScene(scene_pt)


def under(pixel):
    """the item types under a viewport pixel, topmost first"""
    return [str(it.type() - UT) for it in page_view().items(pixel)][:8]


def scene_items():
    its = page_view().scene().items()
    STATE["keep"].append(its)
    return its


def centred_on_it(item):
    """the middle of the item's box lies on the item itself"""
    return item.contains(item.mapFromScene(item.sceneBoundingRect().center()))


def owned(owner_type, kind):
    """the visible items of a type under the one item of another type"""
    its = scene_items()
    owners = [it for it in its if it.type() == owner_type]
    if len(owners) != 1:
        return []
    return [it for it in its if it.type() == kind and it.isVisible()
            and owners[0].isAncestorOf(it)]


def widest(found, along):
    """the item longest along x (along=0) or y (along=1)"""
    if not found:
        return None
    return max(found, key=lambda it: (it.sceneBoundingRect().width(),
                                      it.sceneBoundingRect().height())[along])


def head(arrow):
    """an arrow head lying along x: (its middle, the half width of the head
    there, in page units). A filled head is a third as wide as it is long;
    its box is the head and any pick band round it, the same on each side,
    so the head's length is (long - short) * 3 / 2 either way"""
    r = arrow.sceneBoundingRect()
    size = (r.width() - r.height()) * 1.5
    return r.center(), size / 12.0


def make():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 30
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    front = doc.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [box]
    front.Direction = (0.0, -1.0, 0.0)
    front.ScaleType = "Custom"
    front.Scale = 1.0
    front.X, front.Y = VIEW_X, VIEW_Y
    doc.recompute()
    settle(3)
    # every line thin, 0.1 mm: a line's ink is always picked where it is
    # drawn, and zoomed in a thick one's reaches past 9 pixels
    front.ViewObject.LineWidth = 0.1
    front.ViewObject.HiddenWidth = 0.1  # the section line's
    front.ViewObject.IsoWidth = 0.1  # the detail's circle's
    top = None
    for i in range(12):
        try:
            e = front.getEdgeByIndex(i)
        except ValueError:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.y - b.y) < 1e-6 and abs(a.x - b.x) > 30 and (top is None or a.y > top[1]):
            top = (i, a.y)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
    dim.Type = "DistanceX"
    dim.References2D = [(front, "Edge%d" % top[0])]
    page.addView(dim)
    dim.X, dim.Y = 0.0, 30.0
    # a section across the box, its line upright 12 mm right of the middle
    sec = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [box]
    sec.BaseView = front
    sec.ScaleType = "Custom"
    sec.Scale = 1.0
    sec.Direction = (1.0, 0.0, 0.0)
    sec.SectionNormal = (1.0, 0.0, 0.0)
    sec.SectionOrigin = FreeCAD.Vector(32, 10, 15)
    sec.X, sec.Y = VIEW_X + 70, VIEW_Y
    # a detail's circle left of the middle, inside the outline
    det = doc.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(det)
    det.Source = [box]
    det.BaseView = front
    det.Direction = front.Direction
    det.AnchorPoint = FreeCAD.Vector(-8, 0, 0)
    det.Radius = DETAIL_R
    det.X, det.Y = VIEW_X, VIEW_Y - 70
    # a horizontal leader below the box, its arrow at its right end
    lead = doc.addObject("TechDraw::DrawLeaderLine", "Leader")
    page.addView(lead)
    lead.LeaderParent = front
    lead.X, lead.Y = -30.0, -30.0
    # way points in page units (a tenth of a mm): 30 mm long
    lead.WayPoints = [FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(-300, 0, 0)]
    # a balloon left of the box, its leader horizontal
    bal = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    bal.SourceView = front
    bal.Text = "7"
    bal.OriginX, bal.OriginY = -15.0, 8.0
    bal.X, bal.Y = -45.0, 8.0
    page.addView(bal)
    doc.recompute()
    for o in (dim, lead, bal):
        o.ViewObject.LineWidth = 0.1
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc


def targets():
    """(name, P, unit direction off the line, is an arrow) for each item,
    in scene coordinates, measured on the page as drawn"""
    out = []
    line = widest(owned(T_LEADER, T_PRIM), 0)
    if line is not None:
        out.append(("the leader's line", line.sceneBoundingRect().center(),
                    QtCore.QPointF(0, -1), None))
    arrows = owned(T_LEADER, T_ARROW)
    if arrows:
        c, half = head(arrows[0])
        note("INFO the leader's arrow head: box %s, half width at its middle %.2f"
             % (arrows[0].sceneBoundingRect(), half))
        out.append(("the leader's arrow head", c, QtCore.QPointF(0, -1), half))
    arrows = sorted(owned(T_DIM, T_ARROW), key=lambda it: it.sceneBoundingRect().center().x())
    if len(arrows) == 2:
        a, b = arrows[0].sceneBoundingRect().center(), arrows[1].sceneBoundingRect().center()
        # a quarter of the way along, clear of the value in the middle
        out.append(("the dimension's line", QtCore.QPointF(a.x() + 0.25 * (b.x() - a.x()), a.y()),
                     QtCore.QPointF(0, 1), None))
        c, half = head(arrows[0])
        note("INFO the dimension's arrow head: box %s, half width at its middle %.2f"
             % (arrows[0].sceneBoundingRect(), half))
        out.append(("the dimension's arrow head", c, QtCore.QPointF(0, 1), half))
    line = widest(owned(T_BALLOON, T_DIM_LINES), 0)
    if line is not None:
        out.append(("the balloon's line", line.sceneBoundingRect().center(),
                    QtCore.QPointF(0, -1), None))
    # the line itself, not the ISO extension ticks: those are one item whose
    # box reaches from the top tick to the bottom one, as tall as the line's
    # and centred on nothing; which of the two comes first in the scene's
    # item order differs from box to box (dwin's Windows had the ticks first)
    # the line is the tallest of the edges centred on themselves (the short
    # marks at its ends are centred too) and the only one that tall; a tie
    # fails the leg's row for it rather than leaving the choice to the item
    # order
    centred = []
    for it in owned(T_SECTION_LINE, T_EDGE):
        r = it.sceneBoundingRect()
        on = centred_on_it(it)
        note("INFO a section line edge: box centre (%.1f, %.1f), height %.1f, centred on it %s"
             % (r.center().x(), r.center().y(), r.height(), on))
        if on:
            centred.append(it)
    top = max([it.sceneBoundingRect().height() for it in centred] or [0.0])
    tallest = [it for it in centred if it.sceneBoundingRect().height() > top - 0.5]
    STATE["section_centred"] = len(tallest) if centred else 0
    line = tallest[0] if len(tallest) == 1 else None
    if line is not None:
        out.append(("the section line", line.sceneBoundingRect().center(),
                    QtCore.QPointF(1, 0), None))
    circle = owned(T_HIGHLIGHT, T_EDGE)
    if circle:
        c = circle[0].sceneBoundingRect().center()
        out.append(("the detail's circle", QtCore.QPointF(c.x(), c.y() - DETAIL_R * 10.0),
                    QtCore.QPointF(0, -1), None))
    return out


def agrees(hovered, picked):
    """the hover named the object the press picked, or nothing if none"""
    if not picked:
        return hovered[0] == ""
    return hovered[0] in [p[0] for p in picked]


def owner_of(picked):
    return sorted(set(p[0] for p in picked))


def rows(leg, name, p, n, half, k, tag, hover_rows):
    """zoomed to k: the press on the item, then 3 and 9 pixels off it"""
    zoom(k, p)
    base = pixel_of(p)
    if half is not None:
        # beside the head, level with its middle: the flank is half the
        # head's width there off the axis
        base = base + QtCore.QPoint(round(n.x() * half * k), round(n.y() * half * k))
    hovered, ref = press(pixel_of(p))
    want = owner_of(ref)
    if not check("%s: %s: a press on it picks something" % (leg, name + tag), bool(want),
                 "picked %s, hover %s, under %s" % (ref, hovered, under(pixel_of(p)))):
        return
    note("INFO %s: %s%s picks %s" % (leg, name, tag, want))
    for off, near in ((3, True), (9, False)):
        pix = base + QtCore.QPoint(round(n.x() * off), round(n.y() * off))
        below = under(pix)
        hovered, picked = press(pix)
        got = owner_of(picked)
        hit = bool(got) and set(got) <= set(want)
        what = "picks it" if near else "does not"
        check("%s: %s%s, %d px off %s" % (leg, name, tag, off, what), hit == near,
              "picked %s, hover %s, under %s" % (picked, hovered, below))
        if name not in NO_HOVER:
            hover_rows.append(("%s%s, %d px off" % (name, tag, off), agrees(hovered, picked),
                               hovered, picked))


def balloon_rows(leg, doc, found):
    """a press on the balloon's line selects it and drags nothing; Ctrl
    takes it away again"""
    at = [t for t in found if t[0] == "the balloon's line"]
    if not at:
        return
    _, p, n, _ = at[0]
    bal = doc.getObject("Balloon")
    zoom(NEAR, p)
    pix = pixel_of(p)
    was = (bal.X, bal.Y, bal.OriginX, bal.OriginY)
    FreeCADGui.Selection.clearSelection()
    leave()
    mouse(QtCore.QEvent.MouseMove, pix)
    settle(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, pix, Qt.LeftButton, Qt.LeftButton)
    settle(0.1)
    for step in range(1, 7):
        mouse(QtCore.QEvent.MouseMove, pix + QtCore.QPoint(5 * step, 5 * step), Qt.NoButton,
              Qt.LeftButton)
        settle(0.05)
    mouse(QtCore.QEvent.MouseButtonRelease, pix + QtCore.QPoint(30, 30), Qt.LeftButton,
          Qt.NoButton)
    settle(0.5)
    now = (bal.X, bal.Y, bal.OriginX, bal.OriginY)
    check("%s: a drag from the balloon's line selects the balloon" % leg,
          owner_of(selected()) == ["Balloon"], selected())
    check("%s: ... and moves nothing" % leg,
          all(abs(float(a) - float(b)) < 1e-6 for a, b in zip(was, now)), (was, now))
    mouse(QtCore.QEvent.MouseMove, pix)
    settle(0.2)
    mouse(QtCore.QEvent.MouseButtonPress, pix, Qt.LeftButton, Qt.LeftButton, Qt.ControlModifier)
    settle(0.1)
    mouse(QtCore.QEvent.MouseButtonRelease, pix, Qt.LeftButton, Qt.NoButton, Qt.ControlModifier)
    settle(0.4)
    check("%s: a Ctrl press on the selected balloon's line takes it away" % leg,
          "Balloon" not in owner_of(selected()), selected())
    FreeCADGui.Selection.clearSelection()


def scenario(leg, on):
    doc = make()
    renderer(on)
    if not check("%s: the page is shown" % leg, page_view() is not None):
        FreeCAD.closeDocument(doc.Name)
        return
    zoom(1.0, QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    found = targets()
    names = [t[0] for t in found]
    check("%s: one section line edge is the tallest centred on itself, the line" % leg,
          STATE.get("section_centred") == 1,
          "%s of them, the INFO lines above list each" % STATE.get("section_centred"))
    check("%s: every line item is on the page" % leg, len(found) == 7, names)
    for name, p, n, half in found:
        note("INFO %s: %s at scene (%.1f, %.1f)" % (leg, name, p.x(), p.y()))
    hover_rows = []
    for name, p, n, half in found:
        rows(leg, name, p, n, half, NEAR, ", zoomed in", hover_rows)
        if half is None:
            rows(leg, name, p, n, half, FAR, ", zoomed out", hover_rows)
    balloon_rows(leg, doc, found)
    for name, ok, hovered, picked in hover_rows:
        check("%s: the hover named what the press picked -- %s" % (leg, name), ok,
              "hover %s, picked %s" % (hovered, picked))
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(1)


def run():
    try:
        mw().showMaximized()
        settle(1)
        scenario("drawn by Qt", False)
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
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
