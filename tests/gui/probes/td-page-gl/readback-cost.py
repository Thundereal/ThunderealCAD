"""666 cost probe (for a Linux GL session): the page's paint with PageRendererVg on,
composited on a GL viewport (PageRendererVgComposite on, today's route) against read
back into the raster viewport (off, the route every backend would take).

For each TD template, A4, A3 and A0, in each mode: the page fitted to the window, then
zoom 10 on the frame's bottom left corner. Per case: the viewport's class and size,
the ms per paint (20 synchronous repaints after 5 to warm up: median and max; a
window not exposed paints nothing on repaint(), so also 10 grabs, each a paint forced
plus its copy out -- on a GL viewport grabFramebuffer() adds a read-back of its own), the
"Painter path exceeds" warnings in one repaint, and the frame lines' ink -- dark
pixels on the viewport's middle row and column, where the two lines cross at zoom 10.
Run with the bgfx device on OpenGL (Linux default). Writes INFO lines and DONE; no
claims.
"""
import os
import statistics
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
TEMPLATES = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
WARN = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def handler(mode, context, message):
    if "exceeds" in message:
        WARN.append(message)


def pump(s):
    end = time.time() + s
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def grab(vp):
    if hasattr(vp, "grabFramebuffer"):
        return vp.grabFramebuffer()
    return vp.grab().toImage()


def ink_cross(img):
    """dark pixels on the middle row and the middle column (+/-2 px)"""
    w, h = img.width(), img.height()
    row = col = 0
    for x in range(w):
        for dy in range(-2, 3):
            c = img.pixelColor(x, h // 2 + dy)
            if c.red() + c.green() + c.blue() < 384:
                row += 1
                break
    for y in range(h):
        for dx in range(-2, 3):
            c = img.pixelColor(w // 2 + dx, y)
            if c.red() + c.green() + c.blue() < 384:
                col += 1
                break
    return row, col


def measure(tag, gv):
    vp = gv.viewport()
    for _ in range(5):
        vp.repaint()
    times = []
    for _ in range(20):
        t0 = time.perf_counter()
        vp.repaint()
        times.append((time.perf_counter() - t0) * 1000.0)
    grabs = []
    for _ in range(3):
        grab(vp)
    for _ in range(10):
        t0 = time.perf_counter()
        grab(vp)
        grabs.append((time.perf_counter() - t0) * 1000.0)
    WARN[:] = []
    vp.repaint()
    QtWidgets.QApplication.processEvents()
    img = grab(vp)
    img.save(os.path.join(OUT, tag + ".png"))
    row, col = ink_cross(img)
    note("INFO %s: viewport %s %dx%d dpr %.1f; ms per repaint median %.2f max %.2f; "
         "ms per grab (a paint forced, plus its copy out) median %.2f max %.2f; "
         "warnings %d; ink row %d/%d col %d/%d; layer covered %s painted %s" % (
             tag, vp.metaObject().className(), vp.width(), vp.height(),
             vp.devicePixelRatioF(), statistics.median(times), max(times),
             statistics.median(grabs), max(grabs), len(WARN),
             row, img.width(), col, img.height(), gv.property("vgItemsCovered"),
             gv.property("vgItemsPainted")))


def set_mode(composite):
    GEN.SetBool("PageRendererVgComposite", composite)
    gv = page_view()
    want = "QOpenGLWidget" if composite else "QWidget"
    end = time.time() + 10
    while time.time() < end:
        gv = page_view()
        gv.viewport().update()
        pump(0.3)
        if gv.viewport().metaObject().className() == want:
            break
    return page_view()


def run():
    QtCore.qInstallMessageHandler(handler)
    GEN.SetBool("PageRendererVg", True)
    note("INFO bgfx device: see the log's bgfx lines")
    for size in ("A4", "A3", "A0"):
        name = "%s_Landscape_ISO7200TD.svg" % size if size == "A0" else "%s_LandscapeTD.svg" % size
        path = os.path.join(TEMPLATES, name)
        if not os.path.exists(path):
            name = "%s_Landscape_ISO7200TD.svg" % size
            path = os.path.join(TEMPLATES, name)
        d = FreeCAD.newDocument("Cost" + size)
        bar = d.addObject("Part::Box", "Bar")
        bar.Length, bar.Width, bar.Height = 100, 20, 10
        page = d.addObject("TechDraw::DrawPage", "Page")
        t = d.addObject("TechDraw::DrawSVGTemplate", "Template")
        t.Template = path
        page.Template = t
        v = d.addObject("TechDraw::DrawViewPart", "View")
        page.addView(v)
        v.Source = [bar]
        v.Direction = FreeCAD.Vector(0, 0, 1)
        d.recompute()
        FreeCADGui.getDocument(d.Name).getObject("Page").show()
        pump(3.0)
        note("INFO %s: template %s, sheet %.0f x %.0f mm" % (size, name, t.Width.Value,
                                                          t.Height.Value))
        for composite in (True, False):
            gv = set_mode(composite)
            mode = "composite" if composite else "readback"
            gv.resetTransform()
            gv.fitInView(gv.scene().itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)
            pump(1.0)
            measure("%s-%s-fit" % (size, mode), gv)
            gv.resetTransform()
            gv.scale(10.0, 10.0)
            gv.centerOn(QtCore.QPointF(100.0, -100.0))
            pump(1.0)
            measure("%s-%s-zoom10" % (size, mode), gv)
        FreeCAD.closeDocument(d.Name)
        pump(1.0)
    GEN.SetBool("PageRendererVgComposite", True)
    GEN.SetBool("PageRendererVg", False)
    QtCore.qInstallMessageHandler(None)
    note("DONE")


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, go)
