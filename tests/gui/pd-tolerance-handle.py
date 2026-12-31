"""A handle in the view for a sketch based feature's Tolerance (register 1260)

The user: "try add on view edit handle for 'Tolerance' for sketch based features", and
of its first place: "it should always at the side of the subshape and move towards the
center where the subshape will shrink to nothing". It is the Fitting group's Tolerance
(Fit).

A Pad of 100 x 60, in edit:
  - the handle stands at the middle of a long side, the nearest to the centre, the length's
    arrow at the profile's middle as before;
  - pulled 8 mm outwards it sets 8, and stands on the pad's side; the panel's field has the
    value; Inner fit is untouched;
  - 5 typed in the panel: it stands on the side again;
  - pulled inwards the value is negative, and at the last that works it is by the centre,
    where the length's arrow can still be taken, and it can be pulled out again;
  - a step typed for lengths is not its own, it goes by tenths of the zoom's;
  - a value the profile can not take goes back to one that works;
  - with a start offset it is where the pad starts, and turned with a revolution's;
with two outlines it is on the larger one; on a circle at the radius; on a rounded
rectangle at the middle of a long side; on an L at one of its outer sides; on a star, which
has no side with all of it behind, at a tip; a hole does not move it; a Pocket, a Revolution and a Groove have it; one of an open profile has none, and
no value of it in the view.

  scripts/gui-test.sh tests/gui/pd-tolerance-handle.py /tmp/pd-tolerance-handle
"""
import math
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


def middle_of(line, within=None, about=None):
    """The handle's middle on `line`: that between its first pixel and its last;
    `within` as many mm of the line's point, or the one nearest to `about` mm out,
    where another handle is on it"""
    at, out = line
    got, groups = [], []
    for d in [0.5 * k for k in range(-120, 161)]:
        if within is not None and abs(d) > within:
            continue
        x, y = view().getPointOnViewport(at + out * d)
        if dragger_at(x, y, "LinearDraggerContainer"):
            got.append(d)
        elif got:
            groups.append((got[0] + got[-1]) / 2)
            got = []
            if about is None:
                break
    if got:
        groups.append((got[0] + got[-1]) / 2)
    return min(groups, key=lambda d: abs(d - (about or 0))) if groups else None


# How far along its line the last pull() took the pointer, in mm: Qt's points are whole,
# half a mm and more in these views, so it is not quite the travel asked for
MOVED = [0.0]


def pull(line, travel, moves=12, what="Fit"):
    """The handle pulled `travel` mm along `line`; `what` after each move"""
    at, out = line
    feature = FreeCADGui.ActiveDocument.getInEdit().Object
    start = middle_of(line, about=getattr(feature, what).Value)
    if start is None:
        return None
    win = mw().windowHandle()

    def pixel(d):
        return to_window(*view().getPointOnViewport(at + out * d))

    p = first = pixel(start)
    QtTest.QTest.mouseMove(win, p)
    pump(8)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    values = []
    for k in range(1, moves + 1):
        p = pixel(start + travel * k / moves)
        QtTest.QTest.mouseMove(win, p)
        pump(10)
        values.append(round(getattr(feature, what).Value, 6))
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    (x0, y0), (x1, y1) = (view().getPointOnViewport(at + out * d) for d in (0, 100))
    ratio = viewer_widget().devicePixelRatioF()
    x, y = ((x1 - x0) / ratio / 100, (y0 - y1) / ratio / 100)  # points a mm, y down
    MOVED[0] = ((p.x() - first.x()) * x + (p.y() - first.y()) * y) / (x * x + y * y)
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


def tolerance_box(feature, place=0):
    """The panel's Tolerance, the first length of its Fitting group; or that at `place`"""
    for group in mw().findChildren(QtWidgets.QGroupBox):
        if group.isVisible() and group.title() == "Fitting":
            boxes = [w for w in group.findChildren(QtWidgets.QAbstractSpinBox)]
            boxes.sort(key=lambda w: w.mapTo(group, QtCore.QPoint(0, 0)).y())
            return boxes[place] if boxes else None
    return None


def type_in(box, text):
    box.setFocus()
    box.selectAll()
    pump(3)
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Tab)
    pump(80)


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
    sides = [(V(50, 0, 0), V(0, -1, 0)), (V(50, 60, 0), V(0, 1, 0))]
    lines = [e for e in sides if near(middle_of(e), 0, 1.5)]
    if not check("the handle stands at the middle of a long side", lines,
                 [middle_of(e) for e in sides]):
        return
    line = lines[0]

    def side():
        """How far out the pad's side is that the handle is for"""
        box = pad.AddSubShape.BoundBox
        return box.YMax - 60 if line[1].y > 0 else -box.YMin

    values = pull(line, 8)
    check("pulled 8 mm outwards it sets 8", near(pad.Fit.Value, 8, 0.6), values)
    check("and stands on the pad's side",
          near(side(), pad.Fit.Value, 1e-3) and near(middle_of(line), side(), 1.5),
          (middle_of(line), side(), pad.Fit))
    # Two of the moves may be to one point: Qt's are whole, half a mm each here
    check("it goes by tenths of the zoom's step", values == sorted(values)
          and len(set(values)) >= len(values) - 2
          and all(abs(10 * v - round(10 * v)) < 1e-6 for v in values), values)
    box = tolerance_box(pad)
    check("the panel's field has the value",
          box is not None and near(box.property("rawValue"), pad.Fit.Value, 1e-6),
          box and box.property("rawValue"))
    check("Inner fit is untouched", pad.InnerFit.Value == 0, pad.InnerFit)

    type_in(box, "5")
    check("5 typed in the panel is the value", near(pad.Fit.Value, 5, 1e-6), pad.Fit)
    check("and the handle is on the side again",
          near(side(), 5, 1e-3) and near(middle_of(line), 5, 1.5), (middle_of(line), side()))

    type_in(box, "0")
    check("at 0 it is on the outline", near(middle_of(line), 0, 1.5), middle_of(line))
    values = pull(line, -20)
    check("pulled inwards the value is negative and the pad smaller",
          near(pad.Fit.Value, -20, 0.6) and near(side(), pad.Fit.Value, 1e-3), values)
    check("and the handle is on its side", near(middle_of(line), side(), 1.5),
          (middle_of(line), side()))

    # ---- to the centre, where nothing would be left ----
    values = pull(line, -20)
    check("a value the profile can not take goes back to one that works",
          -30 < pad.Fit.Value <= -25 and pad.AddSubShape.Volume > 0
          and near(side(), pad.Fit.Value, 1e-3), (values, pad.Fit))
    check("and not to the same without its sign", all(v < 0 for v in values), values)
    type_in(box, "-29")
    was = pad.Length.Value
    check("by the centre the length's arrow is still to be taken", handle_at(up) is not None
          and near(middle_of(line), -29, 1.5), (handle_at(up), middle_of(line)))
    pull(line, 19)
    check("and the handle: pulled out again from there, the length left alone",
          near(pad.Fit.Value, -10, 0.6) and pad.Length.Value == was, (pad.Fit, pad.Length))

    type_in(box, "0")
    gizmos().SetFloat("LinearDragStep", 5.0)
    pump(20)
    values = pull(line, 8)
    check("a step typed for lengths is not its own",
          near(pad.Fit.Value, 8, 0.6) and len(set(values)) > 5, values)
    gizmos().RemFloat("LinearDragStep")
    type_in(box, "-25")
    values = pull(line, -20, moves=2)
    check("let go at once it stays negative too", -30 < pad.Fit.Value <= -25, (values, pad.Fit))
    type_in(box, "3")
    leave()

    # ---- with a start offset ----
    pad.StartType = "Offset"
    pad.StartOffset = 15
    doc.recompute()
    edit(pad)
    low = pad.AddSubShape.BoundBox.ZMin
    raised = [middle_of((at + V(0, 0, low), out), within=10) for at, out in sides]
    check("with a start offset it is where the pad starts",
          near(low, 15, 1e-3) and any(near(d, 3, 1.5) for d in raised), (low, raised))
    pad.StartOffset = 0
    pad.StartType = "Profile plane"
    pad.Fit = 0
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
    larger = [middle_of((V(70, 100, 0), V(0, -1, 0))), middle_of((V(70, 140, 0), V(0, 1, 0)))]
    check("of two outlines it is on the larger", any(near(d, 0, 1.5) for d in larger),
          (larger, pad2.State))
    leave()

    # ---- other outlines ----
    def rounded(sk):
        x0, y0, x1, y1, r = 0, 300, 60, 330, 5
        lines = [(V(x0 + r, y0, 0), V(x1 - r, y0, 0)), (V(x1, y0 + r, 0), V(x1, y1 - r, 0)),
                 (V(x1 - r, y1, 0), V(x0 + r, y1, 0)), (V(x0, y1 - r, 0), V(x0, y0 + r, 0))]
        sk.addGeometry([Part.LineSegment(a, b) for a, b in lines], False)
        for cx, cy, a in ((x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90),
                          (x0 + r, y0 + r, 180)):
            circle = Part.Circle(V(cx, cy, 0), V(0, 0, 1), r)
            sk.addGeometry(Part.ArcOfCircle(circle, math.radians(a), math.radians(a + 90)), False)

    def ell(sk):
        pts = [V(0, 400, 0), V(60, 400, 0), V(60, 420, 0), V(20, 420, 0), V(20, 450, 0),
               V(0, 450, 0)]
        sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 6]) for i in range(6)], False)

    def holed(sk):
        rectangle(sk, 0, 500, 60, 30)
        sk.addGeometry(Part.Circle(V(10, 515, 0), V(0, 0, 1), 4), False)

    def round_one(sk):
        sk.addGeometry(Part.Circle(V(30, 600, 0), V(0, 0, 1), 20), False)

    def star(sk):
        pts = [V(30, 700, 0) + (12 if i % 2 else 30) * V(math.cos(a), math.sin(a), 0)
               for i, a in ((i, math.radians(90 + 36 * i)) for i in range(10))]
        sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 10]) for i in range(10)], False)

    tips = [V(math.cos(a), math.sin(a), 0) for a in
            (math.radians(90 + 72 * i) for i in range(5))]
    for what, draw, places in (
            ("a rounded rectangle: at the middle of a long side", rounded,
             [(V(30, 300, 0), V(0, -1, 0)), (V(30, 330, 0), V(0, 1, 0))]),
            ("an L: at one of its outer sides", ell,
             [(V(30, 400, 0), V(0, -1, 0)), (V(0, 425, 0), V(-1, 0, 0))]),
            ("a profile with a hole: on its outer outline", holed,
             [(V(30, 500, 0), V(0, -1, 0)), (V(30, 530, 0), V(0, 1, 0))]),
            ("a star: at a tip", star, [(V(30, 700, 0) + 30 * way, way) for way in tips]),
            ("a circle: at the radius", round_one, None)):
        sk = body.newObject("Sketcher::SketchObject", "Outline")
        draw(sk)
        f = body.newObject("PartDesign::Pad", "OutlinePad")
        f.Profile = sk
        f.Length = 6
        doc.recompute()
        edit(f)
        if places is None:
            ways = [V(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
                    for a in range(0, 360, 5)]
            places = [(V(30, 600, 0) + 20 * way, way) for way in ways]
        found = [d for d in (middle_of(p, about=0) for p in places) if near(d, 0, 1.5)]
        check(what, found, (found, f.State))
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
        places = [middle_of((V(25, 10, 0), V(0, -1, 0))), middle_of((V(25, 30, 0), V(0, 1, 0)))]
        check("a %s has it" % kind, any(near(d, 0, 1.5) for d in places), (places, f.State))
        leave()
        if kind == "Revolution":
            f.StartType = "Offset"
            f.StartOffset = 40
            doc.recompute()
            edit(f)
            places = []
            for turned in (40, -40):
                r = FreeCAD.Rotation(V(0, 1, 0), turned)
                places += [middle_of((r.multVec(V(25, 10, 0)), V(0, -1, 0))),
                           middle_of((r.multVec(V(25, 30, 0)), V(0, 1, 0)))]
            check("with a start offset of an angle it is turned with it",
                  any(near(d, 0, 1.5) for d in places), (places, f.State))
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


def start(run=run):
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


# pd-tolerance-join-type.py and pd-inner-tolerance-handle.py take what is above for its own run
if "HELPERS_ONLY" not in globals():
    QtCore.QTimer.singleShot(1500, start)
