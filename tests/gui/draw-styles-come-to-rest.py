# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view at rest paints nothing, whatever its draw style (register 1685).

The draw style Hidden Line has a background of its own colour. Each frame switched the
gradient off and on again for it, by the function that asks for a redraw when the pattern
changes: each frame asked for the next, and the view was drawn about 100 times a second
with nothing happening.

Claims, for each draw style of the view, with a linear and with a radial background:
  - some time after the style was chosen the viewport gets no paint event any more;
  - nor after the camera changed, which is painted.
And the background is what it was before: one colour in Hidden Line, the gradient in the
style chosen after it.

GT_BACKEND=none lets Coin draw the view.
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
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
if os.environ.get("GT_BACKEND") == "none":
    BACKEND = "Legacy"
else:
    BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
        sys.platform, "bgfx - Vulkan"
    )
    VIEW.SetInt("RenderCache", 3)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", BACKEND)
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetBool("CornerCoordSystem", False)
VIEW.SetBool("UseNavigationAnimations", False)
VIEW.SetBool("ShowFPS", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)
        time.sleep(0.001)


class Paints(QtCore.QObject):
    """Counts the paint events of a view's viewport"""

    def __init__(self, view):
        super().__init__()
        self.count = 0
        self.port = view.graphicsView().viewport()
        self.port.installEventFilter(self)

    def eventFilter(self, _obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False

    def during(self, seconds):
        before = self.count
        settle(seconds)
        return self.count - before


def ground(view):
    """How much the background changes from the picture's corner to the middle of its side"""
    img = view.graphicsView().viewport().grab().toImage()
    a = img.pixelColor(6, 6).getRgb()[:3]
    b = img.pixelColor(6, img.height() // 2).getRgb()[:3]
    return max(abs(x - y) for x, y in zip(a, b))


def run():
    try:
        doc = FreeCAD.newDocument("StylesRest")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(2.0)
        paints = Paints(view)
        camera = view.getCameraNode()
        height = camera.height.getValue()
        styles = view.getEnumerationsOfProperty("DrawStyle")
        check("the instrument: Hidden Line is one of the draw styles", "Hidden Line" in styles,
              styles)
        for what, linear in (("linear", True), ("radial", False)):
            VIEW.SetBool("Gradient", linear)
            VIEW.SetBool("RadialGradient", not linear)
            settle(0.5)
            grounds = {}
            for style in styles:
                view.DrawStyle = style
                settle(2.0)
                chosen = paints.during(1.5)
                camera.height.setValue(height * 1.02)
                moved = paints.during(1.0)
                rest = paints.during(1.5)
                camera.height.setValue(height)
                check("%s, %s background: the view comes to rest" % (style, what),
                      chosen == 0 and rest == 0 and moved >= 1,
                      "%d paints in 1.5 s at rest, %d as the camera changed, %d in 1.5 s at rest"
                      % (chosen, moved, rest))
                grounds[style] = ground(view)
            after = styles[styles.index("Hidden Line") + 1]
            check("the background of Hidden Line is one colour, %s" % what,
                  grounds["Hidden Line"] <= 2, grounds)
            check("and the %s one is there again after it" % what, grounds[after] > 8,
                  (after, grounds[after]))
    except Exception:
        check("no exception", False, traceback.format_exc()[-900:])
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
