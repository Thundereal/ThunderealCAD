"""A sketch's grid counts in no bounding box (register 474, ShaderGrid.md
sec 10, decision 7).

The sketch grid is a lattice sized for the view -- 1.5 times its size, about
the view's centre -- in an SoSkipBoundingGroup, whose mode defaults to
INCLUDE_BBOX (register 472). So it counted in the scene's bounding box:
a fit took the grid in and came out larger than the sketch alone, and every
fit grew the next grid; the near and far planes, set from the same box,
spread out, which costs depth precision.

A sketch on XY with one line, 10 mm, edited in an ortho view looking down
on it. With the grid hidden, then shown:

  1. SoGetBoundingBoxAction on the view's scene: the same box;
  2. Fit All: the same camera (its height and its position);
  3. the near and far planes of a frame drawn from one tilted camera (the
     sketch's plane seen at a slant, so the grid's extent reaches into
     depth): the same.

Fit All already leaves the grid out (viewAll skips SoSkipBoundingGroup);
claim 2 keeps it so.

And, so the claims are about the grid: with the grid shown, the scene holds
the grid's root (GridRoot) with something in it.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from pivy import coin

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchGridOutOfBox"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def near(a, b, rel=1e-4):
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def grid_root_children(root):
    search = coin.SoSearchAction()
    search.setName("GridRoot")
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    paths = search.getPaths()
    if paths.getLength() == 0:
        return None
    node = paths[0].getTail()
    return node.getNumChildren() if hasattr(node, "getNumChildren") else 0


def scene_box(view):
    viewer = view.getViewer()
    root = viewer.getSoRenderManager().getSceneGraph()
    action = coin.SoGetBoundingBoxAction(viewer.getSoRenderManager().getViewportRegion())
    action.apply(root)
    box = action.getBoundingBox()
    if box.isEmpty():
        return None
    lo, hi = box.getMin().getValue(), box.getMax().getValue()
    return tuple(round(v, 4) for v in lo + hi)


def camera(view):
    cam = view.getCameraNode()
    pos = cam.position.getValue().getValue()
    height = cam.height.getValue() if hasattr(cam, "height") else cam.heightAngle.getValue()
    return height, pos


def clip(view):
    cam = view.getCameraNode()
    return cam.nearDistance.getValue(), cam.farDistance.getValue()


def state(gdoc, view, sk, shown):
    FreeCAD.ParamGet(
        "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("ShowGrid", shown)
    settle(0.8)
    root = view.getViewer().getSoRenderManager().getSceneGraph()
    got = {"grid": grid_root_children(root), "box": scene_box(view)}
    # near/far: the same camera for both, a frame drawn from it -- tilted, so
    # a plane's extent across reaches into depth (looking straight down, a
    # grid in the sketch's plane spans no depth at all)
    cam = view.getCameraNode()
    cam.orientation.setValue(coin.SbRotation(coin.SbVec3f(1, 0, 0), 0.9))
    cam.position.setValue(coin.SbVec3f(5, -78.3, 62.2))
    cam.height.setValue(40)
    view.redraw()
    settle(0.8)
    got["clip"] = clip(view)
    view.viewTop()
    settle(0.5)
    # a fit, twice: a grid that counts grows the second
    view.fitAll()
    settle(0.8)
    got["fit"] = camera(view)
    view.fitAll()
    settle(0.8)
    got["fit2"] = camera(view)
    note("INFO grid %s: %r" % ("shown" if shown else "hidden", got))
    return got


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1280, 900)
        settle(1.0)
        doc = FreeCAD.newDocument(DOC)
        import Part
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        view = gdoc.activeView()
        view.setCameraType("Orthographic")
        view.viewTop()
        FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool("GridAuto", True)
        gdoc.setEdit(sk.Name)
        settle(2.0)
        off = state(gdoc, view, sk, False)
        on = state(gdoc, view, sk, True)
        check("the instrument: the grid shown has something in its root, hidden nothing",
              (on["grid"] or 0) > 0 and not off["grid"], (off["grid"], on["grid"]))
        # to a hundredth of a millimetre: what is sized to the screen (an
        # icon, a label) moves the box by less as the view redraws
        check("the scene's bounding box is the same with the grid shown",
              on["box"] is not None and off["box"] is not None
              and all(abs(a - b) <= 0.01 for a, b in zip(on["box"], off["box"])),
              (off["box"], on["box"]))
        check("Fit All gives the same camera height with the grid shown",
              near(on["fit"][0], off["fit"][0]), (off["fit"][0], on["fit"][0]))
        check("... and the same camera position",
              all(near(a, b) for a, b in zip(on["fit"][1], off["fit"][1])),
              (off["fit"][1], on["fit"][1]))
        check("a second Fit All with the grid shown does not grow the view",
              near(on["fit2"][0], on["fit"][0]), (on["fit"][0], on["fit2"][0]))
        check("the near and far planes are the same with the grid shown",
              near(on["clip"][0], off["clip"][0]) and near(on["clip"][1], off["clip"][1]),
              (off["clip"], on["clip"]))
        gdoc.resetEdit()
        settle(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
