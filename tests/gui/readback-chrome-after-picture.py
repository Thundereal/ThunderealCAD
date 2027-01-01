# SPDX-License-Identifier: LGPL-2.1-or-later
"""After Save Picture the 3D view shows its navigation cube and background again (register 1630).

A picture of the model has no navigation cube, no axis cross and the background asked for.
It is one of the view's own frames, so it reaches the window too, and the frame after it
puts the view back. On the copy route (docs/DeviceAdoption.md section 10) a paint waits
for its copy a few milliseconds at most; a later paint shows a late one (register 800).
What must not come of that is a view left as the picture was: nothing else draws after it.

The window's corner with the cube is read as it stands, by GL from what the view's widget
holds: no paint is asked for, and the screen is not read. Claims, with pictures on white:
  - after one picture the corner is as it was before, once the program has handled its
    events for a while;
  - after two in a row, and after a second asked for while the frame that puts the view
    back is on its way;
  - and it is still so half a second later.
The rows make each copy late (FC_BGFX_READBACK_LATENCY_MS), and leave it as fast as it is.
"""
import ctypes
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore
from PySide6 import QtOpenGL, QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LATENCY = int(os.environ.get("FC_BGFX_READBACK_LATENCY_MS", "0") or 0)
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
CORNER = 220  # points, each way, from the view's top right corner
TIMES = 5
# A few copies may be on their way, one after the other
WITHIN_S = 3.0 + 4 * LATENCY / 1000.0
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", True)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def run_events(ms):
    """The program's events, as they run for a user"""
    loop = QtCore.QEventLoop()
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.setTimerType(QtCore.Qt.PreciseTimer)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    loop.exec()


def gl_widget():
    found = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget)
        if w.isVisible()
    ]
    return max(found, key=lambda w: w.width() * w.height())


def held(w):
    """What the widget holds for the screen in its top right corner, as it stands"""
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
    else:
        gl = ctypes.CDLL("libGL.so.1")
    dpr = w.devicePixelRatioF()
    n = int(CORNER * dpr)
    x0, y0 = int(w.width() * dpr) - n, int(w.height() * dpr) - n
    buf = (ctypes.c_ubyte * (n * n * 4))()
    w.makeCurrent()
    small = QtOpenGL.QOpenGLFramebufferObject(n, n)
    extra = w.context().extraFunctions()
    extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())  # READ
    extra.glBindFramebuffer(0x8CA9, small.handle())  # DRAW
    extra.glBlitFramebuffer(x0, y0, x0 + n, y0 + n, 0, 0, n, n, 0x4000, 0x2600)
    extra.glBindFramebuffer(0x8D40, small.handle())
    gl.glPixelStorei(0x0D05, 1)
    gl.glReadPixels(0, 0, n, n, 0x1908, 0x1401, buf)
    extra.glBindFramebuffer(0x8D40, w.defaultFramebufferObject())
    small = None
    w.doneCurrent()
    return bytes(buf)


def differ(a, b):
    """Pixels told apart"""
    return sum(
        max(abs(a[i + k] - b[i + k]) for k in range(3)) > 24 for i in range(0, len(a), 4)
    )


def settled(view):
    """The view as it is meant to be, what the corner holds then: drawn again and again,
    each time once the copy before is back, so that it does not stand on what is tested"""
    for _ in range(4):
        view.redraw()
        run_events(400 + 2 * LATENCY)
    return held(gl_widget())


def run():
    try:
        main = FreeCADGui.getMainWindow()
        main.showNormal()
        main.resize(1000, 800)
        doc = FreeCAD.newDocument("ChromeAfterPicture")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        view.waitFrameComplete(20000)
        run_events(1500)
        w = gl_widget()
        before = settled(view)
        FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
        off = differ(settled(view), before)
        check("the instrument: the cube is in the corner, and seen to go", off > 200,
              "%d pixels" % off)
        FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", True)
        off = differ(settled(view), before)
        if not check("the instrument: and to come back the same", off <= 4, "%d pixels" % off):
            return

        size = (w.width(), w.height())

        def picture(name):
            view.saveImage(os.path.join(OUT, name + ".png"), *size, "White")

        def two_in_a_row():
            picture("first")
            picture("second")

        def one_meanwhile():
            picture("first")
            run_events(max(5, LATENCY // 2))
            picture("meanwhile")

        pixels = size[0] * size[1]
        for what, take in (
            ("one picture", lambda: picture("one")),
            ("two pictures in a row", two_in_a_row),
            ("a second picture asked for meanwhile", one_meanwhile),
        ):
            took, most, stayed = [], 0, 0
            for _ in range(TIMES):
                take()
                begin = time.monotonic()
                while True:
                    off = differ(held(w), before)
                    most = max(most, off)
                    spent = time.monotonic() - begin
                    if off <= 4 and spent > 0.05 + LATENCY / 1000.0 or spent > WITHIN_S:
                        break
                    run_events(10)
                took.append(spent if off <= 4 else 99.0)
                run_events(500)
                stayed += differ(held(w), before) <= 4
            check("after %s the cube and the background are back" % what, max(took) < 99.0,
                  "%d of %d; after %s ms; %d pixels apart at most on the way" % (
                      sum(t < 99.0 for t in took), TIMES,
                      ", ".join("%.0f" % (1000 * t) for t in took), most))
            check("... and half a second later still", stayed == TIMES,
                  "%d of %d" % (stayed, TIMES))
        note("INFO the view %d x %d, %d pixels; copies late by %d ms" % (*size, pixels, LATENCY))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
