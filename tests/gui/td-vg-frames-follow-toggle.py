# SPDX-License-Identifier: LGPL-2.1-or-later
"""Vertex dots and centre marks follow Show Frames and the selected view, on both layers.

The user (register 373, the Windows stage, PageRendererVg on): frames
turned off on a page hid the vertex dots; turned back on, the dots stayed
gone on the projection views, while "the section view always show the
vertex regardless of frame on or off"; then, on what is right: "vertex is
still shown when the view is selected. then that is the acceptable
behavior"; "I just use the Qt renderer. looks like the vertex is not shown
when view selected"; "make section view behave the same"; "be careful to
not have unnecessary redraw, only when toggle frame is off and selection
state change".

The rule, on Qt's page and the page renderer's, a projection view and a
section view alike: frames on -> dots and centre marks shown; frames off ->
hidden, but on a view with something of it selected (its frame shows then,
docs/HandsOnQueue.md entry 155). The page renderer drew the dots and marks
with a view's geometry as the frames were when it last fed it; Qt's page
made them only in a full draw, which a selection's frame refresh is not.

A plate from above with a hole through it ("View": a circle, a centre
mark) and its section across a second, sideways hole ("Section": a circle
too); dots red and marks blue (this test's own settings), counted in each
view's place in the page's picture. On each layer:
  - frames on: dots and marks on both; off: on neither;
  - a feed while off (requestPaint, as a worker's put-in does), then on:
    on both again; fed while on, then off: on neither; on: back;
  - frames off, an edge of View selected: on View only; an edge of the
    section instead: on the section only; none selected: on neither;
  - no needless redraw (the page renderer's feed count, Qt's items): a
    repaint with nothing changed feeds nothing; frames on, a selection
    change feeds nothing; frames off, View's edge selected feeds View
    alone.
Said, not claimed: the dots after a PDF export (which turns frames off for
its run and back), and after one started with a feed pending.
"""
import os
import sys
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import shiboken6
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# Drawn with the line widths this row was written for, FC 0.70mm: what it
# measures follows them, and the default became FC 0.50mm (register 642).
# The row's profile is its own.
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").SetInt(
    "LineGroup", 3)
DOC = "VgFramesFollow"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DEC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
HAD_GEN = {k: GEN.GetBool(k, d) for k, d in (("PageRendererVg", False),
                                             ("PageRendererVgComposite", True),
                                             ("PageRendererVgVerify", False),
                                             ("PageRendererVgRoundLineWidth", True))}
HAD_DEC = {k: DEC.GetUnsigned(k, 0x000000FF) for k in ("VertexColor", "CenterColor")}
UT = QtWidgets.QGraphicsItem.UserType

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def renderer(on):
    """the page renderer read back into a raster viewport (a widget grab
    cannot read a GL one), or Qt"""
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVgRoundLineWidth", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def feeds(what="vgViewFeeds"):
    """the page renderer's count of view feeds: all of them, or with
    "vgGeometryFeeds" those of a view's geometry (where its dots are made;
    a selection's highlight is a feed of its state only)"""
    v = page_view()
    n = v.property(what) if v is not None else None
    return int(n) if n is not None else None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        if UT + 100 < it.type() < UT + 130 and abs((it.scenePos() - want).x()) + abs(
                (it.scenePos() - want).y()) < 1.0:
            return it
    return None


def children(view):
    """the view's Qt items, as pointers: a redraw makes new ones"""
    it = view_item(view)
    if it is None:
        return set()
    return {shiboken6.getCppPointer(c)[0] for c in it.childItems()}


def count(views):
    """red (dot) and blue (mark) pixels about each view's place, in the
    page's window as it is shown"""
    v = page_view()
    img = per_point(v.viewport().grab().toImage())
    state["grabs"] = state.get("grabs", 0) + 1
    img.save(os.path.join(OUT, "page-%02d.png" % state["grabs"]))
    out = {}
    for view in views:
        cx, cy = view.X.Value * 10.0, -view.Y.Value * 10.0
        tl = v.mapFromScene(QtCore.QPointF(cx - 400.0, cy - 400.0))
        br = v.mapFromScene(QtCore.QPointF(cx + 400.0, cy + 400.0))
        reds = blues = 0
        for y in range(max(0, tl.y()), min(img.height(), br.y())):
            for x in range(max(0, tl.x()), min(img.width(), br.x())):
                c = img.pixelColor(x, y)
                if c.red() > 180 and c.green() < 110 and c.blue() < 110:
                    reds += 1
                elif c.blue() > 180 and c.red() < 110 and c.green() < 110:
                    blues += 1
        out[view.Name] = (reds, blues)
    return out


def frames(page, on):
    page.ViewObject.ShowFrames = on
    settle(1.5)


def feed(views):
    for view in views:
        view.requestPaint()
    settle(1.5)


def shown(seen, name):
    r, b = seen[name]
    return r > 0 and b > 0


def hidden(seen, name):
    r, b = seen[name]
    return r == 0 and b == 0


def both(seen, on):
    return all((shown if on else hidden)(seen, n) for n in seen)


def make():
    doc = FreeCAD.newDocument(DOC)
    plate = Part.makeBox(40, 30, 10)
    plate = plate.cut(Part.makeCylinder(5, 10, FreeCAD.Vector(20, 15, 0)))
    plate = plate.cut(Part.makeCylinder(2, 30, FreeCAD.Vector(8, 0, 5), FreeCAD.Vector(0, 1, 0)))
    src = doc.addObject("Part::Feature", "Plate")
    src.Shape = plate
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 80, 150
    sec = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [src]
    sec.BaseView = view
    sec.Direction = FreeCAD.Vector(0, 1, 0)
    sec.SectionNormal = FreeCAD.Vector(0, 1, 0)
    sec.SectionOrigin = FreeCAD.Vector(20, 20, 5)
    sec.SectionSymbol = "A"
    sec.X, sec.Y = 200, 150
    doc.recompute()
    settle(3)
    for v in (view, sec):
        v.ViewObject.ArcCenterMarks = True
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(3)
    v = page_view()
    if v is not None:
        # Wide enough that a centre mark's thin lines are drawn in their full
        # colour, however wide the side panels are (register 771)
        short = 900 - v.viewport().width()
        if short > 0:
            wide = mw().width() + short
            mw().showNormal()
            settle(1.0)  # macOS takes its time to un-maximize, and its size then
            mw().resize(max(mw().width(), wide), max(mw().height(), 700))
            settle(1.0)
        r = v.scene().itemsBoundingRect()
        v.fitInView(r, QtCore.Qt.KeepAspectRatio)
        settle(1.0)
        note("INFO the page's window %d x %d" % (v.viewport().width(), v.viewport().height()))
    return doc, page, [view, sec]


def edge_of(view):
    return "Edge0"


def toggles(tag, page, views):
    frames(page, True)
    feed(views)
    seen = count(views)
    check("%s: frames on: dots and marks on both views" % tag, both(seen, True), seen)
    frames(page, False)
    seen = count(views)
    check("%s: frames off: on neither" % tag, both(seen, False), seen)
    feed(views)
    frames(page, True)
    seen = count(views)
    check("%s: fed while off, then frames on: on both again" % tag, both(seen, True), seen)
    feed(views)
    frames(page, False)
    seen = count(views)
    check("%s: fed while on, then frames off: on neither" % tag, both(seen, False), seen)
    frames(page, True)
    seen = count(views)
    check("%s: frames on again: back on both" % tag, both(seen, True), seen)


def selected(tag, doc, page, views):
    view, sec = views
    frames(page, False)
    FreeCADGui.Selection.clearSelection()
    settle(1.0)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge_of(view))
    settle(1.5)
    seen = count(views)
    check("%s: frames off, an edge of View selected: on View only" % tag,
          shown(seen, view.Name) and hidden(seen, sec.Name), seen)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, sec.Name, edge_of(sec))
    settle(1.5)
    seen = count(views)
    check("%s: frames off, an edge of the section selected instead: on the section only"
          % tag, shown(seen, sec.Name) and hidden(seen, view.Name), seen)
    FreeCADGui.Selection.clearSelection()
    settle(1.5)
    seen = count(views)
    check("%s: frames off, none selected: on neither" % tag, both(seen, False), seen)


def redraws(doc, page, views):
    """the page renderer on"""
    view, sec = views
    frames(page, True)
    settle(1.0)
    n = feeds()
    page_view().viewport().update()
    settle(1.0)
    check("no needless redraw: a repaint with nothing changed feeds nothing",
          feeds() == n, (n, feeds()))
    n = feeds("vgGeometryFeeds")
    items = children(view)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge_of(view))
    settle(1.5)
    FreeCADGui.Selection.clearSelection()
    settle(1.5)
    check("no needless redraw: frames on, a selection change feeds no geometry and redraws "
          "no Qt item", n is not None and feeds("vgGeometryFeeds") == n
          and children(view) == items,
          (n, feeds("vgGeometryFeeds"), len(items), len(items & children(view))))
    frames(page, False)
    settle(1.0)
    n = feeds("vgGeometryFeeds")
    sec_items = children(sec)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge_of(view))
    settle(1.5)
    check("no needless redraw: frames off, View's edge selected feeds View's geometry "
          "alone, the section's Qt items as they were",
          n is not None and feeds("vgGeometryFeeds") == n + 1 and children(sec) == sec_items,
          (n, feeds("vgGeometryFeeds"), len(sec_items), len(sec_items & children(sec))))
    FreeCADGui.Selection.clearSelection()
    settle(1.0)
    frames(page, True)


def export_rows(page, views):
    import TechDrawGui
    frames(page, True)
    path = os.path.join(tempfile.mkdtemp(dir=OUT), "page.pdf")
    TechDrawGui.exportPageAsPdf(page, path)
    settle(1.5)
    note("INFO after a PDF export (frames on before): %s; frames %s"
         % (count(views), page.ViewObject.ShowFrames))
    for view in views:
        view.requestPaint()
    TechDrawGui.exportPageAsPdf(page, path)
    settle(1.5)
    note("INFO after a PDF export started with a feed pending: %s; frames %s"
         % (count(views), page.ViewObject.ShowFrames))


def run():
    try:
        DEC.SetUnsigned("VertexColor", 0xFF0000FF)
        DEC.SetUnsigned("CenterColor", 0x0000FFFF)
        doc, page, views = make()
        note("INFO views %s, items %s" % ([v.Name for v in views],
                                          [view_item(v) is not None for v in views]))
        renderer(False)
        toggles("Qt", page, views)
        selected("Qt", doc, page, views)
        renderer(True)
        toggles("renderer", page, views)
        selected("renderer", doc, page, views)
        redraws(doc, page, views)
        export_rows(page, views)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for k, v in HAD_GEN.items():
        GEN.SetBool(k, v)
    for k, v in HAD_DEC.items():
        DEC.SetUnsigned(k, v)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
