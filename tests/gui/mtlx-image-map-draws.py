"""A MaterialX surface fed by an image draws its faces in the default renderer.

Found 2026-12-05 by the chess render goldens: from 2026-11-25 (94c5367b64,
the bulbs' translucent shadows) every MaterialX surface with an <image> in
its graph drew no faces in the bgfx renderer -- only the shape's edges, the
background through the faces -- while a surface of constants drew, and the
legacy renderer and Cycles drew all of them. The bulbs' near map had been
put on texture unit 13 of the mesh fragment program, the unit a MaterialX
material spliced into that program binds its image array to
(kImageUnit, src/Gui/Renderer/MaterialXSupportP.h). It is on 14 now, and
tests/render/shader_sampler_units.py keeps the units apart.

Claims, a 10 mm Part::Box labelled Box, one MaterialX document imported
onto it per case (ImportGui.insert, the document's look assigning its one
material to geom "Box"), a plain background, the default renderer, the frame
dumped (saveRenderDump) and read at the middle of the top face:
  - control: base_color a constant red -- the face is red;
  - base_color from an RGB image of that red -- the face is red, not the
    background;
  - a constant red base and the roughness from a one-channel (grey) image
    -- the face is red;
  - and the background where no box is (the reading is of the picture).

Where the user shader does not build, no claim on a MaterialX surface can
hold, and this test FAILS there rather than skipping: on Direct3D 11 (the
Windows default) the MaterialX library's GLSL helpers did not compile as
HLSL as of 2026-12-05 (mx_matrix_mul, "error X3020: type mismatch" -- found
by g1pro, a fault of its own, not of texture units), and every case read the
plain grey of a shape without its look. A failing face claim names any user
shader build error the report view shows, so the next reader is not sent to
the texture units by it.

The images and documents are written by the test into its own output
folder. Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it
says SKIP.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
BACKGROUND = (64, 128, 64)
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def write_inputs():
    img = os.path.join(OUT, "img")
    os.makedirs(img, exist_ok=True)
    red = QtGui.QImage(64, 64, QtGui.QImage.Format_RGB32)
    red.fill(QtGui.QColor(200, 40, 40))
    red.save(os.path.join(img, "red_rgb.png"))
    grey = QtGui.QImage(64, 64, QtGui.QImage.Format_Grayscale8)
    grey.fill(QtGui.QColor(128, 128, 128))
    grey.save(os.path.join(img, "grey_l.png"))


def document(name, graph, surface):
    path = os.path.join(OUT, name + ".mtlx")
    with open(path, "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0"?>
<materialx version="1.39" colorspace="lin_rec709">
  <nodegraph name="NG_%(n)s">
%(g)s
  </nodegraph>
  <standard_surface name="S_%(n)s" type="surfaceshader">
%(s)s
  </standard_surface>
  <surfacematerial name="M_%(n)s" type="material">
    <input name="surfaceshader" type="surfaceshader" nodename="S_%(n)s" />
  </surfacematerial>
  <look name="L_%(n)s">
    <materialassign name="A_%(n)s" geom="Box" material="M_%(n)s" />
  </look>
</materialx>
""" % {"n": name, "g": graph, "s": surface})
    return path


RED = '    <input name="base_color" type="color3" value="0.6, 0.03, 0.03" />'
CASES = [
    (
        "a constant base colour (control)",
        "Const",
        '    <image name="unused" type="color3"><input name="file" type="filename" '
        'value="img/red_rgb.png" colorspace="srgb_texture" /></image>\n'
        '    <output name="o_unused" type="color3" nodename="unused" />',
        RED,
    ),
    (
        "the base colour from an RGB image",
        "BaseImage",
        '    <image name="b" type="color3"><input name="file" type="filename" '
        'value="img/red_rgb.png" colorspace="srgb_texture" /></image>\n'
        '    <output name="o_base" type="color3" nodename="b" />',
        '    <input name="base_color" type="color3" nodegraph="NG_BaseImage" output="o_base" />',
    ),
    (
        "the roughness from a one-channel image",
        "RoughImage",
        '    <image name="r" type="float"><input name="file" type="filename" '
        'value="img/grey_l.png" /></image>\n'
        '    <output name="o_rough" type="float" nodename="r" />',
        RED + '\n    <input name="specular_roughness" type="float" nodegraph="NG_RoughImage" '
        'output="o_rough" />',
    ),
]


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note(
            "SKIP a MaterialX surface with an image draws | the platform is offscreen: no "
            "render engine draws there; run on a screen (xvfb is one)"
        )
        CASES[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("Gradient", False)
    VIEW.SetBool("RadialGradient", False)
    VIEW.SetUnsigned(
        "BackgroundColor",
        (BACKGROUND[0] << 24) | (BACKGROUND[1] << 16) | (BACKGROUND[2] << 8) | 0xFF,
    )
    S["type"] = RENDER.GetString("Type", "")
    write_inputs()


def shader_errors():
    """The user shader build errors the report view shows, as one line"""
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            lines = [
                l.strip()
                for l in w.toPlainText().splitlines()
                if "user shader" in l.lower() or "shaderc" in l.lower()
            ]
            return " / ".join(lines[-3:])[:400]
    return ""


def is_red(c):
    return c[0] > 60 and c[0] > 2 * c[1] and c[0] > 2 * c[2]


def run_case(what, name, graph, surface):
    import ImportGui

    doc = FreeCAD.newDocument("Mtlx" + name)
    box = doc.addObject("Part::Box", "Box")
    box.Label = "Box"
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    ImportGui.insert(document(name, graph, surface), doc.Name)
    doc.recompute()
    v = FreeCADGui.getDocument(doc.Name).ActiveView
    v.setAnimationEnabled(False)
    v.viewIsometric()
    v.fitAll()
    pump(300)
    path = os.path.join(OUT, name + ".png")
    v.saveRenderDump(path)
    img = QtGui.QImage(path)
    x, y = v.getPointOnViewport(FreeCAD.Vector(5, 5, 10))
    px = int(round(x))
    py = img.height() - 1 - int(round(y))
    c = QtGui.QColor(img.pixel(px, py))
    face = (c.red(), c.green(), c.blue())
    b = QtGui.QColor(img.pixel(3, 3))
    corner = (b.red(), b.green(), b.blue())
    surf = box.ShapeMaterial.getAppearanceValue("MaterialXSurface") if box.ShapeMaterial else None
    check("%s: the box wears the document's surface" % what, surf == "M_" + name, surf)
    detail = "pixel %s at (%d, %d); the background %s" % (face, px, py, corner)
    if not is_red(face):
        errors = shader_errors()
        detail += (
            "; user shader build errors: " + errors
            if errors
            else "; no user shader build error in the report view"
        )
    check("%s: the top face is drawn, red" % what, is_red(face), detail)
    if name == "Const":
        check(
            "the reading is of the picture: the background where no box is",
            all(abs(a - e) < 20 for a, e in zip(corner, BACKGROUND)),
            corner,
        )
    FreeCAD.closeDocument(doc.Name)
    pump(30)


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if "started" not in S:
        S["started"] = True
        step, args = start, ()
    elif CASES:
        case = CASES.pop(0)
        step, args = run_case, case
    else:
        finish()
        return
    try:
        step(*args)
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        CASES[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
