# SPDX-License-Identifier: LGPL-2.1-or-later
"""The page renderer shows every change of selection on a TechDraw page.

Register 403. With the page renderer on (Mod/TechDraw/General/
PageRendererVg), what a view shows of its state -- preselected, selected --
is fed to the layer again when the scene reports where its Qt items
changed (QGraphicsScene::changed). A change of an item's selection reaches
changed() with no area at all, so it marked no view: a second edge of a view
already selected was not lit, and one of two selected edges taken away
stayed lit after it was deselected -- on every profile.

Two things hid it from a first selection, and neither is the mechanism: on
most window layouts a whole-scene update came with each selection (from
where is not known) and fed every view again; and with frames off a view
whose frame state flips is fed again in full (register 373). The second
run (GuiTdVgSelectionRefeedsDocksAndBottomOverlay) starts from a profile
with an overlay at the bottom and the tree and property views enabled as
docks of their own: with that combination no whole-scene update comes, and
before 373 even a first selection was not lit.

The page now listens to the scene's selectionChanged as well and feeds again
the views whose selected items changed, and no other.

Two pages are open at once, as tabs: the view area is turned off for the
run and put back after (in it, a page opened takes the place of the one
shown).

Claims, the page read back into a raster viewport and compared with the
picture before (pixels that changed, and of those how many are in a
highlight colour):
  - for edges, vertices (with frames on, which draws them) and faces of a
    view: one selected is lit, a second of the same view lit as well, one
    of the two taken away goes out with the other still lit, all cleared
    the page is as before;
  - a dimension, a balloon and an annotation selected are lit, and cleared
    the page is as before;
  - a selection moved from an edge of one view to an edge of another marks
    exactly those two views to be fed again (vgSelectionMarks); where no
    whole-scene update came with it, exactly two feeds (vgViewFeeds);
  - a view picked in the tree is lit and goes out cleared; an edge clicked
    on the page is lit, and a click on the empty sheet clears it all;
  - a view hidden, and a view deleted, while an edge of it is selected:
    the program carries on, and a selection after it is lit;
  - with a second page open, a selection on the first marks nothing on it
    and feeds it nothing: a view of another page selected no longer redraws
    this page's frames;
  - frames off, a view selected shows its frame and dots on its own page,
    and deselected they go;
  - a view moved to the second page while selected, a view copied to it,
    and a view on no page selected: the program carries on, and only the
    page the view is on marks it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "VgSelectionRefeeds"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False), ("PageRendererVgRoundLineWidth", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
STATE = {"done": False}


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


def pages():
    return [v for v in mw().findChildren(QtWidgets.QGraphicsView)
            if v.metaObject().className() == "TechDrawGui::QGVPage"]


def title_of(view):
    w = view
    while w is not None and w.metaObject().className() != "TechDrawGui::MDIViewPage":
        w = w.parentWidget()
    return w.windowTitle() if w is not None else ""


def page_view(page):
    """the page view of that page: its window is titled with the page's
    label, then a space (another page's label may start with this one's)"""
    for v in pages():
        t = title_of(v).replace("[*]", "").strip()
        if t == page.Label or t.startswith(page.Label + " "):
            return v
    return None


def prop(view, name):
    n = view.property(name) if view is not None else None
    return int(n) if n is not None else None


def counted(gv):
    """what the layer covers and Qt paints, read right after a whole paint
    of the viewport: every paint sets both anew, and a later partial repaint
    holding no item (a strip of a large window) leaves 0 and 0, so a read
    after update() and a wait may see that strip instead of the page"""
    gv.viewport().repaint()
    return prop(gv, "vgItemsCovered"), prop(gv, "vgItemsPainted")


def renderer(on):
    """the page renderer read back into a raster viewport (a widget grab
    cannot read a GL one)"""
    # Composite off: the rows compare pixels read with QWidget.grab(), which needs the raster
    # readback; under a seed that opened the page composited, this flip also covers the
    # switch from a GL viewport back to raster (register 417).
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVgRoundLineWidth", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def grab():
    v = STATE["gv"]
    img = v.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    return img


def compare(a, b):
    """pixels that differ, and how many more of b's are in a colour than a's
    (in a highlight colour)"""
    w, h = min(a.width(), b.width()), min(a.height(), b.height())
    differ = 0
    more = 0
    for y in range(h):
        for x in range(w):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if pa == pb:
                continue
            differ += 1
            more += lit(pb) - lit(pa)
    return differ, more


def lit(p):
    """in a highlight colour: green over the rest (selected), or red and
    green over blue (preselected); the page itself is black on white"""
    r, g, b = (p >> 16) & 255, (p >> 8) & 255, p & 255
    return int(g - max(r, b) > 12 or min(r, g) - b > 40)


def shot(tag):
    settle(1.2)
    img = grab()
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def sel(obj, sub=""):
    FreeCADGui.Selection.addSelection(DOC, obj.Name, sub)


def unsel(obj, sub=""):
    FreeCADGui.Selection.removeSelection(DOC, obj.Name, sub)


def clear():
    FreeCADGui.Selection.clearSelection()


def make():
    doc = FreeCAD.newDocument(DOC)
    plate = Part.makeBox(40, 30, 10)
    plate = plate.cut(Part.makeCylinder(5, 10, FreeCAD.Vector(20, 15, 0)))
    src = doc.addObject("Part::Feature", "Plate")
    src.Shape = plate
    tmpl_path = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                             "A4_Landscape_blank.svg")
    made = {}
    for name in ("PageB", "Page"):
        page = doc.addObject("TechDraw::DrawPage", name)
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
        tmpl.Template = tmpl_path
        page.Template = tmpl
        made[name] = page
    page = made["Page"]
    views = []
    # the first seen at a slant: faces of its own side by side, edges and
    # corners apart from each other
    for name, direction, x in (("Front", (1.0, -1.0, 1.0), 90), ("Top", (0.0, -1.0, 0.0), 200)):
        v = doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(v)
        v.Source = [src]
        v.Direction = direction
        v.X, v.Y = x, 140
        v.Scale = 2.0
        views.append(v)
    other = doc.addObject("TechDraw::DrawViewPart", "Other")
    made["PageB"].addView(other)
    other.Source = [src]
    other.Direction = (0.0, 0.0, 1.0)
    other.X, other.Y = 150, 100
    doc.recompute()
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(views[1], "Edge0")]
    page.addView(dim)
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = views[0]
    balloon.OriginX = 10.0
    balloon.OriginY = 10.0
    page.addView(balloon)
    balloon.X, balloon.Y = 40.0, 40.0
    anno = doc.addObject("TechDraw::DrawViewAnnotation", "Anno")
    anno.Text = ["A note"]
    page.addView(anno)
    anno.X, anno.Y = 240.0, 40.0
    side = doc.addObject("TechDraw::DrawViewPart", "Side")
    page.addView(side)
    side.Source = [src]
    side.Direction = (1.0, 0.0, 0.0)
    side.X, side.Y = 150.0, 60.0
    views.append(side)
    doc.recompute()
    settle(3)
    return doc, page, made["PageB"], views, dim, balloon, anno


def kind_rows(kind, view, a, b, frames=False):
    """one selected, a second of the same view, one of the two taken away,
    all cleared. With frames on for vertices: with them off a view's
    vertices are not drawn until something of the view is selected"""
    clear()
    settle(0.5)
    if frames:
        STATE["page"].ViewObject.ShowFrames = True
        settle(1.0)
        base = shot("%s-base" % kind)
    else:
        base = STATE["base"]
    sel(view, a)
    one = shot("%s-one" % kind)
    note("INFO %s: %s selected, the scene's selected items %s" % (
        kind, a, [i.type() for i in STATE["gv"].scene().selectedItems()]))
    d, more = compare(base, one)
    check("%s: one selected is lit" % kind, d > 20 and more > 10,
          "%d pixels differ, %d more coloured" % (d, more))
    sel(view, b)
    two = shot("%s-two" % kind)
    d, more = compare(one, two)
    check("%s: a second of the same view selected is lit as well" % kind,
          d > 20 and more > 10, "%d pixels differ, %d more coloured" % (d, more))
    unsel(view, a)
    left = shot("%s-one-taken-away" % kind)
    d, more = compare(two, left)
    check("%s: one of the two taken away goes out" % kind, d > 20 and more < -10,
          "%d pixels differ, %d more coloured" % (d, more))
    d, more = compare(base, left)
    check("%s: ... the other still lit" % kind, d > 20 and more > 10,
          "%d pixels differ from none selected, %d more coloured" % (d, more))
    clear()
    gone = shot("%s-cleared" % kind)
    d, _ = compare(base, gone)
    check("%s: all cleared, the page is as before" % kind, d == 0, "%d pixels differ" % d)
    if frames:
        STATE["page"].ViewObject.ShowFrames = False
        settle(1.0)


def object_rows(tag, obj):
    base = STATE["base"]
    gv = STATE["gv"]
    clear()
    settle(0.5)
    covered, painted = counted(gv)
    sel(obj)
    lit = shot("%s-selected" % tag)
    d, more = compare(base, lit)
    note("INFO %s: layer covers %s items, Qt paints %s, before; selected: covers %s, paints %s"
         % ((tag, covered, painted) + counted(gv)))
    check("%s selected is lit" % tag, d > 20 and more > 10,
          "%d pixels differ, %d more coloured" % (d, more))
    clear()
    gone = shot("%s-cleared" % tag)
    d, _ = compare(base, gone)
    check("%s: cleared, the page is as before" % tag, d == 0, "%d pixels differ" % d)


def where(view, sub):
    """a viewport point on an element: selected by script, read off the
    scene's selected item, let go"""
    gv = STATE["gv"]
    clear()
    settle(0.3)
    sel(view, sub)
    settle(0.3)
    items = gv.scene().selectedItems()
    r = items[0].sceneBoundingRect() if items else None
    clear()
    settle(0.5)
    return gv.mapFromScene(r.center()) if r is not None else None


def click(point):
    gv = STATE["gv"]
    QtTest.QTest.mouseMove(gv.viewport(), point)
    QtTest.QTest.mouseClick(gv.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, point)
    # the pointer moves on, as a user's does: nothing preselected
    QtTest.QTest.mouseMove(gv.viewport(), QtCore.QPoint(2, 2))


def run():
    try:
        # two pages open at once: as tabs, the view area off for the run (in
        # it, a page opened takes the place of the one shown)
        STATE["area"] = VIEW.GetBool("UseViewArea", True)
        VIEW.SetBool("UseViewArea", False)
        doc, page, page_b, views, dim, balloon, anno = make()
        front, top, side = views
        page_b.ViewObject.doubleClicked()
        settle(3)
        note("INFO opened the second page: %s" % [title_of(v) for v in pages()])
        page.ViewObject.doubleClicked()
        settle(3)
        gv, gv_b = page_view(page), page_view(page_b)
        note("INFO page views: %s" % [title_of(v) for v in pages()])
        if not check("both pages have their view, the first shown",
                     gv is not None and gv_b is not None and gv.isVisible()):
            return
        STATE["gv"], STATE["gv_b"] = gv, gv_b
        STATE["page"] = page
        renderer(True)
        gv.resetTransform()
        # the views, the balloon and the note, large enough that a line is
        # more than a pixel: page millimetres 40 to 240 across, 40 to 200 up
        gv.fitInView(QtCore.QRectF(400.0, -2000.0, 2000.0, 1600.0), QtCore.Qt.KeepAspectRatio)
        clear()
        settle(2.0)
        STATE["base"] = shot("0-base")
        covered = counted(gv)[0]
        check("the page renderer draws the page", (covered or 0) > 20,
              "covers %s items" % covered)

        kind_rows("edges", front, "Edge0", "Edge1")
        kind_rows("vertices", front, "Vertex0", "Vertex1", frames=True)
        kind_rows("faces", front, "Face0", "Face1")

        # frames off: a view selected shows its frame and dots on its own
        # page, deselected they go
        clear()
        settle(0.5)
        geo0 = prop(gv, "vgGeometryFeeds")
        sel(front)
        d, _ = compare(STATE["base"], shot("view-selected"))
        check("frames off, a view selected: its frame and dots show on its own page",
              d > 100, "%d pixels differ; geometry feeds %s -> %s" % (
                  d, geo0, prop(gv, "vgGeometryFeeds")))
        clear()
        d, _ = compare(STATE["base"], shot("view-deselected"))
        check("... deselected, they go: the page is as before", d == 0, "%d pixels differ" % d)
        object_rows("a dimension", dim)
        object_rows("a balloon", balloon)
        object_rows("an annotation", anno)

        # a selection moved from one view to another: those two, no other
        full = []

        def spy(rects):
            sr = gv.scene().sceneRect()
            if any(rc == sr for rc in rects):
                full.append(1)

        clear()
        sel(front, "Edge0")
        settle(1.5)
        gv.scene().changed.connect(spy)
        marks0, feeds0 = prop(gv, "vgSelectionMarks"), prop(gv, "vgViewFeeds")
        b_marks0 = prop(STATE["gv_b"], "vgSelectionMarks")
        b_feeds0 = prop(STATE["gv_b"], "vgViewFeeds")
        clear()
        sel(top, "Edge0")
        settle(1.5)
        gv.scene().changed.disconnect(spy)
        marks1, feeds1 = prop(gv, "vgSelectionMarks"), prop(gv, "vgViewFeeds")
        check("moved from one view to another: exactly those two marked",
              marks0 is not None and marks1 - marks0 == 2, (marks0, marks1))
        if full:
            note("INFO moved: a whole-scene update came with it (%d), which feeds every"
                 " view: the feed count is not claimed; %s -> %s" % (len(full), feeds0, feeds1))
        else:
            check("moved, no whole-scene update with it: exactly two views fed",
                  feeds1 - feeds0 == 2, (feeds0, feeds1))
        check("the second page: nothing marked on it",
              prop(STATE["gv_b"], "vgSelectionMarks") == b_marks0,
              (b_marks0, prop(STATE["gv_b"], "vgSelectionMarks")))
        check("the second page: nothing fed to it",
              prop(STATE["gv_b"], "vgViewFeeds") == b_feeds0,
              (b_feeds0, prop(STATE["gv_b"], "vgViewFeeds")))
        clear()
        settle(1.0)

        # from the tree, and by a click
        base = STATE["base"]
        found = None
        for t in mw().findChildren(QtWidgets.QTreeWidget):
            if t.isVisible():
                hits = t.findItems(top.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
                if hits:
                    found = t
                    break
        if check("the view is in a tree shown", found is not None):
            it = found.findItems(top.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)[0]
            p = it.parent()
            while p is not None:
                found.expandItem(p)
                p = p.parent()
            settle(0.3)
            it = found.findItems(top.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)[0]
            found.scrollToItem(it)
            settle(0.3)
            QtTest.QTest.mouseClick(found.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                    found.visualItemRect(it).center())
            lit = shot("tree-picked")
            d, more = compare(base, lit)
            check("a view picked in the tree is lit", d > 20 and more > 10,
                  "%d pixels differ, %d more coloured; selected %s" % (
                      d, more, [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx()]))
            clear()
            d, _ = compare(base, shot("tree-cleared"))
            check("... cleared, the page is as before", d == 0, "%d pixels differ" % d)

        at = where(front, "Edge1")
        if check("a point on an edge found", at is not None):
            click(at)
            lit = shot("clicked")
            d, more = compare(base, lit)
            check("an edge clicked on the page is lit", d > 20 and more > 10,
                  "%d pixels differ, %d more coloured; selected %s" % (
                      d, more, [(s.ObjectName, s.SubElementNames)
                                for s in FreeCADGui.Selection.getSelectionEx()]))
            sel(front, "Edge0")
            settle(0.5)
            empty = gv.mapFromScene(QtCore.QPointF(150.0 * 10.0, -190.0 * 10.0))
            click(empty)
            gone = shot("clicked-empty")
            d, _ = compare(base, gone)
            check("a click on the empty sheet clears it all: the page is as before",
                  d == 0 and not FreeCADGui.Selection.getSelectionEx(),
                  "%d pixels differ, selected %s" % (
                      d, [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx()]))

        # hidden, then deleted, while an edge of it is selected
        clear()
        sel(top, "Edge0")
        settle(0.5)
        top.ViewObject.hide()
        settle(1.5)
        clear()
        settle(0.5)
        top.ViewObject.show()
        settle(2.0)
        sel(front, "Edge0")
        d, more = compare(base, shot("after-hidden"))
        check("a view hidden with an edge of it selected: a selection after it is lit",
              d > 20 and more > 10, "%d pixels differ, %d more coloured" % (d, more))
        clear()
        sel(top, "Edge1")
        settle(0.5)
        doc.removeObject(top.Name)
        doc.recompute()
        settle(2.0)
        clear()
        settle(0.5)
        sel(front, "Edge1")
        lit = shot("after-deleted")
        check("a view deleted with an edge of it selected: the page is still shown",
              STATE["gv"].isVisible())
        clear()
        gone = shot("after-deleted-cleared")
        d, more = compare(gone, lit)
        check("... a selection after it is lit", d > 20 and more > 10,
              "%d pixels differ, %d more coloured" % (d, more))

        # a view moved to the second page while selected, one copied to it,
        # and one on no page
        gv_b = STATE["gv_b"]

        def marks():
            return prop(gv, "vgSelectionMarks"), prop(gv_b, "vgSelectionMarks")

        clear()
        sel(side, "Edge0")
        settle(0.5)
        page.removeView(side)
        page_b.addView(side)
        doc.recompute()
        settle(1.5)
        clear()
        sel(front, "Edge0")
        settle(0.5)
        copy = doc.copyObject(front, False)
        page_b.addView(copy)
        doc.recompute()
        settle(1.5)
        clear()
        # the second page in front, its picture made with both on it
        page_b.ViewObject.doubleClicked()
        settle(3.0)
        for view, what in ((side, "moved"), (copy, "copied")):
            a0, b0 = marks()
            sel(view, "Edge1")
            settle(1.0)
            a1, b1 = marks()
            check("a view %s to the second page while selected: selected again, that page"
                  " marks it and the first page does not" % what,
                  b1 is not None and b1 - b0 >= 1 and a1 == a0, ((a0, b0), (a1, b1)))
            clear()
            settle(0.5)
        loose = doc.addObject("TechDraw::DrawViewPart", "Loose")
        loose.Source = [doc.getObject("Plate")]
        loose.Direction = (0.0, 0.0, 1.0)
        doc.recompute()
        settle(1.0)
        a0, b0 = marks()
        sel(loose)
        sel(loose, "Edge0")
        settle(1.0)
        a1, b1 = marks()
        check("a view on no page selected: the program carries on, and no page marks it",
              a1 == a0 and b1 == b0 and gv_b.isVisible(), ((a0, b0), (a1, b1)))
        clear()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for (k, d), had in zip(KEYS, HAD):
        GEN.SetBool(k, had)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    if "area" in STATE:
        VIEW.SetBool("UseViewArea", STATE["area"])
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
