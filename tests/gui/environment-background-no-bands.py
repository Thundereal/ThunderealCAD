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
  - both upright edges of the studio's light run evenly, sharp, a little and
    much blurred: neither teeth nor slow streaks across the fade;
  - the picture stands still from one frame to the next;
  - a plain background of the user's is one colour, the same in each pixel.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import sys
import time
import traceback

import numpy
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ACROSS = 16  # columns looked at together
# Levels the edge of the light may be off an even line. At most 0.50 was measured with
# the background blurred once; 0.66 to 0.80 with a streak where the cube's faces meet.
EVEN = 0.6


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


def greens(img):
    """the green of each pixel, a row of the picture a row"""
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    a = numpy.frombuffer(bytes(img.constBits()), numpy.uint8)
    return a.reshape(img.height(), img.bytesPerLine())[:, 1 : 4 * img.width() : 4].astype(float)


def edge(a, grey, side):
    """(rows, how far out the light falls to that grey there, how many levels it
    falls a pixel), from the middle of the view out"""
    half = a.shape[1] // 2
    out = a[:, half:] if side == "right" else a[:, half::-1]
    reach = max(3, a.shape[0] // 100)
    rows, where, slope = [], [], []
    for y, line in enumerate(out):
        x = int(numpy.argmax(line < grey))
        if x < reach or x + reach >= len(line):  # no light in this row, or no end of it
            continue
        rows.append(y)
        where.append(x - 1 + (line[x - 1] - grey) / (line[x - 1] - line[x]))
        slope.append((line[x - reach] - line[x + reach - 1]) / (2 * reach - 1))
    return numpy.array(rows), numpy.array(where), numpy.array(slope)


def uneven(a, grey, side):
    """(rows judged, how far off an even line the edge of the light is, in levels)

    Off from a parabola through the rows round each one, a seventh of the view's
    height of them: that follows the light's own bend, and leaves a wave of up to
    a twentieth of the height in. Only where the edge is near upright over all of
    them, less than a pixel aside for a row, so without the light's corners. In
    levels, by the slope there, it is the same at every size of the view: in
    pixels half a level of rounding is more the wider the fade is drawn (1675)."""
    rows, where, slope = edge(a, grey, side)
    k, few = a.shape[0] // 14, max(2, a.shape[0] // 100)
    if len(rows) < 2 * k + 1:
        return 0, 0.0
    t = numpy.arange(-k, k + 1)
    middle = numpy.linalg.pinv(numpy.stack([numpy.ones(len(t)), t, t * t], 1))[0]
    aside = numpy.full(len(rows), 9.0)
    aside[few:-few] = abs(where[2 * few :] - where[: -2 * few]) / (2 * few)
    off = []
    for n in range(k, len(rows) - k):
        part = slice(n - k, n + k + 1)
        if rows[n + k] - rows[n - k] == 2 * k and aside[part].max() < 1:
            off.append((where[n] - middle @ where[part]) * slope[part].mean())
    return len(off), float(numpy.mean(numpy.square(off)) ** 0.5) if off else 0.0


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
        doc = App.newDocument("Background")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.setAxisCross(False)
        view.viewIsometric()
        view.fitAll()
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 4)
        realistic(view)
        view.Render_PBREnvBackground = True
        view.Render_PBREnvBlur = 0.6
        rooms = {0: "Studio", 1: "Gradient", 2: "Overcast", 3: "Sunset", 4: "Interior"}
        rooms.update({6: "Photo studio", 7: "new Light tent", 8: "new Overcast"})
        for index, name in rooms.items():
            view.Render_PBREnvPreset = index
            view.Render_PBREnvBackgroundBrightness = 1.0
            view.Render_PBREnvIntensity = 1.0
            lines = rows(picture(view, name))
            stripe = widest_stripe(lines)
            check("%s: no stripe of one level" % name, stripe <= 12, "%d rows" % stripe)
            mean = means(lines)
            step = max(abs(a - b) for a, b in zip(mean, mean[1:]))
            # the smooth change itself, between one stretch of 16 rows and the next
            bend = max(abs(a - 2 * b + c) for a, b, c in zip(mean, mean[1:], mean[2:]))
            check("%s: the change is smooth" % name, bend <= 0.45, (round(bend, 2), round(step, 2)))

        view.Render_PBREnvPreset = 0
        view.Render_PBREnvBackgroundBrightness = 1.0
        view.Render_PBREnvIntensity = 1.0
        before = cam.orientation.getValue().getValue()
        box = doc.getObject("Box").ViewObject
        box.Visibility = False
        turn = App.Rotation(App.Vector(0, 0, 1), -50) * App.Rotation(App.Vector(1, 0, 0), 128)
        cam.orientation.setValue(*turn.Q)

        for blur in (0.0, 0.25, 0.6):
            view.Render_PBREnvBlur = blur
            a = greens(picture(view, "light-%s" % blur))
            for side in ("left", "right"):
                got = [uneven(a, grey, side) for grey in (150, 190, 230)]
                check("precondition: the light's %s edge is there to judge, blur %s" % (side, blur),
                      min(n for n, _ in got) >= a.shape[0] // 10, [n for n, _ in got])
                check("the light's %s edge runs evenly, blur %s" % (side, blur),
                      max(off for _, off in got) <= EVEN, [round(off, 2) for _, off in got])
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
