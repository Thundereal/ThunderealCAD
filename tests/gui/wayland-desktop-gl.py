# gui-test: wayland
"""FreeCAD starts as a native Wayland client: no crash in the renderer's warm-up.

On native Wayland, Qt gives a QOpenGLContext of the default format OpenGL ES
(3.2 on NVIDIA), where X11 gives desktop OpenGL. bgfx's desktop GL backend
refused that context (no ARB_framebuffer_object) and, with bgfx's fallback
on, went on to Vulkan with the same Init -- whose platformData.context, the
EGL context, Vulkan takes for an external VkDevice. The start's warm-up
crashed there: SIGBUS, SIGSEGV or SIGABRT inside libvulkan, whichever the
garbage handle met (dell, RTX 3060, GNOME 50, 2026-12-03).

Two legs, one script, run by gui-test.sh on a private headless GNOME Shell:

  - by default: the session's GL context is desktop OpenGL; a 3D view of a
    box has bgfx - OpenGL as its backend (the render dump's sidecar says
    so), and the renderer's own frame shows the box.
  - with QT_OPENGL=es2 in the environment (an explicit ask for OpenGL ES,
    which FreeCAD leaves alone): the context is OpenGL ES, the start gets
    past the warm-up, and the log says why bgfx was not used. No 3D view is
    opened in this leg: with an ES context the render cache's own GL
    renderer cannot draw either (below). Where the platform's Wayland
    default is desktop GL anyway -- Mesa, llvmpipe included -- there is no
    ES context to show and the leg says SKIP.

Without a GPU the compositor runs on llvmpipe (mutter's surfaceless
renderer) and the default leg runs there too. The crash itself was NVIDIA's:
Mesa's Wayland default is desktop GL, so there the warm-up never met an ES
context.

Before the fix neither leg gets this far: FreeCAD dies in the warm-up, the
result has no DONE. Off Wayland (Windows, a run not under the launcher's
compositor) the test says SKIP.

Not claimed, and written as NOTE lines for the record: what the 3D widget
itself shows on Wayland. Its grabbed framebuffer is black but for one patch
while the renderer's frame is right; Coin warns of a GL context it cannot
read, and the render cache's GL renderer (Legacy, or an ES context) crashes
in SoFCVertexCache::enableArrays on a null glClientActiveTexture. Those are
defects of their own, outside this fix.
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

    mdi = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
           if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible()]
    gl = mdi[-1].findChildren(QtOpenGLWidgets.QOpenGLWidget) if mdi else []
    if gl:
        img = gl[0].grabFramebuffer()
        img.save(os.path.join(OUT, "grab.png"))
        note("NOTE the widget's grabbed framebuffer (not claimed): %d colours,"
             " %.1f%% unlike the corner" % colours(img))
    FreeCAD.closeDocument(doc.Name)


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
