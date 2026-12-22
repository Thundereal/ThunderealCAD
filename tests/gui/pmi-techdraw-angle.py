# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Model Annotations brings an angle between two flat faces over as
TechDraw's own angle dimension (register 882).

A plate with a blunt corner of 120 and a sharp one of 60 at its lower side, both
dimensioned in 3D, the blunt one set to the side beside, so that each measures 60;
two flatnesses on its top. Claims, by
what the page draws:
  - both angles come, each showing 60, the blunt one between its first line and
    the other's extension;
  - their arcs and texts are drawn where the frames were kept off: no frame, and
    no leader, is drawn over an angle;
  - one undo step, and one undo takes all away;
  - saved and opened again, they show the same;
  - an angle dimension made on the drawing itself shows 120, as always.
"""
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
SAID = []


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


def hear(who, text, level):
    if level == "Warning" and who == "Import Model Annotations":
        SAID.append(text.strip())


def run(command, *objects):
    del SAID[:]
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

    def feature(self, *points):
        from PMITests.TestModel import face_at

        return self.add("TolerancedFeature", "Feature", References=[
            (self.solid, [face_at(self.solid.Shape, p) for p in points])])

    def on(self, kind, name, at, facing=V(0, 0, 1), **props):
        return self.add(kind, name, Feature=self.feature(at), AutoPlace=False,
                        Plane=FreeCAD.Placement(at, FreeCAD.Rotation(V(0, 0, 1), facing)),
                        **props)


def new_page(doc, show=True):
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


def imported(view):
    return [o for o in view.Document.Objects if getattr(o, "Source", None)
            and (o.isDerivedFrom("TechDraw::DrawPMICallout") and o.SourceView == view
                 or o.isDerivedFrom("TechDraw::DrawViewDimension")
                 and o.References2D and o.References2D[0][0] == view)]


def papers(page):
    """What each item takes on the paper: {name: (boxes, lines)}"""
    import TechDrawGui

    return {name: (boxes, lines) for name, boxes, lines in TechDrawGui.itemsOnPaper(page) or ()}


def over(ours, theirs):
    """Whether what is drawn of two items meets: their lines crossing, or one's
    line in the other's text"""
    import TechDrawPMI

    return ([("line in text", b) for b in theirs[0] for p, q in ours[1]
             if TechDrawPMI._clip(b, p, q)]
            + [("line in text", b) for b in ours[0] for p, q in theirs[1]
               if TechDrawPMI._clip(b, p, q)]
            + [("lines", p, q) for p, q in ours[1] for a, b in theirs[1]
               if TechDrawPMI._crosses(a, b, p, q)])


def body():
    import TechDrawGui
    import TechDrawPMI

    doc = FreeCAD.newDocument("Angles")
    doc.UndoMode = 1
    # 120 at the lower left, 60 at the lower right
    pts = [V(0, 0, 0), V(90, 0, 0), V(90 - 40 / 3 ** 0.5, 40, 0), V(-40 / 3 ** 0.5, 40, 0)]
    part = Annotated(doc, Part.Face(Part.makePolygon(pts + pts[:1])).extrude(V(0, 0, 10)))
    low, left, right = V(45, 0, 5), V(-20 / 3 ** 0.5, 20, 5), V(90 - 20 / 3 ** 0.5, 20, 5)
    for name, side, at in (("Blunt", left, V(12, 12, 10)), ("Sharp", right, V(75, 10, 10))):
        part.add("Dimension", name, Type="Angle", Features=[part.feature(low),
                                                            part.feature(side)],
                 Plane=FreeCAD.Placement(at, FreeCAD.Rotation()))
    doc.recompute()
    check("a new angle is the one its faces form: 120 and 60",
          [round(doc.getObject(n).Nominal.Value, 6) for n in ("Blunt", "Sharp")] == [120, 60])
    doc.getObject("Blunt").AngleSide = "Supplement"
    for name, value in (("Flat", 0.05), ("Flat2", 0.1)):
        part.on("GeometricTolerance", name, V(40, 20, 10), Characteristic="Flatness",
                Value=value)
    doc.recompute()
    check("in 3D both measure 60", [round(doc.getObject(n).Nominal.Value, 6)
                                    for n in ("Blunt", "Sharp")] == [60, 60])
    page = new_page(doc)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part.solid]
    view.Direction, view.XDirection = V(0, 0, 1), V(1, 0, 0)
    view.ScaleType, view.Scale = "Custom", 1.0
    view.X, view.Y = 200, 170
    doc.recompute()
    drawn(doc)
    steps = doc.UndoCount
    run("TechDraw_ImportModelAnnotations", view)
    settle(1)

    def angles(document):
        return {d.Source.Name: d for d in document.findObjects("TechDraw::DrawViewDimension")
                if d.Source}

    got = angles(doc)
    shown = {n: (d.Type, d.Supplement, round(d.getRawValue(), 6), d.getDrawnText())
             for n, d in got.items()}
    check("both angles come, each showing 60",
          sorted(got) == ["Blunt", "Sharp"]
          and all(s[0] == "Angle" and s[2] == 60 and "60" in s[3] for s in shown.values()), shown)
    check("the blunt one on the other line's extension",
          len(got) == 2 and got["Blunt"].Supplement and not got["Sharp"].Supplement)
    check("nothing is told as left out", not SAID, SAID)
    on = papers(page)
    # An extension line runs back along the part's own line, which a leader from
    # outside crosses in any case
    part_lines = [tuple((p[0] + 200, p[1] + 170) for p in seg)
                  for seg in TechDrawPMI._lines(view, view.getEdgeNames(), 1.0)]
    for d in got.values():
        on[d.Name] = (on[d.Name][0], [
            seg for seg in on[d.Name][1]
            if not any(all(TechDrawPMI._distance(p, *o) < 0.01 for p in seg)
                       for o in part_lines)])
    marks = [o for o in imported(view) if o.isDerivedFrom("TechDraw::DrawPMICallout")]
    hits = {(m.Label, n): over(on[m.Name], on[d.Name])[:2] for m in marks
            for n, d in got.items()}
    check("both flatnesses come, and nothing of them is drawn over an angle",
          len(marks) == 2 and not any(hits.values()), hits)
    between = over(on[got["Blunt"].Name], on[got["Sharp"].Name]) if len(got) == 2 else ["none"]
    check("nor one angle over the other", not between, between[:2])
    # The arc and the text where the import reckoned them
    off = {}
    for n, d in got.items():
        at = (d.X.Value, d.Y.Value)
        wedge = TechDrawPMI._Wedge(view, TechDrawPMI._subs(d), 1.0, d.Supplement)
        size = TechDrawPMI._text_size(d.Source, "Angle")
        p = wedge.lines(at, size)[2][0]
        r = ((p[0] - wedge.apex[0]) ** 2 + (p[1] - wedge.apex[1]) ** 2) ** 0.5
        ax, ay = wedge.apex[0] + 200, wedge.apex[1] + 170
        radii = [((x - ax) ** 2 + (y - ay) ** 2) ** 0.5 for a, b in on[d.Name][1]
                 for x, y in (a, b)]
        x0, y0, x1, y1 = wedge.text(at, size)
        # where most of what is drawn is: the arc's many short lines
        arc = sorted(radii)[len(radii) // 2]
        off[n] = (round(arc - r, 2), all(
            x0 + 200 - 1 < b[0] and y0 + 170 - 1 < b[1] and b[2] < x1 + 200 + 1
            and b[3] < y1 + 170 + 1 for b in on[d.Name][0]))
    check("arc and text are drawn where their room was kept",
          len(off) == 2 and all(abs(r) < 0.5 and text for r, text in off.values()), off)
    TechDrawGui.renderPageVg(page, os.path.join(OUT, "page.png"), 2200, 1556)

    check("one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    doc.undo()
    check("one undo takes all of it away", not imported(view),
          [o.Name for o in imported(view)])
    doc.redo()
    settle(0.5)

    own = doc.addObject("TechDraw::DrawViewDimension", "Own")
    own.Type = "Angle"
    own.References2D = [(view, s) for s in TechDrawPMI._subs(angles(doc)["Blunt"])]
    page.addView(own)
    own.X, own.Y = -20, -10
    doc.recompute()
    check("one made on the drawing itself shows 120",
          not own.Supplement and abs(own.getRawValue() - 120) < 1e-6, own.getRawValue())

    path = os.path.join(OUT, "angles.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    settle(1)
    drawn(doc)
    doc.recompute()
    again = {n: (d.Type, d.Supplement, round(d.getRawValue(), 6), d.getDrawnText())
             for n, d in angles(doc).items()}
    check("saved and opened again they show the same", again == shown and bool(shown), again)
    check("and the drawing's own still 120",
          abs(doc.getObject("Own").getRawValue() - 120) < 1e-6)


def main():
    try:
        FreeCAD.Console.AttachObserver(hear)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.Console.DetachObserver(hear)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
