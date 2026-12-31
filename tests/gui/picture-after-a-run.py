# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture saved right after a run of changes is of the scene as it is.

The backend draws what the last traversal fed it, so the first paint after a
change is of the scene before it, and a picture asked for is not taken from
such a paint: it is held back, three times at most, for a scene that changes
with every paint. The paints of a run of changes -- an animation played --
counted as held back too, with no picture asked for; the three were used up
when the run ended, and a picture saved right then was the scene of the last
paint: the step the animation had been paused at, not the one set since.

A box is moved up with every paint, six times, and again with no paint after
it; the picture saved then has to be the one saved at rest (register 1588).
And so:

  - of two pictures one after the other, with a run of changes before each, each;
  - a picture asked for while a complete frame is waited for;
  - in a scene that changes with every paint a picture still comes, soon;
  - each frame of an animation exported right after such a run is the picture
    of that frame at rest.

  scripts/gui-test.sh tests/gui/picture-after-a-run.py /tmp/picture-after-a-run
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
W, H = 480, 360
PAINTS = 6  # more than the three a picture is held back for


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def pump(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def differing(a, b, tolerance=6):
    """How many pixels of the two pictures differ"""
    if a.isNull() or a.size() != b.size():
        return -1
    pa, pb = (bytes(i.convertToFormat(QtGui.QImage.Format_RGB32).constBits()) for i in (a, b))
    return sum(max(abs(pa[i + k] - pb[i + k]) for k in range(3)) > tolerance
               for i in range(0, len(pa), 4))


class Paints(QtCore.QObject):
    """The paints of the 3D view, counted; `before` is called ahead of each"""

    count = 0
    before = None

    def eventFilter(self, _watched, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
            if self.before:
                self.before()
        return False


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)
        App.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", "Default")
        Gui.getMainWindow().resize(1300, 900)
        doc = App.newDocument("Run")
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = 80
        doc.recompute()
        view = Gui.activeDocument().activeView()
        view.viewIsometric()
        view.fitAll()
        widget = view.graphicsView().viewport()
        paints = Paints()
        widget.installEventFilter(paints)

        def put(value):
            # A move, not a new shape: that one's visual is built on a later turn
            box.Placement.Base.z = value

        def shot(name):
            path = os.path.join(OUT, name)
            view.saveImage(path, W, H, "Current")
            return QtGui.QImage(path)

        def paint_run():
            """A paint for each of some changes, and no more. Asked for and waited for: of several
            repaint() in a row some machines make one paint"""
            for k in range(PAINTS):
                put(11 + k)
                before, end = paints.count, time.monotonic() + 2
                widget.update()
                while paints.count == before and time.monotonic() < end:
                    QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)

        # Each place at rest, its own picture
        rest = {}
        for value in (10 + PAINTS, 40):
            put(value)
            pump(600)
            rest[value] = shot("rest-%d.png" % value)
        check("the two places are two pictures", differing(rest[10 + PAINTS], rest[40]) > 500,
              "%d pixels" % differing(rest[10 + PAINTS], rest[40]))

        for turn in range(3):
            put(10)
            pump(600)
            before = paints.count
            paint_run()
            painted = paints.count - before
            put(40)
            got = shot("run-%d.png" % turn)
            check("turn %d: painted with each change" % turn, painted >= PAINTS, painted)
            check("turn %d: the picture is of the scene as it is" % turn,
                  0 <= differing(got, rest[40]) < 100,
                  "%d pixels differ, %d from the last one painted"
                  % (differing(got, rest[40]), differing(got, rest[10 + PAINTS])))

        # One after the other, a run before each
        paint_run()
        put(40)
        first = shot("first.png")
        paint_run()
        put(40)
        second = shot("second.png")
        check("two pictures one after the other: the first is of its scene",
              0 <= differing(first, rest[40]) < 100, "%d pixels" % differing(first, rest[40]))
        check("and so is the second", 0 <= differing(second, rest[40]) < 100,
              "%d pixels" % differing(second, rest[40]))

        # A picture asked for in the wait for a complete frame
        inside = []
        paint_run()
        put(40)
        QtCore.QTimer.singleShot(0, lambda: inside.append(shot("inside.png")))
        done = view.waitFrameComplete()
        pump(300)
        check("a picture asked for while a complete frame is waited for",
              done and inside and 0 <= differing(inside[0], rest[40]) < 100,
              "%s, %d pixels" % (done, differing(inside[0], rest[40]) if inside else -1))

        # A scene that never rests
        def move():
            box.Placement.Base.z = 10 + paints.count % 20

        paints.before = move
        begun, before = time.monotonic(), paints.count
        moving = shot("moving.png")
        took = time.monotonic() - begun
        paints.before = None
        check("in a scene that changes with every paint a picture comes",
              not moving.isNull() and took < 4.0,
              "%.2f s, %d paints" % (took, paints.count - before))

        # An animation's frames, exported right after a run
        from freecad import videoexport

        put(0)
        anim = doc.addObject("App::Animation", "Anim")
        anim.FrameRate = 10
        anim.addKey("Box.Placement", 0.0)
        anim.addKey("Box.Placement", 1.0, App.Placement(App.Vector(0, 0, 40), App.Rotation()))
        doc.recompute()
        pump(600)
        paint_run()
        sequence = os.path.join(OUT, "sequence.png")
        done = videoexport.exportAnimation(anim, sequence, size=(W, H))
        frames = [QtGui.QImage(videoexport.frameName(sequence, k)) for k in range(done["Frames"])]
        anim.activate()
        off = {}
        for k, name in ((0, "first"), (5, "middle"), (10, "last")):
            anim.Time = k / 10
            pump(600)
            off[name] = (differing(frames[k], shot("still-%02d.png" % k)),
                         round(box.Placement.Base.z, 3))
        anim.stop()
        check("each exported frame is the picture of its own time",
              len(frames) == 11 and all(0 <= pixels < 100 for pixels, _z in off.values()), off)
        check("and they are different pictures", differing(frames[0], frames[1]) > 500
              and differing(frames[9], frames[10]) > 500,
              "%d, %d pixels" % (differing(frames[0], frames[1]), differing(frames[9], frames[10])))
        widget.removeEventFilter(paints)
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    Gui.getMainWindow().close()


QtCore.QTimer.singleShot(1500, run)
