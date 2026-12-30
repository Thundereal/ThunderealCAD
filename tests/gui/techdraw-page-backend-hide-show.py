"""A TechDraw page drawn by the backend (PageRendererVg) is drawn whole at once
when its window is shown again, also when the window changed size meanwhile.

A page view that is hidden (another tab in front, its window hidden) gives
back the layer's read-back target and the pixels it keeps for it
(QGVPage::hideEvent, docs/TechDrawPortAndSection.md sec 36); the next paint
makes them again. That next paint is the first one after the window shows,
and it must draw the page as before, not a blank frame or a frame of the
old size.

The page is made here: a blank A4 sheet and a block with a bore seen from
the front, read back onto the raster viewport (the path a Windows session
takes, its device being Direct3D). It is grabbed; the page's window is
hidden and shown, and the first paint after it is grabbed and compared with
the first picture. Then the window is hidden, the main window made smaller,
the page's window shown, and its first paint compared with a paint asked
for after everything settled at the new size.

The layer's counters (vgItemsCovered, vgItemsPainted) are set anew by every
paint, and a later partial repaint that holds no item -- a strip of a large
window, or under a transparent overlay -- leaves them at 0: they are read
right after a whole repaint of the viewport, not after update() and a wait.
The view's ink is counted around the view, on the white sheet: past the
sheet the page's background is the profile's, which may be dark.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# Drawn with the line widths this row was written for, FC 0.70mm: what it
# measures follows them, and the default became FC 0.50mm (register 642).
# The row's profile is its own.
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").SetInt(
    "LineGroup", 3)
DOC = "HideShow"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
# The page's window hidden, the 3D view is the active one: the workbench would
# change with it (register 1477), and the tool bars' rows, and so the page's size
GEN.SetBool("PageActivatesWorkbench", False)
VIEW_X, VIEW_Y = 150.0, 105.0
# around the view, all on the sheet: the part is 80 x 50 seen from the front
INK_HALF_W, INK_HALF_H = 50.0, 35.0
ZOOM = 2.0  # pixels to the millimetre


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
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def page_window(v):
    w = v
    while w is not None and w.metaObject().className() != "TechDrawGui::MDIViewPage":
        w = w.parentWidget()
    return w


def make():
    import TechDrawGui  # noqa: F401  the view providers
    GEN.SetBool("PageRendererVg", False)
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 80, 20, 50
    bore = doc.addObject("Part::Cylinder", "Bore")
    bore.Radius, bore.Height = 10, 40
    bore.Placement = FreeCAD.Placement(FreeCAD.Vector(40, 30, 25),
                                       FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90))
    part = doc.addObject("Part::Cut", "Part")
    part.Base, part.Tool = box, bore
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = FreeCAD.Vector(0, -1, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = VIEW_X, VIEW_Y
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def look():
    v = page_view()
    v.resetTransform()
    v.scale(ZOOM / 10.0, ZOOM / 10.0)
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))


def picture(tag):
    """the viewport painted now: a grab paints it"""
    img = per_point(page_view().viewport().grab().toImage()).convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def differ(a, b):
    """pixels that differ by more than 40 in a channel; None for two sizes"""
    if a.size() != b.size():
        return None
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            p, q = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((p >> s) & 255) - ((q >> s) & 255)) for s in (0, 8, 16)) > 40:
                n += 1
    return n


def ink(img):
    """dark pixels around the view, on the white sheet: the view's edges"""
    v = page_view()
    a = v.mapFromScene(QtCore.QPointF((VIEW_X - INK_HALF_W) * 10.0,
                                      -(VIEW_Y + INK_HALF_H) * 10.0))
    b = v.mapFromScene(QtCore.QPointF((VIEW_X + INK_HALF_W) * 10.0,
                                      -(VIEW_Y - INK_HALF_H) * 10.0))
    r = QtCore.QRect(a, b).normalized().intersected(img.rect())
    n = 0
    for y in range(r.top(), r.bottom() + 1):
        for x in range(r.left(), r.right() + 1):
            p = img.pixel(x, y)
            if max((p >> 16) & 255, (p >> 8) & 255, p & 255) < 80:
                n += 1
    return n


def run():
    mw = FreeCADGui.getMainWindow()
    try:
        mw.showMaximized()
        make()
        pump(5.0)
        GEN.SetBool("PageRendererVgComposite", False)
        GEN.SetBool("PageRendererVgVerify", False)
        GEN.SetBool("PageRendererVg", True)
        pump(4.0)
        look()
        pump(1.0)
        v = page_view()
        # the count is the last paint's: a whole one, read at once -- a
        # partial one after it (a hover over a part of the template, a strip
        # of a large window) sets it anew
        v.viewport().repaint()
        if not check("the backend draws the page: the layer covers the view's items",
                     int(v.property("vgItemsCovered") or 0) > 0,
                     v.property("vgItemsCovered")):
            return
        before = picture("before")
        win = page_window(v)
        if not check("the page's window is there", win is not None):
            return

        # hidden and shown at the same size
        win.hide()
        pump(1.0)
        check("the page view is hidden with its window", not v.isVisible())
        win.show()
        QtWidgets.QApplication.processEvents()
        first = picture("shown")
        d = differ(before, first)
        check("shown again, the first paint is the page as before",
              d is not None and d <= before.width() * before.height() // 500,
              "%s of %d pixels differ, view ink %d before, %d now" % (
                  d, before.width() * before.height(), ink(before), ink(first)))

        # hidden, the main window made smaller, shown
        size0 = v.viewport().size()
        win.hide()
        pump(1.0)
        mw.showNormal()
        pump(1.0)
        geo = mw.screen().availableGeometry()
        mw.setGeometry(geo.x() + 20, geo.y() + 20, geo.width() * 2 // 3, geo.height() * 2 // 3)
        pump(1.5)
        win.show()
        QtWidgets.QApplication.processEvents()
        look()
        QtWidgets.QApplication.processEvents()
        first = picture("resized-shown")
        pump(2.0)
        v.viewport().update()
        pump(1.5)
        settled = picture("resized-settled")
        check("the viewport changed size while it was hidden",
              v.viewport().size() != size0, (size0, v.viewport().size()))
        d = differ(first, settled)
        check("shown at the new size, the first paint is the page as it settles",
              d is not None and d <= settled.width() * settled.height() // 500,
              "%s of %d pixels differ (sizes %s, %s)" % (
                  d, settled.width() * settled.height(), first.size(), settled.size()))
        check("and the view is drawn in it", ink(first) > 100 and ink(first) >= ink(settled) * 0.9,
              "view ink %d first, %d settled" % (ink(first), ink(settled)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for (k, d), had in zip(KEYS, HAD):
            GEN.SetBool(k, had)
        try:
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw.close)


QtCore.QTimer.singleShot(2000, run)
