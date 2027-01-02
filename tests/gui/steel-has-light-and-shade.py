"""Steel looks like metal in Realistic: light and shade on it, side by side (1714).

The user, 2027-01-02, of another program's picture: "I like 3d builder's
realistic view a lot". Steel standing in ours was one dark grey from side to
side: nothing for its sides to mirror. The Studio has light panels for that.

An upright cylinder with the Steel material in a new view switched to Realistic,
looked down upon as in the isometric view, from eight sides, without the lamp: its
bright line is on the steel either way. Claims:
  - from every side its brightest part is a good deal lighter than its darkest;
  - what stands behind it has no panels: the background is even from side to
    side;
  - the same for the path tracer, where it is in the build;
  - a plain grey plate seen from above from each of the four corners: both its
    sides stand out from the background, and from each other. With two equal
    panels the front was as light as the background in the first isometric view.
    Not asked: the side that stands over the plate's own shadow against that.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Materials
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEEL = "4b849c55-6b3a-4f75-a055-40c0d0324596"


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def strips(view, name):
    """How light the cylinder is from its left to its right, and the background"""
    widget = view.graphicsView().viewport()
    img = widget_image(widget)
    img.save(os.path.join(OUT, name + ".png"))
    scale = img.width() / (widget.width() * widget.devicePixelRatioF())
    x, y = view.getPointOnScreen(App.Vector(0, 0, 30))
    side = view.getCameraOrientation().multVec(App.Vector(10, 0, 0))
    edge = view.getPointOnScreen(App.Vector(0, 0, 30) + side)[0]
    x, y, half = int(x * scale), int(img.height() - 1 - y * scale), abs(edge - x / scale) * scale

    def light(at):
        # past the noise that spreads the display's levels, and the path tracer's
        seen = [img.pixelColor(int(at) + dx, y + dy) for dx in range(-2, 3) for dy in range(-12, 13)]
        return sum(0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue() for c in seen) / len(seen)

    part = [light(x + half * i / 10.0) for i in range(-9, 10)]
    back = [light(v) for v in (8, 0.25 * img.width(), 0.75 * img.width(), img.width() - 9)]
    return part, back


def look(view, seconds, name):
    """From eight sides: the least that the lightest is above the darkest"""
    found, behind = [], 0.0
    for side in range(0, 360, 45):
        view.setCameraOrientation(
            App.Rotation(App.Vector(0, 0, 1), side).multiply(App.Rotation(App.Vector(1, 0, 0), 55)))
        view.fitAll()
        seconds()
        part, back = strips(view, "%s-%03d" % (name, side))
        note("INFO %s from %d: %s, behind %s" % (
            name, side, [round(v) for v in part], [round(v) for v in back]))
        # of its middle: a cylinder's very sides mirror the horizon
        part = part[3:-3]
        found.append(round(max(part) - min(part)))
        behind = max(behind, max(back) - min(back))
    check("%s: light and shade on the steel from every side" % name, min(found) >= LEAST, found)
    check("%s: the background is even" % name, behind <= 3, round(behind, 1))


# It was 2 to 9 in the room without panels, and 33 to 65 with them
LEAST = 25


def cycles(view):
    def rest():
        end = time.monotonic() + 20
        turn(0.5)
        while time.monotonic() < end and not view.cyclesViewportStatus().get("complete"):
            turn(0.2)

    try:
        view.cyclesViewport(True, device="CPU", samples=32, denoise=False)
    except Exception as e:
        note("SKIP no live Cycles view here: %s" % str(e)[:160])
        return
    look(view, rest, "Cycles")
    view.cyclesViewport(False)


CLEAR = 12  # of 255


def plate():
    """Both sides of a plain grey plate against the background beside them"""
    doc = App.newDocument("Plate")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = Part.makeBox(120, 80, 10)
    obj.ViewObject.ShapeColor = (0.8, 0.8, 0.8)
    doc.recompute()
    Gui.Selection.clearSelection()
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.setAnimationEnabled(False)
    view.viewIsometric()
    first = view.getCameraOrientation()
    view.ShadingType = "Realistic"
    view.Render_PBREnvPreset = "Studio"
    view.Render_TemporalAccum = False
    turn(1.5)
    sides = {
        "front": (App.Vector(60, 0, 5), App.Vector(0, -1, 0)),
        "right": (App.Vector(120, 40, 5), App.Vector(1, 0, 0)),
        "back": (App.Vector(60, 80, 5), App.Vector(0, 1, 0)),
        "left": (App.Vector(0, 40, 5), App.Vector(-1, 0, 0)),
    }
    for corner in range(4):
        angle = 90 * corner
        view.setCameraOrientation(App.Rotation(App.Vector(0, 0, 1), angle).multiply(first))
        view.fitAll()
        turn(0.7)
        widget = view.graphicsView().viewport()
        img = widget_image(widget)
        img.save(os.path.join(OUT, "plate-%03d.png" % angle))
        scale = img.width() / (widget.width() * widget.devicePixelRatioF())

        def light(x, y):
            seen = [img.pixelColor(x + i, y + j) for i in range(-2, 3) for j in range(-2, 3)]
            return sum(0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue() for c in seen) / 25

        seen = {}
        for name, (point, out) in sides.items():
            if out.dot(view.getViewDirection()) > -0.2:
                continue
            x, y = view.getPointOnScreen(point)
            x, y = int(x * scale), int(img.height() - 1 - y * scale)
            # the background is even from side to side: taken clear of the shadow
            seen[name] = (light(x, y), (light(8, y) + light(img.width() - 9, y)) / 2)
        (a, behind_a), (b, behind_b) = seen.values()
        least = min(abs(a - behind_a), abs(b - behind_b), abs(a - b))
        text = {name: "%.0f before %.0f" % both for name, both in seen.items()}
        check("plate turned %d: its two sides stand out" % angle, least >= CLEAR, text)


def run():
    plate()
    doc = App.newDocument("Steel")
    obj = doc.addObject("Part::Feature", "Shaft")
    obj.Shape = Part.makeCylinder(10, 60)
    doc.recompute()
    obj.ShapeMaterial = Materials.MaterialManager().getMaterial(STEEL)
    doc.recompute()
    Gui.Selection.clearSelection()
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.setAnimationEnabled(False)
    view.ShadingType = "Realistic"
    view.Render_PBREnvPreset = "Studio"
    view.Render_Light = False
    # a picture of one frame does
    view.Render_TemporalAccum = False
    turn(1.5)
    look(view, lambda: turn(0.5), "view")
    cycles(view)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
