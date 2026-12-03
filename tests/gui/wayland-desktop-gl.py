# gui-test: wayland
"""FreeCAD as a native Wayland client: it starts, and its 3D view draws.

On native Wayland, Qt gives a context of a format that names no renderable
type OpenGL ES (3.2 on NVIDIA's EGL), where X11 gives desktop OpenGL. Three
things went wrong with that on NVIDIA (dell, RTX 3060, GNOME 50, 2026-12-03):
  - the start: bgfx's desktop GL backend refused the ES context and, with
    bgfx's fallback on, went on to Vulkan with the same Init, whose
    platformData.context -- the EGL context -- Vulkan takes for a VkDevice:
    SIGBUS, SIGSEGV or SIGABRT inside libvulkan in the warm-up. Fixed by the
    default format asking for desktop GL and the warm-up having no fallback;
  - the 3D view's widget built its format from scratch, so it was still ES:
    it shared nothing with the desktop GL contexts, and the renderer's frame
    never reached it (a black view, 2 colours);
  - and Coin read its GL version as 0.0 ("OpenGL ES 3.2"), bound no vertex
    array entry points, and the render cache called a null one at the first
    draw (Legacy: SIGSEGV). Fixed by the widget taking the default format's
    renderable type, and by the render cache drawing nothing -- with one
    line -- on a context without vertex arrays.

Two legs, one script, run by gui-test.sh on a private headless GNOME Shell:

  - by default: the session's GL context is desktop OpenGL; a 3D view of a
    box has bgfx - OpenGL as its backend (the render dump's sidecar says
    so) and the renderer's frame shows the box; the view's own context is
    desktop GL sharing with the rest, and the widget itself shows the box
    (its framebuffer against the same view without it), in bgfx - OpenGL and
    in Legacy.
  - with QT_OPENGL=es2 in the environment (an explicit ask for OpenGL ES,
    which FreeCAD leaves alone): the context is OpenGL ES, the start gets
    past the warm-up and the log says why bgfx was not used; a Legacy 3D
    view opens without a crash and the log says why it draws nothing. Where
    the platform's Wayland default is desktop GL anyway -- Mesa, llvmpipe
    included -- there is no ES context to show and the leg says SKIP.

Without a GPU the compositor runs on llvmpipe (mutter's surfaceless
renderer) and the default leg runs there too, but passes before the fixes
as well: Mesa's Wayland default is desktop GL, so only an NVIDIA box sees
the ES contexts. ViewGLFormat_tests_run checks the widget's requested format
on any box.

Before the fixes: the start crashes in the warm-up (no DONE); with only the
start fixed, the view's context is "OpenGL ES 3.2, sharing False", the
widget's grab 2 colours, and Legacy crashes; the ES leg crashes at its
Legacy view until the render cache's guard. Off Wayland (Windows, a run not
under the launcher's compositor) the test says SKIP.
"""
import glob
import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
ES_ASKED = os.environ.get("QT_OPENGL", "").lower() == "es2"
ES_LINE = "the GL context is OpenGL ES, which this renderer's GL backend cannot run on"
NO_ARRAYS = "has no vertex arrays; the render cache draws nothing on it"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def colours(img):
    """(colours, percent unlike the corner) of an image"""
    corner = img.pixel(2, 2)
    seen, other, n = set(), 0, 0
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            p = img.pixel(x, y)
            n += 1
            seen.add(p)
            other += p != corner
    return len(seen), round(100.0 * other / max(1, n), 1)


def differ(a, b):
    """percent of sampled pixels where two images differ by more than 24 in a channel"""
    if a.isNull() or b.isNull() or a.size() != b.size():
        return 0.0
    n = other = 0
    for y in range(0, a.height(), 4):
        for x in range(0, a.width(), 4):
            p, q = QtGui.QColor(a.pixel(x, y)), QtGui.QColor(b.pixel(x, y))
            n += 1
            other += max(abs(p.red() - q.red()), abs(p.green() - q.green()),
                         abs(p.blue() - q.blue())) > 24
    return 100.0 * other / max(1, n)


def run_log():
    try:
        with open(os.path.join(OUT, "run.log"), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def es_leg():
    # This script runs after the main window's setup, warm-up included: that
    # it runs at all is the start surviving it.
    check("the start got past the renderer's warm-up", True)
    check("the log says why bgfx was not used", ES_LINE in run_log(),
          "looked for: " + ES_LINE)
    # A 3D view through Coin's own renderer on that ES context: the render
    # cache finds no vertex arrays there and draws nothing -- and says so --
    # where it called a null entry point (SIGSEGV)
    FreeCAD.ParamGet(VIEW).GetGroup("Render").SetString("Type", "Legacy")
    doc = FreeCAD.newDocument("WaylandES")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(2.0)
    FreeCADGui.ActiveDocument.ActiveView.fitAll()
    settle(1.0)
    check("a Legacy 3D view on the ES context draws without a crash", True)
    check("the log says why nothing is drawn", NO_ARRAYS in run_log(),
          "looked for: " + NO_ARRAYS)
    FreeCAD.closeDocument(doc.Name)


def default_leg():
    prefs = FreeCAD.ParamGet(VIEW)
    prefs.SetInt("RenderCache", 3)
    prefs.GetGroup("Render").SetString("Type", "bgfx - OpenGL")
    doc = FreeCAD.newDocument("WaylandGL")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    settle(1.0)
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(2.0)

    backend, device = None, None
    path = os.path.join(OUT, "view.png")
    try:
        view.saveRenderDump(path)
        for side in glob.glob(os.path.join(OUT, "view*.json")):
            with open(side, encoding="utf-8") as f:
                meta = json.load(f)
            backend, device = meta.get("backend"), meta.get("device")
    except RuntimeError as e:
        note("NOTE the render dump: %s" % e)
    check("the view's backend is bgfx - OpenGL", backend == "bgfx - OpenGL",
          "backend %r, device %r" % (backend, device))
    # The box against the same view without it: the background is a
    # gradient, so a count of colours alone would pass an empty view.
    empty = os.path.join(OUT, "view-empty.png")
    box.Visibility = False
    settle(1.0)
    try:
        view.saveRenderDump(empty, metadata=False)
    except RuntimeError as e:
        note("NOTE the render dump without the box: %s" % e)
    a, b = QtGui.QImage(path), QtGui.QImage(empty)
    share = differ(a, b)
    check("the renderer's frame shows the box: it differs from the view without it",
          share > 5.0, "%.1f%% of the samples differ" % share)
    box.Visibility = True
    settle(0.5)

    gl = view_widget()
    ctx = gl.context() if gl else None
    shared = QtGui.QOpenGLContext.globalShareContext()
    check("the 3D view's own context is desktop GL and shares with the rest",
          ctx is not None and not ctx.isOpenGLES()
          and QtGui.QOpenGLContext.areSharing(ctx, shared),
          context_desc(ctx))
    # what the window shows: the widget's own framebuffer, the box against
    # the same view without it
    check("the 3D view widget shows the box (bgfx - OpenGL)",
          widget_shows(gl, box, "grab") > 5.0)
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)

    # Coin's own renderer, through the render cache, in the same kind of view
    prefs.GetGroup("Render").SetString("Type", "Legacy")
    doc = FreeCAD.newDocument("WaylandLegacy")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    settle(1.0)
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(2.0)
    check("the 3D view widget shows the box (Legacy)",
          widget_shows(view_widget(), box, "legacy") > 5.0)
    FreeCAD.closeDocument(doc.Name)
    prefs.GetGroup("Render").SetString("Type", "bgfx - OpenGL")


def view_widget():
    mdi = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
           if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible()]
    gl = mdi[-1].findChildren(QtOpenGLWidgets.QOpenGLWidget) if mdi else []
    return gl[0] if gl else None


def context_desc(ctx):
    if ctx is None:
        return "no context"
    f = ctx.format()
    return "%s %d.%d, sharing %s" % (
        "OpenGL ES" if ctx.isOpenGLES() else "OpenGL", f.majorVersion(), f.minorVersion(),
        QtGui.QOpenGLContext.areSharing(ctx, QtGui.QOpenGLContext.globalShareContext()))


def widget_shows(gl, box, tag):
    """percent of samples where the widget's framebuffer with the box differs from without"""
    if gl is None:
        return 0.0
    with_box = gl.grabFramebuffer()
    with_box.save(os.path.join(OUT, tag + ".png"))
    box.Visibility = False
    settle(1.0)
    without = gl.grabFramebuffer()
    without.save(os.path.join(OUT, tag + "-empty.png"))
    box.Visibility = True
    settle(0.5)
    share = differ(with_box, without)
    note("NOTE %s: %d colours, %.1f%% of the samples differ from the view without the box"
         % (tag, colours(with_box)[0], share))
    return share


def run():
    platform = QtGui.QGuiApplication.platformName()
    if platform != "wayland":
        note("SKIP the Qt platform is %r, not wayland: this test is for a native"
             " Wayland client" % platform)
        return
    shared = QtGui.QOpenGLContext.globalShareContext()
    fmt = shared.format() if shared else None
    desc = ("%s %d.%d" % ("OpenGL ES" if shared.isOpenGLES() else "OpenGL",
                          fmt.majorVersion(), fmt.minorVersion())) if shared else "none"
    if ES_ASKED:
        # FreeCAD only leaves the default format alone here; whether that is
        # ES is the platform's choice -- NVIDIA's EGL makes ES, Mesa makes
        # desktop GL (llvmpipe: 4.5 compatibility). Without an ES context
        # this leg has nothing to show.
        if shared is None or not shared.isOpenGLES():
            note("SKIP with QT_OPENGL=es2 the context is %s here, not OpenGL ES:"
                 " this platform's Wayland default is desktop GL" % desc)
            return
        check("with QT_OPENGL=es2 the context is OpenGL ES, as asked", True, desc)
        es_leg()
    else:
        check("the session's GL context is desktop OpenGL, not OpenGL ES",
              shared is not None and not shared.isOpenGLES(), desc)
        default_leg()


def main():
    try:
        run()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        if not state["done"]:
            state["done"] = True
            for name in list(FreeCAD.listDocuments().keys()):
                FreeCAD.closeDocument(name)
            note("DONE")
            QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, main)
