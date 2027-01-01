# SPDX-License-Identifier: LGPL-2.1-or-later
"""A concave fill far past 32767 device pixels is drawn, on both page routes (666).

A user's page on stage 24, PageRendererVg on, Linux: zoomed in, the log had "Painter
path exceeds +/-32767 pixels." 233 times in one redraw. The backend's picture was laid
on a QOpenGLWidget viewport (the zero-copy route), and Qt painted its own items on it
through its GL engine; that viewport had no stencil buffer, so the engine cut a path
that is not convex into triangles, and skipped whole any whose device coordinates pass
+/-32767 pixels -- neither drawn nor clipped (Qt 6.11's QOpenGL2PaintEngineEx, read by
dell). An A4 sheet is past that from a zoom of about 11.

The zero-copy route (PageRendererVgComposite, on by default) now has a stencil buffer;
the copy route (the setting off) lays the backend's picture on a raster viewport.

An A4 page (A4_LandscapeTD), a view on it, PageRendererVg on; on the page's scene an
L-shaped fill across most of the sheet, an item the backend does not draw, so Qt paints
it. At zoom 20 on a point inside the L's upright, for each route -- the copy route, then
the zero-copy route: the L reaches past +/-32767 device pixels (at zoom 10 an A4
sheet is some 29700 pixels across: not yet), no "exceeds" warning in a redraw, and the
middle of the viewport is the fill's colour. Where the zero-copy route cannot engage (its viewport
stays raster: Metal, Direct3D, an OpenGL below 3.1) that is noted, and the claims hold
of the page as it is drawn there.

The picture is read from the screen, where the zero-copy page is composited (a
QOpenGLWidget's own grab() comes back white). On Windows the test runs on a hidden
desktop, where the screen reads back black or as the user's own screen; there a raster
viewport is read with its own grab(), and a zero-copy page, which is only on the screen,
gives no picture: its picture claim is a SKIP with the reason, the warning claim runs.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", False))
HAD = [(GEN.GetBool(k, d), k in GEN.GetBools()) for k, d in KEYS]
DOC = "ConcaveFill"
FILL = QtGui.QColor("#3060c0")
ZOOM = 20.0
WARN = []
HELD = []  # the L, kept by Python while it is on the scene


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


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
    """what the screen shows of the viewport, or None where it cannot be read. A
    QOpenGLWidget's own grab() and grabFramebuffer() come back white on the
    zero-copy route (dell, xvfb, Mesa): the page is composited on screen, so the
    screen is what is read. Not on Windows: the hidden desktop's screen reads back
    black, or as the user's own screen (687), so a raster viewport is read with its
    own grab(), and a QOpenGLWidget there gives None. Nor on macOS, where it is the
    user's own screen, a window's id given or not."""
    if sys.platform in ("win32", "darwin"):
        if vp.metaObject().className() == "QOpenGLWidget":
            return None
        return vp.grab().toImage()
    win = vp.window()
    top = vp.mapTo(win, QtCore.QPoint(0, 0))
    return win.windowHandle().screen().grabWindow(
        win.winId(), top.x(), top.y(), vp.width(), vp.height()).toImage()


def scene_of(x, y):
    """page mm from the sheet's bottom left, on the scene"""
    return QtCore.QPointF(x * 10.0, -y * 10.0)


def the_l():
    """an L across the sheet, 20 to 277 mm wide and 20 to 190 mm high, its upright
    40 mm wide and its foot 40 mm high: not convex"""
    pts = [(20, 20), (277, 20), (277, 60), (60, 60), (60, 190), (20, 190)]
    path = QtGui.QPainterPath(scene_of(*pts[0]))
    for p in pts[1:]:
        path.lineTo(scene_of(*p))
    path.closeSubpath()
    return path


def route(name, composite):
    GEN.SetBool("PageRendererVgComposite", composite)
    want = "QOpenGLWidget" if composite else "QWidget"
    end = time.time() + 10
    gv = page_view()
    while time.time() < end:
        gv = page_view()
        gv.viewport().update()
        pump(0.3)
        if gv.viewport().metaObject().className() == want:
            break
    cls = gv.viewport().metaObject().className()
    if composite and cls != "QOpenGLWidget":
        note("INFO %s: the zero-copy route does not engage here, the viewport stays %s; "
             "the claims are of the page as it is drawn here" % (name, cls))
    gv.resetTransform()
    gv.scale(ZOOM, ZOOM)
    inside = scene_of(40, 120)  # the upright's middle
    gv.centerOn(inside)
    pump(1.0)
    ext = gv.mapFromScene(the_l().boundingRect()).boundingRect()
    note("INFO %s: viewport %s; the L's device extent %d..%d x %d..%d px" % (
        name, cls, ext.left(), ext.right(), ext.top(), ext.bottom()))
    check("%s: at zoom %g the L reaches past +/-32767 device pixels" % (name, ZOOM),
          max(abs(ext.left()), abs(ext.right()), abs(ext.top()), abs(ext.bottom())) > 32767,
          (ext.left(), ext.right(), ext.top(), ext.bottom()))
    WARN[:] = []
    gv.viewport().repaint()
    pump(0.5)
    img = grab(gv.viewport())
    check("%s: no 'Painter path exceeds' warning in a redraw at zoom %g" % (name, ZOOM), not WARN,
          "%d warnings, the first: %s" % (len(WARN), WARN[0] if WARN else ""))
    if img is None:
        note("SKIP %s: the L is drawn -- the zero-copy page is only on the screen, and "
             "the screen is not read on Windows or macOS: it is the user's" % name)
        return
    img.save(os.path.join(OUT, "%s.png" % name))
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    near = (abs(c.red() - FILL.red()) < 24 and abs(c.green() - FILL.green()) < 24
            and abs(c.blue() - FILL.blue()) < 24)
    check("%s: the L is drawn: the viewport's middle is its colour" % name, near,
          "middle %s, the fill %s" % (c.name(), FILL.name()))


def run():
    QtCore.qInstallMessageHandler(handler)
    GEN.SetBool("PageRendererVg", True)
    GEN.SetBool("PageRendererVgComposite", False)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    page = d.addObject("TechDraw::DrawPage", "Page")
    t = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    t.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                              "A4_LandscapeTD.svg")
    page.Template = t
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.X, v.Y = 200, 130
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    gv = page_view()
    item = QtWidgets.QGraphicsPathItem(the_l())
    item.setPen(QtGui.QPen(QtCore.Qt.NoPen))
    item.setBrush(QtGui.QBrush(FILL))
    item.setZValue(1000)
    HELD.append(item)
    gv.scene().addItem(item)
    pump(0.5)
    route("the copy route", False)
    route("the zero-copy route", True)
    gv = page_view()
    gv.scene().removeItem(item)


def finish():
    QtCore.qInstallMessageHandler(None)
    for (k, d), (had, stored) in zip(KEYS, HAD):
        if stored:
            GEN.SetBool(k, had)
        else:
            GEN.RemBool(k)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


QtCore.QTimer.singleShot(2000, go)
