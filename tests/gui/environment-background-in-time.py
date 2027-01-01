"""The blurred surroundings of a Realistic view come in time.

They are blurred once, beside the frames (register 1677): till that is done the
window shows a stand-in. Nobody who keeps a picture may get the stand-in, and the
frames asked for meanwhile have to end.

  - a picture saved right after the background is switched on, and right after each
    change of the blur or of the environment, is the one saved once all is at rest;
  - View.waitFrameComplete() returns with that picture in the window;
  - a slider drawn over many blurs leaves the last one;
  - then the view rests: it is not painted any more;
  - two views with blurs of their own, painted in turn, each keep theirs;
  - after the background was off it comes back as it was.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def saved(view, name):
    # a setting reaches the renderer with the frame after the change
    # (SoFCRenderer::pushExternalConfigs)
    view.redraw()
    QtWidgets.QApplication.processEvents()
    path = os.path.join(OUT, name + ".png")
    view.saveRenderDump(path)
    return QtGui.QImage(path)


def apart(a, b):
    """the most two pictures are apart, in grey levels, at every seventh pixel"""
    if a.isNull() or a.size() != b.size():
        return 999
    most = 0
    for y in range(0, a.height(), 7):
        for x in range(0, a.width(), 7):
            p, q = a.pixelColor(x, y), b.pixelColor(x, y)
            most = max(
                most,
                abs(p.red() - q.red()),
                abs(p.green() - q.green()),
                abs(p.blue() - q.blue()),
            )
    return most


class Paints(QtCore.QObject):
    def __init__(self, widget):
        super().__init__()
        self.count = 0
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False


def at_the_light(view):
    """into the studio's softbox, whose edge shows what the blur is"""
    view.setAxisCross(False)
    view.ShadingType = "Realistic"
    view.Render_TemporalAccum = False
    view.Render_PBREnvPreset = 0
    rotation = App.Rotation(App.Vector(0, 0, 1), -50) * App.Rotation(App.Vector(1, 0, 0), 128)
    view.getCameraNode().orientation.setValue(*rotation.Q)


def run():
    try:
        doc = App.newDocument("InTime")
        view = Gui.ActiveDocument.ActiveView
        at_the_light(view)
        view.Render_PBREnvBackground = False
        turn(0.5)

        rest = {}
        view.Render_PBREnvBlur = 0.25
        view.Render_PBREnvBackground = True
        first = saved(view, "first")
        turn(1.5)
        rest[0.25] = saved(view, "rest-0.25")
        check("saved as the background comes: the blur asked for", apart(first, rest[0.25]) <= 1,
              apart(first, rest[0.25]))

        for blur in (0.0, 0.6, 0.4):
            view.Render_PBREnvBlur = blur
            at_once = saved(view, "once-%s" % blur)
            turn(1.5)
            rest[blur] = saved(view, "rest-%s" % blur)
            check("saved right after a change to %s: the blur asked for" % blur,
                  apart(at_once, rest[blur]) <= 1, apart(at_once, rest[blur]))
        check("precondition: the blurs are told apart",
              min(apart(rest[a], rest[b]) for a in rest for b in rest if a < b) > 20)

        view.Render_PBREnvPreset = 4
        at_once = saved(view, "once-interior")
        turn(1.5)
        other = saved(view, "rest-interior")
        check("saved right after a change of the environment: the new one",
              apart(at_once, other) <= 1, apart(at_once, other))
        check("precondition: the environments are told apart", apart(other, rest[0.4]) > 20)
        view.Render_PBREnvPreset = 0

        # the slider: no wait between its steps but for the window's own paints
        for step in range(40):
            view.Render_PBREnvBlur = 0.2 + 0.01 * step
            turn(0.01)
        view.Render_PBREnvBlur = 0.6
        check("the wait for a whole frame comes to an end", view.waitFrameComplete())
        paints = Paints(view.graphicsView().viewport())
        turn(0.5)
        paints.count = 0
        turn(1.5)
        check("the view rests then", paints.count <= 2, "%d paints in 1.5 s" % paints.count)
        check("the slider's last blur is the one there", apart(saved(view, "slid"), rest[0.6]) <= 1)

        # a second view of the same size in a document of its own
        App.newDocument("Beside")
        beside = Gui.ActiveDocument.ActiveView
        at_the_light(beside)
        beside.Render_PBREnvBackground = True
        beside.Render_PBREnvBlur = 0.25
        worst = 0
        for _ in range(3):
            for of, name, blur in ((view, doc.Name, 0.6), (beside, "Beside", 0.25)):
                Gui.setActiveDocument(name)
                turn(0.3)
                worst = max(worst, apart(saved(of, "beside-%s" % blur), rest[blur]))
        check("two views keep a blur each", worst <= 1, worst)
        App.closeDocument("Beside")
        turn(0.5)
        check("the other view is closed: this one as before",
              apart(saved(view, "alone"), rest[0.6]) <= 1)

        view.Render_PBREnvBackground = False
        turn(0.3)
        check("precondition: the background is off", apart(saved(view, "off"), rest[0.6]) > 20)
        view.Render_PBREnvBackground = True
        check("back on: as it was", apart(saved(view, "on"), rest[0.6]) <= 1)
        App.closeDocument(doc.Name)
    except Exception:
        note("FAIL exception " + traceback.format_exc())
    note("DONE")
    Gui.getMainWindow().close()


QtCore.QTimer.singleShot(1000, run)
