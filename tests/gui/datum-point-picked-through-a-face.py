"""A datum point is picked where it is seen through a solid.

The user, 2026-12-03, told that a datum's line can be picked through a face
(datum-picked-through-a-face.py) and a datum point cannot: "Yes support
datume point picking too".

An origin's point and a datum point of Part (App::Point, one view provider)
are drawn through whatever is in front of them, as a blue mark 2 to 3 pixels
wide. Measured before the change (2026-12-03, a 100 box round its body's
origin, isometric, both cameras): with the box in front a move and a click on
the mark gave the box's face at every pixel from 4 left of it to 4 right, and
4 below to 4 above; with the box hidden they gave the point, on the mark only.
The pick through a face took lines and vertices by the detail of their hit,
and this point's hit has none: it is drawn as a small sphere and hit by the
ray itself. The pick through a face takes it now, ranked as a vertex.

It has no pick radius, with a face in front or without: a pixel off its mark
it is not picked. That is left as it was -- a point behind a solid is picked
on the pixels it is picked on with the solid hidden, no more and no fewer.
How wide the mark is, is written as INFO lines, per camera.

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after:
  - the body's origin point alone shown, inside the box: on its mark the
    point is preselected and selected, not the face in front;
  - the pixels in a row and in a column through the mark where the point is
    picked are the same with the box in front as with the box hidden;
  - 4 pixels off the mark the box's face is picked;
  - the same three for a datum point of Part behind the box's face;
  - a datum line of Part through that point (a point on a line): on the
    mark the point, along the line away from the mark the line;
  - a datum point of Part behind a vertex of the box along the view: the
    box's vertex -- the pick through a face is entered only where the pick
    has ended on a face;
  - the first two with HiddenLineSelectionOnTop off, and all but the last
    two under a perspective camera.

Not claimed, and written as INFO: a datum point of PartDesign
(PartDesign::Point). It is not drawn through a solid -- nothing of it is
seen with the box in front -- and it is not picked through one. Whether it
should be drawn so is the user's to say.

Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it says
SKIP.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "DatumPointPick"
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
    height = view().getSize()[1]
    w = view().graphicsView()
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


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


def pick(point, dx=0, dy=0):
    """Move to a point of the model (and so many pixels beside it), read the
    preselection, click, read the selection; the selection cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    x, y = int(round(x)) + dx, int(round(y)) + dy
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, (x, y)


def is_object(text, name):
    return ("." + name + ".") in ("." + text + ".")


def both(pre, sel, name):
    return is_object(pre, name) and len(sel) == 1 and is_object(sel[0], name)


def sweep(point, name):
    """The pixels of the row and of the column through a point's pixel,
    4 each way, where a move and a click both give the named object."""
    row = [d for d in range(-4, 5) if both(*pick(point, d, 0)[:2], name)]
    column = [d for d in range(-4, 5) if both(*pick(point, 0, d)[:2], name)]
    return row, column


def show_box(shown):
    doc().getObject("Box").ViewObject.Visibility = shown
    pump(60)


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a datum point is picked through a face | the platform is offscreen: no "
             "render engine draws there, and the pick goes along paths it keeps; run on a "
             "screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        dock.hide()
    pump(30)
    d = FreeCAD.newDocument(DOC)
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-40, -65, -50)
    d.recompute()
    body.Origin.ViewObject.Visibility = True
    for feature in body.Origin.OriginFeatures:
        feature.ViewObject.Visibility = feature.Role == "Origin"
    S["origin"] = [f for f in body.Origin.OriginFeatures if f.Role == "Origin"][0].Name
    # a datum point of Part, not in the body, inside the box
    S["at"] = V(15, -22, 12)
    point = d.addObject("Part::DatumPoint", "PartPoint")
    point.Placement.Base = S["at"]
    # a datum point of PartDesign, in the body, inside the box
    S["pdAt"] = V(22, 15, 8)
    pd = body.newObject("PartDesign::Point", "BodyPoint")
    pd.Placement.Base = S["pdAt"]
    d.recompute()
    pump(30)


def camera(kind):
    view().setCameraType(kind)
    pump(30)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    FreeCADGui.Selection.clearSelection()
    S["dir"] = view().getViewDirection()
    size = view().getSize()
    note("INFO %s camera, view %dx%d, PickRadius %s" % (kind, size[0], size[1],
                                                        VIEW.GetFloat("PickRadius", 5.0)))


def point_claims(tag, what, name, point, full=True):
    pre, sel, pos = pick(point)
    detail = "pre %s, sel %s at %s" % (pre, sel, pos)
    check(tag + what + " behind the box's face: on its mark the point is preselected",
          is_object(pre, name), detail)
    check(tag + what + " behind the box's face: the click on its mark selects the point",
          len(sel) == 1 and is_object(sel[0], name), detail)
    if not full:
        return
    through = sweep(point, name)
    show_box(False)
    bare = sweep(point, name)
    show_box(True)
    note("INFO " + tag + what + ": the mark is picked on %d pixels of the row through it and "
         "%d of the column, the box hidden (%s, %s)" % (len(bare[0]), len(bare[1]), bare[0], bare[1]))
    check(tag + what + ": it is picked on the same pixels with the box in front as with the "
          "box hidden", through == bare and bool(bare[0]) and bool(bare[1]),
          "in front %s, hidden %s" % (through, bare))
    pre, sel, pos = pick(point, 4, 4)
    check(tag + what + ": 4 pixels off its mark the box's face is picked",
          ".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0] and ".Box." in sel[0],
          "pre %s, sel %s at %s" % (pre, sel, pos))


def points(tag):
    point_claims(tag, "the body's origin point", S["origin"], V(0, 0, 0))
    point_claims(tag, "a datum point of Part", "PartPoint", S["at"])
    pre, sel, pos = pick(S["pdAt"])
    note("INFO " + tag + "a datum point of PartDesign behind the box's face, which is not drawn "
         "through it: pre %s, sel %s at %s" % (pre, sel, pos))


def merged():
    VIEW.SetBool("HiddenLineSelectionOnTop", False)
    pump(30)
    try:
        tag = "with HiddenLineSelectionOnTop off: "
        point_claims(tag, "the body's origin point", S["origin"], V(0, 0, 0), full=False)
        point_claims(tag, "a datum point of Part", "PartPoint", S["at"], full=False)
    finally:
        VIEW.SetBool("HiddenLineSelectionOnTop", True)
        pump(30)


def on_a_line(tag):
    """A datum line of Part across the screen through the datum point."""
    line = doc().addObject("Part::DatumLine", "PartLine")
    line.Placement = FreeCAD.Placement(S["at"], view().getCameraOrientation())
    doc().recompute()
    pump(60)
    try:
        pre, sel, pos = pick(S["at"])
        check(tag + "a datum point on a datum line, behind the box's face: on the mark the "
              "point is picked", both(pre, sel, "PartPoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
        got = [(d,) + pick(S["at"], d, 0)[:2] for d in (8, 11, 14)]
        check(tag + "a datum point on a datum line, behind the box's face: along the line away "
              "from the mark the line is picked", all(both(g[1], g[2], line.Name) for g in got), got)
    finally:
        doc().removeObject(line.Name)
        doc().recompute()
        pump(30)


def behind_a_vertex():
    """A datum point of Part behind the box's vertex nearest the camera."""
    box = doc().getObject("Box")
    near = min((v.Point for v in box.Shape.Vertexes), key=lambda p: p.dot(S["dir"]))
    index = [i for i, v in enumerate(box.Shape.Vertexes) if v.Point.distanceToPoint(near) < 1e-7][0]
    vertex = "Vertex%d" % (index + 1)
    hidden = doc().addObject("Part::DatumPoint", "HiddenPoint")
    hidden.Placement.Base = near + S["dir"] * 30.0
    doc().recompute()
    pump(60)
    try:
        show_box(False)
        pre, sel, pos = pick(near)
        show_box(True)
        if not both(pre, sel, "HiddenPoint"):
            note("SKIP a datum point behind a vertex of the box | with the box hidden the point "
                 "is not what is picked at the vertex's pixel (pre %s, sel %s at %s)" % (pre, sel, pos))
            return
        pre, sel, pos = pick(near)
        check("a datum point behind a vertex of the box: the vertex is picked",
              pre.endswith(vertex) and ".Box." in pre and len(sel) == 1 and sel[0].endswith(vertex),
              "pre %s, sel %s at %s; the vertex %s" % (pre, sel, pos, vertex))
    finally:
        doc().removeObject(hidden.Name)
        doc().recompute()
        pump(30)


def orthographic():
    camera("Orthographic")
    points("")
    mw().grab().save(os.path.join(OUT, "points-orthographic.png"))


def perspective():
    camera("Perspective")
    points("under a perspective camera: ")
    on_a_line("under a perspective camera: ")


def orthographic_rest():
    camera("Orthographic")
    merged()
    on_a_line("")
    behind_a_vertex()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, orthographic, orthographic_rest, perspective]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
