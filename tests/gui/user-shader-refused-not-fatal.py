"""A user shader the OpenGL driver refuses ends nothing, whatever the shader.

The guard of GuiUserShaderRefusedByGlNotFatal kept working once its own case
was cured: that test's MaterialX shader compiles now, so this one feeds the
driver a shader that shaderc takes and the driver does not. A user program,
bound to a box, that samples an array texture with textureGradOffset:
glsl-optimizer writes it as texture2DArrayGradOffset, which Mesa does not
define ("no function with name"), on llvmpipe -- what every Linux run under
Xvfb has -- and on Intel. NVIDIA's driver takes the name; there nothing is
refused, an INFO line says so, and only the session and the box are
claimed.

Render::BGFXCallback lets a USER shader's refusal pass (bgfx names the
shader's hash, which the renderer registered); the renderer drops the
program at its next lookup, reports "user shader compile failed" with the
driver's text, and the stock program draws the box. Before that callback
bgfx's own stub aborted: the session ended at the first frame.

Claims, on bgfx - OpenGL:
  - the session survives the frames that draw the box with the program;
  - when the driver refused it: the refusal is reported once, with the
    driver's text, and the box is drawn by the stock program -- over half
    of the view's middle differs from the background at the same height;
  - when it took it: the box is drawn.
"""
import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
PROGRAM = """$input v_vpos
#include <bgfx_shader.sh>
SAMPLER2DARRAY(s_gtArr, 0);
void main()
{
    vec2 uv = v_vpos.xy * 0.1;
    vec4 c = textureGradOffset(s_gtArr, vec3(uv, 0.0), dFdx(uv), dFdy(uv), ivec2(1, 1));
    gl_FragColor = vec4(c.x + 0.6, 0.2, 0.2, 1.0);
}
"""
SAVED = {}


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


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""

def renderer_line():
    """The renderer's own word for falling back, when it said one"""
    for line in report().splitlines():
        if "drawing through the render cache instead" in line or "below the 3.1" in line:
            return line.strip()
    return ""


def gl_backend_drawing(view):
    """Whether bgfx's OpenGL backend is what draws this view: a frame of it
    arrives (a dump that waits on nothing, which gives up after 5 s without
    one) and its sidecar names that backend. Not the platform's name: a Mac's
    legacy 2.1 context and a Linux box's draw through the render cache alike"""
    path = os.path.join(OUT, "backend.png")
    try:
        view.saveRenderDump(path, wait=False)
    except RuntimeError as e:
        return False, renderer_line() or "no frame of the backend: %s" % e
    meta = {}
    try:
        with open(path + ".json", encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    backend = meta.get("backend") or ""
    if not backend.startswith("bgfx - OpenGL"):
        return False, renderer_line() or "the backend drawing is %r" % backend
    return True, "%s, %s" % (backend, meta.get("device"))


def shader_binaries():
    """The compiled user shaders in the renderer's cache: what a program
    built leaves (BGFXRenderer.cpp, <user cache>/BGFXUserShaders)"""
    folder = os.path.join(FreeCAD.getUserCachePath(), "BGFXUserShaders")
    try:
        return {f: os.path.getmtime(os.path.join(folder, f)) for f in os.listdir(folder)
                if f.endswith(".bin")}
    except OSError:
        return {}


def face_share(path):
    """The share of the view's middle that is not background, in percent:
    the background is a gradient from top to bottom only"""
    img = QtGui.QImage(path)
    if img.isNull():
        return 0.0
    n = drawn = 0
    w, h = img.width(), img.height()
    for y in range(int(h * 0.35), int(h * 0.65), 3):
        edge = QtGui.QColor(img.pixel(3, y))
        for x in range(int(w * 0.4), int(w * 0.6), 3):
            c = QtGui.QColor(img.pixel(x, y))
            n += 1
            drawn += max(abs(c.red() - edge.red()), abs(c.green() - edge.green()),
                         abs(c.blue() - edge.blue())) > 6
    return 100.0 * drawn / max(1, n)


def run():
    prefs = FreeCAD.ParamGet(VIEW)
    render = prefs.GetGroup("Render")
    try:
        assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
        SAVED["cache"] = prefs.GetInt("RenderCache", 0)
        SAVED["type"] = render.GetString("Type", "")
        prefs.SetInt("RenderCache", 3)
        render.SetString("Type", "bgfx - OpenGL")
        doc = FreeCAD.newDocument("RefusedProgram")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(1.0)
        drawing, why = gl_backend_drawing(view)
        if not drawing:
            note("SKIP bgfx's OpenGL backend is not drawing here: %s" % why)
            FreeCAD.closeDocument(doc.Name)
            return
        note("INFO the backend: %s" % why)
        compiled = shader_binaries()
        before = report()
        program = doc.addObject("App::ShaderProgram", "Program")
        program.FragmentProgram = PROGRAM
        shader = doc.addObject("App::Shader", "Shader")
        shader.Programs = [program]
        shader.Demo = "None"
        binding = doc.addObject("App::ShaderBinding", "Binding")
        binding.Scope = "Object"
        binding.ElementList = [shader, box]
        doc.recompute()
        # shaderc runs in the background; the view draws on demand: frames
        # until the program is in (refused or taken), each a render dump
        said = ""
        for i in range(16):
            settle(0.5)
            view.saveRenderDump(os.path.join(OUT, "frame%02d.png" % i))
            said = report()
            if said.count("user shader compile failed") > before.count(
                    "user shader compile failed") and i >= 2:
                break
        check("the session survives the frames that draw the box with the program", True)
        with open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8") as f:
            f.write(said)
        refused = said.count("user shader compile failed") - before.count(
            "user shader compile failed")
        settle(0.5)
        shown = os.path.join(OUT, "shown.png")
        view.saveRenderDump(shown)
        share = face_share(shown)
        if refused:
            check("the refusal is reported once, with the driver's text",
                  refused == 1 and "Failed to compile shader" in said,
                  said[-300:].replace("\n", " / "))
            check("the box is drawn by the stock program", share > 50.0,
                  "%.1f%% of the view's middle drawn on" % share)
        else:
            # taken: claimed only for a program that was built (the cache
            # holds a binary this run made), else nothing was compiled
            built = sorted(f for f, t in shader_binaries().items() if compiled.get(f) != t)
            check("the driver took the program: nothing refused, and the program was built",
                  bool(built), "%d binaries built" % len(built))
            check("the box is drawn", share > 50.0, "%.1f%% of the view's middle drawn on" % share)
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if "cache" in SAVED:
            prefs.SetInt("RenderCache", SAVED["cache"])
            render.SetString("Type", SAVED["type"])
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
