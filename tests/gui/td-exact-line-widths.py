"""A TechDraw page draws and prints a line at the width asked for (register 701).

The Qt page cut every line width to a whole tenth of a millimetre: an edge,
a centre mark and every other QGIPrimPath handed its width to
QPen::setWidth(int) (QGIPrimPath::setTools), so a 0.35 mm line was drawn
and exported at 0.30 mm, and a line under 0.1 mm became a one-pixel
hairline. Upstream used setWidthF; the fork changed it in ac5c1cc90e
(2023-09-23). The user, 2026-12-19: "Restore exact widths".

Scene: a 30 x 20 x 10 box seen from the top, three times on an A4 page at
1:1, the views' Line Width 0.35 mm, 0.05 mm and 0. A scene unit is 0.1 mm.
Claims:
  - the page exported as PDF strokes the 0.35 mm view at 3.5 units, not 3,
    and the 0.05 mm view at 0.5;
  - drawn on screen at 8 pixels a unit, a horizontal edge of the 0.35 mm
    view is 28 pixels of ink thick, not 24;
  - the 0.05 mm view's edge still draws, wider than a hairline: 4 pixels;
  - a Line Width of 0 stays a hairline: one pixel, at 8 and at 16 pixels a
    unit alike.

Scored against the tree before the fix: the PDF has 3.0 and no 3.5 or
0.5, the 0.35 mm edge is 24 pixels, the 0.05 mm one a 1-pixel hairline.
"""
import os
import re
import time
import traceback
import zlib

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WIDTHS = [0.35, 0.05, 0.0]
XS = [60.0, 150.0, 240.0]
Y = 100.0
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds):
    t = time.perf_counter()
    while time.perf_counter() - t < seconds:
        QtCore.QCoreApplication.processEvents()


def pdf_widths(path):
    """{stroke width: count} over the PDF's content streams"""
    with open(path, "rb") as f:
        data = f.read()
    out = {}
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        s = m.group(1)
        try:
            s = zlib.decompress(s)
        except Exception:
            pass
        for w in re.findall(rb"([0-9.]+) w\b", s):
            out[float(w)] = out.get(float(w), 0) + 1
    return out


def page_view():
    for gv in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if gv.isVisible() and gv.metaObject().className() == "TechDrawGui::QGVPage":
            return gv
    return None


def edge_inks(scene, x, k):
    """Ink, in pixels, of each line crossed going down the middle of the view
    at x, drawn at k pixels a scene unit (y down, so the page's Y negated)"""
    src = QtCore.QRectF(x * 10 - 50, -(Y + 20) * 10, 100, 400)
    img = QtGui.QImage(int(src.width() * k), int(src.height() * k), QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    scene.render(p, QtCore.QRectF(0, 0, img.width(), img.height()), src)
    p.end()
    col = img.width() // 2
    inks, cur, inside = [], 0.0, False
    for y in range(img.height()):
        d = (255 - QtGui.QColor(img.pixel(col, y)).lightness()) / 255.0
        if d > 0.02:
            cur, inside = (cur + d, True) if inside else (d, True)
        elif inside:
            inks.append(round(cur, 2))
            inside = False
    return img, inks


def near(inks, want, tol):
    return len(inks) == 2 and all(abs(i - want) <= tol for i in inks)


def run():
    try:
        import TechDrawGui
        doc = FreeCAD.newDocument("ExactWidths")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 30, 20, 10
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                    "A4_Landscape_blank.svg")
        page.Template = tpl
        views = []
        for i, x in enumerate(XS):
            v = doc.addObject("TechDraw::DrawViewPart", "View%d" % i)
            page.addView(v)
            v.Source = [box]
            v.Direction = FreeCAD.Vector(0, 0, 1)
            v.ScaleType = "Custom"
            v.Scale = 1.0
            v.X, v.Y = x, Y
            views.append(v)
        doc.recompute()
        page.ViewObject.show()
        settle(1.0)
        for v, w in zip(views, WIDTHS):
            v.ViewObject.LineWidth = w
        doc.recompute()
        settle(3.0)

        pdf = os.path.join(OUT, "page.pdf")
        TechDrawGui.exportPageAsPdf(page, pdf)
        ws = pdf_widths(pdf)
        detail = "stroke widths (width: count) %s" % sorted(ws.items())
        check("PDF: the 0.35 mm view is stroked at 3.5 units", 3.5 in ws and 3.0 not in ws, detail)
        check("PDF: the 0.05 mm view is stroked at 0.5 units", 0.5 in ws, detail)

        scene = page_view().scene()
        found = {}
        for k in (8, 16):
            for v, x in zip(views, XS):
                img, inks = edge_inks(scene, x, k)
                img.save(os.path.join(OUT, "%s-%d.png" % (v.Name, k)))
                found[(v.Name, k)] = inks
        a, b, c = (found[("View%d" % i, 8)] for i in range(3))
        check("screen: the 0.35 mm view's edges are 28 px of ink at 8 px a unit",
              near(a, 28.0, 1.5), a)
        check("screen: the 0.05 mm view's edges still draw, 4 px, not a hairline",
              near(b, 4.0, 1.0), b)
        check("screen: a Line Width of 0 is a hairline, 1 px at 8 and at 16 px a unit",
              near(c, 1.0, 0.5) and near(found[("View2", 16)], 1.0, 0.5),
              "%s, %s" % (c, found[("View2", 16)]))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
