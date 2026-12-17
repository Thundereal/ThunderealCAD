"""A dimension lit under the pointer when Insert Dimension starts is unlit: it does not stay in
the preselect colour after the pointer leaves, nor after the tool ends (register 587).

How it came about: the Dimension tool makes every dimension of the page unpickable while it
runs (QGVPage::setDimensionsPickable, so its clicks pick edges and vertexes), which turns
their hover off. Qt drops an item whose hover is turned off without a leave, so a dimension
the pointer was on kept its hover and its colour -- through the tool, after it, and after the
pointer had gone. Found on the 541 page's pictures: a placed Angle, whose extension lines
run along its edges, hovered by a pointer resting on an edge, stayed blue.

A box seen from above, a DistanceX on its top edge, the page open. The pointer on the
dimension's label, then Insert Dimension started. Claims, with the page drawn by Qt and by the
page renderer:
  - on the label before the tool: the dimension is lit (the case this is about);
  - the tool started, the pointer still there: nothing in the preselect colour;
  - the pointer parked on empty paper: nothing lit;
  - Esc, parked: nothing lit, no preselection;
  - on the label again, the tool ended: the dimension lights (it is pickable again).
Every picture is the viewport's own grab (PageRendererVgComposite off, so the page renderer
reads back into a raster viewport); a blank grab measures nothing, so each claim also needs
the grab to have seen the page.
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


def move(pos):
    port = page_view().viewport()
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(pos),
                           QtCore.QPointF(port.mapToGlobal(pos)), Qt.NoButton, Qt.NoButton,
                           Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(port, ev)
    settle(0.4)


def key(k):
    # the page has the keys, as a click on it gives them (a sent click does not)
    w = page_view()
    w.setFocus()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, k, Qt.NoModifier))
    settle(0.6)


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
    """the grab tagged tag saw the page: the view's lines, not blank paper"""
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


def claim(leg, tag, name, cond, detail):
    if not saw_page(tag):
        check("%s: %s: the grab saw nothing, so it measures nothing" % (leg, name), False,
              SEEN.get(tag))
        return
    check("%s: %s" % (leg, name), cond, detail)


def scenario(leg, vg):
    TDGEN.SetBool("PageRendererVg", vg)
    doc = FreeCAD.newDocument("Unlit")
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
    top = max(horiz, key=lambda i: ends(i)[0].y)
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
    park = QtCore.QPoint(8, 8)
    move(park)
    # the label's middle: the dimension's X, Y are the label's place from the view's
    label = gv.mapFromScene(QtCore.QPointF(REZ * (view.X + dim.X.Value),
                                           -REZ * (view.Y + dim.Y.Value)))
    move(label)
    on = lit(leg + "-on")
    claim(leg, leg + "-on", "the pointer on the label: the dimension is lit", on > 30, on)

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")
    settle(1)
    started = lit(leg + "-started")
    claim(leg, leg + "-started",
          "Insert Dimension started, the pointer still there: nothing in the preselect colour",
          started == 0, started)
    move(park)
    parked = lit(leg + "-parked")
    claim(leg, leg + "-parked", "the pointer parked on empty paper: nothing lit", parked == 0,
          parked)
    key(Qt.Key_Escape)
    move(park)
    ended = lit(leg + "-ended")
    pre = FreeCADGui.Selection.getPreselection()
    claim(leg, leg + "-ended", "Esc, parked: nothing lit, no preselection",
          ended == 0 and not (pre and pre.ObjectName),
          (ended, (pre.ObjectName, pre.SubElementNames) if pre and pre.ObjectName else None))
    move(label)
    again = lit(leg + "-again")
    claim(leg, leg + "-again", "the tool ended, the pointer on the label again: it lights",
          again > 30, again)
    move(park)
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
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        mw().showMaximized()
        scenario("drawn by Qt", False)
        scenario("drawn by the page renderer", True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        COLORS.RemUnsigned("PreSelectColor")
        COLORS.RemUnsigned("SelectColor")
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
