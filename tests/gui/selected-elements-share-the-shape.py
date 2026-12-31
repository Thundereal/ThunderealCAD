"""Selecting many elements of a shape takes no copy of the shape for each.

Every selected edge was drawn from a cache of its own, with a few indices
and all the vertices of the shape's edges, and the backend handed those to
the graphics side once for each. With twice the holes in a plate there are
twice the edges and each brings twice the vertices: 0.3 GB for 250 holes,
1 GB for 500, and past 15 GB for 2000, where the program was ended (an
element box dragged over a perforated plate is enough; register 1551). Faces
and vertices were drawn as a range of the shape's own cache, and edges are now.

Claims, on plates with 100, 200 and 400 holes, for all faces, all edges, all
vertices and all of them together:

  - the geometry the selection brings grows no faster than the elements do,
    and is less than the plate itself has;
  - it is gone when the selection is let go and the view has drawn again,
    and the plates' own is when their documents are closed;
  - the pointer going over 30 edges brings no copy of the plate;
  - in the picture every hole's edge is lit, with one edge selected that one
    alone, and none after it is let go;
  - with a line pattern for the selection, a selected edge behind the part shows
    no dash of the shape's own line between its green ones, also where the edge
    begins at the end of the one before it (that one's count of the dashes goes
    on in the shape's own list, which the selected edge is now drawn from).

The bytes are the backend's own count (getRenderStats()['geometryMemory']).
Under Xvfb the process is measured beside it. The picture's claims are asked
once more where Coin draws the view (render type 'Legacy').

Before the change 10 claims failed, all of them of edges: 37, 147 and 579 MB
of geometry for all edges of 100, 200 and 400 holes, and the dashes.
"""

import ctypes
import math
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore
from PySide6 import QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
KINDS = {
    "faces": ("Face",),
    "edges": ("Edge",),
    "vertices": ("Vertex",),
    "all": ("Face", "Edge", "Vertex"),
}
PITCH = 10.0
RADIUS = 3.0
MB = 1 << 20


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, ok, detail=""):
    note("%s %s | %s" % ("PASS" if ok else "FAIL", name, detail))
    return ok


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def plate(holes):
    V = FreeCAD.Vector
    side = int(math.ceil(math.sqrt(holes)))
    size = PITCH * (side + 1)
    wires = [
        Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0), V(0, size, 0), V(0, 0, 0)])
    ]
    for k in range(holes):
        wire = Part.Wire([Part.Circle(centre(k, side), V(0, 0, 1), RADIUS).toShape()])
        wire.reverse()
        wires.append(wire)
    return Part.Face(wires).extrude(V(0, 0, 2)), side


def centre(k, side, z=0.0):
    return FreeCAD.Vector(PITCH * (k % side + 1), PITCH * (k // side + 1), z)


def drawn(view, times=4):
    for _ in range(times):
        view.redraw()
        settle(0.1)


def held(view):
    """The bytes of geometry the backend holds, in a picture that has come to rest"""
    drawn(view)
    return view.getRenderStats()["geometryMemory"]


def resident():
    """This process's size, what is free in it given back first; None but on Linux"""
    if not sys.platform.startswith("linux"):
        return None
    ctypes.CDLL(None).malloc_trim(0)
    with open("/proc/self/status", encoding="ascii") as f:
        return next(int(line.split()[1]) for line in f if line.startswith("VmRSS")) * 1024


def elements(shape, kind):
    lists = {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}
    return ["%s%d" % (k, i + 1) for k in KINDS[kind] for i in range(len(lists[k]))]


def picture(view):
    drawn(view)
    gl = view.graphicsView().findChildren(QtOpenGLWidgets.QOpenGLWidget)
    return gl[0].grabFramebuffer()


def lit(view, image, side, holes):
    """The holes whose rim, on the top face, is drawn in the selection's green"""
    out = set()
    for k in range(holes):
        for angle in (20, 110, 200, 290):
            a = math.radians(angle)
            p = centre(k, side, 2.0) + FreeCAD.Vector(math.cos(a), math.sin(a), 0) * RADIUS
            x, y = view.getPointOnViewport(p)
            x, y = int(x), int(image.height() - 1 - y)
            near = [
                image.pixelColor(x + dx, y + dy)
                for dx in range(-2, 3)
                for dy in range(-2, 3)
                if image.valid(x + dx, y + dy)
            ]
            if not any(c.green() - max(c.red(), c.blue()) > 50 for c in near):
                break
        else:
            out.add(k)
    return out


def rim(shape, k, side):
    """The name of hole k's edge on the top face"""
    for i, edge in enumerate(shape.Edges):
        curve = getattr(edge, "Curve", None)
        if (
            isinstance(curve, Part.Circle)
            and curve.Center.distanceToPoint(centre(k, side, 2.0)) < 1e-6
        ):
            return "Edge%d" % (i + 1)
    return None


def shown(holes):
    doc = FreeCAD.newDocument("Holes%d" % holes)
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape, side = plate(holes)
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.viewTop()
    view.fitAll()
    settle(2.0)
    return doc, obj, view, side


def let_go(view):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.clearPreselection()
    settle(0.2)


def pictures(tag, obj, view, side, holes):
    let_go(view)
    FreeCADGui.Selection.addSelection(obj, elements(obj.Shape, "edges"))
    after = picture(view)
    after.save(os.path.join(OUT, "%s-all-edges.png" % tag))
    got = lit(view, after, side, holes)
    check(
        "%s: with all edges selected every hole's edge is lit" % tag,
        len(got) == holes,
        "%d of %d" % (len(got), holes),
    )
    let_go(view)
    again = lit(view, picture(view), side, holes)
    check("%s: none is lit once they are let go" % tag, not again, sorted(again)[:9])
    one = holes // 2 + side // 2
    FreeCADGui.Selection.addSelection(obj, rim(obj.Shape, one, side))
    after = picture(view)
    after.save(os.path.join(OUT, "%s-one-edge.png" % tag))
    got = lit(view, after, side, holes)
    check(
        "%s: with one edge selected that one alone is lit" % tag,
        got == {one},
        "%s, wanted %d" % (sorted(got)[:9], one),
    )
    let_go(view)


def bytes_of_selections():
    grown, own = {}, {}
    docs = []
    for holes in (100, 200, 400):
        doc, obj, view, side = shown(holes)
        docs.append(doc)
        # A first selection makes the buffers that draw the shape on top; they are the
        # shape's, one set however much is selected, and stay while it is shown
        FreeCADGui.Selection.addSelection(obj, "Face1")
        drawn(view)
        let_go(view)
        rest = held(view)
        own[holes] = rest - sum(own.values())
        for kind in KINDS:
            names = elements(obj.Shape, kind)
            size = resident()
            FreeCADGui.Selection.addSelection(obj, names)
            grown[kind, holes] = held(view) - rest
            more = "" if size is None else "; the process %+.0f MB" % ((resident() - size) / MB)
            let_go(view)
            back = held(view) - rest
            note(
                "NOTE %d holes, %d %s: %+.2f MB of geometry%s"
                % (holes, len(names), kind, grown[kind, holes] / MB, more)
            )
            check(
                "%d holes, %s: the selection's geometry goes with it" % (holes, kind),
                back <= 0.02 * own[holes],
                "%d bytes stay of %d" % (back, grown[kind, holes]),
            )
            check(
                "%d holes, %s: selected, they bring less geometry than the plate has"
                % (holes, kind),
                grown[kind, holes] < own[holes],
                "%.2f MB, the plate %.2f MB" % (grown[kind, holes] / MB, own[holes] / MB),
            )
        if holes == 400:
            edges = elements(obj.Shape, "edges")[::40][:30]
            worst = 0
            for name in edges:
                FreeCADGui.Selection.setPreselection(obj, name)
                settle(0.05)
                worst = max(worst, view.getRenderStats()["geometryMemory"] - rest)
            check(
                "the pointer over 30 edges brings no copy of the plate",
                worst < 0.25 * own[holes],
                "%.2f MB at most" % (worst / MB),
            )
            pictures("backend", obj, view, side, holes)
    for kind in KINDS:
        small, large = grown[kind, 200], grown[kind, 400]
        check(
            "%s: with twice the holes the selection brings about twice the geometry" % kind,
            large <= 2.5 * small + 0.25 * MB,
            "%.2f MB, then %.2f MB" % (small / MB, large / MB),
        )
    last = docs[0]
    for doc in docs[1:]:
        FreeCAD.closeDocument(doc.Name)
    FreeCAD.setActiveDocument(last.Name)
    settle(0.5)
    left = held(FreeCADGui.getDocument(last.Name).activeView())
    check(
        "the closed documents' geometry is gone",
        left <= 1.1 * own[100],
        "%.2f MB, the one that is left had %.2f" % (left / MB, own[100] / MB),
    )
    FreeCAD.closeDocument(last.Name)


def dashes():
    """The dashes of a selected hidden edge against those of the line itself"""
    params = FreeCAD.ParamGet(VIEW)
    params.SetInt("SelectionLinePattern", 0x0F0F)
    params.SetInt("SelectionLinePatternScale", 2)
    try:
        doc = FreeCAD.newDocument("Dashes")
        obj = doc.addObject("Part::Feature", "Box")
        obj.Shape = Part.makeBox(40, 40, 40)
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).activeView()
        edges = obj.Shape.Edges

        def ends(edge):
            return edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)

        follows = [
            i
            for i in range(1, len(edges))
            if ends(edges[i])[0].distanceToPoint(ends(edges[i - 1])[1]) < 1e-6
        ]
        check("some edge begins where the one before it ends", follows, follows)
        for i in follows[:3]:
            start, end = ends(edges[i])
            # from the other side of the box, a little askew
            out = (start + end) * 0.5 - obj.Shape.BoundBox.Center
            along = (end - start).normalize()
            view.setViewDirection(tuple(out.normalize() + along * 0.35 + out.cross(along) * 0.2))
            view.fitAll()
            settle(0.5)
            points = []
            for k in range(10, 91):
                x, y = view.getPointOnViewport(start + (end - start) * (k / 100))
                points.append((int(x), int(y)))
            x0, y0 = points[0]
            x1, y1 = points[-1]
            length = math.hypot(x1 - x0, y1 - y0)
            side = ((y1 - y0) / length, (x0 - x1) / length)

            def seen(name, tag):
                """Per point: green on the line, else darker there than beside it"""
                let_go(view)
                FreeCADGui.Selection.addSelection(obj, name)
                image = picture(view)
                image.save(os.path.join(OUT, "dashes-%d-%s.png" % (i + 1, tag)))

                def at(x, y, off):
                    c = image.pixelColor(
                        int(round(x + side[0] * off)),
                        int(round(image.height() - 1 - y - side[1] * off)),
                    )
                    return c.red(), c.green(), c.blue()

                kinds = []
                for x, y in points:
                    line = [at(x, y, off) for off in (-1, 0, 1)]
                    beside = min(sum(at(x, y, off)) for off in (-6, 6))
                    if any(g - max(red, blue) > 40 for red, g, blue in line):
                        kinds.append("G")
                    else:
                        kinds.append("d" if beside - min(map(sum, line)) > 60 else ".")
                return "".join(kinds)

            # any edge selected draws the shape's own lines through it
            own = seen("Vertex1", "own")
            green = seen("Edge%d" % (i + 1), "selected")
            check(
                "Edge%d behind the box is dashed, not selected and selected" % (i + 1),
                "d" in own and "." in own and "G" in green and "." in green,
                "%s / %s" % (own, green),
            )
            # one point in either end of a dash is left to the smoothing
            check(
                "Edge%d selected: none of its own dashes between the green ones" % (i + 1),
                "dd" not in green,
                green,
            )
        FreeCAD.closeDocument(doc.Name)
    finally:
        params.RemInt("SelectionLinePattern")
        params.RemInt("SelectionLinePatternScale")


def coin():
    render = FreeCAD.ParamGet(VIEW).GetGroup("Render")
    was = render.GetString("Type", "")
    try:
        render.SetString("Type", "Legacy")
        settle(0.5)
        doc, obj, view, side = shown(400)
        size = resident()
        FreeCADGui.Selection.addSelection(obj, elements(obj.Shape, "edges"))
        drawn(view)
        if size is not None:
            check(
                "Coin: all edges take less than 150 MB",
                resident() - size < 150 * MB,
                "%+.0f MB" % ((resident() - size) / MB),
            )
        pictures("Coin", obj, view, side, 400)
        FreeCAD.closeDocument(doc.Name)
    finally:
        if was:
            render.SetString("Type", was)
        else:
            render.RemString("Type")


def main():
    try:
        bytes_of_selections()
        dashes()
        coin()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
