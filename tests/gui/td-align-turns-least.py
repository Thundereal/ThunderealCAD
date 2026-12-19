# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align Vertices/Edge turns a view the least way, whatever the pick order (699).

A 40 x 20 plate seen from above, its view turned by a tilt of +20, +70, -20
and -70 deg. For each tilt, from that turn:
  - Align Vertices/Edge Horizontally on the two ends of the plate's bottom
    edge, picked left first and right first;
  - Align Vertices/Edge Vertically on the two ends of its left edge, picked
    bottom first and top first;
  - Align Vertices/Edge Horizontally on the bottom and on the top edge, and
    Vertically on the left and on the right edge (an edge's ends run one way
    or the other).
Each must leave the line through the two points level (or upright) and turn
the view by at most 90 deg, with no box. On the build before, Vertically
with the bottom vertex picked first turned the view the wrong way at +20
and +70: the line ended at 130 deg, not upright.
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "AlignTurnsLeast"
V = FreeCAD.Vector
HORIZ = "TechDraw_AlignVertexesHorizontally"
VERT = "TechDraw_AlignVertexesVertically"
# the plate's corners in the view, its middle at (0, 0), the view not turned
BL, BR, TL, TR = V(-20, -10, 0), V(20, -10, 0), V(-20, 10, 0), V(20, 10, 0)
TILTS = (20.0, 70.0, -20.0, -70.0)
STATE = {"boxes": []}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def wait(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def doc():
    return FreeCAD.getDocument(DOC)


def view():
    return doc().getObject("View")


def mw():
    return FreeCADGui.getMainWindow()


def settled():
    """recomputed, and the view's lines drawn"""
    doc().recompute()
    for _ in range(100):
        v = view()
        if not (hasattr(v, "waitingForResult") and v.waitingForResult()):
            break
        wait(50)
    wait(300)


def turned(p, deg):
    a = math.radians(deg)
    return V(p.x * math.cos(a) - p.y * math.sin(a), p.x * math.sin(a) + p.y * math.cos(a), 0)


def near(a, b, tol=1e-2):
    return math.hypot(a.x - b.x, a.y - b.y) < tol


def vertex_at(p):
    for i in range(256):
        try:
            v = view().getVertexByIndex(i)
        except Exception:
            return None
        if v is None:
            return None
        if near(v.Point, p):
            return "Vertex%d" % i
    return None


def edge_between(p, q):
    for i in range(256):
        try:
            e = view().getEdgeByIndex(i)
        except Exception:
            return None
        if e is None:
            return None
        if len(e.Vertexes) < 2:
            continue
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if (near(a, p) and near(b, q)) or (near(a, q) and near(b, p)):
            return "Edge%d" % i
    return None


def point_of(name):
    return view().getVertexByIndex(int(name[len("Vertex"):])).Point


def ends_of(name):
    e = view().getEdgeByIndex(int(name[len("Edge"):]))
    return e.Vertexes[0].Point, e.Vertexes[-1].Point


def close_boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        STATE["boxes"].append(w.text().strip())
        w.close()


def run(names, command):
    """names picked in that order, then the command; the view's turn after it"""
    STATE["boxes"] = []
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(DOC, "View", n)
    QtCore.QTimer.singleShot(600, close_boxes)
    FreeCADGui.runCommand(command)
    wait(800)
    settled()


def off_level(a, b, command):
    """how far, in deg, the line a-b is from level (Horizontally) or upright"""
    ang = math.degrees(math.atan2(b.y - a.y, b.x - a.x)) % 180.0
    target = 0.0 if command == HORIZ else 90.0
    d = abs(ang - target)
    return min(d, 180.0 - d)


def make():
    import TechDrawGui  # noqa: F401
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5)
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [plate]
    v.Direction = V(0, 0, 1)
    v.XDirection = V(1, 0, 0)
    v.ScaleType = "Custom"
    v.Scale = 2.0
    v.X, v.Y = 140.0, 110.0
    d.recompute()
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    wait(3000)
    settled()


def case(tilt, label, command, find):
    """the view turned by tilt, the elements find() names picked, the command"""
    view().Rotation = tilt
    settled()
    names = find()
    if None in names:
        check("tilt %+g, %s: the elements found" % (tilt, label), False, names)
        return
    run(names, command)
    if names[0].startswith("Vertex"):
        a, b = point_of(names[0]), point_of(names[1])
    else:
        a, b = ends_of(names[0])
    turn = view().Rotation.Value - tilt
    off = off_level(a, b, command)
    check("tilt %+g, %s: %s, the turn at most 90 deg, no box"
          % (tilt, label, "level" if command == HORIZ else "upright"),
          off < 0.01 and abs(turn) <= 90.0 + 1e-6 and not STATE["boxes"],
          "names %s, turn %.3f, line %.3f deg off, boxes %s" % (names, turn, off, STATE["boxes"]))


def body():
    make()
    for tilt in TILTS:
        def at(p, t=tilt):
            return vertex_at(turned(p, t))

        def edge(p, q, t=tilt):
            return edge_between(turned(p, t), turned(q, t))

        case(tilt, "Horizontally, bottom edge's ends left first", HORIZ,
             lambda: [at(BL), at(BR)])
        case(tilt, "Horizontally, bottom edge's ends right first", HORIZ,
             lambda: [at(BR), at(BL)])
        case(tilt, "Vertically, left edge's ends bottom first", VERT,
             lambda: [at(BL), at(TL)])
        case(tilt, "Vertically, left edge's ends top first", VERT,
             lambda: [at(TL), at(BL)])
        case(tilt, "Horizontally, the bottom edge", HORIZ, lambda: [edge(BL, BR)])
        case(tilt, "Horizontally, the top edge", HORIZ, lambda: [edge(TL, TR)])
        case(tilt, "Vertically, the left edge", VERT, lambda: [edge(BL, TL)])
        case(tilt, "Vertically, the right edge", VERT, lambda: [edge(BR, TR)])


def main():
    try:
        body()
    except Exception:
        note("ABORT: %s" % traceback.format_exc().replace("\n", " | "))
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1000, main)
