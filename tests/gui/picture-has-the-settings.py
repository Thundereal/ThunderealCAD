# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture taken right after a change has the change (register 1678).

A view's render settings reached the render backend during Coin's pass, which comes after
the backend's frame. So the picture a script took in the line after it changed one was of
the settings before, and waitFrameComplete() between the two helped only as it drew the
frame that handed them over.

For each change and each way to take a picture: the picture taken in the next line is
compared with the one taken the same way once the view has come to rest. Claims: they are
alike, and both differ from the one before the change.

Changes: the environment's intensity; the environment as the background; the shading model
from Realistic to Classic; the scene light's intensity; the edge lines; the look of parts
without a material; the headlight's intensity; the draw style; an object's colour; a
painted ground that comes with its reflection, whole and not cut off at the depth of the
model alone (register 1723); a turn of the camera while the fill light is on, which turns
with it in the scene.
Ways: saveRenderDump(); saveImage() with each method of the preferences; grab() of the
viewport and of the window around it.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", BACKEND)
VIEW.SetInt("RenderCache", 3)
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetBool("CornerCoordSystem", False)
VIEW.SetBool("UseNavigationAnimations", False)
VIEW.SetBool("ShowFPS", False)
METHODS = ("FramebufferObject", "GrabFramebuffer", "CoinOffscreenRenderer", "PixelBuffer")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)
        time.sleep(0.001)


def differing(a, b):
    """Of every third pixel each way, those a colour of which differs by more than 6 of 255"""
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), 3):
        one, two = bytes(a.constScanLine(y)), bytes(b.constScanLine(y))
        if one != two:
            n += sum(
                max(abs(one[i + k] - two[i + k]) for k in range(3)) > 6
                for i in range(0, 3 * a.width(), 9)
            )
    return n


def run():
    try:
        doc = FreeCAD.newDocument("PictureSettings")
        box = doc.addObject("Part::Box", "Box")
        ball = doc.addObject("Part::Sphere", "Ball")
        ball.Placement.Base = FreeCAD.Vector(12, 0, 5)
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(2.0)
        port = view.graphicsView().viewport()
        window = port.window()
        file = os.path.join(OUT, "picture.png")

        def saved(save):
            save(file)
            return QtGui.QImage(file)

        def by_method(method):
            def save(path):
                VIEW.SetString("SavePicture", method)
                view.saveImage(path, port.width(), port.height(), "Current")
            return lambda: saved(save)

        def of_window():
            at = port.mapTo(window, QtCore.QPoint(0, 0))
            return window.grab(QtCore.QRect(at, port.size())).toImage()

        ways = {
            "saveRenderDump": lambda: saved(view.saveRenderDump),
            "grab of the viewport": lambda: port.grab().toImage(),
            "grab of the window": of_window,
        }
        ways.update({"saveImage, " + m: by_method(m) for m in METHODS})

        def shading(value):
            view.ShadingType = value

        def setting(name):
            return lambda value: setattr(view, name, value)

        def headlight(value):
            VIEW.SetInt("HeadlightIntensity", value)

        straight = view.getCameraOrientation()
        turned = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 130).multiply(straight)

        def turn(value):
            view.setCameraOrientation(turned if value else straight)
            view.fitAll()

        def colour(value):
            box.ViewObject.ShapeColor = value

        view.ShadingType = "Realistic"
        settle(1.0)
        view.Render_Light = True
        view.Render_PBREnvPreset = 0
        # Realistic refines a view at rest over some frames: another matter than whether
        # the setting is in the picture
        view.Render_TemporalAccum = False
        settle(1.5)
        changes = (
            ("the environment's intensity", setting("Render_PBREnvIntensity"), 0.4, 1.6),
            ("the environment as background", setting("Render_PBREnvBackground"), False, True),
            ("the scene light's intensity", setting("Render_LightIntensity"), 0.3, 2.5),
            ("the edge lines", setting("Render_EdgeLines"), False, True),
            ("the look of parts without a material", setting("Render_PlainPartLook"), False, True),
            ("an object's colour", colour, (0.8, 0.1, 0.1), (0.1, 0.8, 0.1)),
            ("the draw style", setting("DrawStyle"), "Shaded", "Wireframe"),
            ("a painted ground", setting("Render_GroundReflection"), False, True),
            ("the shading model", shading, "Realistic", "Classic"),
            # the shading model stays Classic: the headlight lights that one
            ("the headlight's intensity", headlight, 100, 20),
            ("the fill light's turn with the camera", turn, False, True),
        )
        clear = view.RenderShadow_GroundTransparency
        for what, change, old, new in changes:
            if what == "a painted ground":
                # no light: the ground is there for the reflection alone
                view.DrawStyle = "Shaded"
                view.Render_Light = False
                view.RenderShadow_ShowGround = True
                view.RenderShadow_GroundTransparency = 0.0
            if what == "the shading model":
                view.Render_Light = True
                view.RenderShadow_GroundTransparency = clear
                view.DrawStyle = "Shaded"
            if what == "the fill light's turn with the camera":
                headlight(5)
                VIEW.SetInt("FillLightIntensity", 100)
                VIEW.SetBool("EnableFillLight", True)
            for way, shoot in ways.items():
                if what == "the headlight's intensity":
                    shading("Classic")
                change(old)
                settle(0.7)
                before = shoot().convertToFormat(QtGui.QImage.Format_RGB888)
                settle(0.2)
                change(new)
                got = shoot().convertToFormat(QtGui.QImage.Format_RGB888)
                settle(0.7)
                best = shoot().convertToFormat(QtGui.QImage.Format_RGB888)
                seen, off = differing(before, best), differing(got, best)
                if not check("%s is in the picture of the next line: %s" % (what, way),
                             seen > 50 and 0 <= off <= 5,
                             "%d pixels changed, %d off the picture at rest" % (seen, off)):
                    got.save(os.path.join(OUT, (what + " " + way).replace(" ", "-") + ".png"))
            change(old)
            settle(0.5)
    except Exception:
        check("no exception", False, traceback.format_exc()[-900:])
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
