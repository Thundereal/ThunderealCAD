# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Model Annotations on a view that is not on its page by itself (register
881): one of a projection group, one in a clip group, a section and a detail.

Found trying 877: on a view of a projection group the marks were made and put on
no page. Nothing was seen, and the command said they had come.

A step, its lower floor half way up, marked on its floor, its front, its right and
one hole; its projection group, front, top and right. Claims, by what the page
draws:
  - on each view of the group its marks are drawn, near that view and on the sheet;
  - the group moved, and its scale halved: they go along;
  - a section made from the group's front view gets the floor's mark; a detail gets
    none and the notice says so;
  - in a clip group the frames are inside its frame, where they are seen;
  - a view on no page: nothing is made, and the notice says so;
  - the top view taken out of the group: its marks go with it, the others stay.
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


def middle(paper):
    """The middle of an item's texts and lines on the paper"""
    boxes, lines = paper
    pts = [p for line in lines for p in line] + [q for b in boxes for q in (b[:2], b[2:])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def body():
    doc = FreeCAD.newDocument("Groups")
    step = Part.makeBox(60, 40, 8).fuse(Part.makeBox(25, 40, 16)).removeSplitter()
    part = Annotated(doc, step.cut(Part.makeCylinder(4, 8, V(45, 20, 0))))
    floor = V(30, 5, 8)
    part.on("GeometricTolerance", "Floor", floor, Characteristic="Flatness", Value=0.05)
    part.on("GeometricTolerance", "Bore", V(41, 20, 4), Characteristic="Cylindricity",
            Value=0.1)
    part.on("Datum", "DatumC", V(30, 0, 4), facing=V(0, -1, 0), Letter="C")
    part.on("Datum", "DatumR", V(60, 20, 4), facing=V(1, 0, 0), Letter="R")
    page = new_page(doc)
    group = doc.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [part.solid]
    group.addProjection("Front")
    group.Anchor.Direction, group.Anchor.XDirection = V(0, -1, 0), V(1, 0, 0)
    group.ScaleType, group.Scale = "Custom", 1.0
    group.X, group.Y = 150, 180
    doc.recompute()
    group.addProjection("Top")
    group.addProjection("Right")
    doc.recompute()
    drawn(doc)
    views = {v.Type: v for v in group.Views}
    want = {"Front": ["DatumC"], "Top": ["Bore", "Floor"], "Right": ["DatumR"]}
    width, height = page.Template.Width.Value, page.Template.Height.Value
    for kind, names in want.items():
        view = views[kind]
        run("TechDraw_ImportModelAnnotations", view)
        got = imported(view)
        on = papers(page)
        check("%s view of the group: its marks are made" % kind,
              sorted(o.Source.Name for o in got) == names, [o.Label for o in got])
        x, y = group.X.Value + view.X.Value, group.Y.Value + view.Y.Value
        at = [middle(on[o.Name]) if on.get(o.Name, ((), ()))[1] else None for o in got]
        check("%s view: and drawn, by the view, on the sheet" % kind,
              bool(at) and all(p and 0 < p[0] < width and 0 < p[1] < height
                               and abs(p[0] - x) < 75 and abs(p[1] - y) < 60 for p in at),
              (at, (x, y)))

    marks = [o for v in views.values() for o in imported(v)]
    was = {o.Name: middle(p) for o in marks for p in [papers(page).get(o.Name)] if p and p[1]}
    group.X, group.Y = group.X.Value + 20, group.Y.Value + 10
    doc.recompute()
    settle(1)
    now = papers(page)
    moved = {n: tuple(round(a - b, 3) for a, b in zip(middle(now[n]), p))
             for n, p in was.items()}
    check("the group moved, its marks go along", len(moved) == 4
          and set(moved.values()) == {(20.0, 10.0)}, moved)

    places = {o.Name: (o.X.Value, o.Y.Value, o.OriginX.Value, o.OriginY.Value) for o in marks}
    group.Scale = 0.5
    doc.recompute()
    drawn(doc)
    settle(1)
    # A place is told from the view, before its scale: the leader's end is half
    # as far from the view's middle, on the same spot of the part
    on = papers(page)
    off = {}
    for o in marks:
        view = o.SourceView
        x = group.X.Value + view.X.Value + o.OriginX.Value * view.getScale()
        y = group.Y.Value + view.Y.Value + o.OriginY.Value * view.getScale()
        off[o.Source.Name] = min(((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5
                                 for line in on.get(o.Name, ((), ()))[1] or [((1e9, 0),)]
                                 for p in line)
    check("its scale halved, each leader still ends on its spot of the part",
          len(off) == 4 and max(off.values()) < 1.2
          and places == {o.Name: (o.X.Value, o.Y.Value, o.OriginX.Value, o.OriginY.Value)
                         for o in marks} and views["Front"].getScale() == 0.5, off)

    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    section.BaseView = views["Front"]
    section.Source = [part.solid]
    section.SectionNormal = section.Direction = V(0, 0, 1)
    section.XDirection = V(1, 0, 0)
    section.SectionOrigin = V(30, 20, 12)
    page.addView(section)
    section.ScaleType, section.Scale = "Custom", 1.0
    section.X, section.Y = 330, 210
    doc.recompute()
    drawn(doc)
    run("TechDraw_ImportModelAnnotations", section)
    got = imported(section)
    on = papers(page)
    check("a section of the group's front view gets the floor's mark, drawn",
          "Floor" in [o.Source.Name for o in got]
          and all(on.get(o.Name, ((), ()))[1] for o in got), [o.Label for o in got])

    detail = doc.addObject("TechDraw::DrawViewDetail", "Detail")
    detail.BaseView = views["Top"]
    detail.Source = [part.solid]
    detail.Direction, detail.XDirection = views["Top"].Direction, views["Top"].XDirection
    page.addView(detail)
    detail.AnchorPoint, detail.Radius = V(15, 0, 0), 12
    detail.X, detail.Y = 330, 120
    doc.recompute()
    drawn(doc)
    run("TechDraw_ImportModelAnnotations", detail)
    check("a detail gets none, and the notice says so", not imported(detail)
          and len(SAID) == 1 and "for a detail view, not supported yet: 4" in SAID[0], SAID)

    clip = doc.addObject("TechDraw::DrawViewClip", "Clip")
    page.addView(clip)
    clip.X, clip.Y, clip.Width, clip.Height = 90, 70, 84, 70
    view = doc.addObject("TechDraw::DrawViewPart", "Clipped")
    page.addView(view)
    view.Source = [part.solid]
    view.Direction, view.XDirection = V(0, 0, 1), V(1, 0, 0)
    view.ScaleType, view.Scale = "Custom", 1.0
    doc.recompute()
    drawn(doc)
    run("TechDraw_ClipGroupAdd", clip, view)
    drawn(doc)
    # against its right side: the marks have room on the left alone
    view.X, view.Y = 8, 0
    doc.recompute()
    settle(0.5)
    run("TechDraw_ImportModelAnnotations", view)
    got = imported(view)
    on = papers(page)
    outside = [(o.Label, p) for o in got for line in on.get(o.Name, ((), ()))[1] for p in line
               if not (48 < p[0] < 132 and 35 < p[1] < 105)]
    check("in a clip group the marks are drawn inside its frame",
          sorted(o.Source.Name for o in got) == ["Bore", "Floor"]
          and all(on.get(o.Name, ((), ()))[1] for o in got) and not outside, outside[:4])

    loose = doc.addObject("TechDraw::DrawViewPart", "Loose")
    loose.Source = [part.solid]
    loose.Direction = V(0, 0, 1)
    doc.recompute()
    drawn(doc)
    before = len(doc.Objects)
    run("TechDraw_ImportModelAnnotations", loose)
    check("on no page nothing is made, and the notice says so", len(doc.Objects) == before
          and len(SAID) == 1 and "on no page: 4" in SAID[0], SAID)

    gone = [o.Name for o in imported(views["Top"])]
    kept = [o.Name for o in imported(views["Front"]) + imported(views["Right"])]
    group.removeProjection("Top")
    doc.recompute()
    settle(1)
    on = papers(page)
    check("the top view out of the group: its marks go with it",
          len(gone) == 2 and not [n for n in gone if doc.getObject(n) or n in on], gone)
    check("the others stay", len(kept) == 2 and all(on.get(n, ((), ()))[1] for n in kept), kept)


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
