# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture Qt takes of a 3D view is of the scene as it is (register 1668).

On the copy route (docs/DeviceAdoption.md section 10) a paint waits for its frame's copy
a few milliseconds at most, and shows the newest that is back; a paint that catches up
shows its own later (register 800). The viewport's grab() and grabFramebuffer(), and a
QWidget.render() of a parent, paint the view and read it at once: on a GPU that was
behind, whoever took the picture -- a test, a user's script -- got the scene before the
last change.

Each copy is made late (FC_BGFX_READBACK_LATENCY_MS), a box is given another colour, the
events run for DRAWN_S, in which the view draws it, and the picture is taken, long before
the copy is back. Claims: the box in the picture has the colour it was given last,
  - by grab() of the viewport, by its grabFramebuffer(), and by grab() of the window
    around the view;
  - by the viewer's own grabFramebuffer() with anti-aliasing off, which gives the same
    picture as the viewport's, and in a picture saved with the method GrabFramebuffer;
  - right after three frames whose copies are all still on their way;
  - and a picture taken from inside a paint of the same view comes back, and waits for
    no copy.
And once the pictures are taken, a paint waits for its copy no longer than before them.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGLWidgets
from pivy import coin

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# long enough for the view to draw a change, and far shorter than LATENCY
DRAWN_S = 0.1
LATENCY = int(os.environ.get("FC_BGFX_READBACK_LATENCY_MS", "0") or 0)
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
FreeCAD.ParamGet(VIEW).SetBool("CornerCoordSystem", False)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)
FreeCAD.ParamGet(VIEW).SetInt("AntiAliasing", 0)
FreeCAD.ParamGet(VIEW).SetString("SavePicture", "GrabFramebuffer")

# told apart by which of red, green and blue are bright
COLOURS = {
    "red": (1.0, 0.0, 0.0),
    "green": (0.0, 1.0, 0.0),
    "yellow": (1.0, 1.0, 0.0),
    "magenta": (1.0, 0.0, 1.0),
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    """Runs the events so long, and the longest it stood in one go (ms)"""
    longest = 0.0
    end = time.monotonic() + seconds
    while True:
        start = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)
        now = time.monotonic()
        longest = max(longest, 1000.0 * (now - start))
        if now >= end:
            return longest


def colour_of(img):
    """The colour most of the box has in the picture, and the pixels of each"""
    count = dict.fromkeys(COLOURS, 0)
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            c = img.pixelColor(x, y)
            rgb = (c.red(), c.green(), c.blue())
            top = max(rgb)
            if top < 60:
                continue
            bright = tuple(1.0 if v > 0.6 * top else 0.0 for v in rgb)
            for name, colour in COLOURS.items():
                # the background is near grey, or blue
                if bright == colour and min(rgb) < 0.4 * top:
                    count[name] += 1
    most = max(count, key=count.get)
    return (most if count[most] > 50 else None), count


def run():
    try:
        doc = FreeCAD.newDocument("GrabShowsItsFrame")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        graphics = view.graphicsView()
        viewport = graphics.findChildren(QtOpenGLWidgets.QOpenGLWidget)[0]
        around = graphics.parentWidget()
        quiet = 1.0 + 2 * LATENCY / 1000.0

        def paint(name):
            box.ViewObject.ShapeColor = COLOURS[name]

        def taken(name, how, tag):
            """the colour given and drawn, the picture taken"""
            paint(name)
            settle(DRAWN_S)
            start = time.monotonic()
            img = how()
            took = time.monotonic() - start
            img.save(os.path.join(OUT, tag + ".png"))
            got, count = colour_of(img)
            return got == name, "the picture %s %s, taken in %.2f s" % (got, count, took)

        paint("red")
        settle(3.0 + 3 * LATENCY / 1000.0)
        ok, said = taken("red", lambda: viewport.grab().toImage(), "start")
        if not check("the instrument: the box is seen red to begin with", ok, said):
            return
        usual = []
        for name in ("green", "red"):
            paint(name)
            usual.append(settle(1.0 + LATENCY / 1000.0))

        check("grab() of the viewport has the change",
              *taken("green", lambda: viewport.grab().toImage(), "grab"))
        settle(quiet)
        check("grabFramebuffer() of the viewport has the change",
              *taken("yellow", viewport.grabFramebuffer, "grabframebuffer"))
        settle(quiet)
        check("grab() of the window around the view has the change",
              *taken("magenta", lambda: around.grab().toImage(), "around"))
        settle(quiet)

        viewer = view.getViewer()
        check("the viewer's own grabFramebuffer() has the change",
              *taken("red", viewer.grabFramebuffer, "viewer"))
        settle(quiet)
        one, other = viewer.grabFramebuffer(), viewport.grabFramebuffer()
        # at a fraction of a scale Qt rounds the size up where the view cuts it off
        down = other.height() - one.height()
        same = 0 <= down <= 1 and 0 <= other.width() - one.width() <= 1
        apart = None
        if same:
            # some points apart are allowed: the idle view is still being refined
            apart = sum(
                max(abs(a - b) for a, b in zip(one.pixelColor(x, y).getRgb()[:3],
                                               other.pixelColor(x, y + down).getRgb()[:3])) > 24
                for y in range(0, one.height(), 4) for x in range(0, one.width(), 4))
            same = apart <= one.width() * one.height() / 16 / 200
        check("and it is the viewport's picture, the same way up", same,
              (one.size(), other.size(), apart))
        check("its pixels are the picture's points", one.devicePixelRatio() == 1.0,
              one.devicePixelRatio())

        def saved():
            path = os.path.join(OUT, "saved-view.png")
            view.saveImage(path, 640, 480, "Current")
            return QtGui.QImage(path)

        check("a picture saved with the method GrabFramebuffer has the change",
              *taken("magenta", saved, "saved"))
        settle(quiet)

        start = time.monotonic()
        # the window shows magenta still: none of these nor the last is that
        for name in ("yellow", "red", "yellow"):
            paint(name)
            view.redraw()
            settle(0.02)
        took = 1000.0 * (time.monotonic() - start)
        ok, said = taken("green", viewport.grabFramebuffer, "after-three")
        check("a change after three frames whose copies are on their way is in the picture",
              ok, said + ", the three frames took %.0f ms" % took)
        if LATENCY:
            check("the instrument: no copy of the three was back by then", took < LATENCY,
                  "%.0f ms" % took)
        settle(quiet)

        inside = []

        outer = []

        def nested(data, sensor):
            """Run by the sensors a paint sees to before it draws, it takes a picture"""
            begun = time.monotonic()
            img = viewport.grabFramebuffer()
            inside.append((1000.0 * (time.monotonic() - begun), img.width(), bool(outer)))

        sensor = coin.SoOneShotSensor(nested, None)
        paint("red")
        settle(DRAWN_S)
        sensor.schedule()
        # the paint of this picture is the one the sensor runs in
        img = viewport.grabFramebuffer()
        outer.append(colour_of(img))
        settle(quiet)
        check("the instrument: a picture was taken inside a paint",
              len(inside) == 1 and inside[0][1] > 0 and not inside[0][2], inside)
        if LATENCY and inside:
            check("and it waited for no copy", inside[0][0] < 0.75 * LATENCY,
                  "%.0f ms" % inside[0][0])
        check("and the picture around it has the change", outer[0][0] == "red", outer)
        check("after it a picture has the change",
              *taken("green", viewport.grabFramebuffer, "after-inside"))
        settle(quiet)

        later = []
        for name in ("red", "green"):
            paint(name)
            later.append(settle(1.0 + LATENCY / 1000.0))
        said = "stood %s ms, before the pictures %s ms" % (
            ["%.0f" % v for v in later], ["%.0f" % v for v in usual])
        if LATENCY:
            check("after the pictures a paint does not stand for its copy",
                  min(later) < 0.75 * LATENCY, said)
        else:
            note("INFO after the pictures a paint " + said)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
