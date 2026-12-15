"""A broken view whose break is a straight edge draws its break lines (register 529).

A broken view takes its breaks from sketches of two parallel lines or from a
single straight edge, whose ends mark the stretch left out. With an edge the
view was cut right, but no break line was drawn: DrawViewPart::projectEdge cast
the projection of the edge -- a compound -- to an edge, the cast threw while
the break lines were drawn, and the first drawing swallowed it. Setting the
view's Break Line Type, or opening the page from Python, raised
Base.FreeCADError "TopoDS::Edge" to the caller.

Claims, a 200 x 20 x 10 box seen from the top, broken by a Part::Line from
(60, 10, 10) to (140, 10, 10), the view at the middle of an A4 sheet at 1:1:
  - the view is cut right: 130 mm long, 200 less the 80 left out plus the 10 mm
    gap;
  - with each Break Line Type -- Simple, ZigZag -- the break lines are drawn:
    ink just above the bar, across the gap, where nothing else is drawn;
  - with None, none: no ink there;
  - opening the page, and setting Break Line Type to each of them, raises
    nothing.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def lines_done(doc):
    end = time.monotonic() + 20
    while time.monotonic() < end and any(
            hasattr(o, "waitingForResult") and o.waitingForResult() for o in doc.Objects):
        settle(0.05)


def span(view):
    e = view.getVisibleEdges()
    xs = [q.X for x in e for q in x.Vertexes]
    ys = [q.Y for x in e for q in x.Vertexes]
    return (round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3)) if xs else None


def ink_above_gap(page, view):
    """drawn pixels in a strip 1-4 mm above the bar, across the gap and 3 mm either
    side of it; the bar's own outline stops at its top edge"""
    gv = page_view()
    scene = gv.scene()
    sheet = scene.itemsBoundingRect()
    k = sheet.width() / page.Template.Width.Value
    cx = view.X.Value
    top = page.Template.Height.Value - (view.Y.Value + 10.0)  # the bar's top, from the sheet's top
    x0, x1 = cx - 5.0 - 3.0, cx + 5.0 + 3.0
    y0, y1 = top - 4.0, top - 1.0
    rect = QtCore.QRectF(sheet.left() + x0 * k, sheet.top() + y0 * k, (x1 - x0) * k, (y1 - y0) * k)
    w, h = 160, 60
    img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(255, 255, 255))
    p = QtGui.QPainter(img)
    scene.render(p, QtCore.QRectF(0, 0, w, h), rect, QtCore.Qt.IgnoreAspectRatio)
    p.end()
    return img, sum(1 for y in range(h) for x in range(w)
                    if QtGui.QColor(img.pixel(x, y)).lightness() < 160)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Shaft")
        bar = doc.addObject("Part::Box", "Bar")
        bar.Length, bar.Width, bar.Height = 200, 20, 10
        cut = doc.addObject("Part::Line", "Break")
        cut.X1, cut.Y1, cut.Z1 = 60, 10, 10
        cut.X2, cut.Y2, cut.Z2 = 140, 10, 10
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                    "A4_LandscapeTD.svg")
        page.Template = tpl
        bv = doc.addObject("TechDraw::DrawBrokenView", "BrokenView")
        page.addView(bv)
        bv.Source = [bar]
        bv.Breaks = [cut]
        bv.Direction = FreeCAD.Vector(0, 0, 1)
        bv.XDirection = FreeCAD.Vector(1, 0, 0)
        bv.ScaleType = "Custom"
        bv.Scale = 1.0
        bv.X, bv.Y = 148.5, 105.0
        doc.recompute()
        err = None
        try:
            page.ViewObject.doubleClicked()
        except Exception as e:
            err = repr(e)
        settle(1.5)
        check("opening the page raises nothing", err is None, err or "")
        lines_done(doc)
        settle(1.0)
        if not check("the page is shown", page_view() is not None):
            note("DONE")
            return
        check("the view is cut: 130 x 20 (200 less 80, plus the 10 mm gap)", span(bv) == (130.0, 20.0),
              span(bv))
        vo = bv.ViewObject
        for kind in ("Simple", "ZigZag", "None"):
            err = None
            try:
                vo.BreakLineType = kind
            except Exception as e:
                err = repr(e)
            doc.recompute()
            lines_done(doc)
            settle(1.0)
            check("Break Line Type %s: setting it raises nothing" % kind, err is None, err or "")
            img, n = ink_above_gap(page, bv)
            img.save(os.path.join(OUT, "gap-%s.png" % kind))
            if kind == "None":
                check("None: no break line above the bar", n == 0, n)
            else:
                check("%s: its break lines drawn above the bar, across the gap" % kind, n > 40, n)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
