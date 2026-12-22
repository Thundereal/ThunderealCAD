# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Model Annotations on a view the user has filled in already (register
877): the marks make way for the dimensions, balloons and notes that are there.

A plate with two holes, dimensioned by hand, with a balloon on a hole, a leader
line, a rich text and a note on the page; then the 3D model's marks imported.
Claims, by what the page draws:
  - none of the user's items moves;
  - no mark, frame, text or leader, is drawn over one of them;
  - a balloon put on an imported frame later: imported again the frame makes way,
    the balloon does not; a frame the user moved stays, even under one;
  - with nothing having drawn the page the import works, and does not draw it.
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
    """Where a mark is drawn over an item: their lines crossing, or one's line in
    the other's text"""
    import TechDrawPMI

    boxes, lines = ours
    out = []
    for b in theirs[0]:
        out += [("text", b) for p, q in lines if TechDrawPMI._clip(b, p, q)][:1]
    for p, q in theirs[1]:
        out += [("line", p, q) for a, b in lines if TechDrawPMI._crosses(a, b, p, q)][:1]
        out += [("line in text", p, q) for b in boxes if TechDrawPMI._clip(b, p, q)][:1]
    return out


def plate(doc):
    shape = Part.makeBox(80, 50, 10)
    for x in (15, 65):
        shape = shape.cut(Part.makeCylinder(4, 10, V(x, 25, 0)))
    part = Annotated(doc, shape)
    part.on("GeometricTolerance", "Flat", V(5, 5, 10), Characteristic="Flatness", Value=0.05)
    part.on("GeometricTolerance", "Bore", V(69, 25, 5), Characteristic="Cylindricity",
            Value=0.1)
    part.on("Datum", "DatumT", V(5, 5, 10), Letter="T")
    part.add("Dimension", "Across", Type="Width", Features=[part.feature(V(40, 0, 5),
                                                                        V(40, 50, 5))],
             Plane=FreeCAD.Placement(V(-12, 25, 10), FreeCAD.Rotation()))
    doc.recompute()
    return part


def look(doc, part, page):
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part.solid]
    view.Direction, view.XDirection = V(0, 0, 1), V(1, 0, 0)
    view.ScaleType, view.Scale = "Custom", 1.0
    view.X, view.Y = 200, 170
    doc.recompute()
    drawn(doc)
    return view


def body():
    import TechDrawGui

    doc = FreeCAD.newDocument("Filled")
    part = plate(doc)
    page = new_page(doc)
    view = look(doc, part, page)

    def edge(vertical, side):
        for i, _name in enumerate(view.getEdgeNames()):
            b = view.getEdgeByIndex(i).BoundBox
            if vertical and b.XLength < 1e-6 and b.XMin * side > 30 \
                    or not vertical and b.YLength < 1e-6 and b.YMin * side > 20:
                return "Edge%d" % i

    def item(kind, name, x, y, **props):
        o = doc.addObject("TechDraw::" + kind, name)
        for k, v in props.items():
            setattr(o, k, v)
        page.addView(o)
        o.X, o.Y = x, y
        return o

    item("DrawViewDimension", "Long", 0, 34, Type="DistanceX",
         References2D=[(view, edge(True, -1)), (view, edge(True, 1))])
    item("DrawViewDimension", "Deep", -50, 0, Type="DistanceY",
         References2D=[(view, edge(False, -1)), (view, edge(False, 1))])
    item("DrawViewBalloon", "Balloon", 58, 1, SourceView=view, OriginX=29, OriginY=0, Text="12")
    item("DrawLeaderLine", "Leader", -10, 5, LeaderParent=view,
         WayPoints=[V(0, 0, 0), V(-100, -260, 0), V(-200, -260, 0)])
    item("DrawRichAnno", "Rich", -62, 14, AnnoParent=view, AnnoText="<p>Deburr all edges</p>")
    item("DrawViewAnnotation", "Hardness", 265, 185, Text=["Hardened", "58 HRC"])
    doc.recompute()
    settle(1.5)
    own = [o for o in page.Views if o != view]
    check("the page tells what each of the user's items takes",
          all(any(papers(page).get(o.Name, ((), ()))) for o in own),
          {n: (len(b), len(li)) for n, (b, li) in papers(page).items()})

    def where(items):
        return {o.Name: (o.X.Value, o.Y.Value) for o in items}

    def clean(what, ours=None):
        on = papers(page)
        marks = ours or imported(view)
        hits = {(m.Label, o.Name): got for m in marks for o in own
                for got in [over(on[m.Name], on[o.Name])] if got}
        check(what, len(marks) > 0 and all(on[m.Name][1] for m in marks) and not hits,
              {k: v[:2] for k, v in hits.items()})

    was = where(own)
    run("TechDraw_ImportModelAnnotations", view)
    check("the marks come", sorted(o.Source.Name for o in imported(view))
          == ["Across", "Bore", "DatumT", "Flat"], [o.Label for o in imported(view)])
    check("none of the user's items moves", where(own) == was, (was, where(own)))
    clean("no mark is drawn over one of them")
    TechDrawGui.renderPageVg(page, os.path.join(OUT, "page.png"), 2200, 1556)

    # A balloon on a frame no one moved
    marks = {o.Source.Name: o for o in imported(view)}
    flat, bore = marks["Flat"], marks["Bore"]
    own.append(item("DrawViewBalloon", "Later", flat.X.Value + 1, flat.Y.Value,
                    SourceView=view, OriginX=0, OriginY=-15, Text="7"))
    # and one frame moved by the user, with one on it as well
    bore.X = bore.X.Value + 3
    under = item("DrawViewBalloon", "Over", bore.X.Value, bore.Y.Value, SourceView=view,
                 OriginX=10, OriginY=-20, Text="8")
    doc.recompute()
    settle(1)
    on = papers(page)
    check("before importing again the balloon is on the frame",
          bool(over(on[flat.Name], on["Later"])))
    was = where(own + [under])
    at = (bore.X.Value, bore.Y.Value)
    run("TechDraw_ImportModelAnnotations", view)
    check("again, no item of the user's moves", where(own + [under]) == was)
    clean("the frames no one moved make way",
          [o for o in imported(view) if o != bore])
    check("the one the user moved stays", (bore.X.Value, bore.Y.Value) == at, at)

    # A page nothing has drawn
    doc = FreeCAD.newDocument("Closed")
    part = plate(doc)
    closed = new_page(doc, show=False)
    view = look(doc, part, closed)
    unseen = TechDrawGui.itemsOnPaper(closed) is None
    views = len(FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView))
    run("TechDraw_ImportModelAnnotations", view)
    check("on a page nothing has drawn the marks come too", unseen
          and len(imported(view)) == 4, (unseen, [o.Label for o in imported(view)]))
    check("and it is not drawn for it", TechDrawGui.itemsOnPaper(closed) is None
          and len(FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)) == views)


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
