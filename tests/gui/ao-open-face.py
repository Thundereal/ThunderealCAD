"""Ambient occlusion darkens corners, and leaves a face with nothing over it.

The horizon method (GTAO, Render_AOMethod 1) took a step across the picture for
a direction in the view. The two are the same only where a picture's first row
is its bottom one, OpenGL; with Vulkan, Direct3D and Metal the steps went the
other way up, and a lone plate that leans in the view hid itself: 116 instead of
168 of 255, seen 2027-01-01 (1655).

Claims, for both methods, on the backend that draws here:
  - a lone plate has the color it has without ambient occlusion, seen from
    above, from below and from two sides;
  - the corner where a block stands on the plate is darker.
The camera is turned by its own orientation, and looked at: seen straight from
above, where the first try of this test stayed, nothing of it shows.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point, view_point, widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
SIDES = {
    "from above": (V(1, -1, 1), V(50, 50, 20)),
    "from above, behind": (V(-1, 1, 1), V(50, 50, 20)),
    "from below": (V(1, -1, -1), V(50, 50, 0)),
    "from the front, turned": (V(0.5, -1, 0.3), V(50, 0, 10)),
}


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def look_from(view, eye):
    """The model seen from that side of it, up being up"""
    turned = App.Rotation(V(), V(0, 0, 1), eye, "ZYX")
    view.getCameraNode().orientation.setValue(*turned.Q)
    view.fitAll()
    turn(0.2)
    off = view.getViewDirection().getAngle(eye * -1)
    if off > 0.01:
        raise RuntimeError("the view looks another way, %.2f rad off" % off)


def green(view, point, name):
    """The view's color at a point of the model, the middle one of 5 x 5"""
    turn(0.5)
    image = per_point(widget_image(view.graphicsView().viewport()))
    image.save(os.path.join(OUT, name + ".png"))
    at = view_point(view, *view.getPointOnViewport(point))
    seen = sorted(
        image.pixelColor(at.x() + i, at.y() + j).green()
        for i in range(-2, 3)
        for j in range(-2, 3)
    )
    return seen[len(seen) // 2]


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("OpenFace")
        plate = doc.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 100
        plate.Height = 20
        block = doc.addObject("Part::Box", "Block")
        block.Length = block.Width = block.Height = 40
        block.Placement.Base = V(30, 50, 20)
        doc.recompute()
        for obj in (plate, block):
            obj.ViewObject.ShapeColor = (0.8, 0.8, 0.8)
        block.ViewObject.Visibility = False
        view = Gui.ActiveDocument.ActiveView
        view.setAxisCross(False)
        view.ShadingType = "Realistic"
        view.DrawStyle = "Shaded"
        view.Render_PBREnvPreset = 0
        view.Render_PBREnvIntensity = 0.6
        view.Render_Light = False
        view.Render_AOIntensity = 1.0
        by = str(view.getRenderInfo())
        want = os.environ.get("GT_AO_BACKEND")
        if want and "bgfx - " + want not in by:
            note("SKIP %s does not draw here: %s" % (want, by[:300]))
            return
        note("INFO drawn by " + by)
        for side, (eye, point) in SIDES.items():
            look_from(view, eye)
            view.Render_AO = False
            plain = green(view, point, side + ", off")
            view.Render_AO = True
            for method, word in ((0, "SSAO"), (1, "GTAO")):
                view.Render_AOMethod = method
                got = green(view, point, side + ", " + word)
                check("%s, %s: an open face stays as it is" % (word, side),
                      abs(got - plain) <= 4, (plain, got))
        block.ViewObject.Visibility = True
        look_from(view, V(1, -1, 1))
        corner = V(50, 49, 20)
        view.Render_AO = False
        plain = green(view, corner, "corner, off")
        view.Render_AO = True
        # the hemisphere method is a faint one this close to the edge
        for method, word, least in ((0, "SSAO", 2), (1, "GTAO", 15)):
            view.Render_AOMethod = method
            got = green(view, corner, "corner, " + word)
            check("%s: the corner is darker" % word, got <= plain - least, (plain, got))
    except Exception:
        note("FAIL stopped | " + traceback.format_exc()[-900:])
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
