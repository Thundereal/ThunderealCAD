# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stateful particle emitter keeps its view drawing while it runs (register 664).

A stateful emitter -- the bundled waterjet, whose droplets live in state textures that a step
program advances -- asked the viewer for the next frame only while its simulation lagged the
clock. Each frame takes at most two fixed steps; once those caught up, nothing asked for
another frame, and the view stopped drawing until something else did: a mouse move, a water
surface with moving waves, a capture. With nothing else animating, the jet ran in bursts of a
second and stood still in between. After 10 s it had simulated about one, its droplets still
queued at the nozzle, and the jet looked as though it drew nothing at all.

The frames are counted as the view's own paint events (an event filter on its GL widget),
which a count does not cause, over a few seconds in which the script asks for no frame.

First a control: the bundled rain, a stateless emitter whose shader reads the clock, has
always kept its view drawing. Where it does not either, the desktop the test runs on does not
deliver the frames an animation asks for, and nothing here can be judged: the row SKIPs saying
so. Register 671: on the Windows hidden desktop of gui-test.cmd the view paints once and then
never again, whatever animates (suspected: Qt's vsync-paced update requests on a desktop
nothing is presented on).

Claims, on the backend the profile picks:
  - the rain taken away, the box alone: the view goes quiet (the count sees idleness, so the
    next claim means something);
  - the waterjet bound to the box, nothing else animating: the view keeps drawing;
  - with the freeze-frame switch on (View/Render DebugFreezeFrame), the emitter reaches its
    warm-up and the view goes quiet again -- a frozen frame is meant to render the same
    picture twice, not to animate.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
WINDOW = 3.0  # seconds a count runs for
QUIET = 3  # paints at most in a window, for a view with nothing to animate
LIVE = 20  # paints at least in a window, for a view that animates (60 Hz gives ~180)
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


class PaintCounter(QtCore.QObject):
    """paint events of the widgets it watches; it lets every event through"""

    def __init__(self):
        super().__init__()
        self.paints = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.paints += 1
        return False


def gl_widgets():
    """the GL widgets of the active 3D view (not the main window's warm-up surface)"""
    mdi = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea).activeSubWindow()
    return [w for w in mdi.findChildren(QtWidgets.QWidget)
            if w.inherits("QOpenGLWidget") and w.isVisible()]


def paints_in(counter, seconds):
    """paints over `seconds`, the script asking for nothing meanwhile"""
    start = counter.paints
    settle(seconds)
    return counter.paints - start


def run():
    doc = None
    try:
        FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
        doc = FreeCAD.newDocument("Jet")
        box = doc.addObject("Part::Box", "Nozzle")
        box.Length, box.Width, box.Height = 6, 6, 6
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(2.0)
        widgets = gl_widgets()
        note("NOTE renderer %s; %d GL widget(s) watched" % (
            FreeCAD.ParamGet(VIEW + "/Render").GetString("Type", "Default"), len(widgets)))
        if not widgets:
            # said only when it fails: a PASS before the control would turn its SKIP into one
            check("the 3D view has a GL widget to count the paints of", False)
            return
        counter = PaintCounter()
        for w in widgets:
            w.installEventFilter(counter)

        import freecad.rendereffects as fx

        # the control, before any claim: a skip is SKIP lines and nothing else
        rain = fx.activate("rain", [box], doc)
        doc.recompute()
        settle(3.0)
        n = paints_in(counter, WINDOW)
        note("NOTE the rain (control): %d paints in %.0f s" % (n, WINDOW))
        if n < LIVE:
            note("SKIP this desktop delivers no animation frames: the rain, which reads the "
                 "clock, painted %d times in %.0f s (register 671)" % (n, WINDOW))
            return
        fx.deactivate(rain)
        doc.recompute()

        # anything the rain or the opening of the view started ends first
        settle(4.0)
        n = paints_in(counter, WINDOW)
        check("the rain taken away, the box alone: the view goes quiet (at most %d paints in "
              "%.0f s)" % (QUIET, WINDOW), n <= QUIET, "%d paints" % n)

        fx.activate("waterjet", [box], doc)
        doc.recompute()
        settle(3.0)
        n = paints_in(counter, WINDOW)
        check("the waterjet bound, nothing else animating: the view keeps drawing (at least %d "
              "paints in %.0f s)" % (LIVE, WINDOW), n >= LIVE, "%d paints" % n)

        render = FreeCAD.ParamGet(VIEW + "/Render")
        render.SetBool("DebugFreezeFrame", True)
        view.redraw()
        # the warm-up (3 s of the emitter's time) is reached over frames of two steps
        settle(6.0)
        n = paints_in(counter, WINDOW)
        check("frozen, the emitter at its warm-up: the view goes quiet again (at most %d paints "
              "in %.0f s)" % (QUIET, WINDOW), n <= QUIET, "%d paints" % n)
        render.RemBool("DebugFreezeFrame")
        for w in widgets:
            w.removeEventFilter(counter)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
