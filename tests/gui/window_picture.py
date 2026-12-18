"""The window's picture, for the tests that read what is shown: text over
the overlays, or the 3D view's pixels.

Not a test itself (it is registered nowhere): the tests import it from
beside them, as the TechDraw page rows import techdraw_page_grab.

Windows: the window's own grab (QWidget.grab), never the screen. There
gui-test.cmd runs every test on a hidden desktop, and a screen read
(QScreen.grabWindow) is the desktop on display: the user's own screen, or
black, every pixel 0,0,0 (register 687). A test that saved it would keep a
picture of the user's screen. The grab holds the 3D view: its viewport is a
QOpenGLWidget and the overlays plain children over it, and the grab composes
the view's picture under them as the window does (against the view's
saveRenderDump, 8 of 57025 samples apart, at the navigation cube's edge).
The grab paints the view anew: it shows the scene as it is now. A scene not
put back (a node left as a drag moved it) is seen; a scene put back but not
redrawn on the screen (a missed update()) is not.

Elsewhere: the screen, which under Xvfb is the test's own, and has the GL
picture that a widget grab lacks there.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from window_picture import window_image, widget_image  # noqa: E402

    img = window_image()          # the main window, a QImage (RGB32)
    img = widget_image(view_gl)   # the part a widget covers, its coordinates
"""

import sys

from PySide import QtCore, QtGui


def reads_screen():
    """Whether pictures come from the screen here (not on Windows)."""
    return sys.platform != "win32"


def window_image(window=None):
    """The picture of window (the main window by default), in its own
    coordinates: a QImage, Format_RGB32."""
    if window is None:
        import FreeCADGui

        window = FreeCADGui.getMainWindow()
    if not reads_screen():
        img = window.grab().toImage()
    else:
        at = window.mapToGlobal(QtCore.QPoint(0, 0))
        img = QtGui.QGuiApplication.primaryScreen().grabWindow(
            0, at.x(), at.y(), window.width(), window.height()).toImage()
    return img.convertToFormat(QtGui.QImage.Format_RGB32)


def widget_image(widget):
    """The part of its window's picture that widget covers, in the widget's
    coordinates: a QImage, Format_RGB32."""
    top = widget.window()
    img = window_image(top)
    at = widget.mapTo(top, QtCore.QPoint(0, 0))
    ratio = img.devicePixelRatio()
    part = img.copy(int(at.x() * ratio), int(at.y() * ratio),
                    int(widget.width() * ratio), int(widget.height() * ratio))
    part.setDevicePixelRatio(ratio)
    return part
