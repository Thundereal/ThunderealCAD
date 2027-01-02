"""The ground reflection needs no light that casts shadows (1657).

Render_GroundReflection promises the model mirrored in the ground with neither
the Shadow display style nor its ground switched on. Its settings were read
only together with those of the scene light, so without one nothing was drawn.

By the pixels the view shows, in Realistic and in Classic:
  - with no light, the reflection is drawn when it is switched on, stronger at
    a greater intensity, and the picture is the one of before when it is off;
  - also with the shadow's ground switched off (RenderShadow_ShowGround);
  - with the renderer's own scene light as before, its ground on and off (what
    a file saved in the former Shadow display style opens with);
  - a ground that is painted looks the same whether or not another light was
    on before;
  - Classic has a strength of its own, fainter than the one of Realistic, and
    each leaves the other alone;
  - what Fit all frames is the model, with the reflection as without.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# of every third pixel each way: a few may change by themselves
STILL = 20
DRAWN = 400


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def settle(seconds=0.8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def picture(view, name):
    settle()
    # the blurred room behind the model comes quick first, and exact after it: on
    # a busy computer not within that time
    view.waitFrameComplete()
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    return img


def apart(a, b):
    """how many pixels differ, and by how much in all"""
    count = total = 0
    for y in range(0, min(a.height(), b.height()), 3):
        for x in range(0, min(a.width(), b.width()), 3):
            p, q = a.pixelColor(x, y), b.pixelColor(x, y)
            d = (
                abs(p.red() - q.red())
                + abs(p.green() - q.green())
                + abs(p.blue() - q.blue())
            )
            if d:
                count += 1
                total += d
    return count, total


def reflected(view, where):
    """off, on, on and strong, off again: in the state the view is in"""
    tag = where.replace(" ", "-").replace(",", "")
    off = picture(view, tag + "-off")
    view.Render_GroundReflection = True
    on = apart(off, picture(view, tag + "-on"))
    strength = "Render_GroundReflectionIntensity"
    if str(view.ShadingType) == "Classic":
        strength += "Classic"
    before = getattr(view, strength)
    setattr(view, strength, 1.0)
    strong = apart(off, picture(view, tag + "-strong"))
    setattr(view, strength, before)
    view.Render_GroundReflection = False
    again = apart(off, picture(view, tag + "-off-again"))
    check("%s: the reflection is drawn" % where, on[0] > DRAWN, on)
    # by half as much again, or by 20000 where a shadow on the ground comes
    # with the reflection and makes most of the change
    check(
        "%s: stronger at a greater intensity" % where,
        strong[1] > min(1.3 * on[1], on[1] + 20000),
        (on, strong),
    )
    check("%s: switched off, the picture is the one of before" % where, again[0] <= STILL, again)


def realistic(view):
    """Realistic with the settings the view had: it comes with a look of its own"""
    names = [n for n in view.PropertiesList if n.startswith(("Render_", "RenderShadow_"))]
    names = [n for n in names if n not in ("Render_PBR", "Render_Matcap", "Render_SetByUser")]
    had = {n: getattr(view, n) for n in names}
    view.ShadingType = "Realistic"
    for name, value in had.items():
        if getattr(view, name) != value:
            setattr(view, name, value)


def run():
    try:
        doc = App.newDocument("Reflection")
        ball = doc.addObject("Part::Sphere", "Ball")
        ball.Radius = 8
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.setAxisCross(False)
        view.viewIsometric()
        view.fitAll()
        settle(1.5)
        # room below the model for its reflection
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 2.5)
        for model in ("Realistic", "Classic"):
            if model == "Realistic":
                realistic(view)
            else:
                view.ShadingType = model
            reflected(view, model + ", no light")
        # still in Classic
        view.Render_GroundReflection = True
        faint = picture(view, "classic-faint")
        view.Render_GroundReflectionIntensity = 1.0
        other = apart(faint, picture(view, "classic-other"))
        check("The strength of Realistic leaves Classic alone", other[0] <= STILL, other)
        view.Render_GroundReflectionIntensity = 0.4
        check(
            "Classic is fainter than Realistic to begin with",
            view.Render_GroundReflectionIntensityClassic < view.Render_GroundReflectionIntensity,
            (view.Render_GroundReflectionIntensityClassic, view.Render_GroundReflectionIntensity),
        )
        view.ShadingType = "Realistic"
        full = picture(view, "realistic-full")
        view.Render_GroundReflectionIntensityClassic = 1.0
        other = apart(full, picture(view, "realistic-other"))
        check("The strength of Classic leaves Realistic alone", other[0] <= STILL, other)
        view.Render_GroundReflectionIntensityClassic = 0.15
        view.Render_GroundReflection = False
        view.RenderShadow_ShowGround = False
        reflected(view, "No light, the shadow's ground off")
        view.RenderShadow_ShowGround = True
        view.Render_Light = True
        reflected(view, "The renderer's own light")
        view.RenderShadow_ShowGround = False
        reflected(view, "The renderer's own light, its ground off")
        view.RenderShadow_ShowGround = True
        view.Render_Light = False

        # a painted ground: nothing of it without the reflection, and no
        # light of before on it
        none = picture(view, "painted-none")
        view.RenderShadow_GroundTransparency = 0.0
        still = apart(none, picture(view, "painted-off"))
        check("A painted ground alone needs a light as before", still[0] <= STILL, still)
        view.Render_GroundReflection = True
        first = picture(view, "painted-first")
        drawn = apart(none, first)
        check("A painted ground comes with the reflection", drawn[0] > DRAWN, drawn)
        # not cut off at the depth the model alone has, until something else
        # makes the view draw again
        view.redraw()
        whole = apart(first, picture(view, "painted-again"))
        check("and it is whole at once", whole[0] <= STILL, whole)
        view.Render_LightColor = (1.0, 0.0, 0.0)
        view.Render_LightDirection = App.Vector(1, 0, -0.1)
        view.Render_Light = True
        red = apart(first, picture(view, "painted-red-light"))
        check("a red light changes it", red[0] > DRAWN, red)
        view.Render_Light = False
        after = apart(first, picture(view, "painted-after"))
        check("with the light off again it is as before", after[0] <= STILL, after)
        view.Render_GroundReflection = False
        view.RenderShadow_GroundTransparency = 1.0

        heights = []
        for on in (False, True):
            view.Render_GroundReflection = on
            settle(0.5)
            view.fitAll()
            settle(1.5)
            heights.append(cam.height.getValue())
        check(
            "Fit all frames the model alone",
            abs(heights[0] - heights[1]) < 1e-3 * heights[0],
            heights,
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
