"""A user shader the OpenGL driver refuses ends nothing; the stock surface stands in.

A MaterialX surface is compiled by shaderc ahead of time. On Direct3D that
compile is the real one, and a failure is reported and the stock surface
stands in. On OpenGL shaderc's output is checked by no driver: the real
compile happens inside bgfx at the first frame that draws the surface, and
a refusal there was Fatal::InvalidShader, which bgfx's default callback
answers with abort() -- a document ended the session. g1pro on Windows
NVIDIA GL, 2026-12-05, and here on every GL: the hextiledimage node's
textureGrad on an array sampler reached the driver as
texture2DArrayGradARB, which no driver defines.

FreeCAD gives bgfx a callback of its own (Render::BGFXCallback): a USER
shader's refusal -- told by the shader's hash, which bgfx names in the
message -- is recorded, and the renderer drops that program at its next
lookup, reports "user shader compile failed" with the driver's text, and
draws the stock surface. A stock shader's refusal, or any other fatal
error, still ends the session as before.

The case is g1pro's, whole: a Box, and a MaterialX document assigning a
hextiledimage-fed open_pbr_surface to it, inserted with ImportGui. The
fork's bgfx loader now maps texture2DArrayGradARB to textureGrad, so the
driver takes this shader: nothing is refused, an INFO line says so, and the
claims are that nothing is refused and the box shows the hex-tiled image
-- all four of its colours.
That needs the MaterialX images off the unit the bulbs' map took
(mtlx-image-unit-collision, occt's): without it the surface draws nothing
on GL and the claim fails, "no colour of the image". With a loader that
does not map the name, the refusal claims below apply.

Claims, on bgfx - OpenGL:
  - the session survives the frames that draw the surface (this step is
    reached; before the change the run ended in bgfx's fatal);
  - when the driver refused the shader: the Report view says "user shader
    compile failed" with the driver's text, once;
  - the driver takes the shader: nothing is refused (before the loader
    mapped the name: refused, and the claims below);
  - when the driver took it: the box shows the hex-tiled image, each of
    its four colours over 2 percent of the view's middle;
  - when it refused it: the box is drawn, the frames after the refusal
    with the stock surface:
    over half of the view's middle differs from the background at the same
    height (the background is a top-to-bottom gradient; a surface that
    draws nothing leaves it as it is). A draw in the refusing frame itself
    has a program bgfx left unlinked (id 0): it is not a crash, and the
    frame after it no longer uses the program.
"""
import glob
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
MTLX = """<?xml version="1.0"?>
<materialx version="1.39" colorspace="lin_rec709">
  <texcoord name="tc" type="vector2" />
  <hextiledimage name="h" type="color3">
    <input name="file" type="filename" value="img/quad.png" colorspace="srgb_texture" />
    <input name="texcoord" type="vector2" nodename="tc" />
  </hextiledimage>
  <open_pbr_surface name="S_i_hextiled" type="surfaceshader">
    <input name="base_color" type="color3" nodename="h" />
  </open_pbr_surface>
  <surfacematerial name="M_i_hextiled" type="material">
    <input name="surfaceshader" type="surfaceshader" nodename="S_i_hextiled" />
  </surfacematerial>
  <look name="L_i_hextiled">
    <materialassign name="A_i_hextiled" geom="Box" material="M_i_hextiled" />
  </look>
</materialx>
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



def make_case():
    case = os.path.join(OUT, "case")
    os.makedirs(os.path.join(case, "img"), exist_ok=True)
    img = QtGui.QImage(64, 64, QtGui.QImage.Format_RGB32)
    colours = [0xff2020, 0x20ff20, 0x2020ff, 0xffff20]
    for y in range(64):
        for x in range(64):
            img.setPixel(x, y, colours[(x // 32) + 2 * (y // 32)])
    img.save(os.path.join(case, "img", "quad.png"))
    path = os.path.join(case, "i_hextiled.mtlx")
    with open(path, "w", encoding="utf-8") as f:
        f.write(MTLX)
    return path


def face_share(path):
    """The share of the view's middle that is not background, in percent.
    The background is a gradient from top to bottom only, so a pixel of the
    middle that differs from the same row's pixel at the left edge is
    something drawn there -- the box's face, whatever its colour; a surface
    that draws nothing leaves the background (and a thin edge or two)."""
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


def image_colours(path):
    """The share of the view's middle in each of the image's four colours
    (red, green, blue, yellow), in percent, as the lit surface shows them"""
    img = QtGui.QImage(path)
    if img.isNull():
        return {}
    n = 0
    seen = {"red": 0, "green": 0, "blue": 0, "yellow": 0}
    w, h = img.width(), img.height()
    for y in range(int(h * 0.3), int(h * 0.7), 3):
        for x in range(int(w * 0.35), int(w * 0.65), 3):
            c = QtGui.QColor(img.pixel(x, y))
            r, g, b = c.red(), c.green(), c.blue()
            n += 1
            if r > 80 and r > 1.8 * g and r > 1.8 * b:
                seen["red"] += 1
            elif g > 80 and g > 1.8 * r and g > 1.8 * b:
                seen["green"] += 1
            elif b > 80 and b > 1.8 * r and b > 1.8 * g:
                seen["blue"] += 1
            elif r > 80 and g > 80 and r > 1.8 * b and g > 1.8 * b:
                seen["yellow"] += 1
    return {k: round(100.0 * v / max(1, n), 1) for k, v in seen.items()}


def dump(view, name):
    path = os.path.join(OUT, name + ".png")
    meta = None
    try:
        view.saveRenderDump(path)
        for side in glob.glob(os.path.join(OUT, name + "*.json")):
            with open(side, encoding="utf-8") as f:
                meta = json.load(f)
    except RuntimeError as e:
        note("INFO the render dump: %s" % e)
    return path, (meta or {}).get("backend"), (meta or {}).get("device")


def run():
    prefs = FreeCAD.ParamGet(VIEW)
    render = prefs.GetGroup("Render")
    try:
        assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
        SAVED["cache"] = prefs.GetInt("RenderCache", 0)
        SAVED["type"] = render.GetString("Type", "")
        path = make_case()
        prefs.SetInt("RenderCache", 3)
        render.SetString("Type", "bgfx - OpenGL")
        doc = FreeCAD.newDocument("RefusedShader")
        box = doc.addObject("Part::Box", "Box")
        box.Label = "Box"
        doc.recompute()
        settle(1.0)
        drawing, why = gl_backend_drawing(FreeCADGui.ActiveDocument.ActiveView)
        if not drawing:
            note("SKIP bgfx's OpenGL backend is not drawing here: %s" % why)
            FreeCAD.closeDocument(doc.Name)
            return
        note("INFO the backend: %s" % why)
        compiled = shader_binaries()
        import ImportGui
        before = report()
        ImportGui.insert(path, doc.Name)
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(2.0)
        # The view draws on demand: a frame -- a render dump makes one --
        # that draws the surface, and a second whose lookup drops a refused
        # program and reports it, and draws the stock surface
        dump(view, "first")
        settle(1.0)
        check("the session survives the frames that draw the surface", True)
        dump(view, "second")
        settle(1.0)
        said = report()
        with open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8") as f:
            f.write(said)
        refused = said.count("user shader compile failed") - before.count(
            "user shader compile failed")
        if refused:
            check("the refusal is reported once, with the driver's text",
                  refused == 1 and "Failed to compile shader" in said,
                  said[-400:].replace("\n", " / "))
        # The fork's bgfx loader maps the name glsl-optimizer gives an array
        # sampler's textureGrad, so the driver takes this shader
        # "Nothing refused" counts only for a program that was built: the
        # cache holds a binary made by this run
        built = sorted(f for f, t in shader_binaries().items() if compiled.get(f) != t)
        check("the driver takes the shader: nothing is refused, and the program was built",
              not refused and bool(built), "%d refusal(s), %d binaries built" % (refused, len(built)))
        shown, backend, device = dump(view, "shown")
        if refused:
            share = face_share(shown)
            check("the box is drawn, with the stock surface",
                  share > 50.0, "%.1f%% of the view's middle is drawn on; %s, %s"
                  % (share, backend, device))
        else:
            # The driver took it (texture2DArrayGradARB mapped by bgfx's
            # loader): the hex-tiled image itself, its four colours
            seen = image_colours(shown)
            check("the driver took the shader: the box shows the hex-tiled image, "
                  "its four colours", seen and min(seen.values()) > 2.0,
                  "%s; %s, %s" % (seen, backend, device))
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
