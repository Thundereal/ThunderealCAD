"""An on-view value's label stays where it belongs on the first frame of a camera move
(register 470).

The labels of an on-view edit are placed by pixel: the top row at a fixed pixel in the
view's top middle, a handle's label beside its handle on the screen. They were placed by
writing each label a world point made from that pixel through the camera, on every
camera change. The render backend draws a frame from the scene the last traversal
published, before this frame's traversal publishes, so it drew each label at the world
point made from the camera of the frame before: on a zoom or a pan the labels jumped
for a frame, the top row most (the reporter: "they all jumps, but center one jumps more
obivous and disturbing"). With Coin alone there is no lag.

A fillet of a box in edit, the box filling the view. The labels are coloured magenta to
be found in the frame. Two cases:
  A. handles off: the value's label in the top row;
  B. handles on, the value active: its label beside the handle.
Each: one camera step -- a zoom, then a pan -- and the first frame after it, against
the frame after the view has settled. The step is taken the way an event loop turn
takes it: the camera set, Coin's sensors run (the labels' placement among them), then
one frame drawn.

Claims, per case and step:
  1. the instrument: the label is found in the settled frames before and after the step,
     and the step moved it on the screen (case B; the top row stays put by design);
  2. on the first frame the label is drawn where the settled frame has it, within 1 px.
GT_RENDER_TYPE "Legacy" runs it with Coin alone: the control.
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
DOC = "OnViewLabelsFollow"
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


def labels():
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName("OnViewRoot"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(view().getAuxSceneGraph())
    path = search.getPath()
    if not path:
        return []
    found = coin.SoSearchAction()
    found.setType(coin.SoType.fromName("SoDatumLabel"))
    found.setInterest(coin.SoSearchAction.ALL)
    found.setSearchingAll(True)
    found.apply(path.getTail())
    return [p.getTail() for p in found.getPaths()]


def label_text(node):
    value = node.getField("string").get()
    return (value.getString() if hasattr(value, "getString") else str(value)).strip().strip('"')


def paint_labels():
    """The value's labels magenta -- not the step label (docs/OnViewValueEditing.md 8.9),
    which stands in the top row too: one label measured at a time"""
    for node in labels():
        if not label_text(node).startswith("Step "):
            node.textColor.setValue(1.0, 0.0, 1.0)


def magenta_centroid(img):
    """The centre of the magenta pixels, (x, y) from the image's top left, or None"""
    xs = ys = n = 0
    for y in range(0, img.height()):
        for x in range(0, img.width()):
            c = img.pixel(x, y)
            r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
            if r > 170 and b > 170 and g < 90:
                xs += x
                ys += y
                n += 1
    # a label is hundreds of pixels; a stray few are not one
    return (xs / n, ys / n, n) if n >= 40 else None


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
    paint_labels()
    pump(30)
    return gl_widget().grabFramebuffer()


def steps(case):
    cam = view().getCameraNode()
    shape = "height" if hasattr(cam, "height") else "heightAngle"

    def zoom():
        f = getattr(cam, shape)
        f.setValue(f.getValue() * 0.85)

    def pan():
        from pivy import coin

        rot = cam.orientation.getValue()
        right = rot.multVec(coin.SbVec3f(1, 0, 0))
        size = cam.height.getValue() if shape == "height" else cam.focalDistance.getValue()
        cam.position.setValue(cam.position.getValue() + right * (0.08 * size))

    for name, step in (("zoom", zoom), ("pan", pan)):
        before = magenta_centroid(settled())
        step()
        first = magenta_centroid(one_frame())
        after = magenta_centroid(settled())
        moved = (before is not None and after is not None
                 and abs(after[0] - before[0]) + abs(after[1] - before[1]) > 2)
        check("1. %s, %s: the instrument -- the label found settled, before and after%s"
              % (case, name, "" if case.startswith("A") else ", and moved by the step"),
              before is not None and after is not None and (case.startswith("A") or moved),
              "before %s settled %s" % (before, after))
        if after is not None:
            if first is None:
                check("2. %s, %s: on the first frame the label is where it settles, within "
                      "1 px" % (case, name), False, "not found on the first frame")
            else:
                dx, dy = first[0] - after[0], first[1] - after[1]
                check("2. %s, %s: on the first frame the label is where it settles, within "
                      "1 px" % (case, name), abs(dx) <= 1.0 and abs(dy) <= 1.0,
                      "off by (%.1f, %.1f) px" % (dx, dy))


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
    if handles:
        # Tab makes the first value active, its label beside its handle
        widget = view().graphicsView()
        widget.setFocus()
        pump(3)
        QtTest.QTest.keyPress(widget, Qt.Key_Tab, Qt.NoModifier)
        pump(5)
        target = QtWidgets.QApplication.focusWidget() or widget
        QtTest.QTest.keyRelease(target, Qt.Key_Tab, Qt.NoModifier)
        pump(40)
    paint_labels()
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
        for case, handles in (("A top row", False), ("B beside the handle", True)):
            doc = start_edit(handles)
            note("INFO %s: labels %s" % (case, [label_text(n) for n in labels()]))
            steps(case)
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
