"""666 gate probe, for a Linux GL session: the zero-copy route (PageRendererVgComposite
on, Qt's items painted on a QOpenGLWidget viewport) against the copy route (off, read
back into a raster viewport), on one page.

The page: A4_LandscapeTD (template lines and text), a view of a plate with a hole
(lines, a circle), an SVG hatch on its face, a text annotation; PageRendererVg on.
Cases: the sheet fitted to the window; scene zoom 1 (10 px a mm), 3 and 10 on the view;
3 and 10 on the title block. Per case and
route: the viewport's class; "Painter path exceeds" warnings in one redraw (a); the
grab saved. Per case, the two routes' grabs compared pixel by pixel (b): the share of
pixels whose largest channel difference passes 16 and 64, and the mean difference; a
difference picture saved. Per route the ms per paint (c): 20 synchronous repaints after
5 to warm up, and 10 grabs (a paint forced plus its copy out; on the GL viewport
grabFramebuffer adds a read-back of its own), median and max.
Writes INFO lines and DONE, no claims. Never the scanner model.
Never run on Windows' hidden desktop: it reads the screen, which reads back black there,
nor on macOS, where the screen is the user's own.
"""
import os
import statistics
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:  # loaded before the page's viewport is made, so it is wrapped as one
    from PySide6.QtOpenGLWidgets import QOpenGLWidget  # noqa: F401
except ImportError:
    QOpenGLWidget = None

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
TEMPLATES = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
WARN = []
DOC = "Gate666"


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
    """what the screen shows of the viewport, the same way for both routes: a
    QOpenGLWidget's own grab() / grabFramebuffer() came back white on the
    zero-copy route (dell, xvfb, Mesa)"""
    if sys.platform in ("win32", "darwin"):
        raise RuntimeError("the screen is the user's here")
    win = vp.window()
    top = vp.mapTo(win, QtCore.QPoint(0, 0))
    img = win.windowHandle().screen().grabWindow(
        win.winId(), top.x(), top.y(), vp.width(), vp.height()).toImage()
    return img.convertToFormat(QtGui.QImage.Format_RGB32)


def finish(vp):
    """the GPU's work for the paint done, where the viewport is GL: a
    repaint() returns once the commands are issued, and the copy route's
    read-back already waits for its own"""
    if hasattr(vp, "makeCurrent") and hasattr(vp, "context") and vp.context() is not None:
        vp.makeCurrent()
        vp.context().functions().glFinish()
        vp.doneCurrent()


def set_route(composite):
    GEN.SetBool("PageRendererVgComposite", composite)
    want = "QOpenGLWidget" if composite else "QWidget"
    end = time.time() + 10
    while time.time() < end:
        gv = page_view()
        gv.viewport().update()
        pump(0.3)
        if gv.viewport().metaObject().className() == want:
            break
    pump(0.5)
    return page_view()


def place(gv, zoom, centre):
    gv.resetTransform()
    if zoom is None:
        # the sheet fitted to the window: scene 0..2970 x -2100..0
        gv.fitInView(QtCore.QRectF(0.0, -2100.0, 2970.0, 2100.0), QtCore.Qt.KeepAspectRatio)
    else:
        gv.scale(zoom, zoom)
        gv.centerOn(centre)
    pump(1.0)


class Paints(QtCore.QObject):
    """times the viewport's paints from inside: the paint event handed to the
    view's own handler here, then the GPU waited for. Update-to-paint time is
    paced by the window's compositing (any window holding a GL widget) and
    measured 50 / 137 ms flat on dell's GPU whatever was drawn, so it is not
    a cost."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.times = []

    def eventFilter(self, obj, ev):
        if ev.type() != QtCore.QEvent.Paint:
            return False
        t0 = time.perf_counter()
        self.view.viewportEvent(ev)
        finish(obj)
        self.times.append((time.perf_counter() - t0) * 1000.0)
        return True


def timing(gv):
    vp = gv.viewport()
    paints = Paints(gv)
    vp.installEventFilter(paints)
    try:
        end = time.time() + 30
        while len(paints.times) < 35 and time.time() < end:
            vp.update()
            QtWidgets.QApplication.processEvents()
    finally:
        vp.removeEventFilter(paints)
    rep = paints.times[5:] or [float("nan")]
    grb = []
    for _ in range(5):
        t0 = time.perf_counter()
        grab(vp)
        grb.append((time.perf_counter() - t0) * 1000.0)
    return rep, grb


def compare(a, b, tag):
    if a.size() != b.size():
        return "sizes differ %s %s" % (a.size(), b.size())
    w, h = a.width(), a.height()
    over16 = over64 = 0
    total = 0
    diff = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    diff.fill(QtGui.QColor("white"))
    for y in range(h):
        for x in range(w):
            p, q = a.pixel(x, y), b.pixel(x, y)
            d = max(abs(((p >> 16) & 255) - ((q >> 16) & 255)),
                    abs(((p >> 8) & 255) - ((q >> 8) & 255)),
                    abs((p & 255) - (q & 255)))
            total += d
            if d > 16:
                over16 += 1
            if d > 64:
                over64 += 1
                diff.setPixel(x, y, 0xFFFF0000)
            elif d > 16:
                diff.setPixel(x, y, 0xFFFFA000)
    diff.save(os.path.join(OUT, "diff-%s.png" % tag))
    n = float(w * h)
    return "pixels past 16: %.3f%%, past 64: %.3f%%, mean difference %.2f (of 255), %dx%d" % (
        100.0 * over16 / n, 100.0 * over64 / n, total / n, w, h)


def make():
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(80, 50, 10).cut(
        Part.makeCylinder(12, 20, FreeCAD.Vector(40, 25, -5)))
    page = d.addObject("TechDraw::DrawPage", "Page")
    t = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    t.Template = os.path.join(TEMPLATES, "A4_LandscapeTD.svg")
    page.Template = t
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [plate]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.X, v.Y = 100, 120
    d.recompute()
    h = d.addObject("TechDraw::DrawHatch", "Hatch")
    h.Source = (v, ["Face0"])
    a = d.addObject("TechDraw::DrawViewAnnotation", "Note")
    page.addView(a)
    a.Text = ["Gate 666: text on the page", "second line 0123456789"]
    a.X, a.Y = 100, 60
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(4.0)
    return d


def run():
    QtCore.qInstallMessageHandler(handler)
    GEN.SetBool("PageRendererVg", True)
    make()
    view_c = QtCore.QPointF(1000.0, -1200.0)   # the view's middle, page mm (100, 120)
    block_c = QtCore.QPointF(2300.0, -250.0)   # the title block, page mm (230, 25)
    cases = [("page-fit", None, None), ("view-z1", 1.0, view_c), ("view-z3", 3.0, view_c), ("view-z10", 10.0, view_c),
             ("block-z3", 3.0, block_c), ("block-z10", 10.0, block_c)]
    grabs = {}
    for composite in (False, True):
        gv = set_route(composite)
        route = "zero-copy" if composite else "copy"
        cls = gv.viewport().metaObject().className()
        note("INFO route %s: viewport %s %dx%d dpr %.1f" % (
            route, cls, gv.viewport().width(), gv.viewport().height(),
            gv.viewport().devicePixelRatioF()))
        for tag, zoom, centre in cases:
            place(gv, zoom, centre)
            WARN[:] = []
            gv.viewport().repaint()
            pump(0.3)
            img = grab(gv.viewport())
            img.save(os.path.join(OUT, "%s-%s.png" % (tag, route)))
            grabs[(tag, route)] = img
            rep, grb = timing(gv)
            note("INFO %s %s: warnings %d; ms per paint median %.2f max %.2f; ms per grab "
                 "median %.2f max %.2f; layer covered %s painted %s" % (
                     route, tag, len(WARN), statistics.median(rep), max(rep),
                     statistics.median(grb), max(grb), gv.property("vgItemsCovered"),
                     gv.property("vgItemsPainted")))
    for tag, zoom, centre in cases:
        note("INFO compare %s, copy against zero-copy: %s" % (
            tag, compare(grabs[(tag, "copy")], grabs[(tag, "zero-copy")], tag)))
    QtCore.qInstallMessageHandler(None)
    note("DONE")


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, go)
