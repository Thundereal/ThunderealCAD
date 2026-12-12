# SPDX-License-Identifier: LGPL-2.1-or-later
"""The page renderer's composite switched off while a page is shown on a GL
viewport: the page is drawn again on a raster one, and nothing crashes.

Register 417. With the page renderer on and its composite on, a shown page
paints on a QOpenGLWidget. Composite switched off, the next paint of that
viewport took the readback path: the page drawn off screen, then the image
drawn through the painter -- the widget's GL engine -- with no context
current, as renderOffscreen() leaves it: a crash in
QOpenGLContext::functions(). The switch to a raster viewport was already
queued; that paint now leaves the page to it.

Claims, where the page gets a GL viewport (where it stays raster -- a
device that does not share Qt's GL, as on macOS or Direct3D -- the row says
SKIP and why):
  - Composite off, the GL viewport repainted at once: alive;
  - within a frame or two the page is on a raster viewport, and drawn
    there, not blank;
  - Composite back on: the page is on a GL viewport again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True))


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
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if "QGVPage" in w.metaObject().className() and w.isVisible():
            return w
    return None


def kind(gv):
    return gv.viewport().metaObject().className()


def ink(gv):
    """samples of the viewport that are not the page's white or the backdrop"""
    img = gv.viewport().grab().toImage()
    dark = 0
    for y in range(0, img.height(), 6):
        for x in range(0, img.width(), 6):
            c = QtGui.QColor(img.pixel(x, y))
            if c.red() < 120 and c.green() < 120 and c.blue() < 120:
                dark += 1
    return dark


def run():
    had = [GEN.GetBool(k, d) for k, d in KEYS]
    try:
        import Part  # noqa: F401

        GEN.SetBool("PageRendererVg", True)
        GEN.SetBool("PageRendererVgComposite", True)
        doc = FreeCAD.newDocument("CompositeOff")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 80, 50, 30
        page = doc.addObject("TechDraw::DrawPage", "Page")
        page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.X, view.Y = 140, 100
        doc.recompute()
        page.ViewObject.doubleClicked()
        pump(3)
        gv = page_view()
        if gv is None or kind(gv) != "QOpenGLWidget":
            note("SKIP the page is not on a GL viewport here (%s): the device does not share "
                 "Qt's GL, so the composite never puts it there" % (kind(gv) if gv else None))
            return
        before = ink(gv)
        GEN.SetBool("PageRendererVgComposite", False)
        gv.viewport().repaint()
        check("Composite off, the GL viewport repainted at once: alive", True)
        pump(0.5)
        gv = page_view()
        now = kind(gv)
        drawn = ink(gv)
        check("within a frame or two the page is on a raster viewport, and drawn there",
              now != "QOpenGLWidget" and drawn > 20, (now, drawn, before))
        GEN.SetBool("PageRendererVgComposite", True)
        gv.viewport().update()
        pump(1.0)
        gv = page_view()
        check("Composite back on: the page is on a GL viewport again",
              kind(gv) == "QOpenGLWidget", kind(gv))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for (k, _), v in zip(KEYS, had):
            GEN.SetBool(k, v)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(2000, run)
