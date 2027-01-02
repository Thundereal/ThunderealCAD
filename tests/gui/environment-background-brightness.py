"""The environment's background has a brightness of its own (1655).

The Realistic look the user chose, 2027-01-01, has a dim room, so that the lamp
shows its shadows, and the grey studio behind the model as bright as before.
One number did both: dimming the room dimmed the background with it.

Claims:
  - from the start the value is 1;
  - the background follows it, by the amount asked for, darker and brighter;
  - at 0.6 of the room's light and 1.25 / 0.6 of this the background is the one
    of a room at 1.25;
  - the model is lit the same whatever the value is;
  - the Display style menu has it as "Background brightness", shows the view's
    value, sets it, and greys it out while no environment is drawn;
  - the live Cycles view does the same, sharp and blurred (where there is one).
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


def linear(level):
    c = level / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def mean(img, x0, y0, x1, y1):
    """the mean linear green of a part of the picture, given in shares of it"""
    w, h = img.width(), img.height()
    seen = [
        linear(img.pixelColor(x, y).green())
        for y in range(int(y0 * h), int(y1 * h), 2)
        for x in range(int(x0 * w), int(x1 * w), 2)
    ]
    return sum(seen) / len(seen)


def look(view, name, wait=1.0):
    """(background, model) of the view as it stands"""
    turn(wait)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    return mean(img, 0.30, 0.10, 0.36, 0.20), mean(img, 0.49, 0.46, 0.51, 0.50)


def near(a, b, share=0.06):
    return abs(a - b) <= share * max(abs(b), 1e-6)


def panel(view):
    menu = Gui.getMainWindow().findChild(QtWidgets.QMenu, "DisplayStyleMenu")
    if menu is None:
        check("there is a Display style menu", False)
        return
    # what is in it is made as it is shown
    menu.aboutToShow.emit()
    turn(0.3)
    labels = [
        x
        for x in menu.findChildren(QtWidgets.QLabel)
        if x.text().startswith("Background brightness")
    ]
    if not check("the menu has Background brightness", len(labels) == 1, len(labels)):
        return
    label = labels[0]
    grid = label.parentWidget()
    sliders = [
        s
        for s in grid.findChildren(QtWidgets.QSlider)
        if s.toolTip() == label.toolTip() and s.toolTip()
    ]
    if len(sliders) != 1:
        check("the menu has one slider for it", False, len(sliders))
        return
    slider = sliders[0]
    shown = round(view.Render_PBREnvBackgroundBrightness * 100)
    check("the menu shows the view's value", slider.value() == shown, (slider.value(), shown))
    slider.setValue(150)
    turn(0.2)
    check(
        "the menu sets the view's value",
        abs(view.Render_PBREnvBackgroundBrightness - 1.5) < 1e-6,
        view.Render_PBREnvBackgroundBrightness,
    )
    view.Render_PBREnvBackground = False
    menu.aboutToShow.emit()
    turn(0.3)
    check("it is grey while no environment is drawn", not slider.isEnabled())
    view.Render_PBREnvBackground = True
    menu.aboutToShow.emit()
    turn(0.3)
    check("and can be used again with one", slider.isEnabled())


def cycles(view):
    def frame(name):
        # "complete" can still be said of the frame before the change, so the
        # picture has to stand still as well
        end = time.monotonic() + 30
        turn(1.0)
        last = None
        while time.monotonic() < end:
            got = look(view, name, 0.4)
            if view.cyclesViewportStatus().get("complete") and got == last:
                return got
            last = got
        raise RuntimeError("%s: the Cycles view does not come to rest" % name)

    for blur, word in ((0.0, "sharp"), (0.6, "blurred")):
        view.Render_PBREnvBlur = blur
        view.Render_PBREnvBackgroundBrightness = 1.0
        try:
            view.cyclesViewport(True, device="CPU", samples=8, denoise=False)
        except Exception as e:
            note("SKIP no live Cycles view here: %s" % str(e)[:160])
            return
        one = frame("cycles-%s-1" % word)
        view.Render_PBREnvBackgroundBrightness = 2.0
        two = frame("cycles-%s-2" % word)
        view.cyclesViewport(False)
        check("Cycles, %s: the background is twice as bright" % word,
              near(two[0], 2 * one[0], 0.1), (one[0], two[0]))
        check("Cycles, %s: the model is lit the same" % word,
              near(two[1], one[1], 0.1), (one[1], two[1]))


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("Brightness")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.setAxisCross(False)
        view.viewIsometric()
        view.fitAll()
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 2)
        view.ShadingType = "Realistic"
        has = "Render_PBREnvBackgroundBrightness" in view.PropertiesList
        check("a view has the value", has)
        # Realistic brings a look of its own, and in it the Studio a dimmer light
        # with a brighter background; the room comes first, what is set by hand
        # after it stays
        view.Render_PBREnvPreset = 0
        check("which goes with the look", has and view.Render_PBREnvBackgroundBrightness > 1.0)
        view.Render_PBREnvBackgroundBrightness = 1.0
        view.Render_PBREnvBackground = True
        view.Render_PBREnvBlur = 0.6
        view.Render_PBREnvIntensity = 1.25
        # the first picture: on a busy computer the edges took two seconds to come
        check("the view is drawn whole", view.waitFrameComplete(settle=True))
        room = look(view, "room-1.25")
        if has:
            for share in (0.5, 2.0):
                view.Render_PBREnvBackgroundBrightness = share
                got = look(view, "times-%s" % share)
                check("the background is %s times as bright" % share,
                      near(got[0], share * room[0]), (room[0], got[0]))
                check("the model is lit the same at %s" % share, near(got[1], room[1], 0.02),
                      (room[1], got[1]))
            view.Render_PBREnvIntensity = 0.6
            view.Render_PBREnvBackgroundBrightness = 1.25 / 0.6
            got = look(view, "dim-room")
            check("a dim room with the background of a bright one", near(got[0], room[0], 0.03),
                  (room[0], got[0]))
            check("and the model is dimmer", got[1] < 0.7 * room[1], (room[1], got[1]))
            panel(view)
            cycles(view)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
