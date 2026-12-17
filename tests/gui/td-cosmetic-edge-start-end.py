"""CosmeticEdge.Start and .End in Python are the ends of the edge as the page
draws it (register 625).

A plate from (0, 0) to (40, 20) seen from above at 2:1, its view's
coordinates centred: (-20, -10) to (20, 10). Cosmetic edges made the ways a
user makes them:
  - makeCosmeticLine((-15, -5), (5, 5)): the control, made from two points;
  - Cosmetic Line Parallel and Perpendicular (the extension commands), on
    the bottom edge and the top-right corner;
  - makeCosmeticCircleArc((10, 0), 4, 0, 90): an arc;
  - makeCosmeticCircle((-10, 0), 3): a circle.
For each, Start and End against the edge the view draws for it, as
getEdgeByIndex gives it (unscaled, +Y up): an edge's Start is one of its
drawn ends and End the other; a circle's Start and End are the point its
drawn edge starts and ends at. Center stays the circle's or arc's centre.
On a turned view (Rotation 30) they stay in the view's own frame, before its
Rotation, as makeCosmeticLine takes them: the drawn ends turned back.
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
DOC = "CosmeticEdgeStartEnd"
V = FreeCAD.Vector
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


def fmt(p):
    return "(%.3f, %.3f)" % (p.x, p.y)


def near(a, b, tol=1e-3):
    return math.hypot(a.x - b.x, a.y - b.y) < tol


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


def drawn_ends(e):
    a, b = e.ParameterRange
    return e.valueAt(a), e.valueAt(b)


def claim(what, tag, drawn):
    ce = view().getCosmeticEdge(tag)
    s, t = ce.Start, ce.End
    a, b = drawn_ends(drawn)
    ok = (near(s, a) and near(t, b)) or (near(s, b) and near(t, a))
    check("%s: Start and End are the drawn edge's ends" % what, ok,
          "Start %s End %s, drawn %s %s" % (fmt(s), fmt(t), fmt(a), fmt(b)))


@step(1000)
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


@step(4000)
def made_by_python():
    n0 = len(edges())
    STATE["line"] = view().makeCosmeticLine(V(-15, -5, 0), V(5, 5, 0))
    STATE["arc"] = view().makeCosmeticCircleArc(V(10, 0, 0), 4.0, 0.0, 90.0)
    STATE["circle"] = view().makeCosmeticCircle(V(-10, 0, 0), 3.0)
    doc().recompute()
    STATE["n0"] = n0


@step(1500)
def parallel():
    made = edges()[STATE["n0"]:]
    note("INFO drawn cosmetic edges: %s" % [(type(e.Curve).__name__, fmt(drawn_ends(e)[0]),
                                             fmt(drawn_ends(e)[1])) for e in made])
    if not check("the three edges Python made are drawn", len(made) == 3, len(made)):
        raise RuntimeError("not drawn")
    STATE["drawn"] = made
    # the bottom edge and the top-right corner
    bottom = corner = None
    for i, e in enumerate(edges()[:STATE["n0"]]):
        if type(e.Curve).__name__ in ("Line", "LineSegment"):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if abs(a.y + 10) < 1e-6 and abs(b.y + 10) < 1e-6:
                bottom = "Edge%d" % i
    for j, p in enumerate(vertexes()):
        if near(p, V(20, 10, 0)):
            corner = "Vertex%d" % j
    if not check("the bottom edge and the top-right corner", bottom and corner,
                 (bottom, corner)):
        raise RuntimeError("no picks")
    STATE["picks"] = (bottom, corner)
    STATE["tags"] = set(t.Tag for t in view().CosmeticEdges) if hasattr(
        view(), "CosmeticEdges") else set()
    STATE["n1"] = len(edges())
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", bottom)
    FreeCADGui.Selection.addSelection(DOC, "View", corner)
    FreeCADGui.runCommand("TechDraw_ExtensionLineParallel")
    doc().recompute()


def newest_tag():
    tags = [t.Tag for t in view().CosmeticEdges]
    fresh = [t for t in tags if t not in STATE["tags"]]
    STATE["tags"] |= set(fresh)
    return fresh


@step(1500)
def perpendicular():
    STATE["parallel"] = newest_tag()
    STATE["parallel_drawn"] = edges()[STATE["n1"]:]
    STATE["n2"] = len(edges())
    bottom, corner = STATE["picks"]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", bottom)
    FreeCADGui.Selection.addSelection(DOC, "View", corner)
    FreeCADGui.runCommand("TechDraw_ExtensionLinePerpendicular")
    doc().recompute()


@step(1500)
def judge():
    STATE["perpendicular"] = newest_tag()
    perp_drawn = edges()[STATE["n2"]:]
    line_d, arc_d, circle_d = STATE["drawn"]
    claim("makeCosmeticLine (the control)", STATE["line"], line_d)
    if check("Cosmetic Line Parallel made one edge, drawn",
             len(STATE["parallel"]) == 1 and len(STATE["parallel_drawn"]) == 1,
             (STATE["parallel"], len(STATE["parallel_drawn"]))):
        claim("Cosmetic Line Parallel", STATE["parallel"][0], STATE["parallel_drawn"][0])
    if check("Cosmetic Line Perpendicular made one edge, drawn",
             len(STATE["perpendicular"]) == 1 and len(perp_drawn) == 1,
             (STATE["perpendicular"], len(perp_drawn))):
        claim("Cosmetic Line Perpendicular", STATE["perpendicular"][0], perp_drawn[0])
    claim("makeCosmeticCircleArc", STATE["arc"], arc_d)
    claim("makeCosmeticCircle", STATE["circle"], circle_d)
    for what, tag, centre in (("the arc", STATE["arc"], V(10, 0, 0)),
                              ("the circle", STATE["circle"], V(-10, 0, 0))):
        c = view().getCosmeticEdge(tag).Center
        check("%s's Center is its centre, %s" % (what, fmt(centre)), near(c, centre), fmt(c))
    circle = view().getCosmeticEdge(STATE["circle"])
    try:
        circle.Start = V(0, 0, 0)
        refused = None
    except TypeError as e:
        refused = str(e)
    check("setting a circle's Start is refused: Center and Radius move it", refused is not None,
          refused)
    # a turned view: Start and End stay in the view's own frame, before its
    # Rotation, as makeCosmeticLine takes them -- the page draws them turned
    STATE["n3"] = len(edges())
    view().Rotation = 30.0
    doc().recompute()


@step(2000)
def judge_turned():
    drawn = None
    tag = STATE["line"]
    ce = view().getCosmeticEdge(tag)
    for e in edges()[STATE["n0"]:]:
        a, b = drawn_ends(e)
        if type(e.Curve).__name__ in ("Line", "LineSegment") and abs(
                math.hypot(b.x - a.x, b.y - a.y) - math.hypot(20, 10)) < 1e-3:
            drawn = (a, b)
            break
    if not check("a turned view: the control line is drawn", drawn is not None):
        return
    turn = FreeCAD.Rotation(V(0, 0, 1), -30.0)
    back = [turn.multVec(p) for p in drawn]
    ok = (near(ce.Start, back[0]) and near(ce.End, back[1])) or (
        near(ce.Start, back[1]) and near(ce.End, back[0]))
    check("a turned view: Start and End are the drawn ends turned back by the view's Rotation",
          ok, "Start %s End %s, drawn turned back %s %s"
          % (fmt(ce.Start), fmt(ce.End), fmt(back[0]), fmt(back[1])))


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
