"""A TechDraw page drawn by the backend (PageRendererVg) shows its template as
Qt does: the same lines, at the same places, as dark, with a view over it.

The template used to be rasterized into the layer once per zoom band (a
power of two) and drawn resampled to the zoom: its lines came out grey,
fainter zoomed out, and up to 2 px off Qt's (measured 2026-12-10,
docs/TechDrawPortAndSection.md sec 39). Qt paints it now, first, and the
layer is laid over it.

The page is made here: the A3 ISO 7200 sheet and a block seen from the
front, placed over the right end of the title block. At three zooms, a part
of the title block with nothing over it is grabbed drawn by Qt alone and
with the layer read back onto the page (the path a Windows session takes,
its device being Direct3D), and the two are compared: every line crossing
three rows and three columns -- where its ink sits and how dark it is --
and the pixels. Then the block over the title block: inside its face, the
title block's lines are hidden in both pictures, and the region is the same
in both. Then the same title-block comparison with the light-on-dark
colours, whose template Qt draws through a colorize effect.
"""
import os
import statistics
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TemplateByQt"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
HAD_DARK = COLORS.GetBool("LightOnDark", False)
HAD_PAGE = COLORS.GetUnsigned("PageColor", 0xFFFFFFFF)
DARK_PAGE = 0x303030FF
TEMPLATE = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                        "A3_Landscape_ISO7200TD.svg")
TITLE_AT = (260.0, 25.0)       # mm: a part of the title block, nothing over it
BLOCK_AT = (395.0, 30.0)       # mm: the block's middle, over the title block
BLOCK_W, BLOCK_H = 40.0, 30.0
ZOOMS = (0.28, 0.37, 0.7)      # viewport pixels to the scene unit (0.1 mm)
# The page view's size, set here: what is compared does not depend on the
# display the test runs on (a maximized window on a small screen held too
# few lines, and the block in the corner of a wide one)
VIEW_W, VIEW_H = 480, 360
HIDDEN = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def switch(on):
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", on)


def fixed_size():
    """the page view at VIEW_W x VIEW_H viewport pixels: the docks and tool
    bars out of the way, the view's widget sized to it"""
    mw = FreeCADGui.getMainWindow()
    HIDDEN[:] = [w for w in mw.findChildren(QtWidgets.QDockWidget)
                 + mw.findChildren(QtWidgets.QToolBar) if w.isVisible()]
    for w in HIDDEN:
        w.hide()
    pump(1.0)
    v = page_view()
    want = QtCore.QSize(VIEW_W, VIEW_H)
    v.setFixedSize(v.size() + want - v.viewport().size())
    pump(1.0)
    got = v.viewport().size()
    if got != want:
        v.setFixedSize(v.size() + want - got)
        pump(1.0)
        got = v.viewport().size()
    return check("the page view is %dx%d, as the test sets it" % (VIEW_W, VIEW_H), got == want,
                 "it is %dx%d (window %dx%d)" % (got.width(), got.height(), mw.width(),
                                                mw.height()))


def block_outside(tag):
    """the block is not in the picture: it cannot enter a sampled row"""
    r = patch(BLOCK_AT[0] - BLOCK_W / 2 - 3, BLOCK_AT[1] - BLOCK_H / 2 - 3,
              BLOCK_AT[0] + BLOCK_W / 2 + 3, BLOCK_AT[1] + BLOCK_H / 2 + 3)
    return check("%s: the block is outside the picture" % tag,
                 not r.intersects(page_view().viewport().rect()), r.getRect())


def make():
    import TechDrawGui  # noqa: F401  the view providers
    switch(False)
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = BLOCK_W, 20, BLOCK_H
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = TEMPLATE
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, -1, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = BLOCK_AT
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def look(zoom, at):
    v = page_view()
    v.resetTransform()
    v.scale(zoom, zoom)
    v.centerOn(QtCore.QPointF(at[0] * 10.0, -at[1] * 10.0))
    pump(1.0)
    v.viewport().update()
    pump(1.5)
    return v


def grab(tag):
    img = page_view().viewport().grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def gray(img, x, y):
    p = img.pixel(x, y)
    return (((p >> 16) & 255) + ((p >> 8) & 255) + (p & 255)) / 3.0


def lines(ref, horizontal):
    """(fixed, along) of the dark lines of `ref` crossing three rows
    (vertical lines) or three columns (horizontal ones)"""
    w, h = ref.width(), ref.height()
    found = []
    for frac in (0.3, 0.5, 0.7):
        fixed = int((w if horizontal else h) * frac)
        n = h if horizontal else w
        prof = [gray(ref, fixed, k) if horizontal else gray(ref, k, fixed) for k in range(n)]
        i = 6
        while i < n - 6:
            if prof[i] < 170:
                j = i
                while j < n - 6 and prof[j] < 170:
                    j += 1
                if j - i <= 6:
                    found.append((fixed, (i + j - 1) / 2.0))
                i = j + 1
            else:
                i += 1
    return found


def measure(img, fixed, at, horizontal, white):
    ink, mom, dark = 0.0, 0.0, 255.0
    for k in range(int(at) - 6, int(at) + 7):
        g = gray(img, fixed, k) if horizontal else gray(img, k, fixed)
        d = max(0.0, white - g)
        ink += d
        mom += d * k
        dark = min(dark, g)
    return (mom / ink if ink > 0 else None), dark


def differ(a, b, tol=24):
    if a.size() != b.size():
        return None
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            p, q = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((p >> s) & 255) - ((q >> s) & 255)) for s in (0, 8, 16)) > tol:
                n += 1
    return n


def mean(img, rect):
    n, acc = 0, [0, 0, 0]
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            p = img.pixel(x, y)
            acc[0] += (p >> 16) & 255
            acc[1] += (p >> 8) & 255
            acc[2] += p & 255
            n += 1
    return tuple(round(c / n) for c in acc) if n else None


def at(mm_x, mm_y):
    return page_view().mapFromScene(QtCore.QPointF(mm_x * 10.0, -mm_y * 10.0))


def patch(x0, y0, x1, y1):
    return QtCore.QRect(at(x0, y1), at(x1, y0)).normalized()


def pictures(zoom, centre, tag):
    """the same place at the same zoom, drawn by Qt alone and with the layer"""
    switch(False)
    pump(2.0)
    look(zoom, centre)
    qt = grab("%s-qt" % tag)
    switch(True)
    pump(3.0)
    v = look(zoom, centre)
    vg = grab("%s-layer" % tag)
    covered = int(v.property("vgItemsCovered") or 0)
    switch(False)
    pump(1.0)
    return qt, vg, covered


def title_block(zoom, tag, with_lines=True):
    qt, vg, covered = pictures(zoom, TITLE_AT, tag)
    if not block_outside(tag):
        return qt
    total = qt.width() * qt.height()
    d = differ(qt, vg)
    check("%s: the title block is the same pixels with the layer as with Qt" % tag,
          d is not None and d <= total // 2000, "%s of %d pixels differ by more than 24" % (d, total))
    if not with_lines:
        return qt
    white = max(200.0, statistics.median(gray(qt, x, 2) for x in range(0, qt.width(), 7)))
    found = lines(qt, False) + [(f, a, True) for f, a in lines(qt, True)]
    rows = []
    for item in found:
        fixed, along = item[0], item[1]
        horizontal = len(item) == 3
        q = measure(qt, fixed, along, horizontal, white)
        b = measure(vg, fixed, along, horizontal, white)
        if q[0] is not None:
            rows.append((None if b[0] is None else b[0] - q[0], q[1], b[1]))
    if not check("%s: there are lines of the title block to compare" % tag, len(rows) >= 5,
                 "%d lines" % len(rows)):
        return
    shifts = [abs(r[0]) for r in rows if r[0] is not None]
    check("%s: every line sits where Qt has it (shift <= 0.1 px)" % tag,
          len(shifts) == len(rows) and max(shifts) <= 0.1,
          "%d lines, |shift| max %.2f median %.2f, %d lost" % (
              len(rows), max(shifts) if shifts else -1,
              statistics.median(shifts) if shifts else -1, len(rows) - len(shifts)))
    darkest = [abs(r[2] - r[1]) for r in rows]
    check("%s: every line is as dark as Qt draws it" % tag, max(darkest) <= 2,
          "darkest Qt median %.0f, the layer %.0f, most apart %.0f" % (
              statistics.median(r[1] for r in rows), statistics.median(r[2] for r in rows),
              max(darkest)))


def over_title_block(zoom):
    qt, vg, covered = pictures(zoom, BLOCK_AT, "over")
    check("over: the layer drew the block (it covers its items)", covered > 0, covered)
    face = patch(BLOCK_AT[0] - BLOCK_W / 2 + 4, BLOCK_AT[1] - BLOCK_H / 2 + 4,
                 BLOCK_AT[0] + BLOCK_W / 2 - 4, BLOCK_AT[1] + BLOCK_H / 2 - 4)
    mq, mv = mean(qt, face), mean(vg, face)
    check("over: inside the block's face the title block is hidden, as with Qt",
          max(abs(mq[i] - mv[i]) for i in range(3)) <= 8, "face %s: Qt %s, the layer %s" % (
              face.getRect(), mq, mv))
    d = differ(qt, vg, 40)
    total = qt.width() * qt.height()
    check("over: the block over the title block is the same picture as Qt's",
          d is not None and d <= total // 100, "%s of %d pixels differ by more than 40" % (d, total))


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        # TPL_WINDOW=small runs it in a window not much larger than the
        # view: the result must not depend on it
        if os.environ.get("TPL_WINDOW") == "small":
            mw.showNormal()
            mw.resize(VIEW_W + 160, VIEW_H + 220)
        else:
            mw.showMaximized()
        COLORS.SetBool("LightOnDark", False)
        make()
        pump(5.0)
        if not fixed_size():
            return
        for zoom in ZOOMS:
            title_block(zoom, "zoom %s" % zoom)
        over_title_block(0.37)
        # light on dark: the template's lines lightened (a colorize
        # effect on its picture), once it is loaded again -- an editable
        # text changed loads it
        COLORS.SetBool("LightOnDark", True)
        COLORS.SetUnsigned("PageColor", DARK_PAGE)
        doc = FreeCAD.getDocument(DOC)
        tmpl = doc.getObject("Template")
        texts = tmpl.EditableTexts
        key = sorted(texts)[0]
        texts[key] = texts[key] + " "
        tmpl.EditableTexts = texts
        doc.recompute()
        pump(3.0)
        qt = title_block(0.37, "light on dark", with_lines=False)
        sheet = patch(TITLE_AT[0] - 50, 3.0, TITLE_AT[0] + 50, 70.0)
        darkest = min(gray(qt, x, y) for y in range(sheet.top(), sheet.bottom() + 1)
                      for x in range(sheet.left(), sheet.right() + 1))
        lightest = max(gray(qt, x, y) for y in range(sheet.top(), sheet.bottom() + 1)
                       for x in range(sheet.left(), sheet.right() + 1))
        check("light on dark: Qt draws the title block's lines light on the dark sheet",
              darkest < 70 and lightest > 160,
              "on the sheet in %s: darkest %.0f, lightest %.0f" % (sheet.getRect(), darkest,
                                                                    lightest))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for (k, d), had in zip(KEYS, HAD):
            GEN.SetBool(k, had)
        COLORS.SetBool("LightOnDark", HAD_DARK)
        COLORS.SetUnsigned("PageColor", HAD_PAGE)
        for w in HIDDEN:
            w.show()
        try:
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
