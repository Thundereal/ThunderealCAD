"""The frame an instant turn draws is lit for the camera it turned to (register 845).

With navigation animation off, View.viewFront/viewTop/viewIsometric turn the
camera in one step and the view draws one frame for it. That frame had the
right geometry and the OLD camera's lighting: the headlight is fed to the
render engine by the Coin pass that runs after the engine has drawn, so a
frame lit itself with the light of the camera before. A camera that moves
on draws again and is right one frame later; a single turn draws nothing
more, so the wrongly lit picture stayed -- a cylinder's side near black
where it should be lit, 10-21% of the view different from the same view
redrawn (on the shared and the copy route alike).

What is done: a box and a cylinder, Classic shading, navigation animation
and the navigation cube off; settled. Then, per turn -- front, top,
isometric, right -- the view is turned and given 1.5 s of events with no
redraw asked; what its GL widget holds is read as it stands (no paint of
its own: the widget's framebuffer blitted to a plain one and read); then
four redraws, and it is read again.

What is asserted: after each turn the picture it was left with is the
redrawn one, under 0.2% of the samples (every second row and column) with
a channel more than 12 apart. And, as a check of the setup, the turn
changed the picture at all (the views before and after differ).

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: 10-21% of the samples differ after each turn.
"""
import ctypes
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_capture import need_one_size  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BOUND = 0.002


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


class Paints(QtCore.QObject):
    """When the GL widget last had a paint event."""

    def __init__(self):
        super().__init__()
        self.last = time.monotonic()

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Paint:
            self.last = time.monotonic()
        return False


def held(tag):
    """What the view's GL widget holds for the screen, as it stands: its
    framebuffer blitted into a plain one (a multisampled one cannot be read)
    and read, with no paint of its own (as readback-frame-mode.py reads)."""
    w = gl_widget()
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
    else:
        gl = ctypes.CDLL("libGL.so.1")
    w.makeCurrent()
    resolved = None
    try:
        ctx = QtGui.QOpenGLContext.currentContext()
        dpr = w.devicePixelRatioF()
        pw, ph = int(w.width() * dpr), int(w.height() * dpr)
        buf = (ctypes.c_ubyte * (pw * ph * 4))()
        while gl.glGetError():
            pass
        resolved = QtOpenGL.QOpenGLFramebufferObject(pw, ph)
        extra = ctx.extraFunctions()
        extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())  # READ
        extra.glBindFramebuffer(0x8CA9, resolved.handle())  # DRAW
        extra.glBlitFramebuffer(0, 0, pw, ph, 0, 0, pw, ph, 0x4000, 0x2600)  # colour, NEAREST
        extra.glBindFramebuffer(0x8D40, resolved.handle())
        gl.glPixelStorei(0x0D05, 1)
        gl.glReadPixels(0, 0, pw, ph, 0x1908, 0x1401, buf)
        error = gl.glGetError()
        if error:
            note("NOTE reading the view: GL error 0x%x" % error)
        extra.glBindFramebuffer(0x8D40, w.defaultFramebufferObject())
    finally:
        resolved = None
        w.doneCurrent()
    img = QtGui.QImage(bytes(buf), pw, ph, pw * 4, QtGui.QImage.Format_RGBA8888)
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def differing(a, b):
    """The share of the samples (every second row and column) with a channel
    more than 12 apart."""
    need_one_size(a, b)
    n = d = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            n += 1
            ca, cb = a.pixel(x, y), b.pixel(x, y)
            if any(abs(((ca >> s) & 255) - ((cb >> s) & 255)) > 12 for s in (0, 8, 16)):
                d += 1
    return d / max(n, 1)


def run():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
        "UseNavigationAnimations", False)
    doc = FreeCAD.newDocument("Turn")
    box = doc.addObject("Part::Box", "Box")
    cyl = doc.addObject("Part::Cylinder", "Cylinder")
    cyl.Radius, cyl.Height = 4, 18
    cyl.Placement.Base = FreeCAD.Vector(15, 5, 0)
    doc.recompute()
    mw = FreeCADGui.getMainWindow()
    mw.showNormal()
    mw.resize(1000, 800)
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    w = gl_widget()
    if w is None:
        check("the 3D view's GL widget is found", False)
        return
    paints = Paints()
    w.installEventFilter(paints)

    def settle():
        try:
            view.waitFrameComplete(20000)
        except Exception:
            pass
        end = time.monotonic() + 20
        while time.monotonic() - paints.last < 1.5 and time.monotonic() < end:
            pump(0.05)

    settle()
    before = held("start")
    for name, turn in (("front", view.viewFront), ("top", view.viewTop),
                       ("isometric", view.viewIsometric), ("right", view.viewRight)):
        turn()
        pump(1.5)
        turned = held(name + "-turned")
        for _ in range(4):
            view.redraw()
            pump(0.25)
        redrawn = held(name + "-redrawn")
        moved = differing(before, redrawn)
        stale = differing(turned, redrawn)
        note("INFO %s: the turn changed %.1f%% of the samples; the picture it was left with"
             " differs from the redrawn one in %.2f%%" % (name, 100 * moved, 100 * stale))
        if moved < 0.01:
            note("FAIL setup: the turn to %s did not change the picture" % name)
        check("after the turn to %s the view holds a picture lit for its new camera" % name,
              stale <= BOUND, "%.2f%% of the samples differ from the same view redrawn"
              % (100 * stale))
        before = redrawn
        settle()
    w.removeEventFilter(paints)


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
