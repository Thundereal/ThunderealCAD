"""The surroundings of a Realistic view have no bands and no teeth in them.

Drawn as the background they are a slow change of grey over the whole window: a
handful of the screen's 256 levels, each of them a stripe with an edge. The
change between two levels is spread over the pixels now. A studio's light is
many times brighter than white: the texels it is stored in, and the single
samples of its blur, were teeth and streaks along its edge. The blur is a
Gaussian now.

By the pixels, for each built-in environment, along columns beside the model:
  - no stripe of one single level across several columns;
  - the mean of a stretch of pixels is still the smooth change it was;
  - the edge of the studio's light runs evenly, sharp, a little and much blurred;
  - the picture stands still from one frame to the next;
  - a plain background of the user's is one colour, the same in each pixel.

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
ACROSS = 16  # columns looked at together


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def picture(view, name):
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    return img


def rows(img):
    """the green of ACROSS columns near the left edge, row by row, the corners
    of the window left out"""
    left = img.width() // 12
    return [
        [img.pixelColor(x, y).green() for x in range(left, left + ACROSS)]
        for y in range(img.height() // 6, img.height() * 5 // 6)
    ]


def widest_stripe(lines):
    """the most rows on end that are one single level from side to side"""
    widest = run = 0
    last = None
    for line in lines:
        level = line[0] if min(line) == max(line) else None
        run = run + 1 if level is not None and level == last else (1 if level is not None else 0)
        last = level
        widest = max(widest, run)
    return widest


def means(lines, tall=16):
    return [
        sum(map(sum, lines[i : i + tall])) / (tall * ACROSS)
        for i in range(0, len(lines) - tall + 1, tall)
    ]


def wobble(img):
    """how far the right edge of the light, in the middle of the view, is from
    running evenly: the worst of three greys, in pixels"""
    k = 12
    worst = 0
    for level in (150, 190, 230):
        edge = []
        for y in range(img.height() * 3 // 10, img.height() * 55 // 100):
            x = img.width() // 2
            while x < img.width() - 1 and img.pixelColor(x, y).green() >= level:
                x += 1
            a, b = img.pixelColor(x - 1, y).green(), img.pixelColor(x, y).green()
            edge.append(x - 1 + (a - level) / max(a - b, 1))
        off = [
            edge[i] - sum(edge[i - k : i + k + 1]) / (2 * k + 1) for i in range(k, len(edge) - k)
        ]
        worst = max(worst, (sum(v * v for v in off) / len(off)) ** 0.5)
    return worst


def run():
    try:
        doc = App.newDocument("Background")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.setAxisCross(False)
        view.viewIsometric()
        view.fitAll()
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 4)
        view.ShadingType = "Realistic"
        view.Render_PBREnvBackground = True
        view.Render_PBREnvBlur = 0.6
        for index, name in enumerate(("Studio", "Gradient", "Overcast", "Sunset", "Interior")):
            view.Render_PBREnvPreset = index
            lines = rows(picture(view, name))
            stripe = widest_stripe(lines)
            check("%s: no stripe of one level" % name, stripe <= 12, "%d rows" % stripe)
            mean = means(lines)
            step = max(abs(a - b) for a, b in zip(mean, mean[1:]))
            # the smooth change itself, between one stretch of 16 rows and the next
            bend = max(abs(a - 2 * b + c) for a, b, c in zip(mean, mean[1:], mean[2:]))
            check("%s: the change is smooth" % name, bend <= 0.45, (round(bend, 2), round(step, 2)))

        view.Render_PBREnvPreset = 0
        before = cam.orientation.getValue().getValue()
        box = doc.getObject("Box").ViewObject
        box.Visibility = False
        turn = App.Rotation(App.Vector(0, 0, 1), -50) * App.Rotation(App.Vector(1, 0, 0), 128)
        cam.orientation.setValue(*turn.Q)

        for blur, limit in ((0.0, 0.2), (0.25, 0.25), (0.6, 0.45)):
            view.Render_PBREnvBlur = blur
            off = wobble(picture(view, "light-%s" % blur))
            check("the light's edge runs evenly, blur %s" % blur, off <= limit, round(off, 2))
        cam.orientation.setValue(*before)
        box.Visibility = True
        view.Render_PBREnvBlur = 0.6

        first = picture(view, "still-1")
        cam.touch()
        view.redraw()
        second = picture(view, "still-2")
        check("the background stands still", rows(first) == rows(second))

        view.Render_PBREnvBackground = False
        group = App.ParamGet("User parameter:BaseApp/Preferences/View")
        group.SetBool("Gradient", False)
        group.SetBool("RadialGradient", False)
        group.SetBool("Simple", True)
        group.SetUnsigned("BackgroundColor", 0x3C6478FF)
        img = picture(view, "plain")
        seen = {
            img.pixelColor(x, y).getRgb()[:3]
            for y in range(img.height() // 6, img.height() * 5 // 6)
            for x in range(img.width() // 12, img.width() // 12 + ACROSS)
        }
        # to one level: it goes to linear light and back
        near = all(abs(a - b) <= 1 for c in seen for a, b in zip(c, (0x3C, 0x64, 0x78)))
        check("a plain background is one colour", len(seen) == 1 and near, sorted(seen)[:5])
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
