"""A sketch edit entered while a view animation is still running ends looking at the
sketch (register 532).

Entering the edit sets the camera to the sketch's view -- at once, then an animated fit
(Sketcher FitSketchOnEdit, the default), or by an animated turn with that off. A view
animation still running from before -- a standard view picked a moment earlier, the
animation on -- went on writing its own frames over the edit's pose: the edit ended
looking along the old view's axis, 125 deg off the sketch's, with the eye beside or
inside the model (register 472's clip test, on Windows under load, about one run in
four: its setEdit came 1.0 s into a 1200 ms turn).

A 10 mm box, a sketch on its bottom face holding one line, perspective, the animation
on (1200 ms). Per case: front view at once, then an animated turn to isometric and a
fit; the edit entered after a delay; then settled.
Claims, for FitSketchOnEdit on and off, the edit entered 0.1, 0.4 and 0.8 s into the
turn, and 2.0 s (after it, the control):
  - the view ends looking along the sketch's axis, within a degree;
  - the whole box lies ahead of the eye.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
SKETCHER = "User parameter:BaseApp/Preferences/Mod/Sketcher/General"
DELAYS = (0.1, 0.4, 0.8, 2.0)
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def case(fit, delay):
    import Part

    how = "fit on edit" if fit else "turn on edit"
    FreeCAD.ParamGet(SKETCHER).SetBool("FitSketchOnEdit", fit)
    prefs = FreeCAD.ParamGet(VIEW)
    doc = FreeCAD.newDocument("SketchEditDuringAnimation")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(box, "Face5")]
    sk.MapMode = "FlatFace"
    doc.recompute()
    sk.addGeometry(Part.LineSegment(FreeCAD.Vector(1, 1, 0), FreeCAD.Vector(8, 1, 0)), False)
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    view = gdoc.activeView()
    view.setCameraType("Perspective")
    settle(0.5)
    prefs.SetBool("UseNavigationAnimations", False)
    view.viewFront()
    view.fitAll()
    settle(0.3)
    prefs.SetBool("UseNavigationAnimations", True)
    view.viewIsometric()
    view.fitAll()
    settle(delay)
    gdoc.setEdit(sk)
    settle(3.0)
    axis = view.getCameraOrientation().multVec(FreeCAD.Vector(0, 0, -1))
    want = sk.getGlobalPlacement().Rotation.multVec(FreeCAD.Vector(0, 0, -1))
    angle = math.degrees(axis.getAngle(want))
    eye = FreeCAD.Vector(*view.getCameraNode().position.getValue().getValue())
    bb = box.Shape.BoundBox
    depths = [(FreeCAD.Vector(x, y, z) - eye).dot(axis) for x in (bb.XMin, bb.XMax)
              for y in (bb.YMin, bb.YMax) for z in (bb.ZMin, bb.ZMax)]
    tag = "%s, entered %.1f s into the turn" % (how, delay)
    check("%s: the view ends looking along the sketch's axis" % tag, angle < 1.0,
          "%.1f deg off" % angle)
    check("%s: the whole box lies ahead of the eye" % tag, min(depths) > 0,
          "box depth %.2f..%.2f" % (min(depths), max(depths)))
    gdoc.resetEdit()
    settle(0.5)
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        prefs = FreeCAD.ParamGet(VIEW)
        # the test profile turns the animation off; the turn is the point here
        prefs.SetBool("UseNavigationAnimations", True)
        prefs.SetInt("AnimationDuration", 1200)
        for fit in (True, False):
            for delay in DELAYS:
                case(fit, delay)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
