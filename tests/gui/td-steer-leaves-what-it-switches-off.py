"""An item the page's pick order switches off under the pointer is told the pointer left it, however
it came to be hovered: nothing stays lit with nothing under the pointer (the reporter on stage
12f: "with no preselection, there are a few items shown with preselection highlight").

How it came about: a redraw put a dimension under the resting pointer, and Qt, replaying the
last mouse event after the scene changed, hovered it -- past QGVPage::steeredMove, which keeps
the chain of what it hovered. The next move, still over the dimension and over an edge, was
steered to the edge (PagePick::Steer): the dimension was switched off for hover, Qt dropped it
without a leave, and steeredMove told only what its chain held. The dimension stayed in the
preselect colour, through the next picks and after its edit's OK.

A box seen from above, frames off (the default), the pick by kind on (the default), a
DistanceX on the top edge. The pointer rests on the left edge, below the top; the dimension is
put on the bottom edge by script and recomputed -- its extension line now runs under the
pointer -- and the page scrolled a pixel along it, which replays the last mouse event (as a
click does after Reattach's pick). Then a nudge of 3 pixels up the edge, and the pointer
parked on empty paper. Claims,
with the page drawn by Qt and by the page renderer:
  - the redraw lit the dimension under the resting pointer (the case this is about);
  - parked: nothing in the preselect colour on the page, and no preselection.
Every picture is the viewport's own grab, which reads the page renderer only read back into a
raster viewport (PageRendererVgComposite off, as the other page-renderer rows have it): a GL
viewport grabs as blank paper. A blank grab measures nothing, so each claim also needs the grab
to have seen the page -- "nothing lit" on a blank grab is a fail, not a pass.
Mouse moves are sent to the viewport as the window system sends them: QTest's mouseMove only
places the cursor, and on a hidden desktop no move follows.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
REZ = 10.0
PRE = (255, 0, 255)
#: the page's ink each grab saw, by tag: pixels that are not paper white
SEEN = {}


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
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def at(view, x, y):
    """a point of the view (unscaled, +Y up) on the page's viewport"""
    k = float(view.Scale)
    return page_view().mapFromScene(QtCore.QPointF(REZ * (view.X + x * k),
                                                   -REZ * (view.Y + y * k)))


def move(pos):
    port = page_view().viewport()
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(pos),
                           QtCore.QPointF(port.mapToGlobal(pos)), Qt.NoButton, Qt.NoButton,
                           Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(port, ev)
    settle(0.4)


def lit(tag):
    """preselect-coloured pixels on the page's viewport as it stands"""
    port = page_view().viewport()
    port.repaint()
    settle(0.3)
    img = port.grab().toImage()
    img.save(os.path.join(OUT, tag + ".png"))
    n = 0
    ink = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = QtGui.QColor(img.pixel(x, y))
            if abs(c.red() - PRE[0]) < 40 and c.green() < 80 and abs(c.blue() - PRE[2]) < 40:
                n += 1
            if min(c.red(), c.green(), c.blue()) < 200:
                ink += 1
    SEEN[tag] = ink
    return n


def saw_page(tag):
    """the grab tagged \a tag saw the page: the view's lines, not blank paper"""
    return SEEN.get(tag, 0) > 100


def edges_of(view):
    out = []
    while True:
        try:
            e = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if e is None:
            break
        out.append(e)
    return out


def scenario(leg, vg):
    TDGEN.SetBool("PageRendererVg", vg)
    doc = FreeCAD.newDocument("Steer")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(40, 20, 10)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(3)
    edges = edges_of(view)

    def ends(i):
        return edges[i].Vertexes[0].Point, edges[i].Vertexes[-1].Point
    horiz = [i for i in range(len(edges)) if abs(ends(i)[0].y - ends(i)[1].y) < 1e-6]
    vert = [i for i in range(len(edges)) if abs(ends(i)[0].x - ends(i)[1].x) < 1e-6]
    top = max(horiz, key=lambda i: ends(i)[0].y)
    bottom = min(horiz, key=lambda i: ends(i)[0].y)
    left = min(vert, key=lambda i: ends(i)[0].x)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(view, "Edge%d" % top)]
    page.addView(dim)
    dim.X, dim.Y = 0, 30
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    gv = page_view()
    gv.resetTransform()
    gv.scale(0.4, 0.4)
    gv.centerOn(QtCore.QPointF(REZ * view.X, -REZ * view.Y))
    settle(1)
    move(QtCore.QPoint(8, 8))
    before = lit(leg + "-start")
    note("INFO %s: Edge%d top, Edge%d bottom, Edge%d left; preselect colour at the start %d"
         % (leg, top, bottom, left, before))

    # the pointer resting on the left edge, a third of the way down from the top
    x = ends(left)[0].x
    y_top = max(ends(left)[0].y, ends(left)[1].y)
    y_bot = min(ends(left)[0].y, ends(left)[1].y)
    rest = at(view, x, y_top - (y_top - y_bot) / 3.0)
    move(rest)
    # the dimension put on the bottom edge: its extension line now under the pointer
    dim.References2D = [(view, "Edge%d" % bottom)]
    doc.recompute()
    settle(2)
    # the page scrolled a pixel along the extension line, the pointer resting: Qt replays the
    # last mouse event over what is under it now (QGraphicsView::scrollContentsBy)
    bar = gv.verticalScrollBar()
    bar.setValue(bar.value() + 1)
    settle(1)
    under = lit(leg + "-redrawn")
    check("%s: the grab after the redraw saw the page" % leg, saw_page(leg + "-redrawn"),
          SEEN.get(leg + "-redrawn"))
    check("%s: the redraw lit the dimension under the resting pointer" % leg, under > 30, under)
    # a nudge up the edge: over the dimension and the edge, steered to the edge
    move(QtCore.QPoint(rest.x(), rest.y() - 3))
    move(QtCore.QPoint(8, 8))
    settle(0.5)
    parked = lit(leg + "-parked")
    pre = FreeCADGui.Selection.getPreselection()
    if not saw_page(leg + "-parked"):
        check("%s: parked: the grab saw nothing, so nothing lit measures nothing" % leg, False,
              SEEN.get(leg + "-parked"))
    check("%s: parked on empty paper: nothing in the preselect colour, no preselection" % leg,
          saw_page(leg + "-parked") and parked == 0 and not (pre and pre.ObjectName),
          (parked, SEEN.get(leg + "-parked"),
           (pre.ObjectName, pre.SubElementNames) if pre and pre.ObjectName else None))
    FreeCAD.closeDocument(doc.Name)


def run():
    had_vg = TDGEN.GetBool("PageRendererVg", False)
    had_comp = (TDGEN.GetBool("PageRendererVgComposite", True),
                "PageRendererVgComposite" in TDGEN.GetBools())
    try:
        # the page renderer read back into a raster viewport, which a widget grab reads
        TDGEN.SetBool("PageRendererVgComposite", False)
        COLORS.SetUnsigned("PreSelectColor", 0xFF00FFFF)
        COLORS.SetUnsigned("SelectColor", 0x00FFFFFF)
        TDGEN.SetBool("PickByKind", True)
        mw().showMaximized()
        scenario("drawn by Qt", False)
        scenario("drawn by the page renderer", True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        COLORS.RemUnsigned("PreSelectColor")
        COLORS.RemUnsigned("SelectColor")
        TDGEN.RemBool("PickByKind")
        TDGEN.SetBool("PageRendererVg", had_vg)
        if had_comp[1]:
            TDGEN.SetBool("PageRendererVgComposite", had_comp[0])
        else:
            TDGEN.RemBool("PageRendererVgComposite")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
