# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Dimension tool's preview label over an edge: the edge (register 837).

The smart Dimension tool, an edge picked: its preview dimension's label
follows the pointer, its centre on it, and the tool has switched the label
off for the pointer (setPickable(false): no hover, no buttons). The pointer
then on a second edge has both under it, and the order's rule 694 -- a
dimension's text lying on an edge, the pointer on both: the text -- took the
label. The hover was steered to the first thing above it that takes hover,
the view, and turned off on everything above that, the edge included: the
edge under the pointer was not preselected, though a click still picked it.
Only on the view's outline, where the view itself is under the pointer (dell's
reads): inside, the view is not, nothing was steered, and Qt hovered the edge.

A page with its frames shown, as the user had it -- and a view shows its frame
anyway while anything of it is selected, as the tool's first pick is. A view
is under the pointer only in a band 2 mm wide along its frame line
(QGIView::shape()), which on the right lies within a millimetre of the outline
(dell's reads of the user's session: the frame line 0.7 mm outside the right
outline edge, the pointer on that edge inside the band). One view from the
front at scale 1.5 of a 100 x 60 x 52 box and a 40 x 10 x 20 block standing
out of its front face at the middle -- the block's outline lies inside the
view's -- the page at a zoom forced to 1.976 px a mm, the same on every
platform. An edge is lit when it is drawn in the colour its control's hover
gave it, read from the page's picture a little beside the pointer, clear of
the preview's label and lines. Not the preselection: the tool makes its
preview again as the pointer moves, and deleting an object drops any
preselection (Selection; register 846), while the edge stays lit. Claims:
  - before the tool, the pointer on the right and the bottom outline edges and
    on the block's bottom edge: each is preselected and drawn lit (control);
  - the tool started with nothing picked, the left edge clicked: a preview
    dimension, its label switched off;
  - the pointer moved onto the right outline edge at three heights, at each on
    it and 2 px either side where its pick band still takes it: the preview's
    label lies under the pointer, switched off, and the edge is lit, not the
    view. The preview's own lines run through its label, so through the
    pointer: they are switched off with it;
  - the view itself lay under the pointer at one of those points at least:
    the user's case, which the row is about;
  - the same on the block's bottom edge, inside the view (control: Qt hovered
    it before the fix too);
  - the tool closed, an ordinary dimension of the bottom edge made by its
    command, its text moved across the edge: the pointer on the text's middle
    has the dimension preselected -- a pickable dimension's text over an
    outline edge is still the text (694).
A pickable dimension's text over an edge is still the text (694):
GuiTdLabelOverEdgePress.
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
DOC = "PreviewLabelOverEdge"
UT = QtWidgets.QGraphicsItem.UserType
DATUM_LABEL = UT + 107
EDGE = UT + 103
VIEW_PART = UT + 102
ZOOM = 0.1976          # 1.976 px a mm: the scene has 10 units a mm
SCALE = 1.5
HALF_W, HALF_H = 50 * SCALE, 26 * SCALE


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


def key(k):
    w = page_view()
    w.setFocus()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "") \
        if pre and pre.ObjectName else None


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


def recompute(doc, view):
    doc.recompute()
    end = time.monotonic() + 30
    while view.waitingForResult() and time.monotonic() < end:
        settle(0.1)
    settle(0.5)


def glide(start, end, steps=8):
    """the pointer from \a start to \a end (scene) in steps, no button held"""
    for i in range(1, steps + 1):
        t = i / steps
        p = QtCore.QPointF(start.x() + (end.x() - start.x()) * t,
                           start.y() + (end.y() - start.y()) * t)
        mouse(QtCore.QEvent.MouseMove, vp_pt(p))
        settle(0.05)
    settle(0.4)


def away(page):
    mouse(QtCore.QEvent.MouseMove, vp_pt(scene_pt(8.0, page.Template.Height.Value - 8.0)))
    settle(0.4)


def strip(x, y, vertical=False, half=4):
    """the page's pixels across the line at (x, y) mm: a column of them across
    a horizontal line, a row across a vertical one"""
    img = page_view().viewport().grab().toImage()
    ratio = img.devicePixelRatio()
    p = vp_pt(scene_pt(x, y))
    px, py = int(round(p.x() * ratio)), int(round(p.y() * ratio))
    if vertical:
        return [img.pixelColor(px + d, py) for d in range(-half, half + 1)
                if 0 <= px + d < img.width()]
    return [img.pixelColor(px, py + d) for d in range(-half, half + 1)
            if 0 <= py + d < img.height()]


def diff(a, b):
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


def dimensions(doc):
    return [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")]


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
        block = doc.addObject("Part::Box", "Block")
        block.Length, block.Width, block.Height = 40, 10, 20
        block.Placement.Base = FreeCAD.Vector(-20, -40, -10)
        view.Source = [box, block]
        view.Direction = FreeCAD.Vector(0, -1, 0)
        view.ScaleType = "Custom"
        view.Scale = SCALE
        view.X, view.Y = 120, 120
        recompute(doc, view)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        page.ViewObject.doubleClicked()
        settle(1.5)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        if not page.ViewObject.ShowFrames:
            FreeCADGui.runCommand("TechDraw_ToggleFrame")
            settle(0.5)
        check("the page's frames are shown, as the user had them", page.ViewObject.ShowFrames)
        gv.resetTransform()
        gv.scale(ZOOM, ZOOM)
        gv.centerOn(scene_pt(page.Template.Width.Value / 2, page.Template.Height.Value / 2))
        settle(0.5)
        note("INFO pick by kind: %s" % FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/TechDraw/General").GetBool("PickByKind", True))
        cx, cy = view.X.Value, view.Y.Value
        bottom_y = cy - HALF_H
        right_x = cx + HALF_W
        left = scene_pt(cx - HALF_W, cy)
        aside = 12.0

        def control(name, x, y, vertical):
            """the edge at (x, y) page mm hovered with no tool: its name, and the
            colour it is lit in, read beside the pointer"""
            sx, sy = (x, y + aside) if vertical else (x + aside, y)
            away(page)
            plain = strip(sx, sy, vertical)
            mouse(QtCore.QEvent.MouseMove, vp_pt(scene_pt(x, y)))
            settle(0.4)
            hovered = strip(sx, sy, vertical)
            pre = preselected()
            away(page)
            best = max(range(len(plain)), key=lambda i: diff(plain[i], hovered[i]))
            ok = check("before the tool, the pointer on %s: an edge of the view is preselected "
                       "and drawn lit beside the pointer" % name,
                       pre is not None and pre[0] == view.Name and pre[1].startswith("Edge")
                       and diff(plain[best], hovered[best]) > 120,
                       (pre, plain[best].name(), hovered[best].name()))
            return (pre[1], hovered[best]) if ok else (None, None)

        # controls: the outline's right and bottom edges, the block's bottom edge
        ys = [cy - 20.0, cy, cy + 20.0]
        right, right_lit = control("the right edge, the view's outline", right_x, ys[0], True)
        bottom, _ = control("the bottom edge, the view's outline", cx - 30.0, bottom_y, False)
        inner_y = cy - 10.0 * SCALE
        inner_along = [cx - 12.0 * SCALE, cx + 8.0 * SCALE]
        inner, inner_lit = control("the block's bottom edge, inside the view",
                                   inner_along[0], inner_y, False)
        if None in (right, bottom, inner) or len({right, bottom, inner}) != 3:
            note("INFO the controls: %s" % ((right, bottom, inner),))
            return

        # the tool, nothing picked; the left edge clicked
        FreeCADGui.Selection.clearSelection()
        before = set(d.Name for d in dimensions(doc))
        FreeCADGui.runCommand("TechDraw_Dimension")
        settle(1.0)
        mouse(QtCore.QEvent.MouseMove, vp_pt(left))
        settle(0.3)
        mouse(QtCore.QEvent.MouseButtonPress, vp_pt(left), QtCore.Qt.LeftButton,
              QtCore.Qt.LeftButton)
        mouse(QtCore.QEvent.MouseButtonRelease, vp_pt(left), QtCore.Qt.LeftButton,
              QtCore.Qt.NoButton)
        settle(1.0)
        made = [d for d in dimensions(doc) if d.Name not in before]
        if not check("the left edge clicked with the tool: a preview dimension", made,
                     [d.Name for d in made]):
            return
        note("INFO the preview: %s, %s" % (made[-1].Name, made[-1].Type))

        # the pointer onto the right outline edge, and the block's edge: the
        # preview's label follows it
        start = left
        spots = [("the right edge, the view's outline,", right_x, y, True, right, right_lit)
                 for y in ys]
        spots += [("the block's bottom edge, inside the view,", x, inner_y, False, inner,
                   inner_lit) for x in inner_along]
        view_under = 0
        for name, x, y, vertical, want, lit in spots:
            on_line = vp_pt(scene_pt(x, y))
            for d in (0, -2, 2):
                shift = QtCore.QPoint(d, 0) if vertical else QtCore.QPoint(0, d)
                target = page_view().mapToScene(on_line + shift)
                glide(start, target)
                start = target
                where = "%s at %s %+.0f mm, %+d px" % (
                    name, "y" if vertical else "x",
                    ((y - cy) if vertical else (x - cx)) / SCALE, d)
                vp = vp_pt(target)
                types = [it.type() - UT for it in page_view().items(vp)]
                if EDGE - UT not in types:
                    note("INFO %s: outside the edge's pick band" % where)
                    continue
                if VIEW_PART - UT in types:
                    view_under += 1
                note("INFO %s: under the pointer %s" % (where, types))
                # the tool makes its preview again as the pointer moves: the
                # one there is now, the newest not placed
                now = [dd for dd in dimensions(doc) if dd.Name not in before]
                lab = label_item(now[-1]) if now else None
                under = lab is not None and lab.sceneBoundingRect().contains(target)
                check("the tool, the pointer on %s: the preview's label lies under it, "
                      "switched off" % where,
                      under and not lab.acceptHoverEvents(),
                      (under, lab.acceptHoverEvents() if lab is not None else None))
                sx, sy = (x, y + aside) if vertical else (x + aside, y)
                nearest = min(diff(c, lit) for c in strip(sx, sy, vertical))
                check("the tool, the pointer on %s: the edge is lit, not the view" % where,
                      nearest < 60, (nearest, lit.name()))
                note("INFO %s: the preselection %s (%s wanted)" % (where, preselected(), want))
        check("on the right outline edge the view itself lay under the pointer somewhere "
              "(its frame's band: the user's case)", view_under > 0, view_under)
        key(QtCore.Qt.Key_Escape)
        settle(0.5)
        key(QtCore.Qt.Key_Escape)
        settle(0.5)
        away(page)
        note("INFO the tool closed: dimensions %s" % [d.Name for d in dimensions(doc)])

        # an ordinary dimension's text over the outline edge: the text (694)
        before = set(d.Name for d in dimensions(doc))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, bottom)
        FreeCADGui.runCommand("TechDraw_HorizontalDimension")
        settle(1.5)
        recompute(doc, view)
        FreeCADGui.Selection.clearSelection()
        made = [d for d in dimensions(doc) if d.Name not in before]
        if not check("the tool closed, the bottom edge's dimension made by its command",
                     made, [d.Name for d in made]):
            return
        dim = made[0]
        edge_scene_y = scene_pt(0, bottom_y).y()
        for _ in range(5):
            lab = label_item(dim)
            if lab is None:
                break
            c = lab.sceneBoundingRect().center()
            off = (edge_scene_y + 0.4 * 10.0 - c.y()) / 10.0
            if abs(off) < 0.02:
                break
            dim.Y = float(dim.Y) - off
            recompute(doc, view)
        lab = label_item(dim)
        if not check("its text is drawn, and takes the pointer",
                     lab is not None and lab.acceptHoverEvents()):
            return
        r = lab.sceneBoundingRect()
        if not check("its text lies across the bottom edge", r.top() < edge_scene_y < r.bottom(),
                     (r.top(), edge_scene_y, r.bottom())):
            return
        mouse(QtCore.QEvent.MouseMove, vp_pt(r.center()))
        settle(0.4)
        pre = preselected()
        check("the pointer on its text's middle, over the outline edge: the dimension is "
              "preselected (694)", pre == (dim.Name, ""), pre)
        away(page)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
