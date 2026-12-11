# SPDX-License-Identifier: LGPL-2.1-or-later
"""With the page renderer, the vertex dots and centre marks follow Show Frames.

The user (register 373, the Windows stage, PageRendererVg on): frames
turned off on a page hid the vertex dots; turned back on, the dots stayed
gone on the projection views, while "the section view always show the
vertex regardless of frame on or off". The page renderer draws the dots
and the centre marks with a view's geometry, as the frame state was when
it last fed that geometry; a frame toggle refed none.

A plate with a round hole seen from above ("View") and its section through
the hole seen from above ("Section"), both with centre marks on; the vertex
dots red and the centre marks blue here (this test's own settings), counted
in the page renderer's picture of each view. Claims, the renderer on:
  - frames on: dots and marks on both views (the precondition);
  - frames off: neither, on both;
  - a geometry feed while off (requestPaint, as a worker's put-in does),
    then frames on: dots and marks on both again;
  - fed with frames on (requestPaint), then frames off: neither, on both;
  - frames on again: both back.
And with Qt drawing the page, the same toggles (the Qt path, right before).
Said, not claimed: the dots after a PDF export (which turns frames off for
its run and back), and after one with a feed pending when it starts.
"""
import os
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "VgFramesFollow"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DEC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
HAD_GEN = {k: GEN.GetBool(k, d) for k, d in (("PageRendererVg", False),
                                             ("PageRendererVgComposite", True),
                                             ("PageRendererVgVerify", False),
                                             ("PageRendererVgRoundLineWidth", True))}
HAD_DEC = {k: DEC.GetUnsigned(k, 0x000000FF) for k in ("VertexColor", "CenterColor")}
RED = (255, 0, 0)
BLUE = (0, 0, 255)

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


def count(views):
    """red (dot) and blue (mark) pixels inside each view's frame on screen"""
    v = page_view()
    img = v.viewport().grab().toImage()
    out = {}
    for view in views:
        # the view's place on the page: X/Y in mm, the scene in 0.1 mm, y up
        cx, cy = view.X.Value * 10.0, -view.Y.Value * 10.0
        tl = v.mapFromScene(QtCore.QPointF(cx - 250.0, cy - 250.0))
        br = v.mapFromScene(QtCore.QPointF(cx + 250.0, cy + 250.0))
        reds = blues = 0
        for y in range(max(0, tl.y()), min(img.height(), br.y())):
            for x in range(max(0, tl.x()), min(img.width(), br.x())):
                c = img.pixelColor(x, y)
                if c.red() > 200 and c.green() < 80 and c.blue() < 80:
                    reds += 1
                elif c.blue() > 200 and c.red() < 80 and c.green() < 80:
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


def both(seen, dots, marks):
    return all((r > 0) == dots and (b > 0) == marks for r, b in seen.values())


def make():
    doc = FreeCAD.newDocument(DOC)
    plate = Part.makeBox(40, 30, 10).cut(
        Part.makeCylinder(5, 10, FreeCAD.Vector(20, 15, 0)))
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
    sec.Direction = FreeCAD.Vector(0, 0, 1)
    sec.SectionNormal = FreeCAD.Vector(0, 0, 1)
    sec.SectionOrigin = FreeCAD.Vector(20, 15, 5)
    sec.SectionSymbol = "A"
    sec.X, sec.Y = 200, 150
    doc.recompute()
    settle(3)
    for v in (view, sec):
        v.ViewObject.ArcCenterMarks = True
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, page, [view, sec]


def sequence(tag, page, views):
    frames(page, True)
    feed(views)
    seen = count(views)
    check("%s: frames on: dots and centre marks on both views" % tag,
          both(seen, True, True), seen)
    frames(page, False)
    seen = count(views)
    check("%s: frames off: neither, on both" % tag, both(seen, False, False), seen)
    feed(views)
    frames(page, True)
    seen = count(views)
    check("%s: fed while off, frames on: dots and marks on both again" % tag,
          both(seen, True, True), seen)
    feed(views)
    frames(page, False)
    seen = count(views)
    check("%s: fed while on, frames off: neither, on both" % tag,
          both(seen, False, False), seen)
    frames(page, True)
    seen = count(views)
    check("%s: frames on again: both back" % tag, both(seen, True, True), seen)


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
        renderer(False)
        sequence("Qt", page, views)
        renderer(True)
        sequence("renderer", page, views)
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
