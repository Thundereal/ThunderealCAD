"""A part's face that is turned away does not show past the face that hides it (1722).

Faces are pushed back a little in depth, the more the steeper they stand, so that
the edges drawn on them stay in front. At the outline of a round part the wall
stands steepest and the face under the part does not: the wall was pushed behind
it, and the face nobody can see came out as a thin crescent at the foot.

Claims:
  - the bottom of standing cylinders, painted red, shows from no side, without
    edge lines and with them, in Realistic and in Classic; also of cylinders
    that are drawn together because they are alike;
  - the same of mirrored ones, by Part Mirroring and by a link with a negative
    scale, in both projections;
  - a single face turned the other way round, close in front of another one in a
    scene of great depth, still hides it: only closed parts are treated so;
  - a box cut open shows its far wall from inside, not the block behind that.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
V = App.Vector


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def count(view, name):
    """How many pixels are red, green and blue, by their hue"""
    turn(1.0)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    seen = {"red": 0, "green": 0, "blue": 0}
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            most = max(r, g, b)
            if most < 60:
                continue
            if r == most and max(g, b) < 0.6 * r:
                seen["red"] += 1
            elif g == most and max(r, b) < 0.6 * g:
                seen["green"] += 1
            elif b == most and max(r, g) < 0.6 * b:
                seen["blue"] += 1
    return seen


def thing(doc, name, shape, color):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    doc.recompute()
    obj.ViewObject.ShapeColor = color
    return obj


def new_view(name):
    doc = App.newDocument(name)
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.setAxisCross(False)
    view.setAnimationEnabled(False)
    return doc, view


def quiet(view):
    """The same picture in every frame, and no colour but the parts' own"""
    view.Render_TemporalAccum = False
    view.RenderShadow_ShowGround = False
    view.Render_PBREnvBackground = False


def feet():
    doc, view = new_view("Feet")
    for i in range(3):
        rod = thing(doc, "Rod%d" % i, Part.makeCylinder(9, 20), (0.0, 0.0, 1.0))
        rod.Placement.Base = V(30 * i, -30 * i, 0)
        colors = []
        for face in rod.Shape.Faces:
            under = face.CenterOfMass.z < 1
            colors.append((1.0, 0.0, 0.0) if under else (0.0, 0.0, 1.0))
        rod.ViewObject.DiffuseColor = colors
    # one that is like no other, so drawn by itself
    lone = thing(doc, "Lone", Part.makeCylinder(12, 25), (0.0, 0.0, 1.0))
    lone.Placement.Base = V(0, -45, 0)
    lone.ViewObject.DiffuseColor = [
        (1.0, 0.0, 0.0) if f.CenterOfMass.z < 1 else (0.0, 0.0, 1.0) for f in lone.Shape.Faces
    ]
    Gui.Selection.clearSelection()
    view.viewIsometric()
    view.fitAll()
    first = view.getCameraOrientation()
    for look in ("Realistic", "Classic"):
        view.ShadingType = look
        quiet(view)
        for lines in (False, True):
            view.Render_EdgeLines = lines
            for angle in (0, 90):
                view.setCameraOrientation(App.Rotation(V(0, 0, 1), angle).multiply(first))
                view.fitAll()
                words = "with" if lines else "without"
                seen = count(view, "feet-%s-%s-%d" % (look, words, angle))
                check(
                    "%s, %s edge lines, turned %d: no face shows that is turned away"
                    % (look, words, angle),
                    seen["red"] == 0 and seen["blue"] > 40000,
                    seen,
                )
    # the count does find the face where it can be seen
    view.viewBottom()
    view.fitAll()
    seen = count(view, "feet-from-below")
    check("from below it shows", seen["red"] > 5000, seen)


def under_is_red(shape):
    return [(1.0, 0.0, 0.0) if f.CenterOfMass.z < 1 else (0.0, 0.0, 1.0) for f in shape.Faces]


def mirrored():
    doc, view = new_view("Mirrored")
    rod = thing(doc, "Rod", Part.makeCylinder(9, 20), (0.0, 0.0, 1.0))
    rod.ViewObject.DiffuseColor = under_is_red(rod.Shape)
    other = doc.addObject("Part::Mirroring", "Mirror")
    other.Source = rod
    other.Base = V(15, 0, 0)
    other.Normal = V(1, 0, 0)
    doc.recompute()
    rod.ViewObject.show()
    other.ViewObject.DiffuseColor = under_is_red(other.Shape)
    for scale, place in ((V(-1, 1, 1), V(0, -35, 0)), (V(1, -1, 1), V(30, -35, 0))):
        link = doc.addObject("App::Link", "Linked")
        link.LinkedObject = rod
        link.ScaleVector = scale
        link.Placement.Base = place
    doc.recompute()
    Gui.Selection.clearSelection()
    view.ShadingType = "Classic"
    quiet(view)
    view.Render_EdgeLines = False
    for kind in ("Orthographic", "Perspective"):
        view.setCameraType(kind)
        view.viewIsometric()
        first = view.getCameraOrientation()
        for angle in (0, 200):
            view.setCameraOrientation(App.Rotation(V(0, 0, 1), angle).multiply(first))
            view.fitAll()
            seen = count(view, "mirrored-%s-%d" % (kind, angle))
            check(
                "%s, turned %d: nor one of a mirrored part" % (kind, angle),
                seen["red"] == 0 and seen["blue"] > 40000,
                seen,
            )


def turned_round():
    doc, view = new_view("TurnedRound")
    thing(doc, "Behind", Part.makeBox(40, 40, 5, V(0, 0, -5)), (1.0, 0.0, 0.0))
    front = Part.makePlane(40, 40, V(0, 0, 0.5))
    front.reverse()
    sheet = thing(doc, "Front", front, (0.0, 1.0, 0.0))
    normal = sheet.Shape.Faces[0].normalAt(0, 0)
    check("the face in front is turned away from the eye", normal.z < -0.9, normal)
    # depth for the scene
    thing(doc, "Deep", Part.makeBox(10, 10, 10, V(15, 15, -4000)), (0.2, 0.2, 0.2))
    Gui.Selection.clearSelection()
    view.ShadingType = "Classic"
    quiet(view)
    view.viewTop()
    camera = view.getCameraNode()
    for tilt in (0, 30):
        view.setCameraOrientation(App.Rotation(V(1, 0, 0), tilt))
        view.fitAll()
        camera.height.setValue(60)
        at = App.Rotation(V(1, 0, 0), tilt).multVec(V(0, 0, 500))
        camera.position.setValue(20 + at.x, 20 + at.y, at.z)
        seen = count(view, "turned-round-%d" % tilt)
        # tilted, the box behind shows its side below the face
        few = 50 if not tilt else 0.25 * seen["green"]
        check(
            "a face turned the other way hides what is behind it, tilted %d" % tilt,
            seen["green"] > 5000 and seen["red"] < few,
            seen,
        )


def cut_open():
    doc, view = new_view("CutOpen")
    thing(doc, "Box", Part.makeBox(40, 40, 40), (0.0, 0.0, 1.0))
    thing(doc, "Block", Part.makeBox(20, 20, 20, V(10, 40.5, 10)), (1.0, 0.0, 0.0))
    thing(doc, "Deep", Part.makeBox(10, 10, 10, V(15, 4000, 15)), (0.2, 0.2, 0.2))
    Gui.Selection.clearSelection()
    view.ShadingType = "Classic"
    quiet(view)
    view.viewFront()
    camera = view.getCameraNode()
    camera.height.setValue(60)
    camera.position.setValue(20, -200, 20)
    fill = VIEW.GetBool("SectionFill", True)
    VIEW.SetBool("SectionFill", False)
    try:
        whole = count(view, "whole")
        check("uncut, the box shows its front", whole["blue"] > 100000, whole)
        # what is left is the half behind y = 20
        place = App.Placement(V(20, 20, 20), App.Rotation(V(0, 0, 1), V(0, -1, 0)))
        view.toggleClippingPlane(1, False, True, place)
        check("the view is cut", view.hasClippingPlane())
        seen = count(view, "cut-open")
        check(
            "cut open, the far wall hides the block behind it",
            # a solid's inside is not lit: the front is gone, and no block
            seen["blue"] < 0.5 * whole["blue"] and seen["red"] < 50,
            seen,
        )
        view.toggleClippingPlane(0)
    finally:
        VIEW.SetBool("SectionFill", fill)


def run():
    try:
        feet()
        mirrored()
        turned_round()
        cut_open()
    except Exception:
        note("FAIL an error | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
