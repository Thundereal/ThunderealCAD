"""A Vulkan view shares its frame with the Qt widget's GL instead of copying it.

On a backend whose frame is not a GL texture the frame reaches the widget
through the readback composite (docs/DeviceAdoption.md section 2). Where
bgfx can export the ring's textures and the widget's GL can import them on
the same GPU -- Vulkan with GL_EXT_memory_object_fd and
GL_EXT_semaphore_fd -- the texture the quad samples is the one bgfx
blitted into, and nothing is read back or uploaded (section 16).

Claims, on the Vulkan backend, wherever the widget's GL has both
extensions (anywhere else the test says SKIP and why):

  - the composite takes the direct-sharing route: its report says
    "route shared";
  - a still view holds the frame the backend drew: what the widget's
    framebuffer holds matches the backend's own picture of that frame
    (saveRenderDump), right way up;
  - the window takes a new size, three times: the view holds a picture of
    the new size that matches the backend's;
  - a spin of pipelined frames stops: the view holds the final camera,
    not the one before it.

What the view holds is read out of its GL widget with no paint of the
test's own (readback-frame-mode.py's way), after the event has settled.
The pictures are compared by mean channel difference, which tolerates the
antialiased edges two draws of one scene can disagree on and not a frame
that is missing, flipped or a camera behind.

Scored against the tree before the change: see the commit message.
"""
import ctypes
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = "bgfx - Vulkan"

FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetInt("AntiAliasing", 0)
# Pipelined: a spin's frames do not wait, so the stop is what has to
# bring the screen up to date.
FreeCAD.ParamGet(RENDER).SetInt("ReadbackFrameMode", 2)
FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)
for off in ("ShowAxisCross", "ShowNaviCube", "CornerCoordSystem", "ShowFPS"):
    FreeCAD.ParamGet(VIEW).SetBool(off, False)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


def held(tag):
    """What the view's GL widget holds for the screen, as it stands."""
    w = gl_widget()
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
    img = QtGui.QImage(bytes(buf), pw, ph, pw * 4, QtGui.QImage.Format_RGBA8888).mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def dumped(view, tag):
    """The backend's own picture of the frame it drew last."""
    path = os.path.join(OUT, tag + ".png")
    view.saveRenderDump(path)
    return QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)


def diff(a, b):
    """Mean absolute channel difference; -1 when the sizes differ."""
    if a.isNull() or b.isNull() or a.size() != b.size():
        return -1.0
    tot, n = 0, 0
    for y in range(0, a.height(), 3):
        for x in range(0, a.width(), 3):
            p, q = a.pixel(x, y), b.pixel(x, y)
            tot += (abs(((p >> 16) & 255) - ((q >> 16) & 255))
                    + abs(((p >> 8) & 255) - ((q >> 8) & 255))
                    + abs((p & 255) - (q & 255)))
            n += 3
    return tot / float(n)


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    flush_stdio()
    try:
        with open(os.path.join(OUT, "run.log"), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def run():
    if sys.platform != "linux":
        note("SKIP direct sharing is the Vulkan -> GL_EXT_memory_object_fd route, Linux only")
        return
    if FreeCAD.ParamGet(RENDER).GetString("Type") != BACKEND:
        note("SKIP the %s backend is not available here" % BACKEND)
        return
    doc = FreeCAD.newDocument("ReadbackShare")
    for i in range(60):
        b = doc.addObject("Part::Box", "Box")
        b.Length = b.Width = 10
        b.Height = 5 + (i % 7) * 4
        b.Placement.Base = FreeCAD.Vector((i % 10) * 15, (i // 10) * 15, 0)
    doc.recompute()
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(2.0)
    w = gl_widget()
    ctx = w.context()
    missing = [e for e in ("GL_EXT_memory_object_fd", "GL_EXT_semaphore_fd")
               if not ctx.hasExtension(e.encode())]
    if missing:
        note("SKIP the widget's GL has no %s: the composite copies here by design"
             % ", ".join(missing))
        return
    for _ in range(30):
        view.redraw()
        settle(0.05)
    settle(1.5)

    text = log_text()
    lines = re.findall(r"render readback composite \(ms/frame\):.*", text)
    if not lines:
        # The Vulkan backend is offered only with FC_BGFX_VULKAN set (the
        # row sets it); without it the view runs GL and blits, and there
        # is nothing to share.
        note("SKIP the view does not run on a read-back backend (no readback"
             " report; is FC_BGFX_VULKAN set?)")
        return
    routes = [m.group(1) if m else "none"
              for m in (re.search(r"\| route (\w+)", ln) for ln in lines)]
    said = re.findall(r"render readback composite: (.*)", text)
    check("the composite takes the direct-sharing route",
          all(r == "shared" for r in routes),
          "report routes %s; %s" % (sorted(set(routes)), said[:1] or "no route line"))

    still = diff(held("still-held"), dumped(view, "still-dump"))
    check("a still view holds the frame the backend drew", 0 <= still < 2.0,
          "mean channel difference %.3f" % still)

    mw = FreeCADGui.getMainWindow()
    if mw.isMaximized() or mw.isFullScreen():
        mw.showNormal()
        settle(0.5)
    sizes = []
    worst = 0.0
    for k, (dw, dh) in enumerate(((-160, -90), (120, 70), (-60, 40))):
        mw.resize(mw.width() + dw, mw.height() + dh)
        settle(1.0)
        view.redraw()
        settle(1.0)
        h = held("resize%d-held" % k)
        d = dumped(view, "resize%d-dump" % k)
        sizes.append("%dx%d" % (h.width(), h.height()))
        dk = diff(h, d)
        worst = dk if dk < 0 else max(worst, dk)
        if dk < 0:
            break
    check("after each new size the view holds the backend's picture of it",
          0 <= worst < 2.0, "sizes %s, worst mean difference %.3f" % (sizes, worst))

    base = FreeCAD.Rotation(0.4247, 0.1759, 0.3389, 0.8226)

    def cam(step):
        q = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), step * 3.0).multiply(base).Q
        view.setCameraOrientation((q[0], q[1], q[2], q[3]))

    last = 40
    for s in range(last + 1):
        cam(s)
        view.redraw()
        QtWidgets.QApplication.processEvents()
    settle(1.0)
    screen = held("stop-held")
    final = dumped(view, "stop-final")
    cam(last - 1)
    view.redraw()
    settle(0.5)
    previous = dumped(view, "stop-previous")
    dF, dP, dFP = diff(screen, final), diff(screen, previous), diff(final, previous)
    check("after a spin stops the view holds the final camera",
          dFP > 0.5 and 0 <= dF < dP * 0.5,
          "held-vs-final %.3f, held-vs-previous %.3f, final-vs-previous %.3f" % (dF, dP, dFP))


def main():
    try:
        run()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
