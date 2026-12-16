"""An on-view edit's handles are their size on the first frame of a camera move
(register 470, phase 2).

The handles of an on-view edit are sized to the view -- a fixed share of it, so a handle
stays its size on the screen as the view zooms -- by a camera sensor that wrote their
scale on every camera change. The render backend draws a frame from the scene the last
traversal published, before this frame's traversal publishes, so it drew each handle at
the scale of the camera of the frame before: on a zoom the handles grew or shrank for a
frame.

A fillet of a box in edit, its handles shown and coloured cyan to be found in the frame
-- a colour nothing else there has (the fillet's edge is pink). Steps: a zoom in, a zoom
out, a pan; each taken the way an event loop turn takes it -- the camera set, Coin's
sensors run, one frame drawn -- against the frame after the view has settled.

Claim 0: settled, the handles are the size the camera's scale gives them -- with the
  dragger's per-frame part taken out, that scale is all that sizes them.
Claims, per step:
  1. the instrument: the handles are found in the settled frames before and after;
  2. on the first frame the handles' extent on the screen is the settled frame's, within
     1 px each way.
With the render backend only: with Coin alone this edit draws no handles to measure.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2 import QtTest
    from PySide2.QtWidgets import QOpenGLWidget

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "OnViewHandlesSized"
GIZMOS = "User parameter:BaseApp/Preferences/Gui/Gizmos"
KIND = os.environ.get("GT_RENDER_TYPE") or ""
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def gl_widget():
    w = view().graphicsView()
    found = w.findChildren(QOpenGLWidget)
    return found[0] if found else (w if isinstance(w, QOpenGLWidget) else None)


def draggers():
    from pivy import coin

    found = coin.SoSearchAction()
    found.setType(coin.SoType.fromName("SoLinearDraggerContainer"))
    found.setInterest(coin.SoSearchAction.ALL)
    found.setSearchingAll(True)
    found.apply(view().getViewer().getSoRenderManager().getSceneGraph())
    out = []
    for p in found.getPaths():
        dragger = p.getTail().getPart("dragger", False)
        if dragger is not None:
            out.append(dragger)
    return out


def paint_handles():
    for dragger in draggers():
        dragger.getField("color").setValue(0.0, 1.0, 1.0)
        dragger.getField("activeColor").setValue(0.0, 1.0, 1.0)


def cyan_extent(img):
    """The cyan pixels' extent (width, height) and count, or None"""
    xs = []
    ys = []
    for y in range(0, img.height()):
        for x in range(0, img.width()):
            c = img.pixel(x, y)
            r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
            # cyan as either drawer gives it, lit or not
            if g > 170 and b > 170 and r < min(g, b) - 60:
                xs.append(x)
                ys.append(y)
    if len(xs) < 40:
        return None
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, len(xs))


def one_frame():
    """What one event loop turn after a camera change draws: Coin's sensors run (the
    labels re-placed among them), then a frame -- no frame drawn in between"""
    from pivy import coin

    manager = coin.SoDB.getSensorManager()
    manager.processTimerQueue()
    manager.processDelayQueue(True)
    return gl_widget().grabFramebuffer()


def settled():
    pump(60)
    paint_handles()
    pump(30)
    return gl_widget().grabFramebuffer()


def steps():
    cam = view().getCameraNode()
    shape = "height" if hasattr(cam, "height") else "heightAngle"

    def zoom(factor):
        def step():
            f = getattr(cam, shape)
            f.setValue(f.getValue() * factor)
        return step

    def pan():
        from pivy import coin

        rot = cam.orientation.getValue()
        right = rot.multVec(coin.SbVec3f(1, 0, 0))
        size = cam.height.getValue() if shape == "height" else cam.focalDistance.getValue()
        cam.position.setValue(cam.position.getValue() + right * (0.08 * size))

    # Settled, sized per frame they are the size the camera's scale gave
    # them: with the per-frame part taken out of each dragger, that scale
    # is all that sizes them
    from pivy import coin

    # each dragger's own part and the group it is in, found down the kit's
    # children
    def parent_of(node, target):
        children = node.getChildren()
        if children is None:
            return None
        for i in range(children.getLength()):
            child = children[i]
            if child == target:
                return node
            found = parent_of(child, target)
            if found is not None:
                return found
        return None

    parts = []
    for dragger in draggers():
        node = dragger.getPart("autoScale", False)
        parent = parent_of(dragger, node) if node is not None else None
        if parent is not None:
            parts.append((parent, parent.findChild(node), node))
    note("INFO per-frame parts %d of %d" % (len(parts), len(draggers())))
    per_frame = cyan_extent(settled())
    for parent, index, node in parts:
        node.ref()
        parent.removeChild(index)
    by_camera = cyan_extent(settled())
    for parent, index, node in reversed(parts):
        parent.insertChild(node, index)
        node.unref()
    note("INFO measured with and without them")
    if per_frame is None or by_camera is None:
        check("0. settled, the handles are the size the camera's scale gives them", False,
              "not found: per frame %s by the camera %s" % (per_frame, by_camera))
    else:
        dw, dh = per_frame[0] - by_camera[0], per_frame[1] - by_camera[1]
        check("0. settled, the handles are the size the camera's scale gives them, within 1 px",
              abs(dw) <= 1 and abs(dh) <= 1,
              "per frame %s by the camera %s: off by (%d, %d) px"
              % (per_frame[:2], by_camera[:2], dw, dh))

    for name, step in (("zoom in", zoom(0.8)), ("zoom out", zoom(1.25)), ("pan", pan)):
        before = cyan_extent(settled())
        step()
        first = cyan_extent(one_frame())
        after = cyan_extent(settled())
        check("1. %s: the instrument -- the handles found settled, before and after" % name,
              before is not None and after is not None,
              "before %s settled %s" % (before, after))
        if after is not None:
            if first is None:
                check("2. %s: on the first frame the handles are their settled size, within "
                      "1 px" % name, False, "not found on the first frame")
            else:
                dw, dh = first[0] - after[0], first[1] - after[1]
                check("2. %s: on the first frame the handles are their settled size, within "
                      "1 px" % name, abs(dw) <= 1 and abs(dh) <= 1,
                      "first %s settled %s: off by (%d, %d) px" % (first[:2], after[:2], dw, dh))


def start_edit(handles):
    FreeCAD.ParamGet(GIZMOS).SetBool("EnableGizmos", handles)
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 1
    doc.recompute()
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump()
    FreeCADGui.getDocument(DOC).setEdit(fillet, 0)
    pump(80)
    # the pointer off the view: a hover recolours a label
    QtTest.QTest.mouseMove(mw().windowHandle(), QtCore.QPoint(5, 5))
    paint_handles()
    pump(20)
    return doc


def run():
    try:
        mw().showMaximized()
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        if KIND:
            prefs.GetGroup("Render").SetString("Type", KIND)
        prefs.SetBool("UseNavigationAnimations", False)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        note("INFO render type %s" % (KIND or "the platform's default"))
        doc = start_edit(True)
        note("INFO %d handles" % len(draggers()))
        steps()
        FreeCADGui.getDocument(DOC).resetEdit()
        pump(20)
        FreeCAD.closeDocument(doc.Name)
        pump(20)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
