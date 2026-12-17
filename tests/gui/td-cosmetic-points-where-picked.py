"""Cosmetic points land where the picks say, on a view where y matters
(register 623).

A plate from (-50, -30) to (50, 30) seen from above at 1:1 -- its centre the
origin, so the view's coordinates are the model's -- with three holes of a
bolt circle centred off the x axis, at (10, 8), radius 15.
  - Add Cosmetic Intersection Vertex on the top edge (y = 30) and the left
    edge (x = -50): the vertex at (-50, 30). It landed at (-50, -30), mirrored
    in y.
  - Add Midpoint Vertices on the top edge, the control the intersection's
    code was written after: the vertex at (0, 30).
  - Add Bolt Circle Centerlines on the three holes (the other callers of
    makeCanonicalPoint): the bolt circle round (10, 8), radius 15, and each
    hole's centre line through its hole's centre.
Points are read as getVertexByIndex and getEdgeByIndex give them: unscaled,
+Y up, as the model is.
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CosmeticPointsWherePicked"
V = FreeCAD.Vector
BOLT_CENTRE, BOLT_RADIUS = V(10, 8, 0), 15.0
HOLES = [BOLT_CENTRE + V(BOLT_RADIUS * math.cos(math.radians(a)),
                         BOLT_RADIUS * math.sin(math.radians(a)), 0) for a in (90, 210, 330)]
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def view():
    return doc().getObject("View")


def edges():
    out = []
    for i in range(256):
        try:
            e = view().getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        out.append(e)
    return out


def vertexes():
    out = []
    for i in range(256):
        try:
            v = view().getVertexByIndex(i)
        except Exception:
            break
        if v is None:
            break
        out.append(v.Point)
    return out


def fmt(p):
    return "(%.3f, %.3f)" % (p.x, p.y)


def near(a, b, tol=1e-3):
    return math.hypot(a.x - b.x, a.y - b.y) < tol


def run_on(names, command):
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(DOC, "View", n)
    STATE["vertexes"] = vertexes()
    STATE["edges"] = len(edges())
    FreeCADGui.runCommand(command)
    doc().recompute()


def new_vertexes():
    """the vertexes the command added: the view lists its cosmetic ones after
    its own, and the intersection falls on the plate's corner, a vertex
    already"""
    return vertexes()[len(STATE["vertexes"]):]


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    solid = Part.makeBox(100, 60, 5, V(-50, -30, 0))
    for c in HOLES:
        solid = solid.cut(Part.makeCylinder(3, 5, c))
    plate.Shape = solid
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
    v.Scale = 1.0
    v.X, v.Y = 140.0, 110.0
    d.recompute()
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(4000)
def intersection():
    top = left = None
    holes = []
    for i, e in enumerate(edges()):
        kind = type(e.Curve).__name__
        if kind in ("Line", "LineSegment"):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if abs(a.y - 30) < 1e-6 and abs(b.y - 30) < 1e-6:
                top = "Edge%d" % i
            elif abs(a.x + 50) < 1e-6 and abs(b.x + 50) < 1e-6:
                left = "Edge%d" % i
        elif kind == "Circle" and abs(e.Curve.Radius - 3) < 1e-6:
            holes.append(("Edge%d" % i, e.Curve.Center))
    STATE["top"], STATE["holes"] = top, holes
    note("INFO top %s, left %s, holes %s" % (top, left, [(n, fmt(c)) for n, c in holes]))
    ok = check("the view has the top edge, the left edge and three holes, where the model has "
               "them", top is not None and left is not None and len(holes) == 3
               and all(any(near(c, h) for _n, c in holes) for h in HOLES))
    if not ok:
        raise RuntimeError("geometry")
    run_on([top, left], "TechDraw_ExtensionVertexAtIntersection")


@step(1500)
def judge_intersection():
    made = new_vertexes()
    check("Add Cosmetic Intersection Vertex, the top and left edges: a vertex at (-50, 30)",
          len(made) == 1 and near(made[0], V(-50, 30, 0)), [fmt(p) for p in made])
    run_on([STATE["top"]], "TechDraw_Midpoints")


@step(1500)
def judge_midpoint():
    made = new_vertexes()
    check("Add Midpoint Vertices, the top edge: a vertex at (0, 30)",
          len(made) == 1 and near(made[0], V(0, 30, 0)), [fmt(p) for p in made])
    run_on([n for n, _c in STATE["holes"]], "TechDraw_ExtensionHoleCircle")


@step(1500)
def judge_bolt_circle():
    made = edges()[STATE["edges"]:]
    circles = [e for e in made if type(e.Curve).__name__ == "Circle"]
    lines = [e for e in made if type(e.Curve).__name__ in ("Line", "LineSegment")]
    check("Add Bolt Circle Centerlines: the bolt circle round (10, 8), radius 15",
          len(circles) == 1 and near(circles[0].Curve.Center, BOLT_CENTRE)
          and abs(circles[0].Curve.Radius - BOLT_RADIUS) < 1e-3,
          [(fmt(c.Curve.Center), round(c.Curve.Radius, 3)) for c in circles])
    mids = [(l.Vertexes[0].Point + l.Vertexes[-1].Point) * 0.5 for l in lines]
    check("... each hole's centre line through its hole's centre",
          len(mids) == 3 and all(any(near(m, h) for m in mids) for h in HOLES),
          [fmt(m) for m in mids])


def finish():
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
