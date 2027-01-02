"""A Realistic view closed, and the program ended, while its surroundings are blurred.

The blur is worked out beside the frames (register 1677), by threads of the view.
They have to be over before what they work on goes:

  - views closed right after the first frame that asked for the blur, one after
    another, and the one left open still gets its own;
  - the program ended with that work going on: the run's exit status and the lack of
    a crash log are the claim, and gui-test.sh looks at both.

With FC_BGFX_NO_ENV_BACKDROP set the blurred cube cannot be made: the row then claims
that a background stands in for it and that the view comes to rest.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt, once
each way.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NO_CUBE = "FC_BGFX_NO_ENV_BACKDROP" in os.environ


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def picture(view, name):
    """the green of a view's picture, here and there"""
    path = os.path.join(OUT, name + ".png")
    view.redraw()
    QtWidgets.QApplication.processEvents()
    view.saveRenderDump(path)
    image = QtGui.QImage(path)
    return [
        image.pixelColor(x, y).green()
        for y in range(0, image.height(), 9)
        for x in range(0, image.width(), 9)
    ]


class Paints(QtCore.QObject):
    def __init__(self, widget):
        super().__init__()
        self.count = 0
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False


def realistic(name, preset):
    App.newDocument(name)
    view = Gui.ActiveDocument.ActiveView
    view.setAxisCross(False)
    view.ShadingType = "Realistic"
    view.Render_TemporalAccum = False
    view.Render_PBREnvPreset = preset
    view.Render_PBREnvBlur = 0.25
    view.Render_PBREnvBackground = False
    rotation = App.Rotation(App.Vector(0, 0, 1), -50) * App.Rotation(App.Vector(1, 0, 0), 128)
    view.getCameraNode().orientation.setValue(*rotation.Q)
    turn(0.3)
    return view


def begin(view):
    """the background on, and the frames that ask for it: two, the setting reaches
    the renderer with the second"""
    view.Render_PBREnvBackground = True
    for _ in range(2):
        view.redraw()
        QtWidgets.QApplication.processEvents()


def run():
    try:
        kept = realistic("Kept", 0)
        off = picture(kept, "off")
        begin(kept)
        on = picture(kept, "on")
        other = sum(abs(a - b) > 20 for a, b in zip(off, on)) / len(on)
        lamp = sum(a > 250 for a in on) / len(on)
        check("the background is there", other > 0.5, "%.2f of it other than without" % other)
        # Without a cube of its own the background is what the parts mirror, and
        # there the lamp is wider (1721)
        most = 0.97 if os.environ.get("FC_BGFX_NO_ENV_BACKDROP") else 0.5
        check("the lamp is in it, and no more than its own part of it is white",
              0.1 < lamp < most, "%.2f" % lamp)
        turn(1.0)
        paints = Paints(kept.graphicsView().viewport())
        turn(1.5)
        check("the view rests then", paints.count <= 2, "%d paints in 1.5 s" % paints.count)

        for number in range(6):
            begin(realistic("Closed%d" % number, number % 5))
            App.closeDocument("Closed%d" % number)
        check("six views closed at once after the first frame", True)
        turn(0.5)
        check("the one left is as it was", picture(kept, "after") == on)

        # and the end of the program, in the middle of it
        last = realistic("Last", 4)
        note("DONE")
        begin(last)
        QtCore.QCoreApplication.exit(0)
    except Exception:
        note("FAIL exception " + traceback.format_exc())
        note("DONE")
        QtCore.QCoreApplication.exit(1)


QtCore.QTimer.singleShot(1000, run)
