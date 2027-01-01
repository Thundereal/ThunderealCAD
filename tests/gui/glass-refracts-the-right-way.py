"""What is seen through a leaning pane of glass is shifted the right way (1663).

The glass shader samples the finished scene at the fragment's own place, moved
by the refracted ray. The ray is a direction of the view, where y goes up; in a
picture whose first row is its top one (Vulkan, Direct3D, Metal) v goes down.

A pane 30 thick stands before a dark wall with one white stripe. It leans up,
down, to the left and to the right by 30 degrees. The stripe's middle is found
in the picture with the pane and without it. Claims, each on the backend that
draws here:
  - the stripe is shifted the way the law of refraction says, and as far as the
    shader's one refraction takes it over the pane's thickness, to 2 pixels: so
    two backends agree as well;
  - the other way across it is not shifted: a pane that leans up moves no
    upright stripe.
"""

import math
import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point, view_point, widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
THICK, LEAN, IOR, HEIGHT = 30.0, 30.0, 1.5, 130.0
# seen from the front: x of the model to the right, z of it up
LEANS = {
    "up": App.Rotation(V(1, 0, 0), -LEAN),
    "down": App.Rotation(V(1, 0, 0), LEAN),
    "to the left": App.Rotation(V(0, 0, 1), -LEAN),
    "to the right": App.Rotation(V(0, 0, 1), LEAN),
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


def refracted(turned):
    """How far the stripe is shifted, (right, up), in units of the model"""
    n = turned.multVec(V(0, -1, 0))
    cos_in = math.cos(math.radians(LEAN))
    cos_out = math.sqrt(1 - (math.sin(math.radians(LEAN)) / IOR) ** 2)
    bent = n * (cos_in / IOR - cos_out)  # what the ray gains across the view
    far = THICK / cos_in
    # a ray bent down shows what is further down, so that looks moved up
    return -bent.x * far, -bent.z * far


def middle(view, lying, name):
    """The stripe's middle, in pixels from the left or from above"""
    turn(0.6)
    image = per_point(widget_image(view.graphicsView().viewport()))
    image.save(os.path.join(OUT, name + ".png"))
    at = view_point(view, *view.getPointOnViewport(V(0, 0, 0)))
    found = []
    for beside in range(-8, 9, 4):
        line = [
            (
                image.pixelColor(at.x() + beside, at.y() + i)
                if lying
                else image.pixelColor(at.x() + i, at.y() + beside)
            ).green()
            for i in range(-90, 91)
        ]
        low, high = min(line), max(line)
        if high - low < 40:
            raise RuntimeError("%s: no stripe in the picture (%d to %d)" % (name, low, high))
        bright = [i for i, g in enumerate(line) if g > (low + high) / 2.0]
        found.append(sum(bright) / len(bright))
    return sum(found) / len(found)


def box(doc, name, size, color):
    """A box with its middle at the origin of its placement"""
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeBox(*size, V(*size) * -0.5)
    obj.ViewObject.ShapeColor = color
    obj.ViewObject.DisplayMode = "Shaded"
    return obj


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("Glass")
        box(doc, "Wall", (400, 5, 400), (0.05, 0.05, 0.05)).Placement.Base = V(0, 100, 0)
        stripes = {
            True: box(doc, "Lying", (400, 5, 8), (1.0, 1.0, 1.0)),
            False: box(doc, "Upright", (8, 5, 400), (1.0, 1.0, 1.0)),
        }
        for stripe in stripes.values():
            stripe.Placement.Base = V(0, 90, 0)
        pane = box(doc, "Pane", (110, THICK, 110), (1.0, 1.0, 1.0))
        pane.ViewObject.addProperty("App::PropertyBool", "Render_Glass")
        pane.ViewObject.Render_Glass = True
        pane.ViewObject.addProperty("App::PropertyFloat", "Render_GlassIOR")
        pane.ViewObject.Render_GlassIOR = IOR
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        by = str(view.getRenderInfo())
        want = os.environ.get("GT_GLASS_BACKEND")
        if want and "bgfx - " + want not in by:
            note("SKIP %s does not draw here: %s" % (want, by[:300]))
            return
        note("INFO drawn by " + by)
        view.setAxisCross(False)
        view.setCameraType("Orthographic")
        camera = view.getCameraNode()
        camera.orientation.setValue(*App.Rotation(V(1, 0, 0), 90).Q)
        view.fitAll()
        turn(0.5)
        camera.position.setValue(0, -300, 0)
        camera.focalDistance.setValue(300)
        camera.height.setValue(HEIGHT)
        turn(0.5)
        size = view.graphicsView().viewport().size()
        at = view_point(view, *view.getPointOnViewport(V(0, 0, 0)))
        off = abs(at.x() - size.width() / 2) + abs(at.y() - size.height() / 2)
        if view.getViewDirection().getAngle(V(0, 1, 0)) > 0.01 or off > 4:
            raise RuntimeError("the view does not look from the front at the middle: %s" % at)
        a, b = (view.getPointOnViewport(V(0, 0, z)) for z in (0, 10))
        scale = abs(view_point(view, *b).y() - view_point(view, *a).y()) / 10.0
        for lying, word in ((True, "lying"), (False, "upright")):
            stripes[lying].ViewObject.Visibility = True
            stripes[not lying].ViewObject.Visibility = False
            pane.ViewObject.Visibility = False
            plain = middle(view, lying, word + ", no pane")
            pane.ViewObject.Visibility = True
            for lean, turned in LEANS.items():
                pane.Placement = App.Placement(V(), turned)
                got = middle(view, lying, "%s, pane leans %s" % (word, lean)) - plain
                right, up = refracted(turned)
                wanted = (-up if lying else right) * scale
                check(
                    "a pane that leans %s, the %s stripe" % (lean, word),
                    abs(got - wanted) <= 2.0,
                    "%s by %.1f pixels, by the law of refraction %.1f"
                    % ("down" if lying else "right", got, wanted),
                )
    except Exception:
        note("FAIL stopped | " + traceback.format_exc()[-900:])
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
