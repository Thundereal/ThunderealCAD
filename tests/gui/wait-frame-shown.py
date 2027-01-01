# SPDX-License-Identifier: LGPL-2.1-or-later
"""waitFrameComplete() returns once the frame is in the window (register 1638).

On the copy route (docs/DeviceAdoption.md section 10) a frame reaches the 3D view's
window as a copy, and a paint waits for its copy a few milliseconds at most; a late one
is shown by a paint that catches up (register 800). The wait for a complete frame went by
the frames drawn, so on a GPU that is behind it returned with the picture before still in
the window, and whoever read the window next -- a test that grabs the viewport, a user's
script -- got that one.

Each copy is made late (FC_BGFX_READBACK_LATENCY_MS), a box is given another colour, the
wait is called, and the viewport grabbed right after it. Claims, for each case: the wait
says the frame is there, and the box in the picture has the colour it was given last.
  - one change, on a still view;
  - a change right after three frames whose copies are all still on their way, so that the
    ring of copies has no room for this one;
  - a wait inside a wait: for the inner one as for the outer;
  - a view that spins, whose frames otherwise show the one before.
And once the waits are over, a paint waits for its copy no longer than it did before them.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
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


def seen(view, tag):
    img = view.graphicsView().viewport().grab().toImage()
    img.save(os.path.join(OUT, tag + ".png"))
    return colour_of(img)


def run():
    try:
        doc = FreeCAD.newDocument("WaitFrameShown")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()

        def paint(name):
            box.ViewObject.ShapeColor = COLOURS[name]

        def waited(name, what):
            """the colour given, the frame waited for, the window read"""
            paint(name)
            start = time.monotonic()
            done = view.waitFrameComplete()
            took = time.monotonic() - start
            got, count = seen(view, what.replace(" ", "-"))
            return done is True and got == name, "%s, the picture %s %s, waited %.2f s" % (
                done, got, count, took)

        paint("red")
        settle(3.0 + 3 * LATENCY / 1000.0)
        got, count = seen(view, "start")
        if not check("the instrument: the box is seen red to begin with", got == "red", count):
            return
        usual = []
        for name in ("green", "red"):
            paint(name)
            usual.append(settle(1.0 + LATENCY / 1000.0))

        check("one change on a still view is in the window after the wait",
              *waited("green", "one change"))
        settle(1.0 + 2 * LATENCY / 1000.0)

        start = time.monotonic()
        # the window shows green still: neither these nor the last is that
        for name in ("yellow", "magenta", "yellow"):
            paint(name)
            view.redraw()
            settle(0.02)
        took = 1000.0 * (time.monotonic() - start)
        ok, said = waited("red", "after three frames")
        check("a change after three frames whose copies are on their way is in the window",
              ok, said + ", the three frames took %.0f ms" % took)
        if LATENCY:
            check("the instrument: no copy of the three was back by then", took < LATENCY,
                  "%.0f ms" % took)
        settle(1.0 + 2 * LATENCY / 1000.0)

        inner = []
        QtCore.QTimer.singleShot(0, lambda: inner.append(waited("yellow", "the inner wait")))
        ok, said = waited("green", "the outer wait")
        check("a wait inside a wait has its change in the window",
              bool(inner) and inner[0][0], inner)
        # the inner one's colour was given last
        check("and so has the wait around it", "the picture yellow" in said
              and said.startswith("True"), said)
        settle(1.0 + 2 * LATENCY / 1000.0)

        view.setAnimationEnabled(True)
        view.startAnimating(0.0, 1.0, 0.0, 0.2)
        turned = view.getCameraOrientation().Q
        settle(0.5 + 2 * LATENCY / 1000.0)
        check("the instrument: the view spins", view.getCameraOrientation().Q != turned)
        ok, said = waited("magenta", "spinning")
        view.stopAnimating()
        check("a change on a view that spins is in the window after the wait", ok, said)
        settle(1.0 + 2 * LATENCY / 1000.0)

        later = []
        for name in ("green", "red"):
            paint(name)
            later.append(settle(1.0 + LATENCY / 1000.0))
        said = "stood %s ms, before the waits %s ms" % (
            ["%.0f" % v for v in later], ["%.0f" % v for v in usual])
        if LATENCY:
            check("after the waits a paint does not stand for its copy",
                  min(later) < 0.75 * LATENCY, said)
        else:
            note("INFO after the waits a paint " + said)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
