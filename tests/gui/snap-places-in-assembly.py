# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's snapping takes a point where it is seen, in an assembly too (1746).

The Snapper remembers the objects the pointer was over by their names, and
took their shapes from the active document as they stand in their own group.
In a part that is moved, or for an object of another file, the crossing with
such an object, its extension and a parallel to it lay in another place, with
no word about it. So did the points an object gives by itself: a structure's
base, a wall's line, a polygon's centre, a mesh's corners, a dimension's ends.

Each claim: one kind of snapping on, the pointer over something in a part that
is moved and turned, the answer where the thing is seen. And once as a user
does it, with the mouse: the tool is told of the object of the other file, not
of one in the active document that has the same name.

Usage: Thundereal snap-places-in-assembly.py
Env: GT_OUT (required), GT_RESULT (default GT_OUT/result.txt)
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
# Of the part everything lies in: moved by 100 and turned by 90 degrees
PLACE = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))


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
        time.sleep(0.005)


def view():
    return Gui.ActiveDocument.ActiveView


def text(p):
    return "none" if p is None else "(%.4f, %.4f, %.4f)" % (p.x, p.y, p.z)


def near(p, q):
    return p is not None and p.sub(q).Length < 1e-4


def over(p, last=None):
    """The Snapper's answer for the pointer at a place of the scene"""
    x, y = view().getPointOnScreen(p)
    answer = Gui.Snapper.snap((int(x), int(y)), lastpoint=last, active=True)
    return None if answer is None else V(answer)


def only(*kinds):
    Gui.Snapper.off()
    Gui.Snapper.lastExtensions = []
    Gui.Snapper.active_snaps = ["Lock", *kinds]


def line(doc, name, a, b, group=None):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeLine(a, b)
    if group:
        group.addObject(obj)
    return obj


def begin(name):
    for other in list(App.listDocuments()):
        App.closeDocument(other)
    doc = App.newDocument(name)
    return doc


def moved(doc):
    group = doc.addObject("App::Part", "Moved")
    group.Placement = PLACE
    return group


def show(doc):
    App.setActiveDocument(doc.Name)
    Gui.setActiveDocument(doc.Name)
    doc.recompute()
    view().setCameraType("Orthographic")
    view().viewTop()
    view().fitAll()
    turn(0.5)


def crossing():
    doc = begin("Crossing")
    group = moved(doc)
    line(doc, "First", V(5, -10, 0), V(5, 10, 0), group)
    line(doc, "Second", V(-120, 2, 0), V(30, 2, 0), group)
    show(doc)
    for kinds, title in (
        (("Intersection",), "the crossing of two lines"),
        (("Intersection", "WorkingPlane"), "and on the working plane"),
    ):
        only(*kinds)
        over(PLACE.multVec(V(5, -6, 0)))
        got = over(PLACE.multVec(V(8, 2, 0)))
        check(title, near(got, PLACE.multVec(V(5, 2, 0))), text(got))


def face():
    doc = begin("Face")
    group = moved(doc)
    plate = doc.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makePlane(40, 40, V(-20, -20, 0))
    group.addObject(plate)
    line(doc, "Through", V(3, 4, -10), V(13, 4, 10), group)
    show(doc)
    only("Intersection")
    over(PLACE.multVec(V(11, 4, 6)))
    got = over(PLACE.multVec(V(-15, -12, 0)))
    check("an edge through a face", near(got, PLACE.multVec(V(8, 4, 0))), text(got))
    only("Intersection")
    over(PLACE.multVec(V(-15, -12, 0)))
    got = over(PLACE.multVec(V(11, 4, 6)))
    check("and the face first", near(got, PLACE.multVec(V(8, 4, 0))), text(got))


def extension():
    doc = begin("Extension")
    group = moved(doc)
    line(doc, "First", V(0, 0, 0), V(20, 10, 0), group)
    line(doc, "Far", V(-60, -60, 0), V(-60, 60, 0), group)
    show(doc)
    only("Extension")
    over(PLACE.multVec(V(10, 5, 0)))
    at = V(40, 20, 0)
    got = over(PLACE.multVec(at))
    back = V() if got is None else PLACE.inverse().multVec(got)
    check(
        "a line's extension",
        got is not None and abs(back.x - 2 * back.y) < 1e-4,
        "%s, in the part %s" % (text(got), text(back)),
    )
    only("Parallel")
    last = PLACE.multVec(V(-40, 0, 0))
    over(PLACE.multVec(V(10, 5, 0)), last)
    got = over(PLACE.multVec(V(-20, 10.2, 0)), last)
    back = V() if got is None else PLACE.inverse().multVec(got)
    check(
        "a parallel to it",
        got is not None and abs((back.x + 40) - 2 * back.y) < 1e-4,
        "%s, in the part %s" % (text(got), text(back)),
    )


def twice():
    """One part shown in two places: each is remembered where it was"""
    doc = begin("Twice")
    group = moved(doc)
    line(doc, "First", V(5, -10, 0), V(5, 10, 0), group)
    line(doc, "Long", V(0, -120, 0), V(0, 120, 0)).Placement = App.Placement(
        V(60, 0, 0), App.Rotation()
    )
    link = doc.addObject("App::Link", "Again")
    link.LinkedObject = group
    link.Placement = App.Placement(V(60, 50, 0), App.Rotation(V(0, 0, 1), 90))
    show(doc)
    only("Intersection")
    over(PLACE.multVec(V(5, 6, 0)))
    over(link.Placement.multVec(V(5, 6, 0)))
    got = over(V(60, 53, 0))
    check("a part shown twice, the second", near(got, V(60, 55, 0)), text(got))

    # Stretched along the line across: the crossing goes with it
    link.ScaleVector = V(3, 1, 1)
    show(doc)
    only("Intersection")
    over(link.Placement.multVec(V(15, 6, 0)))
    got = over(V(60, 62, 0))
    check("and stretched threefold", near(got, V(60, 65, 0)), text(got))


def special():
    import Arch
    import Draft
    import Mesh

    def one(title, kinds, make, at, want, sure=1e-4):
        doc = begin("Special")
        group = moved(doc)
        obj = make(doc)
        for o in list(doc.Objects):
            if o is not group and not o.getParentGeoFeatureGroup():
                group.addObject(o)
        line(doc, "Far", V(-60, -60, 0), V(-60, 60, 0), group)
        show(doc)
        only(*kinds)
        got = over(PLACE.multVec(at))
        check(title, got is not None and got.sub(PLACE.multVec(want)).Length < sure, text(got))
        return obj

    def structure(doc):
        obj = Arch.makeStructure(length=10, width=8, height=6)
        obj.Placement.Base = V(12, 4, 0)
        return obj

    def wall(doc):
        base = line(doc, "Base", V(0, 0, 0), V(30, 0, 0))
        doc.recompute()
        return Arch.makeWall(base, width=6, height=5)

    def polygon(doc):
        place = App.Placement(V(8, 3, 0), App.Rotation())
        return Draft.make_polygon(6, 10, face=False, placement=place)

    def own(doc):
        obj = doc.addObject("Part::FeaturePython", "Own")
        obj.addProperty("App::PropertyVectorList", "SnapPoints")
        obj.Shape = Part.makeBox(10, 10, 10)
        obj.ViewObject.Proxy = 0
        obj.Placement.Base = V(2, 0, 0)
        obj.SnapPoints = [V(3, 4, 10)]
        return obj

    def mesh(doc):
        obj = doc.addObject("Mesh::Feature", "Mesh")
        obj.Mesh = Mesh.createBox(10, 10, 10)
        return obj

    def dimension(doc):
        return Draft.make_linear_dimension(V(0, 0, 0), V(30, 0, 0), V(15, 8, 0))

    def building(doc):
        obj = Arch.makeBuildingPart()
        box = doc.addObject("Part::Box", "Box")
        obj.addObject(box)
        obj.Placement.Base = V(5, 5, 0)
        return obj

    def axis(doc):
        # Two lines along y, 20 apart; the crossing is with a line of the part
        obj = Arch.makeAxis(num=2, size=20)
        obj.Length = 50
        return obj

    one("an axis' end", ("Endpoint",), axis, V(20, 30, 0), V(20, 50, 0))
    one("a structure's base", ("Special",), structure, V(12, 4, 6), V(12, 4, 0))
    one("the ends of a wall's line", ("Special",), wall, V(26, 1, 5), V(30, 0, 0))
    # the pointer is on a side of the polygon
    side = V(8 + 8.125, 3 + 3.2476, 0)
    one("a polygon's centre", ("Center",), polygon, side, V(8, 3, 0))
    one("points an object names itself", ("Special",), own, V(8, 8, 10), V(5, 4, 10))
    one("a mesh's corner", ("Endpoint",), mesh, V(3, 3.5, 5), V(5, 5, 5))
    one("a dimension's end", ("Endpoint",), dimension, V(25, 8, 0), V(30, 8, 0))


def other_file():
    import WorkingPlane

    lib = begin("Library")
    group = lib.addObject("App::Part", "Group")
    line(lib, "Shared", V(5, -10, 0), V(5, 10, 0), group)
    lib.recompute()
    doc = App.newDocument("Assembly")
    line(doc, "Shared", V(-30, -10, 0), V(-30, 10, 0))
    line(doc, "Long", V(-60, 2, 0), V(60, 2, 0))
    link = doc.addObject("App::Link", "Sub")
    link.setLink(group)
    link.Placement.Base = V(20, 0, 0)
    show(doc)
    only("Intersection")
    over(V(25, -6, 0))
    got = over(V(28, 2, 0))
    check("the crossing with a line of another file", near(got, V(25, 2, 0)), text(got))

    # With the mouse, as a tool asks for a point
    WorkingPlane.get_working_plane()
    only("Endpoint")
    said = []
    Gui.Snapper.getPoint(callback=lambda point, obj: said.append((point, obj)))
    turn(0.3)
    window = Gui.getMainWindow()
    port = view().graphicsView().viewport()
    x, y = view().getPointOnScreen(V(25, -7, 0))
    ratio = port.devicePixelRatioF()
    at = QtCore.QPoint(round(x / ratio), round(port.height() - 1 - y / ratio))
    at = window.mapFromGlobal(port.mapToGlobal(at))
    for step in (6, 3, 0):
        QTest.mouseMove(window.windowHandle(), at + QtCore.QPoint(step, 0))
        turn(0.15)
    QTest.mouseClick(window.windowHandle(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    turn(0.3)
    point, obj = said[0] if said else (None, None)
    check("a click takes the other file's point", near(point, V(25, -10, 0)), text(point))
    check(
        "and tells of its object",
        obj is not None and obj.Document.Name == lib.Name and obj.Name == "Shared",
        obj.FullName if obj else None,
    )


def main():
    try:
        Gui.activateWorkbench("DraftWorkbench")
        turn(0.5)
        kinds = list(Gui.Snapper.active_snaps)
        for step in (crossing, face, extension, twice, special, other_file):
            try:
                step()
            except Exception:
                what = traceback.format_exc()[-900:].replace("\n", " / ")
                note("FAIL " + step.__name__ + " " + what)
        Gui.Snapper.off()
        Gui.Snapper.active_snaps = kinds
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
