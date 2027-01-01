# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view left alone after one change is refined, and then it is quiet (register 1682).

With Render_TemporalAccum on, a view at rest draws more frames, each shifted by a part of a
pixel, and shows their mean (docs/RenderEngine.md section 3.5). The next frame was asked for
only by a frame that had added to the mean. The frame that shows a change does not, so a
view changed once kept its first picture until something else painted it, however long it
was left alone.

The paints of the viewport are counted while nothing but the events run, and a picture is
taken afterwards. A picture is smooth if it is like the one the view comes to after it was
painted twice more and left alone, which worked before as well. Claims:
  - after the camera changed once, after an object's colour changed once, with a highlight
    that came and with it gone: the view paints by itself, its picture is smooth, and some
    time later it paints no more;
  - with the refinement off a change is painted as before and nothing after it;
  - of two views side by side the one that was not changed paints nothing;
  - while the camera turns, step by step, no more frames are drawn than without refinement.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
SAMPLES = 32
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
FreeCAD.ParamGet(VIEW).SetBool("CornerCoordSystem", False)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)
FreeCAD.ParamGet(VIEW).SetBool("ShowFPS", False)
# the first picture's edges are to be jagged, so that a smooth one is told from it
FreeCAD.ParamGet(VIEW).SetInt("AntiAliasing", 0)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/NotificationArea").SetBool(
    "NotificationAreaEnabled", False
)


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


def picture(view, tag=None):
    img = view.graphicsView().viewport().grab().toImage()
    img = img.convertToFormat(QtGui.QImage.Format_RGB888)
    if tag:
        img.save(os.path.join(OUT, tag.replace(" ", "-") + ".png"))
    return img


def differing(a, b):
    """The pixels in which one of the colours differs by more than 12 of 255"""
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(a.height()):
        one, two = bytes(a.constScanLine(y)), bytes(b.constScanLine(y))
        if one != two:
            width = 3 * a.width()
            n += sum(
                max(abs(one[i + k] - two[i + k]) for k in range(3)) > 12
                for i in range(0, width, 3)
            )
    return n


def nudged(view):
    """The view painted twice more: what it came to rest with before"""
    for _ in range(2):
        view.redraw()
        settle(0.1)
    settle(2.5)
    return picture(view)


def run():
    try:
        doc = FreeCAD.newDocument("StillView")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        box.ViewObject.ShapeColor = (0.9, 0.9, 0.2)
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.viewIsometric()
        view.fitAll()
        view.DrawStyle = "Shaded"
        settle(2.0)
        if "Render_TemporalAccum" not in view.PropertiesList:
            check("the instrument: the view has a refinement to switch on", False)
            return
        paints = Paints(view)
        camera = view.getCameraNode()
        height = camera.height.getValue()
        state = {"step": 0}

        def turn_camera():
            state["step"] += 1
            camera.height.setValue(height * (1.0 + 0.013 * state["step"]))

        def turning():
            """The frames drawn while the camera moves on every 30 ms"""
            before = paints.count
            for _ in range(40):
                turn_camera()
                settle(0.03)
            n = paints.count - before
            state["step"] -= 40
            turn_camera()
            settle(3.0)
            return n

        # --- without refinement
        view.Render_TemporalAccum = False
        settle(1.5)
        turn_camera()
        plain = paints.during(2.5)
        after = paints.during(1.5)
        check("without refinement a change is painted and nothing after it",
              1 <= plain <= 4 and after == 0, "%d paints, then %d" % (plain, after))
        jagged = picture(view, "without refinement")
        turning_plain = turning()

        # --- with it
        view.Render_TemporalAccum = True
        view.Render_TemporalAccumSamples = SAMPLES
        settle(3.0)

        def left_alone(what, change):
            change()
            n = paints.during(3.0)
            quiet = paints.during(1.5)
            got = picture(view, what)
            best = nudged(view)
            off = differing(got, best)
            check("%s: the view paints on by itself" % what, n >= SAMPLES,
                  "%d paints in 3 s" % n)
            check("%s: its picture is smooth" % what, 0 <= off <= 5,
                  "%d pixels differ from the smooth one" % off)
            check("%s: and then the view is quiet" % what, quiet == 0,
                  "%d paints in 1.5 s" % quiet)
            return best

        # the same camera as in the picture without refinement
        state["step"] = 0
        smooth = left_alone("the camera changed once", turn_camera)
        off = differing(jagged, smooth)
        check("the instrument: a smooth picture is told from a first one", off > 100,
              "%d pixels differ" % off)

        def colour():
            box.ViewObject.ShapeColor = (0.2, 0.8, 0.9)

        left_alone("a colour changed once", colour)
        plain_box = picture(view)
        left_alone("a highlight shows",
                   lambda: FreeCADGui.Selection.setPreselection(box, "Face6"))
        check("the instrument: the highlight is seen", differing(plain_box, picture(view)) > 100)
        left_alone("the highlight is gone", FreeCADGui.Selection.clearPreselection)
        check("the instrument: the highlight is no longer seen",
              differing(plain_box, picture(view)) <= 5)

        n = turning()
        check("while the camera turns no more frames are drawn than without refinement",
              n <= turning_plain + 3, "%d, without refinement %d, in 40 steps" % (n, turning_plain))

        # --- two views
        FreeCADGui.runCommand("Std_ViewCreate", 0)
        settle(1.0)
        area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
        area.setViewMode(QtWidgets.QMdiArea.SubWindowView)
        area.tileSubWindows()
        settle(1.0)
        views = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
        other = [v for v in views
                 if v.graphicsView().viewport() is not view.graphicsView().viewport()
                 and v.graphicsView() != view.graphicsView()]
        ports = [v.graphicsView().viewport() for v in views]
        if check("the instrument: two views of the document are seen side by side",
                 len(views) == 2 and len(other) == 1
                 and all(p.isVisible() and not p.visibleRegion().isEmpty() for p in ports),
                 [(len(views), len(other))] + [p.size().toTuple() for p in ports]):
            other = other[0]
            other.Render_TemporalAccum = True
            settle(4.0)
            second = Paints(other)
            turn_camera()
            n, m = paints.count, second.count
            settle(3.0)
            n, m = paints.count - n, second.count - m
            check("of two views the changed one is refined", n >= SAMPLES, "%d paints" % n)
            check("and the other paints nothing", m == 0, "%d paints" % m)
            n, m = paints.count, second.count
            settle(1.5)
            check("and then both are quiet", (paints.count, second.count) == (n, m),
                  (paints.count - n, second.count - m))
    except Exception:
        check("no exception", False, traceback.format_exc()[-900:])
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
