# SPDX-License-Identifier: LGPL-2.1-or-later
"""A selected vertex stays lit on the page when its view recomputes.

Register 416. With the frames on, a cosmetic vertex selected, and its view
recomputed: the selection kept the vertex, but the page no longer lit its
dot. A view's redraw takes away every vertex, edge and face item it drew
and makes them again (QGIViewPart::removePrimitives, with the scene's
selection signal blocked so that the selection is not told); nothing
selected the new item that stands for the vertex still selected.

A box seen from the top, frames on, a cosmetic vertex on the view. Claims,
with the page drawn by Qt and by the page renderer (read back into a raster
viewport, which a widget grab reads):
  - the vertex selected: its dot is lit, and the page's item for it is
    selected;
  - the view recomputed: the selection still holds the vertex, the page's
    item for it is selected, and its dot is as lit as before.
Every picture has to have seen the page: on a blank grab "lit" measures
nothing.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SelectedVertexKeepsHighlight"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = ("PageRendererVg", "PageRendererVgComposite")
HAD = {k: (GEN.GetBool(k, k == "PageRendererVgComposite"), k in GEN.GetBools()) for k in KEYS}
STATE = {"done": False}
#: QGIVertex::Type
VERTEX_TYPE = QtWidgets.QGraphicsItem.UserType + 105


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


def renderer(on):
    """the page drawn by Qt, or by the page renderer read back into a raster
    viewport (a widget grab cannot read a GL one)"""
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def lit(p):
    """in the selection colour: green over the rest; the page is black on white"""
    r, g, b = (p >> 16) & 255, (p >> 8) & 255, p & 255
    return g - max(r, b) > 12


def shot(tag):
    """(selection-coloured pixels, ink pixels) of the page's viewport as drawn now"""
    gv = page_view()
    gv.viewport().repaint()
    settle(1.0)
    img = gv.viewport().grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    n = ink = 0
    for y in range(img.height()):
        for x in range(img.width()):
            p = img.pixel(x, y)
            if lit(p):
                n += 1
            if min((p >> 16) & 255, (p >> 8) & 255, p & 255) < 200:
                ink += 1
    return n, ink


def selected_items():
    """the page's selected items that are a view's vertex (QGIVertex)"""
    return [i for i in page_view().scene().selectedItems() if i.type() == VERTEX_TYPE]


def vertex_name_of(view, tag):
    for i in range(len(view.getVertexNames())):
        try:
            cv = view.getCosmeticVertexBySelection("Vertex%d" % i)
        except Exception:
            continue
        if cv is not None and cv.Tag == tag:
            return "Vertex%d" % i
    return None


def scenario(leg, on):
    doc = FreeCAD.newDocument(DOC)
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
    view.Scale = 2.0
    doc.recompute()
    # the view's geometry is made off the main thread: wait for it
    settle(4)
    doc.recompute()
    settle(1)
    tag = view.makeCosmeticVertex(FreeCAD.Vector(5.0, 5.0, 0.0))
    doc.recompute()
    settle(2)
    page.ViewObject.ShowFrames = True
    page.ViewObject.doubleClicked()
    settle(3)
    renderer(on)
    gv = page_view()
    gv.resetTransform()
    gv.fitInView(QtCore.QRectF(10.0 * 120 - 600, -10.0 * 120 - 400, 1200, 800),
                 QtCore.Qt.KeepAspectRatio)
    FreeCADGui.Selection.clearSelection()
    settle(1.5)
    sub = vertex_name_of(view, tag)
    if not check("%s: the cosmetic vertex has a selection name" % leg, sub is not None, sub):
        FreeCAD.closeDocument(doc.Name)
        return
    none_lit, none_ink = shot(leg + "-none")
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    one_lit, one_ink = shot(leg + "-selected")
    items = selected_items()
    note("INFO %s: %s selected; selected items %s; lit %d -> %d" % (
        leg, sub, [i.type() for i in page_view().scene().selectedItems()],
        none_lit, one_lit))
    check("%s: the grabs saw the page" % leg, none_ink > 100 and one_ink > 100,
          (none_ink, one_ink))
    check("%s: the vertex selected, its dot is lit" % leg, one_lit - none_lit > 5,
          (none_lit, one_lit))
    check("%s: ... and the page's item for it is selected" % leg, len(items) == 1,
          len(items))

    view.touch()
    doc.recompute()
    settle(2)
    after_lit, after_ink = shot(leg + "-recomputed")
    sels = [s for s in FreeCADGui.Selection.getSelectionEx(doc.Name)
            if s.ObjectName == view.Name]
    subs = sels[0].SubElementNames if sels else ()
    check("%s: the view recomputed, the selection still holds the vertex" % leg,
          sub in subs, subs)
    check("%s: ... the grab saw the page" % leg, after_ink > 100, after_ink)
    items = selected_items()
    check("%s: ... the page's item for it is selected" % leg, len(items) == 1,
          [i.type() for i in page_view().scene().selectedItems()])
    check("%s: ... its dot is as lit as before" % leg,
          after_ink > 100 and after_lit - none_lit > 5
          and after_lit >= 0.8 * one_lit,
          (none_lit, one_lit, after_lit))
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
    for k in KEYS:
        value, there = HAD[k]
        if there:
            GEN.SetBool(k, value)
        else:
            GEN.RemBool(k)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
