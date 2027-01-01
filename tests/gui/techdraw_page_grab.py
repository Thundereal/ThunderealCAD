"""A picture of a TechDraw page view, for the tests that read its pixels.

Not a test itself (it is registered nowhere): the page-view tests import it
from beside them, as sandbox-bridge-serve.py imports wsclient.

With the page drawn by the backend (Mod/TechDraw/General/PageRendererVg) the
view's viewport is a QOpenGLWidget where GL is had, and QWidget.grab() of the
view, or of that viewport, comes back white on Linux: the page is not in it.
page_image() is what QWidget.grab() gave with a raster viewport -- the size
of the view and in its coordinates, so a point of the scene is where
view.mapFromScene() and the viewport's offset put it -- and, with a GL one,
the screen's pixels of the view (QScreen.grabWindow), which is what is shown.

Not QOpenGLWidget.grabFramebuffer(): tried first, it gave the first page view
of a run, but after it a second page view's framebuffer came back white, and
the screen then showed that page without its dimension and hatch -- the grab
itself spoiled the drawing that followed (techdraw-colour-without-opacity.py,
2026-12-09). Where the screen cannot be read, the widget's grab is returned
as it is and the log says the GL viewport was not read: a test reading it
then fails rather than passing on a picture of something else. On Windows
the screen is never read: gui-test.cmd's hidden desktop shows the user's
screen there, or black (register 687, window_picture.py). The page's
viewport there has been a plain QWidget in every run, so the widget path.
On macOS the screen is the user's too, and a page on a GL viewport raises:
the viewport there is a plain QWidget, which its own grab shows.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from techdraw_page_grab import page_image  # noqa: E402

    img = page_image(view)  # a QImage
    img = viewport_image(view)  # the viewport's part, in its coordinates
"""

import sys

import FreeCAD
from PySide import QtCore, QtGui

#: How the last picture was had: "widget", "screen" or
#: "widget, GL viewport not read"
LAST = None


def _say(how, view):
    global LAST
    LAST = how
    FreeCAD.Console.PrintMessage(
        "techdraw_page_grab: %s, viewport %s\n" % (how, view.viewport().metaObject().className())
    )


def is_gl(view):
    """Whether the view's viewport is a QOpenGLWidget."""
    return view.viewport().metaObject().className() == "QOpenGLWidget"


def _from_screen(view):
    """The view's pixels as the screen has them."""
    if sys.platform in ("win32", "darwin"):
        raise RuntimeError("the screen is the user's here")
    top = view.window()
    at = view.mapTo(top, QtCore.QPoint(0, 0))
    screen = top.screen() or QtGui.QGuiApplication.primaryScreen()
    return screen.grabWindow(top.winId(), at.x(), at.y(), view.width(), view.height()).toImage()


def page_image(view):
    """A picture of the page view as it is drawn now, a QImage of view.grab()'s
    size and coordinates, whatever its viewport."""
    img = view.grab().toImage()
    if not is_gl(view):
        _say("widget", view)
        return img
    if sys.platform == "win32":
        # the screen there is the user's or black: never read
        _say("widget, GL viewport not read", view)
        return img
    if sys.platform == "darwin":
        raise RuntimeError("a page on a GL viewport: only the screen has it, the user's on macOS")
    shot = _from_screen(view)
    if shot.isNull() or shot.size() != img.size():
        _say("widget, GL viewport not read", view)
        return img
    _say("screen", view)
    return shot


def viewport_image(view):
    """The viewport's part of page_image(), in the viewport's coordinates:
    what view.viewport().grab() gave with a raster viewport."""
    port = view.viewport()
    at = port.mapTo(view, QtCore.QPoint(0, 0))
    img = page_image(view)
    ratio = img.devicePixelRatio()
    part = img.copy(
        int(at.x() * ratio),
        int(at.y() * ratio),
        int(port.width() * ratio),
        int(port.height() * ratio),
    )
    part.setDevicePixelRatio(ratio)
    return part
