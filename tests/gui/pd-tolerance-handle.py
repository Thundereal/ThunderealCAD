"""A handle in the view for a sketch based feature's Tolerance (register 1260)

The user: "try add on view edit handle for 'Tolerance' for sketch based features". It
is the Fitting group's Tolerance (Fit), a tenth of a millimetre on a part of a
hundred, so the handle is geared: it travels ten, a hundred or a thousand times the
value, by the profile's size, and less where it would stand far off the part.

A Pad of 100 x 60, in edit:
  - the handle stands on the outline, at the middle of an end's edge, the length's
    arrow at the profile's middle as before;
  - pulled 40 mm outwards it sets 0.4, the pad is 100.8 long; it stays where it was let
    go, and the panel's field has the value; Inner fit is untouched;
  - 2 typed in the panel: it stands 20 mm out, a tenth of the gear;
  - from 0 pulled inwards: a negative value, the pad smaller;
  - a step typed for lengths is not its own;
  - a value the profile can not take goes back to one that works;
with two outlines it is on the larger one; a Pocket, a Revolution and a Groove have it;
one of an open profile has none, and no value of it in the view.

  scripts/gui-test.sh tests/gui/pd-tolerance-handle.py /tmp/pd-tolerance-handle
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GIZMOS = "User parameter:BaseApp/Preferences/Gui/Gizmos"
V = FreeCAD.Vector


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.ActiveDocument.ActiveView


def viewer_widget():
    return view().graphicsView()


def gizmos():
    return FreeCAD.ParamGet(GIZMOS)


def to_window(x, y):
    """A pixel of the view, y up, in the main window's coordinates: Qt's units,
    of which one is two pixels on a screen of twice the resolution"""
    width, height = view().getSize()
    w = viewer_widget()
    ratio = w.devicePixelRatioF()
    local = QtCore.QPoint(int(round(x / ratio)), int(round((height - 1 - y) / ratio)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def dragger_at(x, y, kind):
    from pivy import coin

    rm = view().getViewer().getSoRenderManager()
    a = coin.SoRayPickAction(rm.getViewportRegion())
    a.setPoint(coin.SbVec2s(int(x), int(y)))
    a.setRadius(1)
    a.apply(rm.getSceneGraph())
    picked = a.getPickedPoint()
    if picked is None:
        return False
    path = picked.getPath()
    return any(path.getNode(i).getTypeId().getName().getString().endswith(kind)
               for i in range(path.getLength()))


def handle_at(line):
    """How far out along `line` (a point, a direction) the handle's pixel is, or None"""
    at, out = line
    for d in [0.5 * k for k in range(-120, 161)]:
        x, y = view().getPointOnViewport(at + out * d)
        if dragger_at(x, y, "LinearDraggerContainer"):
            return d
    return None


def middle_of(line):
    """The handle's middle on `line`: that between its first pixel and its last"""
    at, out = line
    got = []
    for d in [0.5 * k for k in range(-120, 161)]:
        x, y = view().getPointOnViewport(at + out * d)
        if dragger_at(x, y, "LinearDraggerContainer"):
            got.append(d)
        elif got:
            break
    return (got[0] + got[-1]) / 2 if got else None


def pull(line, travel, moves=12):
    """The handle pulled `travel` mm along `line`; Fit after each move"""
    at, out = line
    start = middle_of(line)
    if start is None:
        return None
    win = mw().windowHandle()

    def pixel(d):
        return to_window(*view().getPointOnViewport(at + out * d))

    p = pixel(start)
    QtTest.QTest.mouseMove(win, p)
    pump(8)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    values = []
    feature = FreeCADGui.ActiveDocument.getInEdit().Object
    for k in range(1, moves + 1):
        p = pixel(start + travel * k / moves)
        QtTest.QTest.mouseMove(win, p)
        pump(10)
        values.append(round(feature.Fit.Value, 6))
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(80)
    QtTest.QTest.mouseMove(win, to_window(5, 5))
    pump(20)
    return values


def rectangle(sketch, x, y, w, h, closed=True):
    pts = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
    sketch.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4])
                        for i in range(4 if closed else 3)], False)


def edit(feature):
    FreeCADGui.ActiveDocument.setEdit(feature)
    pump(40)
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(30)
    cam = view().getCameraNode()
    cam.height.setValue(cam.height.getValue() * 1.6)
    pump(50)


def leave():
    FreeCADGui.ActiveDocument.resetEdit()
    pump(40)


def tolerance_box(feature):
    """The panel's Tolerance: the first length of its Fitting group"""
    for group in mw().findChildren(QtWidgets.QGroupBox):
        if group.isVisible() and group.title() == "Fitting":
            boxes = [w for w in group.findChildren(QtWidgets.QAbstractSpinBox)]
            boxes.sort(key=lambda w: w.mapTo(group, QtCore.QPoint(0, 0)).y())
            return boxes[0] if boxes else None
    return None


def type_in(box, text):
    box.setFocus()
    box.selectAll()
    pump(3)
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Tab)
    pump(80)


def long(feature):
    """The feature's length along X as the edit previews it: its Shape waits for the end"""
    return feature.AddSubShape.BoundBox.XLength


def near(a, b, by):
    return a is not None and abs(a - b) <= by


def run():
    doc = FreeCAD.newDocument("Tolerance")
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    view().setCameraType("Orthographic")
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    rectangle(sk, 0, 0, 100, 60)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 20
    doc.recompute()
    edit(pad)
    up = (V(50, 30, 0), V(0, 0, 1))
    check("the length's arrow is at the profile's middle", handle_at(up) is not None,
          handle_at(up))
    ends = [(V(100, 30, 0), V(1, 0, 0)), (V(0, 30, 0), V(-1, 0, 0))]
    # the outline's place without the way the handle came to look: near 0 is on it
    lines = [e for e in ends if near(middle_of(e), 0, 3)]
    if not check("the handle stands on the outline, at the middle of an end", lines,
                 [middle_of(e) for e in ends]):
        return
    line = lines[0]

    values = pull(line, 40)
    check("pulled 40 mm outwards it sets 0.4", near(pad.Fit.Value, 0.4, 0.05), values)
    check("the pad grew by it on each side",
          near(long(pad), 100 + 2 * pad.Fit.Value, 1e-3)
          and pad.Fit.Value > 0, (long(pad), pad.Fit.Value))
    check("it stays where it was let go", near(middle_of(line), 40, 4), middle_of(line))
    box = tolerance_box(pad)
    check("the panel's field has the value",
          box is not None and near(box.property("rawValue"), pad.Fit.Value, 1e-6),
          box and box.property("rawValue"))
    check("Inner fit is untouched", pad.InnerFit.Value == 0, pad.InnerFit)

    type_in(box, "2")
    check("2 typed in the panel is the value", near(pad.Fit.Value, 2, 1e-6), pad.Fit)
    check("and the handle stands 20 mm out, not 200", near(middle_of(line), 20, 3),
          middle_of(line))

    type_in(box, "0")
    check("at 0 it is on the outline again", near(middle_of(line), 0, 3), middle_of(line))
    values = pull(line, -30)
    check("pulled inwards the value is negative and the pad smaller",
          near(pad.Fit.Value, -0.3, 0.05)
          and near(long(pad), 100 + 2 * pad.Fit.Value, 1e-3), values)

    type_in(box, "0")
    gizmos().SetFloat("LinearDragStep", 5.0)
    pump(20)
    values = pull(line, 40)
    check("a step typed for lengths is not its own", near(pad.Fit.Value, 0.4, 0.05), values)
    gizmos().RemFloat("LinearDragStep")

    type_in(box, "-25")
    values = pull(line, -20)
    check("a value the profile can not take goes back to one that works",
          -30 < pad.Fit.Value <= -25 and near(long(pad), 100 + 2 * pad.Fit.Value, 1e-3),
          (values, pad.Fit, long(pad)))
    check("and not to the same without its sign", all(v < 0 for v in values), values)
    type_in(box, "-25")
    values = pull(line, -20, moves=2)
    check("let go at once it stays negative too", -30 < pad.Fit.Value <= -25, (values, pad.Fit))
    type_in(box, "0")
    leave()

    # ---- two outlines ----
    two = body.newObject("Sketcher::SketchObject", "Two")
    rectangle(two, 0, 100, 20, 20)
    rectangle(two, 40, 100, 60, 40)
    pad2 = body.newObject("PartDesign::Pad", "Pad2")
    pad2.Profile = two
    pad2.Length = 10
    doc.recompute()
    edit(pad2)
    larger = [middle_of((V(100, 120, 0), V(1, 0, 0))), middle_of((V(40, 120, 0), V(-1, 0, 0)))]
    check("of two outlines it is on the larger", any(near(d, 0, 3) for d in larger),
          (larger, pad2.State))
    leave()

    # ---- the other three ----
    for kind in ("Pocket", "Revolution", "Groove"):
        sk = body.newObject("Sketcher::SketchObject", "For" + kind)
        rectangle(sk, 10, 10, 30, 20)
        f = body.newObject("PartDesign::" + kind, kind)
        f.Profile = sk
        if kind == "Pocket":
            f.Length = 5
            f.Reversed = True
        else:
            f.ReferenceAxis = (sk, ["V_Axis"])
            f.Angle = 90
        doc.recompute()
        edit(f)
        # the larger side's ends: the middles of the short edges
        places = [middle_of((V(40, 20, 0), V(1, 0, 0))), middle_of((V(10, 20, 0), V(-1, 0, 0)))]
        check("a %s has it" % kind, any(near(d, 0, 3) for d in places), (places, f.State))
        leave()

    # ---- an open profile ----
    sk = body.newObject("Sketcher::SketchObject", "Open")
    rectangle(sk, 10, 200, 30, 20, closed=False)
    f = body.newObject("PartDesign::Revolution", "OpenRevolution")
    f.Profile = sk
    f.ReferenceAxis = (sk, ["V_Axis"])
    f.Angle = 90
    doc.recompute()
    edit(f)
    places = [handle_at((V(40, 210, 0), V(1, 0, 0))), handle_at((V(10, 210, 0), V(-1, 0, 0))),
              handle_at((V(25, 200, 0), V(0, -1, 0)))]
    check("an open profile has none", places == [None] * 3, (places, f.State))
    leave()


def start():
    try:
        mw().showNormal()
        mw().resize(1200, 850)
        pump(20)
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        try:
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
        finally:
            note("DONE")
            QtCore.QTimer.singleShot(500, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
