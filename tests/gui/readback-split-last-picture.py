# SPDX-License-Identifier: LGPL-2.1-or-later
"""A split 3D view shows the last picture by itself, with each copy slow (register 800).

On the copy route the frame of a single 3D view waits a few milliseconds for its copy and
leaves a late one to a paint that catches up. The one canvas that draws the cells of a split
view (View/UnifiedCanvas) asks for no such paint: were its frames treated alike, it would stay one picture behind until something
else drew. So its paint waits for its copy, however slow.

A box in a view split in two, side by side, and the row's copies made slow
(FC_BGFX_READBACK_LATENCY_MS). One change at a time; then what the canvas holds for the
screen is read out of it, with no paint of the test's own.

Claims, for each change (the box selected, the selection cleared, a colour, a face
preselected, the preselection gone, one cell's camera turned):
  - the canvas holds another picture than before it;
  - it is the picture it holds after four paints more: under a tenth of the change's pixels
    differ. The shading of a still view goes on settling, up to 44 of 32000 pixels here; a
    canvas one picture behind differs by all of them.
And once: one canvas draws both views, and its frames are read back.
"""
import ctypes
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW + "/Render").SetBool("DebugTiming", True)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
FreeCAD.ParamGet(VIEW).SetBool("CornerCoordSystem", False)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)
FreeCAD.ParamGet(VIEW).SetBool("UnifiedCanvas", True)
FreeCAD.ParamGet(VIEW + "/OpenView").SetInt("MinimumCellSize", 200)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def canvases():
    found = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
        if w.metaObject().className() == "Gui::ViewAreaCanvas" and w.isVisible()
    ]
    return [
        shiboken6.wrapInstance(shiboken6.getCppPointer(w)[0], QtOpenGLWidgets.QOpenGLWidget)
        for w in found
    ]


class Paints(QtCore.QObject):
    """The canvas's paints, counted"""

    n = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.n += 1
        return False


def quiet(paints, seconds=1.0, most=15.0):
    """No paint for a while: longer than a copy takes here"""
    start = last = time.monotonic()
    seen = paints.n
    while time.monotonic() - last < seconds and time.monotonic() - start < most:
        settle(0.05)
        if paints.n != seen:
            last, seen = time.monotonic(), paints.n


def held(w, tag):
    """What the canvas holds for the screen, as it stands: no paint asked for"""
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
    else:
        gl = ctypes.CDLL("libGL.so.1")
    dpr = w.devicePixelRatioF()
    pw, ph = int(w.width() * dpr), int(w.height() * dpr)
    buf = (ctypes.c_ubyte * (pw * ph * 4))()
    w.makeCurrent()
    plain = QtOpenGL.QOpenGLFramebufferObject(pw, ph)
    extra = w.context().extraFunctions()
    extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())  # READ
    extra.glBindFramebuffer(0x8CA9, plain.handle())  # DRAW
    extra.glBlitFramebuffer(0, 0, pw, ph, 0, 0, pw, ph, 0x4000, 0x2600)
    extra.glBindFramebuffer(0x8D40, plain.handle())
    gl.glPixelStorei(0x0D05, 1)
    gl.glReadPixels(0, 0, pw, ph, 0x1908, 0x1401, buf)
    extra.glBindFramebuffer(0x8D40, w.defaultFramebufferObject())
    plain = None
    w.doneCurrent()
    img = QtGui.QImage(bytes(buf), pw, ph, pw * 4, QtGui.QImage.Format_RGBA8888)
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def differing(a, b):
    """Pixels told apart, of every other row and column"""
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((pa >> s) & 255) - ((pb >> s) & 255)) for s in (16, 8, 0)) > 12:
                n += 1
    return n


def log_text():
    try:
        libc = ctypes.CDLL("ucrtbase") if os.name == "nt" else ctypes.CDLL(None)
        libc.fflush(None)
    except Exception:
        pass
    text = ""
    for name in ("run.log", "FreeCAD.log"):
        try:
            with open(os.path.join(OUT, name), errors="replace", encoding="utf-8") as f:
                text += f.read()
        except OSError:
            pass
    return text


def run():
    try:
        latency = int(os.environ.get("FC_BGFX_READBACK_LATENCY_MS", "0") or 0)
        note("INFO a copy's latency %d ms" % latency)
        main = FreeCADGui.getMainWindow()
        main.showNormal()
        main.resize(1200, 800)
        doc = FreeCAD.newDocument("SplitLast")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1.0)
        FreeCADGui.runCommand("Std_ViewSplitRight")
        settle(2.0)
        found = canvases()
        if not check("one canvas draws the split view", len(found) == 1, len(found)):
            return
        canvas, paints = found[0], Paints()
        canvas.installEventFilter(paints)
        new = FreeCADGui.ActiveDocument.ActiveView
        new.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        quiet(paints)
        sel = FreeCADGui.Selection

        def colour():
            box.ViewObject.ShapeColor = (0.9, 0.2, 0.1)

        changes = (
            ("the box selected", lambda: sel.addSelection(doc.Name, "Box")),
            ("the selection cleared", sel.clearSelection),
            ("a colour", colour),
            ("a face preselected", lambda: sel.setPreselection(box, "Face6")),
            ("the preselection gone", sel.clearPreselection),
            ("one cell's camera turned", new.viewFront),
        )
        before = held(canvas, "0-start")
        for i, (what, change) in enumerate(changes, 1):
            count = paints.n
            change()
            settle(0.5)
            quiet(paints)
            by_itself = held(canvas, "%d-held" % i)
            count = paints.n - count
            for _ in range(4):
                canvas.update()
                settle(0.5 + latency / 200.0)
            after = held(canvas, "%d-redrawn" % i)
            changed = differing(before, after)
            check(what + ": another picture than before", changed > 40, "%d pixels" % changed)
            off = differing(by_itself, after)
            check(
                what + ": the canvas holds by itself what four paints more give it",
                0 <= off < changed / 10,
                "%d pixels differ; %d paints till then" % (off, count),
            )
            before = after
        settle(1.2)
        canvas.update()
        settle(1.0)
        routes = re.findall(r"render readback composite \(ms/frame\):.*\| route (\w+)", log_text())
        check("the canvas's frames are read back", "copy" in routes, sorted(set(routes)))
        canvas.removeEventFilter(paints)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui.Selection.clearSelection()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
