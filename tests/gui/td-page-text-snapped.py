"""Small text on a TechDraw page drawn by the backend is as crisp as Qt draws it,
and does not shimmer as it moves (register 310).

The user, from the stage: with the page render layer on, small label text is
drawn lighter than Qt draws it ("a dimension value: 33 dark pixels by Qt, 13
by the layer"). Measured: the layer's glyphs covered MORE pixels than Qt's,
each lighter -- soft, not thin. The glyph atlas is sampled bilinearly, and the
glyph quads did not meet the device's pixels: the text's origin landed
anywhere between pixels, and the glyphs were rasterised at a size other than
the one drawn (vg rounds its scale to a tenth and knows nothing of the
residual zoom Page2D applies in the bgfx view matrix), so every glyph was
resampled and spread over an extra ring of pixels.

On a page at zoom 0.35 and 0.5: a dimension and an annotation at half, the
default and twice the default dimension font size; a vertical dimension (its
text turned 90 degrees); and one annotation text straight, turned 90 and
turned 30 degrees, at the default size. Each is read back with the layer off (Qt) and on, moved by 0, 1/4, 1/2
and 3/4 of a device pixel. Per text: the pixels inked, the pixels dark, the
mean darkness of the inked ones, and the ink (their sum). Judged against Qt
in the same run, for every text whose glyphs can meet the pixel grid (not the
one at 30 degrees):
  - not soft: the layer inks no more than a sixth more pixels than Qt;
  - as dark: the layer's mean darkness is within 0.1 of Qt's (Qt on macOS
    darkens stems, plain coverage does not: the rest of the gap is a look,
    not this defect);
  - no shimmer: across the four offsets the layer's ink varies no more than
    Qt's does, give or take a pixel's worth.
Turned text is judged apart: Qt draws it without antialiasing (every inked
pixel black), which is no yardstick for softness. A text turned a quarter
(an annotation at 90 degrees, a vertical dimension's value) meets the grid
too: the layer draws the annotation as it draws the same text straight, and
neither shimmers. A text at 30 degrees cannot meet the grid: it is drawn at
its device size, unsnapped, and only its numbers are noted.
Each text's crop is saved, six times enlarged, for the eye.

The page view is given the window's width (the docks hidden, put back at the
end), and every text read must lie wholly inside it: at a device pixel ratio
of 2 the screen is 960 by 540, and with the docks shown the page view was 268
wide, narrower than the double-size annotation at zoom 0.5 -- its ink, cut by
the view's edge, varied with the scroll, a shimmer of the measurement, not of
the text (492's window fits the screen; it used to grow past it).
"""
import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# Drawn with the line widths this row was written for, FC 0.70mm: what it
# measures follows them, and the default became FC 0.50mm (register 642).
# The row's profile is its own.
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").SetInt(
    "LineGroup", 3)
REZ = 10.0
ZOOMS = (0.35, 0.5)
V = FreeCAD.Vector
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
UT = QtWidgets.QGraphicsItem.UserType
TEXT = UT + 130
AREA_MORE = 1.0 / 6.0     # the layer may ink this much more than Qt
MEAN_LESS = 0.10          # and be this much lighter on average

state = {"done": False}


# One handle for the run, a flush per line: the launcher, and a crash, need
# each line on disk at once. Not opened again per line: on a box whose file
# agent rescans a file each time it is closed, every line cost more as the
# file grew (register 411).
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


state_docks = []


def hide_docks():
    """every dock shown, hidden: the page view takes the window's width"""
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.isVisible() and not d.isFloating():
            state_docks.append(d.objectName())
            d.hide()


def show_docks():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() in state_docks:
            d.show()
    del state_docks[:]


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.isVisible() and v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def busy(doc):
    try:
        if FreeCAD.workerPool(doc).recomputing():
            return True
    except Exception:
        pass
    return doc.Recomputing or any(
        o.waitingForResult() for o in doc.Objects if hasattr(o, "waitingForResult"))


def settle(doc, most=60):
    end = time.time() + most
    quiet = 0
    pump(0.3)
    while time.time() < end and quiet < 3:
        pump(0.3)
        quiet = 0 if busy(doc) else quiet + 1


def plain(item):
    """the text of a QGraphicsTextItem subclass, which PySide hands out as a
    bare QGraphicsItem"""
    try:
        obj = item.toGraphicsObject()
        if obj is None:
            return ""
        if hasattr(obj, "toPlainText"):
            return obj.toPlainText()
        if not obj.inherits("QGraphicsTextItem"):
            return ""
        return shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0],
                                      QtWidgets.QGraphicsTextItem).toPlainText()
    except Exception:
        return ""


def edge_index(view, horizontal, longest):
    for k, e in enumerate(view.getVisibleEdges()):
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        along = abs(a.y - b.y) < 1e-6 if horizontal else abs(a.x - b.x) < 1e-6
        if along and e.Length > longest - 1e-6:
            return k
    return None


def build(doc, base):
    import glob
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    found = sorted(glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                          "Templates", "**", "*A4*Landscape*blank*.svg"),
                             recursive=True))
    if found:
        tmpl.Template = found[0]
    page.Template = tmpl
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    texts = []
    for i, (tag, f) in enumerate((("half", 0.5), ("default", 1.0), ("double", 2.0))):
        view = doc.addObject("TechDraw::DrawViewPart", "View%d" % i)
        page.addView(view)
        view.Source = [box]
        view.Direction = V(0, 0, 1)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        view.X, view.Y = 60 + 90 * i, 150
        doc.recompute()
        settle(doc)
        dim = doc.addObject("TechDraw::DrawViewDimension", "Dim_" + tag)
        dim.Type = "Distance"
        dim.References2D = [(view, "Edge%d" % edge_index(view, True, 40))]
        page.addView(dim)
        dim.X, dim.Y = 0, 20
        doc.recompute()
        dim.ViewObject.Fontsize = base * f
        texts.append(("dim", tag, dim, "40", view))
        ann = doc.addObject("TechDraw::DrawViewAnnotation", "Ann_" + tag)
        page.addView(ann)
        ann.Text = ["ABC 123 %s" % tag]
        ann.TextSize = base * f
        ann.X, ann.Y = 60 + 90 * i, 100
        texts.append(("ann", tag, ann, ann.Text[0], None))
        if tag == "default":
            vdim = doc.addObject("TechDraw::DrawViewDimension", "Dim_vertical")
            vdim.Type = "DistanceY"
            vdim.References2D = [(view, "Edge%d" % edge_index(view, False, 20))]
            page.addView(vdim)
            vdim.X, vdim.Y = -32, 0
            doc.recompute()
            vdim.ViewObject.Fontsize = base
            texts.append(("vdim", tag, vdim, "20", view))
            # one text, straight, turned a quarter and turned 30 degrees
            for kind, angle, x in (("straight", 0, 60), ("turned90", 90, 150),
                                   ("turned30", 30, 230)):
                a = doc.addObject("TechDraw::DrawViewAnnotation", "Ann_" + kind)
                page.addView(a)
                a.Text = ["ABC 123 turned"]
                a.TextSize = base
                a.Rotation = angle
                a.X, a.Y = x, 50
                texts.append((kind, tag, a, a.Text[0], None))
    doc.recompute()
    settle(doc)
    return page, texts


def find_text(gv, kind, obj, want, view):
    # the text, nearest the object's place: a dimension's value is placed
    # from its view's, and three annotations say the same
    if view is not None:
        cx = REZ * (float(view.X) + float(obj.X))
        cy = -REZ * (float(view.Y) + float(obj.Y))
    else:
        cx, cy = REZ * float(obj.X), -REZ * float(obj.Y)
    best = None
    for c in gv.scene().items():
        if plain(c).strip() == want:
            p = c.sceneBoundingRect().center()
            d = abs(p.x() - cx) + abs(p.y() - cy)
            if best is None or d < best[0]:
                best = (d, c)
    return best[1] if best and best[0] < 40 * REZ else None


def measure(img, gv, rect):
    ratio = img.devicePixelRatio()
    tl = gv.mapFromScene(rect.topLeft())
    br = gv.mapFromScene(rect.bottomRight())
    x0, y0 = int(tl.x() * ratio), int(tl.y() * ratio)
    x1, y1 = int(br.x() * ratio) + 1, int(br.y() * ratio) + 1
    xs = range(max(0, x0), min(img.width(), x1))
    ys = range(max(0, y0), min(img.height(), y1))
    # the background: the median of the rectangle's border
    border = sorted([sum(img.pixelColor(x, y).getRgb()[:3]) / 3.0
                     for x in xs for y in (ys[0], ys[-1])]
                    + [sum(img.pixelColor(x, y).getRgb()[:3]) / 3.0
                       for y in ys for x in (xs[0], xs[-1])])
    bg = border[len(border) // 2] if border else 255.0
    dark = glyph = 0
    ink = 0.0
    for y in ys:
        for x in xs:
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            lum = (r + g + b) / 3.0
            if max(r, g, b) < 110:
                dark += 1
            if lum < bg - 25:
                glyph += 1
                ink += (bg - lum) / bg
    crop = img.copy(QtCore.QRect(x0 - 4, y0 - 4, x1 - x0 + 8, y1 - y0 + 8))
    return {"dark": dark, "glyph": glyph, "ink": round(ink, 2),
            "mean": round(ink / glyph, 3) if glyph else 0.0}, crop


def picture(gv):
    port = gv.viewport()
    port.repaint()
    pump(0.3)
    return port.grab().toImage()


def judge(zoom, rows):
    for (kind, tag), per in sorted(rows.items()):
        qt, vg = per.get(False), per.get(True)
        if not qt or not vg or len(qt) != 4 or len(vg) != 4:
            check("zoom %.2f, %s %s: read back with the layer off and on, four offsets each"
                  % (zoom, kind, tag), False, "%s / %s" % (qt and len(qt), vg and len(vg)))
            continue
        avg = lambda rs, k: sum(r[k] for r in rs) / len(rs)
        q_glyph, v_glyph = avg(qt, "glyph"), avg(vg, "glyph")
        q_mean, v_mean = avg(qt, "mean"), avg(vg, "mean")
        name = "zoom %.2f, %s %s" % (zoom, kind, tag)
        detail = "inked Qt %.1f layer %.1f; dark Qt %.1f layer %.1f; mean Qt %.3f layer %.3f" % (
            q_glyph, v_glyph, avg(qt, "dark"), avg(vg, "dark"), q_mean, v_mean)
        q_spread = max(r["ink"] for r in qt) - min(r["ink"] for r in qt)
        v_spread = max(r["ink"] for r in vg) - min(r["ink"] for r in vg)
        if kind in ("vdim", "turned90", "turned30"):
            # Qt draws turned text without antialiasing (every inked pixel
            # black: mean 1.0), no yardstick for a turned glyph's softness
            note("INFO %s (Qt draws it aliased): %s; ink spread Qt %.2f, layer %.2f"
                 % (name, detail, q_spread, v_spread))
            if kind == "turned30":
                continue
            if kind == "turned90":
                twin = rows.get(("straight", tag), {}).get(True)
                if twin and len(twin) == 4:
                    t_glyph, t_mean = avg(twin, "glyph"), avg(twin, "mean")
                    check("%s: turned a quarter, the layer draws it as it draws it straight -- "
                          "inked within a tenth, mean darkness within 0.05" % name,
                          abs(v_glyph - t_glyph) <= 0.1 * t_glyph
                          and abs(v_mean - t_mean) <= 0.05,
                          "inked straight %.1f turned %.1f; mean straight %.3f turned %.3f"
                          % (t_glyph, v_glyph, t_mean, v_mean))
            check("%s: no shimmer -- turned a quarter, it meets the pixel grid: the layer's ink "
                  "across four sub-pixel offsets varies by less than a pixel" % name,
                  v_spread < 1.0, "layer ink %s" % [r["ink"] for r in vg])
            continue
        check("%s: not soft -- the layer inks at most a sixth more pixels than Qt" % name,
              v_glyph <= q_glyph * (1.0 + AREA_MORE), detail)
        check("%s: as dark -- the layer's mean darkness within %.2f of Qt's" % (name, MEAN_LESS),
              v_mean >= q_mean - MEAN_LESS, detail)
        check("%s: no shimmer -- across four sub-pixel offsets the layer's ink varies no more "
              "than Qt's, plus a pixel" % name, v_spread <= q_spread + 1.0,
              "ink spread Qt %.2f, layer %.2f; layer ink %s"
              % (q_spread, v_spread, [r["ink"] for r in vg]))


def run():
    try:
        TDGEN.SetBool("PageRendererVgComposite", False)
        TDGEN.SetBool("PageRendererVgVerify", False)
        TDGEN.SetBool("PageRendererVg", False)
        base = FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions").GetFloat("FontSize", 0) \
            or 3.5
        doc = FreeCAD.newDocument("PageTextSnapped")
        page, texts = build(doc, base)
        page.ViewObject.doubleClicked()
        pump(3)
        hide_docks()
        pump(1)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        note("INFO page view %d x %d on a screen of %d x %d" % (
            gv.viewport().width(), gv.viewport().height(),
            mw().screen().geometry().width(), mw().screen().geometry().height()))
        cut = []
        dpr = gv.viewport().devicePixelRatioF()
        for zoom in ZOOMS:
            gv.resetTransform()
            gv.scale(zoom, zoom)
            pump(1)
            note("INFO base font size %.2f mm, zoom %.2f, dpr %.2f" % (base, zoom, dpr))
            px_mm = 1.0 / (zoom * dpr * REZ)
            rows = {}
            for vg in (False, True):
                TDGEN.SetBool("PageRendererVg", vg)
                pump(2)
                for kind, tag, obj, want, view in texts:
                    x0 = float(obj.X)
                    for q in (0, 1, 2, 3):
                        obj.X = x0 + q * 0.25 * px_mm
                        doc.recompute()
                        settle(doc, 10)
                        it = find_text(gv, kind, obj, want, view)
                        if it is None:
                            note("MISS zoom %.2f %s %s q%d" % (zoom, kind, tag, q))
                            continue
                        r = it.sceneBoundingRect()
                        gv.centerOn(r.center())
                        pump(0.8)
                        img = picture(gv)
                        port = QtCore.QRectF(gv.viewport().rect())
                        seen = QtCore.QRectF(gv.mapFromScene(r.topLeft()),
                                             gv.mapFromScene(r.bottomRight()))
                        if not port.contains(seen):
                            cut.append("zoom %.2f %s %s q%d" % (zoom, kind, tag, q))
                        got, crop = measure(img, gv, r)
                        if q == 0:
                            crop.scaled(crop.width() * 6, crop.height() * 6).save(
                                os.path.join(OUT, "crop-%.2f-%s-%s-%s.png" % (
                                    zoom, "layer" if vg else "qt", kind, tag)))
                        rows.setdefault((kind, tag), {}).setdefault(vg, []).append(got)
                        note("ROW " + json.dumps({"zoom": zoom, "vg": vg, "kind": kind,
                                                  "size": tag, "q": q, **got}))
                    obj.X = x0
                    doc.recompute()
                    settle(doc, 10)
            judge(zoom, rows)
        check("every text read lies wholly inside the page view, none cut by its edge",
              not cut, cut[:6])
        TDGEN.SetBool("PageRendererVg", False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    TDGEN.SetBool("PageRendererVg", False)
    show_docks()
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
