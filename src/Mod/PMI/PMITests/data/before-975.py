# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes the documents of before 975 that TestReferences reads (PMITests/data/before-975-*):
annotations on feature objects, PMI::TolerancedFeature, of every kind there was. Run with
a build whose PMI still makes them (the ones here are of 835dd6a8d1, the commit before the
annotations held their references), the folder to write to in PMI_OLD_OUT:

    FreeCADCmd before-975.py

Beside each document its .json: what each annotation said and where it was, as that build
had it -- "made", in the session that made it; "opened", the document opened again by that
build; "recomputed", every object of it computed again after that -- which the reader has
to give again: opened as "opened", computed again as "recomputed".

The documents are saved without their history: that holds the folder a document was saved
in and the path of this script, and these are read by everyone.
"""
import json
import os
import sys

import FreeCAD as App
import Part
import PMI
import PartDesign  # noqa: F401

V = App.Vector
OUT = os.environ["PMI_OLD_OUT"]
# 1: the history is kept beside a document, not in it
PARAMS = App.ParamGet("User parameter:BaseApp/Preferences/Document")
HISTORY = PARAMS.GetInt("TransactionLog", 2)
PARAMS.SetInt("TransactionLog", 1)


def face_at(shape, point):
    for i, f in enumerate(shape.Faces):
        if f.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def edge_at(shape, point):
    for i, e in enumerate(shape.Edges):
        if e.distToShape(Part.Vertex(point))[0] < 1e-6:
            return "Edge%d" % (i + 1)
    raise AssertionError("no edge at %s" % point)


def vertex_at(shape, point):
    for i, v in enumerate(shape.Vertexes):
        if v.Point.distanceToPoint(point) < 1e-6:
            return "Vertex%d" % (i + 1)
    raise AssertionError("no vertex at %s" % point)


def body(doc, holes=((20, 10, 3),)):
    b = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    b.addObject(box)
    box.Length, box.Width, box.Height = 60, 40, 10
    for i, (x, y, r) in enumerate(holes):
        h = doc.addObject("PartDesign::SubtractiveCylinder", "Hole%d" % (i + 1))
        b.addObject(h)
        h.Radius, h.Height = r, 10
        h.Placement.Base = V(x, y, 0)
    s = doc.addObject("PMI::AnnotationSet", "PMI")
    b.addObject(s)
    doc.recompute()
    return b, s, b.SolidBodies[0]


class Maker:
    def __init__(self, doc, aset):
        self.doc, self.set = doc, aset

    def add(self, kind, name, **props):
        o = self.doc.addObject("PMI::" + kind, name)
        self.set.addObject(o)
        for k, v in props.items():
            setattr(o, k, v)
        return o

    def on(self, solid, subs, kind=None):
        return PMI.feature(self.set, solid, subs, kind) if kind else PMI.feature(self.set, solid, subs)


def told(doc):
    """what each annotation says, is on and looks like"""
    def refs(f):
        return {"kind": f.Kind, "on": [[o.Name, [s for s in subs]] for o, subs in f.References],
                "condition": f.Condition, "message": f.ConditionMessage, "size": f.IsSize}

    out = {}
    for o in doc.Objects:
        if not o.TypeId.startswith("PMI::") or o.TypeId in ("PMI::TolerancedFeature", "PMI::AnnotationSet"):
            continue
        d = {"type": o.TypeId, "label": o.Label}
        feats = list(o.Features) if "Features" in o.PropertiesList else \
            [o.Feature] if getattr(o, "Feature", None) else []
        d["references"] = [refs(f) for f in feats]
        for p in ("Condition", "ConditionMessage", "EquivalentText", "Type", "Characteristic", "Letter",
                  "TargetType", "Number", "AngleSide", "AutoPlace"):
            if p in o.PropertiesList:
                d[p] = getattr(o, p)
        for p in ("Nominal", "Upper", "Lower", "Value"):
            if p in o.PropertiesList:
                d[p] = round(float(getattr(getattr(o, p), "Value", getattr(o, p))), 9)
        if "Plane" in o.PropertiesList:
            d["Plane"] = [round(v, 7) for v in tuple(o.Plane.Base) + tuple(o.Plane.Rotation.Q)]
            b = o.Presentation.BoundBox if not o.Presentation.isNull() else None
            d["drawn"] = None if b is None else [round(v, 6) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]
        for p in ("AttachedTo", "DatumSystem", "Composite"):
            if getattr(o, p, None):
                d[p] = getattr(o, p).Name
        if "Targets" in o.PropertiesList:
            d["Targets"] = [t.Name for t in o.Targets]
        if "Views" in o.PropertiesList:
            d["Views"] = [v.Name for v in o.Views]
        if o.TypeId in ("PMI::Datum", "PMI::DatumTarget") and not o.Shape.isNull():
            d["shape"] = o.Shape.ShapeType
        out[o.Name] = d
    checks = sorted([o.Name, sev, msg] for o, sev, msg in PMI.check(doc.PMI) if not o.TypeId.endswith("TolerancedFeature"))
    return {"annotations": out, "check": checks}


def save(doc, name):
    # settled: an annotation placed after another one is placed again once that
    # has its place
    for _ in range(3):
        for o in doc.Objects:
            o.touch()
        doc.recompute()
    path = os.path.join(OUT, "before-975-%s.FCStd" % name)
    doc.saveAs(path)
    said = {"made": told(doc)}
    n = {}
    for o in doc.Objects:
        n[o.TypeId] = n.get(o.TypeId, 0) + 1
    App.Console.PrintMessage("MADE %s %d bytes %s\n" % (name, os.path.getsize(path), n))
    App.Console.PrintMessage("SAID %s\n" % [(o.Name, o.Condition, o.ConditionMessage) for o in doc.Objects
                                          if getattr(o, "Condition", "Ok") != "Ok"])
    App.closeDocument(doc.Name)
    # and as this build has it back
    doc = App.openDocument(path)
    said["opened"] = told(doc)
    for o in doc.Objects:
        o.touch()
    doc.recompute()
    said["recomputed"] = told(doc)
    App.closeDocument(doc.Name)
    with open(os.path.join(OUT, "before-975-%s.json" % name), "w", newline="\n") as f:
        json.dump(said, f, indent=1, sort_keys=True)
        f.write("\n")
    for when in ("opened", "recomputed"):
        a, b = json.dumps(said["made"], sort_keys=True), json.dumps(said[when], sort_keys=True)
        App.Console.PrintMessage("BACK %s %s: %s\n" % (name, when, "as made" if a == b else "NOT as made"))


def kinds():
    doc = App.newDocument("Kinds")
    pins = [(8, 8, 3), (52, 8, 3), (8, 32, 3), (52, 32, 3), (30, 20, 6)]
    b, s, solid = body(doc, pins)
    m, sh = Maker(doc, s), solid.Shape
    wall = [face_at(sh, V(x + r, y, 5)) for x, y, r in pins]
    top, bottom, left, right, front, back = (face_at(sh, V(*p)) for p in (
        (30, 5, 10), (30, 5, 0), (0, 5, 5), (60, 5, 5), (30, 0, 5), (30, 40, 5)))
    a = m.add("Datum", "DatumA", Letter="A", Feature=m.on(solid, [bottom]))
    m.add("Datum", "DatumB", Letter="B", Feature=m.on(solid, [wall[4]], "Axis"))
    ts = [m.add("DatumTarget", "Target%d" % (i + 1), TargetType="Point", Number=i + 1,
                Target=App.Placement(p, App.Rotation(V(1, 0, 0), 0)), Feature=m.on(solid, [top]))
          for i, p in enumerate((V(5, 20, 10), V(55, 20, 10), V(30, 36, 10)))]
    ts.append(m.add("DatumTarget", "TargetArea", TargetType="Area", Number=4, Feature=m.on(solid, [left])))
    m.add("Datum", "DatumC", Letter="C", Targets=ts)
    ab = m.add("DatumReferenceFrame", "SystemAB", Compartments=["A", "B(M)"])
    # two on one place, stacked: the size and the position of the bore, and the datum there
    dia = m.add("Dimension", "Diameter", Type="Diameter", Features=[m.on(solid, [wall[4]], "Axis")], Upper=0.021)
    pos = m.add("GeometricTolerance", "Position", Characteristic="Position", ZoneShape="Diameter", Value=0.1,
                Modifiers=[], DatumSystem=ab, Feature=m.on(solid, [wall[4]], "Axis"))
    pos.AttachedTo = PMI.stackUnder(pos)
    # four holes as one
    m.add("Dimension", "FourHoles", Type="Diameter", Features=[m.on(solid, wall[:4])], Upper=0.1, Lower=-0.1)
    m.add("GeometricTolerance", "FourPositions", Characteristic="Position", ZoneShape="Diameter", Value=0.2,
          DatumSystem=ab, Feature=m.on(solid, wall[:4]))
    m.add("Dimension", "Width", Type="Width", Features=[m.on(solid, [left, right])], Basic=True)
    m.add("GeometricTolerance", "Middle", Characteristic="Position", Value=0.3, DatumSystem=ab,
          Feature=m.on(solid, [front, back], "CentrePlane"))
    m.add("Dimension", "Between", Type="Distance", Features=[m.on(solid, [wall[0]], "Axis"), m.on(solid, [wall[1]], "Axis")])
    m.add("Dimension", "Corners", Type="Distance", Features=[
        m.on(solid, [vertex_at(sh, V(0, 0, 10))]), m.on(solid, [vertex_at(sh, V(60, 40, 10))])])
    m.add("Dimension", "Square", Type="Angle", Features=[m.on(solid, [front]), m.on(solid, [left])])
    m.add("Dimension", "Depth", Type="Depth", Features=[m.on(solid, [wall[4]])])
    m.add("Dimension", "Along", Type="CurveLength", Features=[m.on(solid, [edge_at(sh, V(30, 0, 10))])])
    m.add("Dimension", "Rim", Type="Radius", Features=[m.on(solid, [edge_at(sh, V(36, 20, 10))])])
    m.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05, Feature=m.on(solid, [top]))
    m.add("GeometricTolerance", "Straight", Characteristic="Straightness", Value=0.02,
          Feature=m.on(solid, [edge_at(sh, V(0, 20, 10))]))
    m.add("GeometricTolerance", "AllOver", Characteristic="ProfileOfSurface", Value=0.5,
          Feature=m.on(solid, [], "WholePart"))
    up = m.add("GeometricTolerance", "Upper", Characteristic="Position", ZoneShape="Diameter", Value=0.4,
               DatumSystem=ab, Feature=m.on(solid, wall[:4]))
    m.add("GeometricTolerance", "Lower", Characteristic="Position", ZoneShape="Diameter", Value=0.1,
          Feature=m.on(solid, wall[:4]), Composite=up)
    view = m.add("View", "Front")
    m.add("Note", "OnFace", Text=["BREAK EDGES", "0.2 MAX"], Feature=m.on(solid, [right]), Views=[view])
    m.add("Note", "OnNothing", Text=["GENERAL NOTE"])
    m.add("Hole", "Bore", Diameter=12, HasDepth=True, Depth=10, Feature=m.on(solid, [wall[4]]))
    # moved by hand: not placed again
    moved = m.add("Dimension", "Moved", Type="Distance", Features=[m.on(solid, [front]), m.on(solid, [back])])
    doc.recompute()
    moved.AutoPlace = False
    p = moved.Plane
    p.Base = p.Base + V(12, 0, 0)
    moved.Plane = p
    # a cone, a ball and a ring, beside the body: no set of theirs, on the body's
    save(doc, "kinds")


def beside():
    """a part that is no body, with a cone, a ball and a fillet, and curves beside it"""
    doc = App.newDocument("Beside")
    solid = Part.makeBox(40, 40, 10).fuse(Part.makeCone(8, 4, 10, V(10, 10, 10))).fuse(
        Part.makeSphere(6, V(30, 30, 14)))
    solid = solid.removeSplitter()
    solid = solid.makeFillet(2, [e for e in solid.Edges if abs(e.CenterOfMass.x) < 1e-6 and abs(e.CenterOfMass.z - 10) < 1e-6])
    part = doc.addObject("Part::Feature", "Part")
    part.Shape = solid
    curves = doc.addObject("Part::Feature", "Curves")
    curves.Shape = Part.makeCompound([Part.makeCircle(5, V(10, 30, 12)), Part.makeLine(V(0, 0, 20), V(20, 0, 20))])
    s = PMI.getSet(part)
    s.Label = "PMI"
    m = Maker(doc, s)
    of = lambda t: ["Face%d" % (i + 1) for i, f in enumerate(part.Shape.Faces) if f.Surface.TypeId == "Part::Geom" + t]
    cone, ball, fillet = of("Cone"), of("Sphere"), of("Cylinder")
    m.add("Dimension", "ConeAngle", Type="AngularSize", Features=[m.on(part, cone[:1])])
    m.add("Dimension", "Ball", Type="SphericalDiameter", Features=[m.on(part, ball)])
    m.add("Dimension", "Fillet", Type="Radius", Features=[m.on(part, fillet[:1])])
    m.add("GeometricTolerance", "BallPlace", Characteristic="Position", ZoneShape="SphericalDiameter", Value=0.2,
          Feature=m.on(part, ball[:1], "CentrePoint"))
    m.add("GeometricTolerance", "Tip", Characteristic="Position", Value=0.2, Feature=m.on(part, cone[:1], "Apex"))
    # on the part and on a curve beside it, as a STEP file's thread is
    both = m.add("TolerancedFeature", "Feature", References=[(part, ("Face1",)), (curves, ("Edge1",))])
    m.add("GeometricTolerance", "OnBoth", Characteristic="ProfileOfSurface", Value=0.3, Feature=both)
    save(doc, "beside")


def edited():
    """references found again and lost"""
    doc = App.newDocument("Edited")
    b, s, solid = body(doc, [(30, 20, 5)])
    m = Maker(doc, s)
    lid = doc.addObject("PartDesign::AdditiveBox", "Lid")
    b.addObject(lid)
    lid.Length, lid.Width, lid.Height = 12, 40, 5
    lid.Placement.Base = V(0, 0, 10)
    doc.recompute()
    at = lambda *p: face_at(solid.Shape, V(*p))
    m.add("GeometricTolerance", "ByGeometry", Characteristic="Flatness", Value=0.1, Feature=m.on(solid, [at(6, 5, 15)]))
    m.add("Dimension", "Split", Type="Distance", Features=[m.on(solid, [at(30, 5, 0)]), m.on(solid, [at(40, 5, 10)])])
    # (one of the two faces of a width lost is not here: what a link of several does with
    # its lost one when the document is opened is the part's, register 979)
    m.add("GeometricTolerance", "Lost", Characteristic="Flatness", Value=0.1, Feature=m.on(solid, [at(30, 0, 5)]))
    m.add("Dimension", "Kept", Type="Diameter", Features=[m.on(solid, [at(35, 20, 5)], "Axis")])
    m.add("Datum", "DatumA", Letter="A", Feature=m.on(solid, [at(30, 5, 0)]))
    doc.recompute()
    # the lid made again by another feature
    b.removeObject(lid)
    doc.removeObject(lid.Name)
    lid = doc.addObject("PartDesign::AdditiveBox", "Lid2")
    b.addObject(lid)
    lid.Length, lid.Width, lid.Height = 12, 40, 5
    lid.Placement.Base = V(0, 0, 10)
    doc.recompute()
    # the top cut in two, the front taken away
    slot = doc.addObject("PartDesign::SubtractiveBox", "Slot")
    b.addObject(slot)
    slot.Length, slot.Width, slot.Height = 2, 42, 2
    slot.Placement.Base = V(50, -1, 9)
    skin = doc.addObject("PartDesign::AdditiveBox", "Skin")
    b.addObject(skin)
    skin.Length, skin.Width, skin.Height = 60, 1, 10
    skin.Placement.Base = V(0, -1, 0)
    doc.recompute()
    save(doc, "edited")


for make in (kinds, beside, edited):
    try:
        make()
    except Exception:
        import traceback
        App.Console.PrintError("FAILED %s\n%s\n" % (make.__name__, traceback.format_exc()))
PARAMS.SetInt("TransactionLog", HISTORY)
