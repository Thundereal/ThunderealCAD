# SPDX-License-Identifier: LGPL-2.1-or-later
"""After a stream of pointer moves the view shows the last picture (register 800).

On the copy route a paint waits a few milliseconds for its frame's copy and leaves it
otherwise to a paint that catches up. What must not come of that is a view one picture
behind: nothing draws after the pointer's last move, so a copy that was missed then would
stay missed.

A box and a pointer that moves over its edge, by events sent to the window: nothing of the
real pointer is touched. A stream is 12 moves, 5 to 15 ms apart, to and fro over the edge;
it ends beside the box or on the edge, by turns, 100 of each. What the view's GL widget
holds around the edge is read as it stands: no paint is asked for. The moves' times differ
from stream to stream by a fixed row of numbers, so that they meet the copies' at
different places.

Claims:
  - after each stream that ends on nothing, the edge is as dark as it was before the
    first within a second;
  - after each that ends on the edge, it is lit within a second;
  - and it is so still half a second later, for the last ten of each.
The rows make each copy slower than the wait, about as long as it, or leave it as it is.
"""
import ctypes
import os
import random
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets, QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_to_window  # noqa: E402

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
TIMES = 100
WITHIN_S = 1.0
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
FreeCAD.ParamGet(VIEW).SetBool("CornerCoordSystem", False)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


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


def held(w, at, half=20):
    """What the widget holds for the screen around a point of its own, as it stands"""
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
    else:
        gl = ctypes.CDLL("libGL.so.1")
    dpr = w.devicePixelRatioF()
    high, n = int(w.height() * dpr), int(2 * half * dpr)
    x0, y0 = int((at.x() - half) * dpr), int(high - (at.y() + half) * dpr)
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


def move(x, y):
    window = FreeCADGui.getMainWindow().windowHandle()
    QtTest.QTest.mouseMove(window, QtCore.QPoint(int(x), int(y)))


def run():
    try:
        main = FreeCADGui.getMainWindow()
        main.showNormal()
        main.resize(1000, 800)
        doc = FreeCAD.newDocument("HoverLast")
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = box.Height = 40
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewFront()
        view.setCameraType("Orthographic")
        FreeCADGui.SendMsgToActiveView("ViewFit")
        view.waitFrameComplete(20000)
        run_events(2500)
        w = gl_widget()
        c = view_to_window(view, *view.getPointOnViewport(FreeCAD.Vector(40, 0, 20)))
        x, y = c.x(), c.y()
        at = w.mapFrom(main, QtCore.QPoint(int(x), int(y)))
        move(x + 80, y + 20)
        run_events(1500)
        dark = held(w, at)
        move(x, y)
        run_events(2500)
        lit = held(w, at)
        if not check_sight(dark, lit):
            return
        rng = random.Random(800)
        took = {"nothing": [], "the edge": []}
        stayed = {"nothing": 0, "the edge": 0}
        for n in range(2 * TIMES):
            end = "nothing" if n % 2 == 0 else "the edge"
            want = dark if end == "nothing" else lit
            for i in range(12):
                move(x + rng.choice((-3, 0, 3, 30, 60)), y + rng.randint(-10, 10))
                run_events(rng.randint(5, 15))
            move(*((x + 80, y + 20) if end == "nothing" else (x, y)))
            begin = time.monotonic()
            while True:
                run_events(10)
                off = differ(held(w, at), want)
                spent = time.monotonic() - begin
                if off <= 4 or spent > 3 * WITHIN_S:
                    break
            took[end].append(spent if off <= 4 else 99.0)
            if n >= 2 * TIMES - 20:
                run_events(500)
                stayed[end] += differ(held(w, at), want) <= 4
        for end, times in took.items():
            times.sort()
            late = sum(t > WITHIN_S for t in times)
            check(
                "%d streams that end on %s: the view shows it within %.0f s, each time"
                % (len(times), end, WITHIN_S),
                late == 0,
                "%d late; middle %.0f ms, 9 of 10 %.0f, last %.0f"
                % (late, *(1000 * times[int(k)] for k in (len(times) // 2, len(times) * 0.9, -1))),
            )
            check("... and half a second later still", stayed[end] == 10, "%d of 10" % stayed[end])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def check_sight(dark, lit):
    """The test can tell the two apart"""
    n = differ(dark, lit)
    check("the edge lit is another picture than the edge dark", n > 40, "%d pixels" % n)
    return n > 40


QtCore.QTimer.singleShot(1500, run)
