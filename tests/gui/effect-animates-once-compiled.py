# SPDX-License-Identifier: LGPL-2.1-or-later
"""An animated effect starts animating by itself once its shader has compiled (register 673).

An effect's shader compiles in the background the first time it is used. Until it is ready,
its draws use the stock program instead, and a frame drawn that way is not animated, so
it asks for no next frame. The compile then finished with nobody drawing: the effect stood
still until something else drew -- a mouse move, a capture. The bundled rain, bound to a
box, painted three times and then never again on every desktop tried (Windows hidden
desktop on OpenGL and Direct3D 11, Linux xvfb); one render dump after the binding started
it, and so did a single redraw once the compile had landed.

The frames are counted as the view's own paint events (an event filter on its GL widget),
which a count does not cause, over a few seconds in which the script asks for no frame.
Each run has a home of its own, so the compile is a fresh one.

Claims, on the backend the profile picks:
  - the box alone: the view goes quiet (the count sees idleness, so the next claim means
    something);
  - the rain bound, nothing else drawing, given the time a compile takes: the view keeps
    drawing;
  - the rain taken away: the view goes quiet again -- the fix must not leave it drawing.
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
COMPILE = 8.0  # seconds given to the rain's first compile, well past what one takes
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
    try:
        FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
        doc = FreeCAD.newDocument("Rain")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 6, 6, 6
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(2.0)
        widgets = gl_widgets()
        note("NOTE renderer %s; %d GL widget(s) watched" % (
            FreeCAD.ParamGet(VIEW + "/Render").GetString("Type", "Default"), len(widgets)))
        if not check("the 3D view has a GL widget to count the paints of", bool(widgets)):
            return
        counter = PaintCounter()
        for w in widgets:
            w.installEventFilter(counter)

        settle(2.0)
        n = paints_in(counter, WINDOW)
        check("the box alone: the view goes quiet (at most %d paints in %.0f s)"
              % (QUIET, WINDOW), n <= QUIET, "%d paints" % n)

        import freecad.rendereffects as fx

        rain = fx.activate("rain", [box], doc)
        doc.recompute()
        first = paints_in(counter, COMPILE)
        n = paints_in(counter, WINDOW)
        check("the rain bound, nothing else drawing: once its shader has compiled the view "
              "keeps drawing (at least %d paints in %.0f s)" % (LIVE, WINDOW), n >= LIVE,
              "%d paints, after %d in the first %.0f s" % (n, first, COMPILE))

        fx.deactivate(rain)
        doc.recompute()
        settle(2.0)
        n = paints_in(counter, WINDOW)
        check("the rain taken away: the view goes quiet again (at most %d paints in %.0f s)"
              % (QUIET, WINDOW), n <= QUIET, "%d paints" % n)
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
