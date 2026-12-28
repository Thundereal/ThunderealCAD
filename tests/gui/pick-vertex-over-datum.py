"""A vertex is picked where a datum's line starts at it or passes in front.

The Mac mini and occt measured it (fcad-fb 2026-12-02): a PartDesign LCS
attached to a box's vertex starts its axes a gap away from it, a gap drawn at
a fixed screen size; within the pick radius of the vertex the axes are nearer
the camera, and on a short view the pick at the vertex took the LCS. The
selection keeps the nearest hit of a body and lets a vertex take the pick from
it only within 0.2 (squared, so 0.447 units) of it: on a 10 mm box the axis
starts 0.27 units away and the vertex won, on a 100 mm box 2.6 away and the
LCS won -- in a 300 px view; from about 340 px the axes are outside the
radius. An origin's axes and planes' borders took the corner of a box on the
origin the same way.

A datum's lines give way to a vertex now: within the pick radius the vertex
takes the pick from a datum line if the pick without the datums' lines is
that vertex; if it is anything else -- a face in front of the vertex, a
model's edge, nothing -- the line keeps it.

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after:
  - 100 box, LCS on its nearest vertex, a 300 px view: the vertex, both;
  - the same with HiddenLineSelectionOnTop off (the pick that merges hit by
    hit, SoFCRayPickAction::afterPick, not postProcessPickedList);
  - the LCS's X axis away from the vertex: still the LCS;
  - a 10 box (the control, the vertex before as well) and a 440 px view
    (the axes outside the radius): the vertex;
  - a datum line, PartDesign's and Part's, in front of the vertex: the
    vertex;
  - the body's origin shown, the box's corner on it: the vertex;
  - an LCS outside the body on the vertex (another object in the pick):
    the vertex;
  - a datum line in front of a face with another body's vertex hidden
    behind that face within the radius: the line; and a datum line over
    empty space: the line.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point, view_ratio, view_widget  # noqa: E402

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "PickVertexDatum"
V = FreeCAD.Vector
S = {}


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


def doc():
    return FreeCAD.getDocument(DOC)


def to_window(x, y):
    return mw().mapFromGlobal(view_widget(view()).mapToGlobal(view_point(view(), x, y)))


def move(x, y):
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(x + 40, y + 40))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x + 1, y))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x, y))
    pump(30)


def click(x, y):
    win = mw().windowHandle()
    p = to_window(x, y)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(10)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(60)


def preselection():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def selection():
    return ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


def pick(point):
    """Move to a point of the model, read the preselection, click, read the
    selection; the selection cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, (int(x), int(y))


def is_vertex(text, box, vertex):
    # "Body.Box.Vertex5" preselected; "Body.Box.;FrontRT.Vertex5" selected
    return ("." + box + ".") in ("." + text) and text.endswith(vertex)


def claim_vertex(name, point, box, vertex):
    pre, sel, pos = pick(point)
    size = view().getSize()
    detail = "pre %s, sel %s at %s, view %dx%d" % (pre, sel, pos, size[0], size[1])
    check(name + ": the vertex is preselected", is_vertex(pre, box, vertex), detail)
    check(name + ": the click selects the vertex",
          len(sel) == 1 and is_vertex(sel[0], box, vertex), detail)


def set_view_height(target):
    for _ in range(8):
        h = view().getSize()[1]
        if abs(h - target) <= 1:
            break
        g = mw().geometry()
        mw().setGeometry(QtCore.QRect(g.x(), g.y(), g.width(), g.height() + (target - h)))
        pump(40)
    view().viewIsometric()
    view().fitAll()
    pump(60)
    return view().getSize()[1]


def vertex_name(shape, point):
    for i, v in enumerate(shape.Vertexes):
        if v.Point.distanceToPoint(point) < 1e-7:
            return "Vertex%d" % (i + 1)
    raise RuntimeError("no vertex at %s" % point)


def box_size(edge):
    box = S["box"]
    box.Length = box.Width = box.Height = edge
    doc().recompute()
    pump(20)


def start():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    d = FreeCAD.newDocument(DOC)
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    S["body"], S["box"] = body, box
    box_size(100)
    view().setCameraType("Orthographic")
    view().viewIsometric()
    pump(30)
    # the vertex nearest the camera: the LCS's axes leave it towards the camera
    direction = view().getViewDirection()
    S["dir"] = direction
    S["near"] = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(direction))
    S["nearName"] = vertex_name(box.Shape, S["near"])
    note("INFO view direction %s, the nearest vertex %s %s; PickRadius %s"
         % (direction, S["nearName"], S["near"], VIEW.GetFloat("PickRadius", 5.0)))


def scale(point):
    """The nearest vertex's point at the box's current size."""
    edge = S["box"].Length.Value
    return V(point.x / 100.0 * edge, point.y / 100.0 * edge, point.z / 100.0 * edge)


def lcs_cases():
    body, box = S["body"], S["box"]
    lcs = body.newObject("PartDesign::CoordinateSystem", "LCS")
    lcs.AttachmentSupport = [(box, S["nearName"])]
    lcs.MapMode = "Translate"
    doc().recompute()
    S["lcs"] = lcs
    h = set_view_height(300)
    claim_vertex("100 box, an LCS on its vertex, a %d px view" % h, S["near"], "Box", S["nearName"])

    VIEW.SetBool("HiddenLineSelectionOnTop", False)
    pump(10)
    try:
        claim_vertex("the same with HiddenLineSelectionOnTop off", S["near"], "Box", S["nearName"])
    finally:
        VIEW.SetBool("HiddenLineSelectionOnTop", True)
        pump(10)

    # the LCS's X axis away from the vertex: a point along it where a plain
    # ray pick (screen pixels, y down) meets the LCS first -- the box's face
    # lies behind it -- more than twice the pick radius from the vertex
    # (viewport pixels, y up)
    x0, y0 = view().getPointOnViewport(S["near"])
    spot = None
    found = []
    for t in range(1, 60):
        point = S["near"] + V(t, 0, 0)
        x, y = view().getPointOnViewport(point)
        d = ((x - x0) ** 2 + (y - y0) ** 2) ** 0.5
        if d < 12 * view_ratio(view()):
            continue
        sx, sy = view().getPointOnScreen(point)
        hits = view().getObjectsInfo((int(round(sx)), int(round(sy))), 1.0) or []
        found.append((t, int(d), [h.get("Object") for h in hits[:2]]))
        if hits and hits[0].get("Object") == lcs.Name:
            spot = (x, y, d)
            break
    if check("the LCS's X axis is found away from the vertex", spot is not None, found[:6]):
        x, y, d = spot
        FreeCADGui.Selection.clearSelection()
        move(x, y)
        pre = preselection()
        click(x, y)
        sel = selection()
        FreeCADGui.Selection.clearSelection()
        detail = "pre %s, sel %s, %d px from the vertex" % (pre, sel, d)
        check("away from the vertex the axis is preselected", (".%s." % lcs.Name) in ("." + pre + "."), detail)
        check("away from the vertex the click selects the axis",
              len(sel) == 1 and (".%s." % lcs.Name) in ("." + sel[0] + "."), detail)

    h = set_view_height(440)
    claim_vertex("100 box, an LCS on its vertex, a %d px view (the axes outside the radius)" % h,
                 S["near"], "Box", S["nearName"])
    box_size(10)
    set_view_height(300)
    claim_vertex("10 box, an LCS on its vertex, a 300 px view (the control)",
                 scale(S["near"]), "Box", S["nearName"])
    box_size(100)
    set_view_height(300)
    doc().removeObject(lcs.Name)
    doc().recompute()
    pump(20)


def line_through(cls, name, point, toward=20.0, body=None):
    """A datum line across the screen through a point's pixel, `toward` units
    nearer the camera than the point. The camera's orientation turns x to the
    screen's right; Part's line runs along its x, PartDesign's along its z."""
    if body is not None:
        line = body.newObject(cls, name)
        line.MapMode = "Deactivated"
    else:
        line = doc().addObject(cls, name)
    rotation = view().getCameraOrientation()
    if cls.startswith("PartDesign::"):
        rotation = rotation.multiply(FreeCAD.Rotation(V(0, 1, 0), 90))
    line.Placement = FreeCAD.Placement(point - S["dir"] * toward, rotation)
    doc().recompute()
    pump(20)
    return line


def datum_line_cases():
    set_view_height(300)
    for cls, body in (("PartDesign::Line", S["body"]), ("Part::DatumLine", None)):
        line = line_through(cls, "DLine", S["near"], body=body)
        claim_vertex("%s in front of the vertex" % cls, S["near"], "Box", S["nearName"])
        doc().removeObject(line.Name)
        doc().recompute()
        pump(20)


def origin_case():
    set_view_height(300)
    body, box = S["body"], S["box"]
    body.Origin.ViewObject.Visibility = True
    for feature in body.Origin.OriginFeatures:
        feature.ViewObject.Visibility = True
    pump(20)
    corner = V(0, 0, 0)
    claim_vertex("the body's origin shown, the box's corner on it", corner, "Box",
                 vertex_name(box.Shape, corner))
    body.Origin.ViewObject.Visibility = False
    pump(20)


def outside_lcs_case():
    """An LCS that is not the body's: another object in the pick, which the
    vertex never took the pick from."""
    set_view_height(300)
    body = S["body"]
    lcs = doc().addObject("PartDesign::CoordinateSystem", "OutLCS")
    lcs.AttachmentSupport = [(body, S["nearName"])]
    lcs.MapMode = "Translate"
    doc().recompute()
    pump(20)
    check("the LCS is outside the body", body.getParentGeoFeatureGroup() is None
          and lcs not in body.Group and lcs.ViewObject.Visibility,
          "%s at %s" % (lcs.Name, lcs.Placement.Base))
    claim_vertex("an LCS outside the body on the vertex", S["near"], "Box", S["nearName"])
    doc().removeObject(lcs.Name)
    doc().recompute()
    pump(20)


def face_and_empty_cases():
    set_view_height(300)
    box = S["box"]
    # the top face's centre, and a point behind it along the view, past the
    # box: the corner of another body's box there is hidden by the top face
    top = V(50, 50, 100)
    d = S["dir"]
    t = 0.0
    while box.Shape.isInside(top + d * (t + 1.0), 1e-6, True):
        t += 1.0
    hidden = top + d * (t + 30.0)
    body2 = doc().addObject("PartDesign::Body", "Body2")
    box2 = body2.newObject("PartDesign::AdditiveBox", "Box2")
    box2.Length = box2.Width = box2.Height = 10
    box2.Placement.Base = hidden
    doc().recompute()
    line = line_through("Part::DatumLine", "FrontLine", top)
    pre, sel, pos = pick(hidden)
    detail = "pre %s, sel %s at %s; the hidden corner %s" % (pre, sel, pos, hidden)
    check("a datum line in front of a face, a hidden vertex behind it: the line is preselected",
          pre.startswith(line.Name + "."), detail)
    check("a datum line in front of a face, a hidden vertex behind it: the click selects the line",
          len(sel) == 1 and sel[0].startswith(line.Name + "."), detail)
    doc().removeObject(line.Name)
    body2.removeObjectsFromDocument()
    doc().removeObject(body2.Name)
    doc().recompute()
    # over empty space: left of the box's leftmost vertex on the screen
    right = view().getCameraOrientation().multVec(V(1, 0, 0))
    empty = V(0, 0, 100) - right * 30
    line = line_through("Part::DatumLine", "EmptyLine", empty)
    pre, sel, pos = pick(empty)
    detail = "pre %s, sel %s at %s" % (pre, sel, pos)
    check("a datum line over empty space: the line is preselected", pre.startswith(line.Name + "."), detail)
    check("a datum line over empty space: the click selects the line",
          len(sel) == 1 and sel[0].startswith(line.Name + "."), detail)
    doc().removeObject(line.Name)
    doc().recompute()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, lcs_cases, datum_line_cases, origin_case, outside_lcs_case, face_and_empty_cases]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
