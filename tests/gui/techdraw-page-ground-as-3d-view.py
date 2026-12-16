"""The ground of a TechDraw page view, around the sheet, is the 3D view's
background.

docs/HandsOnQueue.md entry 112: "techdraw page background same as 3d view" --
around the sheet only, the gradient too, and "add a setting to gate techdraw
background default same as 3d view. Check if you can do it in qt renderer as
well. do it if easy."

The ground is Qt's painting whichever way the page is drawn (the render engine
lays the page over it), so one rule serves both.

How the view is read: through techdraw_page_grab.viewport_image(), beside
this script -- a raster viewport by a widget grab; a GL viewport (the page
renderer's composite, where its device shares Qt's GL, as on Linux) from the
test's own window as its display shows it, because a widget grab of a
QGraphicsView's GL viewport sees none of what is painted on it: on dell's
Linux run every picture was one white, sheet and template missing too
(register 440). Not QOpenGLWidget.grabFramebuffer(): the helper records it
spoiling the drawing that follows. A GL viewport the helper could not read
fails, as does a picture of one colour, before any colour claim -- a blind
read fails as itself rather than as a wrong ground.

Claims, a blank page, its sheet small in the middle of the view:
  - with a linear gradient set for the 3D view (two colours given here), the
    page view's top row is the first colour and its bottom row the second;
  - with the gradient off, the whole ground is the 3D view's plain colour;
  - with Colors/BackgroundAs3DView off, it is TechDraw's own background
    colour, top and bottom alike;
  - on again, the gradient again: the setting applies at once.

Runs offscreen as well as on a screen; the pointer is not moved.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import techdraw_page_grab  # noqa: E402 -- beside this script

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
STEPS = []
S = {}
TOP = (40, 60, 160)
BOTTOM = (200, 180, 90)
PLAIN = (30, 120, 60)
OWN = (112, 112, 112)


def packed(rgb):
    return (rgb[0] << 24) | (rgb[1] << 16) | (rgb[2] << 8) | 255


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def near(a, b, tol=10):
    return max(abs(a[i] - b[i]) for i in range(3)) <= tol


def picture(view):
    """What the page view's viewport shows, in its coordinates, read by the
    route its viewport needs; and whether that route could read it"""
    image = techdraw_page_grab.viewport_image(view)
    route = techdraw_page_grab.LAST
    return image, view.viewport().metaObject().className(), route, route != (
        "widget, GL viewport not read")


def colours(image):
    """How many different colours a grid of samples over the picture holds"""
    seen = set()
    for y in range(0, image.height(), 4):
        for x in range(0, image.width(), 4):
            seen.add(image.pixel(x, y))
    return len(seen)


def ground(tag):
    """The colours of the page view's top and bottom rows, at its right edge:
    clear of the sheet, which is in the middle, and of the view's menu button,
    a three-line glyph in its top-left corner (x 1-12, y 2-12), which a
    picture read from the screen holds (occt's Linux run, renderer on: the
    top read (27,39,104) off the glyph for (40,60,160)). Each is the median
    of a small patch, 6 px in from the edge, clear of the 1 px frame"""
    view = S["view"]
    view.viewport().update()
    settle(800)
    image, kind, route, read = picture(view)
    image = image.convertToFormat(QtGui.QImage.Format_RGB32)
    image.save(os.path.join(OUT, tag + ".png"))
    many = colours(image)
    note("INFO %s: viewport %s, read by %s, %dx%d, %d colours sampled" % (
        tag, kind, route, image.width(), image.height(), many))
    check("the %s picture shows the page, not one colour" % tag, read and many > 1,
          "%d colours, read by %s" % (many, route))
    x = image.width() - 7
    top = patch(image, x, 3)
    bottom = patch(image, x, image.height() - 6)
    note("INFO %s: top %s, bottom %s at x %d; the left edge's top %s" % (
        tag, top, bottom, x, patch(image, 6, 3)))
    return top, bottom


def patch(image, x, y):
    """The median colour of the 4x4 pixels from (x - 3, y), channel by channel"""
    seen = [QtGui.QColor(image.pixel(x - i, y + j)) for i in range(4) for j in range(4)]
    return tuple(sorted(getattr(c, k)() for c in seen)[len(seen) // 2]
                 for k in ("red", "green", "blue"))


def start():
    VIEW.SetBool("Simple", False)
    VIEW.SetBool("RadialGradient", False)
    VIEW.SetBool("Gradient", True)
    VIEW.SetBool("UseBackgroundColorMid", False)
    VIEW.SetUnsigned("BackgroundColor2", packed(TOP))
    VIEW.SetUnsigned("BackgroundColor3", packed(BOTTOM))
    VIEW.SetUnsigned("BackgroundColor", packed(PLAIN))
    COLORS.SetUnsigned("Background", packed(OWN))
    COLORS.RemBool("BackgroundAs3DView")
    doc = FreeCAD.newDocument("PageGround")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    settle(2500)
    views = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
             if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible()]
    if not check("the page has a view", bool(views), len(views)):
        STEPS[:] = []
        return
    S["view"] = views[0]
    # the sheet small in the middle, the ground all around it
    views[0].resetTransform()
    views[0].scale(0.04, 0.04)
    views[0].centerOn(views[0].sceneRect().center())
    settle(800)


def gradient():
    top, bottom = ground("1-gradient")
    check("with a gradient for the 3D view, the page view's top row is its first colour",
          near(top, TOP), top)
    check("and its bottom row the second", near(bottom, BOTTOM), bottom)


def plain():
    VIEW.SetBool("Gradient", False)
    settle(600)
    top, bottom = ground("2-plain")
    check("with the gradient off the ground is the 3D view's plain colour",
          near(top, PLAIN) and near(bottom, PLAIN), (top, bottom))
    VIEW.SetBool("Gradient", True)
    settle(400)


def own():
    COLORS.SetBool("BackgroundAs3DView", False)
    settle(600)
    top, bottom = ground("3-own")
    check("with the setting off it is TechDraw's own background colour",
          near(top, OWN) and near(bottom, OWN), (top, bottom))
    COLORS.SetBool("BackgroundAs3DView", True)
    settle(600)
    top, bottom = ground("4-gradient-again")
    check("on again, the gradient again", near(top, TOP) and near(bottom, BOTTOM), (top, bottom))


def finish():
    COLORS.RemBool("BackgroundAs3DView")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(900, advance)


STEPS[:] = [start, gradient, plain, own]
QtCore.QTimer.singleShot(3000, advance)
