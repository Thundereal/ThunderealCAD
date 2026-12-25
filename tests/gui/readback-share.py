"""A Vulkan, Direct3D 11 or Metal view shares its frame with the Qt widget's GL instead of copying it.

On a backend whose frame is not a GL texture the frame reaches the widget
through the readback composite (docs/DeviceAdoption.md section 2). Where
bgfx can export the ring's textures and the widget's GL can import them on
the same GPU -- Vulkan with GL_EXT_memory_object_fd and
GL_EXT_semaphore_fd -- the texture the quad samples is the one bgfx
blitted into, and nothing is read back or uploaded (section 16).

On Windows the backend is Direct3D 11 and the routes are two (section 17):
WGL_NV_DX_interop2, then GL_EXT_memory_object_win32 with shared fences.
FC_BGFX_READBACK_SHARE=nvdx or =memobj names one, and the row that names
it also claims the route line says that one was taken.

WGL_NV_DX_interop2 is taken only where it was proved, GL and Direct3D 11
both on NVIDIA (714: Intel's GL faulted in wglDXOpenDeviceNV on its own
Direct3D 11 device). Off that pair -- GL_VENDOR in the log, the adapter's
vendor in a render dump's sidecar -- the default row and the nvdx row
claim the copy instead, with one line naming the rule; the pictures below
are claimed all the same. The memobj row says SKIP only where GL is not
NVIDIA's and the log carries GL's refusal of the import (GL_INVALID_ENUM);
on NVIDIA's GL it claims the shared route as before.

On macOS the backend is Metal and the route is one (section 18): bgfx makes
the ring's textures in IOSurfaces, GL opens each as a rectangle texture
(CGLTexImageIOSurface2D), and two shared events order the two, waited for
and set on the CPU. It is taken only on the pair it was proved on, Apple's
GL on Apple silicon (an M2); off it the default row claims the copy, with
one line naming the rule, and the pictures below all the same. The route
line says "direct sharing (IOSurface)".

GT_SHARE_EXPECT=copy is the row for the fall-back: FC_BGFX_ADAPTER puts
Direct3D 11 on another GPU than the widget's GL (a hybrid laptop) with a
route named, and the claims become: the composite copies, the log says why
in one line, and the pictures below still hold. Where both land on one
adapter anyway, or the copy itself is named, that row says SKIP.

Claims, on the Vulkan backend wherever the widget's GL has both
extensions, on Direct3D 11, and on Metal (anywhere else the test says SKIP
and why):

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
import json
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import console_lines  # before the first view, whose route line it is to hear
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(sys.platform,
                                                                    "bgfx - Vulkan")
# "shared", or "copy" for the fall-back row (the docstring).
EXPECT = os.environ.get("GT_SHARE_EXPECT", "shared")
NAMED = os.environ.get("FC_BGFX_READBACK_SHARE", "")

# Where the pair is not the proven one the renderer says so in its narration,
# which is silent unless asked for (register 1018)
FreeCAD.setLogLevel("Renderer", "Log")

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
    # flipped(), where there is one: mirrored() is deprecated in PySide6, and
    # its warning opens the Report view, which takes 24 px from the 3D view.
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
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


def d3d_vendor_of(view):
    """The PCI vendor of the backend's adapter, from a render dump's sidecar
    ("Direct3D 11 / vendor 0x8086 device 0x4680"), or None."""
    path = os.path.join(OUT, "vendor-dump.png")
    try:
        view.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            device = json.load(f).get("device", "")
    except Exception:
        return None
    m = re.search(r"vendor 0x([0-9a-fA-F]+)", device)
    return int(m.group(1), 16) if m else None


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """The console as the run wrote it: run.log under xvfb, FreeCAD.log
    (the --log-file) on Windows, whose GUI build has no stdout."""
    flush_stdio()
    text = ""
    # One of the two: on Windows a warning reaches both.
    for name in (("FreeCAD.log",) if sys.platform == "win32" else ("run.log",)):
        try:
            with open(os.path.join(OUT, name), errors="replace") as f:
                text += f.read()
        except OSError:
            pass
    return text


def gl_strings(w):
    """GL_VENDOR and GL_RENDERER of the widget's context, "" where unread"""
    try:
        w.makeCurrent()
        f = w.context().functions()
        vendor, renderer = f.glGetString(0x1F00), f.glGetString(0x1F01)
        w.doneCurrent()
        decode = lambda v: v.decode() if isinstance(v, bytes) else str(v or "")
        return decode(vendor).strip(), decode(renderer).strip()
    except Exception as e:
        note("INFO GL strings unread: %s" % e)
        return "", ""


def run():
    if sys.platform not in ("linux", "win32", "darwin"):
        note("SKIP direct sharing is Vulkan's on Linux, Direct3D 11's on Windows and Metal's"
             " on macOS")
        return
    if sys.platform != "win32" and (NAMED in ("nvdx", "memobj") or EXPECT == "copy"):
        note("SKIP a Direct3D 11 row (FC_BGFX_READBACK_SHARE=%s, GT_SHARE_EXPECT=%s)"
             % (NAMED, EXPECT))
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
               if sys.platform == "linux" and not ctx.hasExtension(e.encode())]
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
        # Vulkan named and running on GL: it did not come up here (the
        # console says so) and the view blits, with nothing to share.
        note("SKIP the view does not run on a read-back backend (no readback"
             " report; did Vulkan come up? FC_BGFX_VULKAN=0 unregisters it)")
        return
    routes = [m.group(1) if m else "none"
              for m in (re.search(r"\| route (\w+)", ln) for ln in lines)]
    # the route line is a log line, not a message (register 1153)
    console = console_lines.text()
    said = re.findall(r"render readback composite: (.*)", console)
    fell = re.findall(r"direct sharing: (.*); the composite copies instead", console)
    aloud = re.findall(r"render readback composite: .*", console_lines.text("Msg"))
    if aloud:  # no PASS line here: a SKIP may follow, and would count as a pass
        check("the route is said in the log, not in the report view", False, aloud[:1])
    if sys.platform == "win32" and any("GL has neither" in w for w in said):
        note("SKIP the widget's GL has no route to share Direct3D 11's frame: %s" % said[0])
        return
    # WGL_NV_DX_interop2 is taken only on the pair it was proved on, GL and
    # Direct3D 11 both NVIDIA (714): off it, the default and the row that
    # names nvdx copy, and say why in one line.
    unproven = None
    if sys.platform == "win32" and EXPECT != "copy" and NAMED != "memobj":
        gl_vendor = re.search(r"OpenGL vendor is: (.*)", text)
        gl_vendor = gl_vendor.group(1).strip() if gl_vendor else ""
        d3d_vendor = d3d_vendor_of(view)
        if "NVIDIA" not in gl_vendor or d3d_vendor != 0x10DE:
            unproven = "GL %r, Direct3D 11 vendor %s" % (
                gl_vendor, "0x%04x" % d3d_vendor if d3d_vendor is not None else "unknown")
    # The memory-object route named on a GL that is not NVIDIA's and refused
    # the import (Intel: GL_INVALID_ENUM on the memory): the route falls back
    # as it should, and there is no shared route to claim. Narrowly: on
    # NVIDIA's GL the row still claims the shared route.
    if sys.platform == "win32" and NAMED == "memobj" and EXPECT != "copy":
        gl_vendor = re.search(r"OpenGL vendor is: (.*)", text)
        gl_vendor = gl_vendor.group(1).strip() if gl_vendor else ""
        refused = [f for f in fell if "could not open the shared texture" in f
                   and "GL_INVALID_ENUM" in f]
        if "NVIDIA" not in gl_vendor and refused:
            note("SKIP GL is %r, not NVIDIA's, and it refused the import of Direct3D 11's"
                 " texture: %s" % (gl_vendor, refused[0].strip()))
            return
    # Metal's route is taken only on the pair it was proved on, Apple's GL on
    # Apple silicon: off it the composite copies and says why in one line.
    if sys.platform == "darwin" and EXPECT != "copy":
        # Asked of the widget's own context: a Mac run's log has no
        # "OpenGL vendor is" line.
        gl_vendor, gl_renderer = gl_strings(w)
        if gl_vendor != "Apple" or not gl_renderer.startswith("Apple M"):
            check("off the proven pair (Apple's GL on Apple silicon) the composite copies,"
                  " and says why in one line",
                  all(r == "copy" for r in routes) and len(said) >= 1
                  and "Apple silicon" in said[0],
                  "GL %r / %r; report routes %s; route lines %s"
                  % (gl_vendor, gl_renderer, sorted(set(routes)), said[:1]))
            unproven = "GL %r / %r" % (gl_vendor, gl_renderer)
        else:
            check("the composite takes the direct-sharing route",
                  all(r == "shared" for r in routes),
                  "report routes %s; %s; %s" % (sorted(set(routes)),
                                                said[:1] or "no route line", fell[:1]))
            check("the route line says direct sharing (IOSurface)",
                  bool(said) and said[0].startswith("direct sharing (IOSurface)"),
                  said[:1] or "no route line")
    elif unproven:
        check("off the proven pair (GL and Direct3D 11 both NVIDIA) the composite copies,"
              " and says why in one line",
              all(r == "copy" for r in routes) and len(fell) == 1
              and "both on NVIDIA" in fell[0],
              "%s; report routes %s; fall-back lines %s" % (unproven, sorted(set(routes)), fell))
        # Nothing was tried and nothing failed: no error for the user (1018)
        loud = [ln for ln in text.splitlines()
                if "both on NVIDIA" in ln and re.match(r"(Err|Wrn|Msg)", ln)]
        check("... as a log line, not as an error", not loud, loud[:1])
    elif EXPECT == "copy":
        if NAMED == "0":
            note("SKIP the copy is named (FC_BGFX_READBACK_SHARE=0): nothing falls back")
            return
        if all(r == "shared" for r in routes):
            note("SKIP Direct3D 11 and the widget's GL are on one adapter here"
                 " (FC_BGFX_ADAPTER=%s): %s" % (os.environ.get("FC_BGFX_ADAPTER"), said[:1]))
            return
        if len(fell) == 1 and "both on NVIDIA" in fell[0]:
            note("SKIP the adapters' check is not reached here: the pair is not the proven"
                 " one (714), so the route is not tried: %s" % fell[0])
            return
        check("on another adapter the composite copies, and says why in one line",
              all(r == "copy" for r in routes) and len(fell) == 1
              and "another GPU" in fell[0],
              "report routes %s; fall-back lines %s" % (sorted(set(routes)), fell))
    else:
        check("the composite takes the direct-sharing route",
              all(r == "shared" for r in routes),
              "report routes %s; %s; %s" % (sorted(set(routes)), said[:1] or "no route line",
                                            fell[:1]))
    if NAMED in ("nvdx", "memobj") and EXPECT != "copy" and not unproven:
        want = {"nvdx": "WGL_NV_DX_interop2", "memobj": "GL_EXT_memory_object_win32"}[NAMED]
        check("FC_BGFX_READBACK_SHARE=%s takes that route" % NAMED,
              bool(said) and said[0].startswith("direct sharing (" + want),
              said[:1] or "no route line")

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
