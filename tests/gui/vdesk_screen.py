"""The screen's pixels on gui-test.sh --vdesk, where an X read gives none.

Not a test itself (registered nowhere): a test imports it from beside it.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import vdesk_screen  # noqa: E402

    if vdesk_screen.available():
        img = vdesk_screen.widget_image(widget)   # a QImage, or None

On --vdesk the test is an X client of a private headless GNOME Shell's
Xwayland. That Xwayland is rootless: an X read of the screen
(QScreen.grabWindow) comes back all black, for a raster window and a GL
one alike -- as on a GNOME Wayland desktop's own :0. What the shell
composited is had from the shell itself, org.gnome.Shell.Screenshot on the
run's private session bus (GT_VDESK_BUS; never the desktop's).

The shell answers only callers that own one of the names on its allowlist
(gnome-shell's js/ui/screenshot.js): this module's connection owns
org.gnome.SettingsDaemon.MediaKeys -- on the private bus, where no settings
daemon runs, so nothing is displaced.

Coordinates are the screen's: with one virtual monitor at scale 1 they are
X's root coordinates, what QWidget.mapToGlobal() gives.
"""

import os
import tempfile
import time

from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtDBus
except ImportError:  # a PySide without QtDBus: available() says no
    QtDBus = None

_ALLOWED_NAME = "org.gnome.SettingsDaemon.MediaKeys"
_CONN = None
#: why the last call gave no picture, or None
WHY = None


def available():
    """True on gui-test.sh --vdesk, with the means to ask the shell"""
    return bool(os.environ.get("GT_VDESK_BUS")) and QtDBus is not None


def _bus():
    global _CONN
    if _CONN is None:
        conn = QtDBus.QDBusConnection.connectToBus(os.environ["GT_VDESK_BUS"], "gt-vdesk-screen")
        if not conn.isConnected():
            return None
        conn.registerService(_ALLOWED_NAME)
        _CONN = conn
    return _CONN


def area_image(x, y, w, h):
    """the screen's pixels of the rectangle, as the shell composited them: a
    QImage in RGB32, or None (WHY says why)"""
    global WHY
    WHY = None
    if not available():
        WHY = "not on gui-test.sh --vdesk (no GT_VDESK_BUS), or no QtDBus"
        return None
    conn = _bus()
    if conn is None:
        WHY = "the private bus could not be reached"
        return None
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    os.unlink(path)
    try:
        # a message of its own: QDBusInterface.call() takes at most five
        # arguments in PySide, and ScreenshotArea has six (iiiibs)
        msg = QtDBus.QDBusMessage.createMethodCall(
            "org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot",
            "org.gnome.Shell.Screenshot", "ScreenshotArea")
        msg.setArguments([int(x), int(y), int(w), int(h), False, path])
        reply = conn.call(msg, QtDBus.QDBus.Block, 10000)
        if reply.type() == QtDBus.QDBusMessage.ErrorMessage:
            WHY = "the shell said: %s" % reply.errorMessage()
            return None
        img = QtGui.QImage(path)
        if img.isNull():
            WHY = "the shell wrote no picture"
            return None
        return img.convertToFormat(QtGui.QImage.Format_RGB32)
    finally:
        if os.path.exists(path):
            os.unlink(path)


def widget_image(widget, settle=0.15):
    """the screen's pixels where the widget is, after `settle` seconds of
    events so its last frame is on the screen; None as area_image()"""
    end = time.time() + settle
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    top = widget.mapToGlobal(QtCore.QPoint(0, 0))
    return area_image(top.x(), top.y(), widget.width(), widget.height())
