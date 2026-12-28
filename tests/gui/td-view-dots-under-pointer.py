# SPDX-License-Identifier: LGPL-2.1-or-later
"""With frames hidden, a view shows its vertex dots while the pointer is in it.

Register 469, the user: "I want to change how techdraw view show vertex
with toggle frame is off. simply show the vertex with mouse is in the
view's region. so there is no need for special handling in things like
section drag, or cosmetic point adding, and maybe other places". The
region is the rectangle the view's frame encloses (its drawn content),
whether the frame shows or not; only the dots and centre marks show, not
the frame or the label (no hover for those, docs/HandsOnQueue.md entry
155). A view with something of it selected keeps its dots wherever the
pointer is (register 374). Frames shown: unchanged, every view's dots.

A plate from above with a hole through it ("View") and its section
("Section"), side by side, frames hidden; dots red and marks blue (this
test's own settings), counted in each view's place in the page's picture.
By mouse moves through the page, on Qt's page and then the page
renderer's:
  - the pointer on the page outside both views: dots on neither;
  - in View: on View, not on Section; moved into Section: on Section, not
    on View; out again: on neither;
  - out of the page from inside View: on neither;
  - an edge of View selected, the pointer outside both: on View only;
  - moves inside View once it shows its dots feed the page renderer
    nothing more, and make no new Qt items;
  - frames shown: dots on both, wherever the pointer is.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DotsUnderPointer"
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


def feeds():
    v = page_view()
    n = v.property("vgViewFeeds") if v is not None else None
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
                r, g, b = c.red(), c.green(), c.blue()
                # by the colour that stands out, not its depth: a mark a pixel
                # wide at a small page scale is drawn light blue on white;
                # the other two alike keeps out an orange or a green
                if r > 150 and r - max(g, b) > 60 and abs(g - b) < 40:
                    reds += 1
                elif b > 150 and b - max(r, g) > 60 and abs(r - g) < 40:
                    blues += 1
        out[view.Name] = (reds, blues)
    return out


def shown(seen, name):
    r, b = seen[name]
    return r > 0 and b > 0


def hidden(seen, name):
    r, b = seen[name]
    return r == 0 and b == 0


def mouse_to(scene_pt):
    """a move with no button, through the page's viewport"""
    v = page_view()
    vp = v.viewport()
    pos = v.mapFromScene(scene_pt)
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(pos),
                           QtCore.QPointF(vp.mapToGlobal(pos)), Qt.NoButton, Qt.NoButton,
                           Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)
    settle(1.0)


def leave():
    QtWidgets.QApplication.sendEvent(page_view(), QtCore.QEvent(QtCore.QEvent.Leave))
    settle(1.0)


def centre(view):
    """a point inside the view on nothing that lights up when hovered: in
    View right of its middle and below it, as far from every edge as it
    goes: 12 mm right, between the hole (a radius of 5 mm) and the side
    (20 mm off), and 5 mm down, between the section line drawn across it
    (5 mm up) and its bottom edge (15 mm down) -- an edge highlights when
    hovered, in a band of pixels that is wider in the page at a small scale
    (the page's window on the Windows test desktop); in the section its
    middle, on the cut face"""
    if view.Name == "View":
        return QtCore.QPointF(view.X.Value * 10.0 + 120.0, -view.Y.Value * 10.0 + 50.0)
    return QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)


def between(views):
    """a point on the page between the two views, in neither"""
    a, b = centre(views[0]), centre(views[1])
    return QtCore.QPointF((a.x() + b.x()) / 2.0, a.y())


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
    page.ViewObject.ShowFrames = False
    page.ViewObject.doubleClicked()
    settle(3)
    v = page_view()
    if v is not None:
        r = v.scene().itemsBoundingRect()
        v.fitInView(r, QtCore.Qt.KeepAspectRatio)
        settle(1.0)
    return doc, page, [view, sec]


def leg(tag, doc, page, views):
    view, sec = views
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    mouse_to(between(views))
    seen = count(views)
    check("%s: the pointer outside both views: dots on neither" % tag,
          hidden(seen, view.Name) and hidden(seen, sec.Name), seen)

    mouse_to(centre(view))
    seen = count(views)
    check("%s: the pointer in View: dots on View, not on Section" % tag,
          shown(seen, view.Name) and hidden(seen, sec.Name), seen)

    # moves inside the view: nothing fed again, no item made again
    fed, items = feeds(), children(view)
    # each 2.5 mm at most from the point, kept off every edge (centre())
    for d in ((20, 15), (-25, 10), (15, -20), (0, 0)):
        mouse_to(centre(view) + QtCore.QPointF(*d))
    seen = count(views)
    check("%s: moves inside View feed nothing more and make no new items" % tag,
          shown(seen, view.Name) and feeds() == fed and children(view) == items,
          (seen, fed, feeds(), len(items), len(children(view) & items)))

    mouse_to(centre(sec))
    seen = count(views)
    check("%s: moved into Section: dots on Section, not on View" % tag,
          shown(seen, sec.Name) and hidden(seen, view.Name), seen)

    mouse_to(between(views))
    seen = count(views)
    check("%s: out again: dots on neither" % tag,
          hidden(seen, view.Name) and hidden(seen, sec.Name), seen)

    mouse_to(centre(view))
    leave()
    seen = count(views)
    check("%s: out of the page from inside View: dots on neither" % tag,
          hidden(seen, view.Name) and hidden(seen, sec.Name), seen)

    mouse_to(between(views))
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Edge0")
    settle(1.5)
    seen = count(views)
    check("%s: an edge of View selected, the pointer outside both: dots on View only" % tag,
          shown(seen, view.Name) and hidden(seen, sec.Name), seen)
    FreeCADGui.Selection.clearSelection()
    settle(1.5)

    page.ViewObject.ShowFrames = True
    settle(1.5)
    seen = count(views)
    check("%s: frames shown, the pointer outside both: dots on both" % tag,
          shown(seen, view.Name) and shown(seen, sec.Name), seen)
    page.ViewObject.ShowFrames = False
    settle(1.5)


def run():
    try:
        DEC.SetUnsigned("VertexColor", 0xFF0000FF)
        DEC.SetUnsigned("CenterColor", 0x0000FFFF)
        doc, page, views = make()
        note("INFO views %s, items %s" % ([v.Name for v in views],
                                          [view_item(v) is not None for v in views]))
        renderer(False)
        leg("Qt", doc, page, views)
        renderer(True)
        leg("renderer", doc, page, views)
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
