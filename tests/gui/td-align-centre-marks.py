"""Align Vertices takes two hole centres' marks (register 628).

A plate seen from above with two holes, their centres not level: (-10, -3)
and (10, 4) in the view. Their centre marks picked as vertexes:
  - Align Vertices Horizontally turns the view so the two centres are level;
    no box opens;
  - Align Vertices Vertically on them then turns it so one is above the
    other.
On the build before, a centre mark was not one of the view's vertex items,
so the tool said "You must select 2 vertices or 1 edge" and turned nothing.
The two plain corner vertexes, aligned horizontally, are the control.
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
DOC = "AlignCentreMarks"
V = FreeCAD.Vector
# the plate is 40 x 20 from the origin: its view is centred on (20, 10)
HOLES = [V(10, 7, 0), V(30, 14, 0)]
STEPS = []
STATE = {"boxes": []}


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


def mw():
    return FreeCADGui.getMainWindow()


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


def near(a, b, tol=1e-3):
    return math.hypot(a.x - b.x, a.y - b.y) < tol


def fmt(p):
    return "(%.3f, %.3f)" % (p.x, p.y)


def close_boxes():
    """a box the tool opens: its text noted, closed"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        STATE["boxes"].append(w.text().strip())
        w.close()


def align(names, command):
    STATE["boxes"] = []
    STATE["rotation"] = view().Rotation.Value
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(DOC, "View", n)
    QtCore.QTimer.singleShot(600, close_boxes)
    FreeCADGui.runCommand(command)
    doc().recompute()


def points_of(names):
    pts = vertexes()
    return [pts[int(n[len("Vertex"):])] for n in names]


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    solid = Part.makeBox(40, 20, 5)
    for c in HOLES:
        solid = solid.cut(Part.makeCylinder(2, 5, c))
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
    v.Scale = 2.0
    v.X, v.Y = 140.0, 110.0
    d.recompute()
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(4000)
def find():
    pts = vertexes()
    centres = []
    for h in HOLES:
        want = h - V(20, 10, 0)
        hit = [i for i, p in enumerate(pts) if near(p, want)]
        centres.append("Vertex%d" % hit[0] if hit else None)
    corners = [i for i, p in enumerate(pts) if near(p, V(-20, -10, 0)) or near(p, V(20, 10, 0))]
    note("INFO centres %s, corners %s, %d vertexes" % (centres, corners, len(pts)))
    ok = check("the two hole centres are vertexes of the view, as their marks are picked",
               None not in centres, centres)
    check("the two opposite corners are vertexes of the view", len(corners) == 2, corners)
    if not ok:
        raise RuntimeError("no centres")
    STATE["centres"] = centres
    STATE["corners"] = ["Vertex%d" % i for i in corners]
    align(STATE["corners"], "TechDraw_AlignVertexesHorizontally")


@step(2000)
def judge_corners():
    a, b = points_of(STATE["corners"])
    check("control, two corners: Align Vertices Horizontally levels them, no box",
          abs(a.y - b.y) < 1e-3 and not STATE["boxes"], (fmt(a), fmt(b), STATE["boxes"]))
    view().Rotation = 0.0
    doc().recompute()


@step(2000)
def centres_level():
    align(STATE["centres"], "TechDraw_AlignVertexesHorizontally")


@step(2000)
def judge_level():
    a, b = points_of(STATE["centres"])
    check("two hole centres: Align Vertices Horizontally takes them, no box",
          not STATE["boxes"], STATE["boxes"])
    check("... the view turned so the two centres are level",
          abs(a.y - b.y) < 1e-3 and view().Rotation.Value != STATE["rotation"],
          (fmt(a), fmt(b), view().Rotation.Value))
    align(STATE["centres"], "TechDraw_AlignVertexesVertically")


@step(2000)
def judge_vertical():
    a, b = points_of(STATE["centres"])
    check("Align Vertices Vertically on them: one above the other, no box",
          abs(a.x - b.x) < 1e-3 and not STATE["boxes"], (fmt(a), fmt(b), STATE["boxes"]))


def finish():
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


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
