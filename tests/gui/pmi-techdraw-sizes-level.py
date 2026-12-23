# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Model Annotations draws the line of a diameter and of a radius level,
or meets the arc well within it (register 990).

The import puts such a text beside its circle for its line to be level, across the
circle's centre. The ISO styles write the text above its line, and the page draws a
text lower than the place it is given: the line went aslant, about 13 degrees, its
text turned with it.

A plate with a hole, one more with a tolerance, a round end, and a round corner on
either side, whose arc ends where a level line would meet it, imported in each of the four dimension styles, at two heights of the text, on a page
that is shown and on one that is not yet. Claims, by what the page draws:
  - the line of a hole and of the round end is level, its ends within 0.05 mm, and as
    high as the centre;
  - a corner's goes by its centre and leans 10 to 20 degrees, into the arc;
  - each radius goes to the side its arc is on.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def drawn(doc):
    """The part views projected, and their items made of it"""
    end = time.time() + 30
    while time.time() < end and any(v.waitingForResult() or not v.getEdgeNames()
                                    for v in doc.findObjects("TechDraw::DrawViewPart")):
        settle(0.1)
    settle(0.5)


def run(command, *objects):
    FreeCADGui.Selection.clearSelection()
    for o in objects:
        FreeCADGui.Selection.addSelection(o.Document.Name, o.Name)
    FreeCADGui.updateGui()
    FreeCADGui.runCommand(command)
    FreeCADGui.Selection.clearSelection()
    settle(0.8)


class Annotated:
    """A solid with a set of annotations"""

    def __init__(self, doc, shape):
        self.doc = doc
        self.solid = doc.addObject("Part::Feature", "Part")
        self.solid.Shape = shape
        self.pset = doc.addObject("PMI::AnnotationSet", "PMI")
        self.pset.Part = self.solid

    def add(self, kind, name, **props):
        o = self.doc.addObject("PMI::" + kind, name)
        self.pset.addObject(o)
        for k, v in props.items():
            setattr(o, k, v)
        return o

    def size(self, name, kind, sub, **props):
        feature = self.add("TolerancedFeature", "Feature", References=[(self.solid, [sub])])
        return self.add("Dimension", name, Type=kind, Features=[feature], **props)


def new_page(doc, show):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = (FreeCAD.getResourceDir()
                         + "Mod/TechDraw/Templates/A3_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    if show:
        page.ViewObject.show()
        settle(1)
    return page


STYLES = ("ISO Oriented", "ISO Referencing", "ASME Inlined", "ASME Referencing")
AT = (200.0, 170.0)


def plate(doc):
    box = Part.makeBox(60, 60, 10)
    box = box.makeFillet(5, [e for e in box.Edges if abs(e.tangentAt(0).z) > 0.9
                             and e.valueAt(0).y > 30])
    # A round end of 6 to the right, the cylinder's seam inside: one arc
    end = Part.makeCylinder(6, 10)
    end.Placement = FreeCAD.Placement(V(60, 32, 0), FreeCAD.Rotation(V(0, 0, 1), 180))
    box = box.fuse(end).removeSplitter()
    for x in (15, 45):
        box = box.cut(Part.makeCylinder(4, 10, V(x, 12, 0)))
    part = Annotated(doc, box)
    doc.recompute()
    shape = part.solid.Shape

    def find(kind, curve, x, y):
        for i, e in enumerate(getattr(shape, kind + "s")):
            at = getattr(e, curve)
            if isinstance(at, (Part.Circle, Part.Cylinder)) and at.Center.distanceToPoint(
                    V(x, y, at.Center.z)) < 1e-6 and (kind == "Face" or at.Center.z > 5):
                return "%s%d" % (kind, i + 1)
        raise AssertionError("nothing round at %s, %s" % (x, y))

    part.size("Hole", "Diameter", find("Face", "Surface", 15, 12))
    part.size("Exact", "Diameter", find("Face", "Surface", 45, 12), Upper=0.2, Lower=-0.1)
    part.size("Left", "Radius", find("Edge", "Curve", 5, 55))
    part.size("Right", "Radius", find("Edge", "Curve", 55, 55))
    part.size("End", "Radius", find("Edge", "Curve", 60, 32))
    doc.recompute()
    return part


# Where the centre of each is, from the middle of the plate, 66 x 60
CENTRES = {"Hole": (-18, -18), "Exact": (12, -18), "End": (27, 2), "Left": (-28, 25),
           "Right": (22, 25)}


def one(style, height, shown):
    import TechDrawGui

    what = "%s, %s mm, %s" % (STYLES[style], height, "shown" if shown else "not shown yet")
    prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
    prefs.SetInt("StandardAndStyle", style)
    prefs.SetFloat("FontSize", height)
    doc = FreeCAD.newDocument("Level")
    part = plate(doc)
    page = new_page(doc, shown)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part.solid]
    view.Direction, view.XDirection = V(0, 0, 1), V(1, 0, 0)
    view.ScaleType, view.Scale = "Custom", 1.0
    view.X, view.Y = AT
    doc.recompute()
    drawn(doc)
    run("TechDraw_ImportModelAnnotations", view)
    if not shown:
        page.ViewObject.show()
    settle(1)
    got = {d.Source.Name: d for d in doc.findObjects("TechDraw::DrawViewDimension") if d.Source}
    if not check("%s: all five come" % what, sorted(got) == sorted(CENTRES), sorted(got)):
        return
    paper = {name: lines for name, _boxes, lines in TechDrawGui.itemsOnPaper(page) or ()}
    aslant, corners = {}, {}
    for name, d in got.items():
        x, y = (AT[i] + CENTRES[name][i] for i in (0, 1))
        # Its longest is its line
        p, q = max(paper[d.Name], key=lambda s: (s[0][0] - s[1][0]) ** 2
                   + (s[0][1] - s[1][1]) ** 2)
        if name in ("Left", "Right"):
            # up to the side its arc is on; past its centre, by so much
            lean = math.degrees(math.atan2(q[1] - p[1], abs(q[0] - p[0])))
            lean = lean if (q[0] > p[0]) == (name == "Right") else -lean
            by = ((q[0] - p[0]) * (p[1] - y) - (q[1] - p[1]) * (p[0] - x)) / math.dist(p, q)
            corners[name] = (round(lean, 2), round(by, 3))
            continue
        off = (round(q[1] - p[1], 3), round((p[1] + q[1]) / 2 - y, 3))
        if max(map(abs, off)) > 0.05:
            aslant[name] = off
    check("%s: the lines of the holes and the round end level, as high as their centres" % what,
          not aslant, aslant)
    check("%s: a corner's by its centre, and into its arc" % what,
          all(10 < lean < 20 and abs(by) < 0.05 for lean, by in corners.values()), corners)
    check("%s: each radius on its arc's side" % what,
          got["Left"].X.Value < CENTRES["Left"][0]
          and all(got[n].X.Value > CENTRES[n][0] for n in ("Right", "End")),
          {n: got[n].X.Value for n in ("Left", "Right", "End")})
    TechDrawGui.renderPageVg(page, os.path.join(OUT, "page-%d-%g-%d.png" % (style, height, shown)),
                             2200, 1556)
    FreeCAD.closeDocument(doc.Name)


def main():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        for style in range(4):
            one(style, 3.5, True)
        one(0, 2.5, True)
        one(0, 5.0, True)
        one(0, 3.5, False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
