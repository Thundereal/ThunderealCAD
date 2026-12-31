# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value of every kind is the same after a save, in a file and in a folder.

Register 1587. A folder has as text what a file keeps beside the document. A mesh was written so
and not read: it was empty after the open, valid, and written over with nothing once its object
was changed. Nothing had looked at it, as the tests of values had files of their own only.

A document gets one property of every type the program knows, with a value that is not the one it
has to begin with. Saved, opened, saved again and opened, with an edit of something else between,
each says what it said before. A type that no value is given here is in WITHOUT, by its name: a new
one is to be given one.
"""

import os
import re
import uuid

import FreeCAD
import Part

from .LostFileSaveTest import LostFileSaveTest as _Base

V = FreeCAD.Vector
MODULES = ("Mesh", "Points", "Fem", "Path", "Sketcher", "TechDraw", "Spreadsheet", "Materials",
           "Robot")
# Not looked at here: made by the program alone, or by objects of their own. A drawing's are in
# TDTest/FolderDrawingTest.py, results in femtest/app/test_results_in_a_folder.py, curvatures,
# which Python does not set, in tests/src/Mod/Mesh and Points
WITHOUT = {
    "App::PropertyAnimationTracks", "App::PropertyElementAppearance",
    "App::PropertyExpressionEngine", "App::PropertyHistory", "App::PropertyPersistentObject",
    "Fem::PropertyPostDataObject", "Materials::PropertyMaterial", "Mesh::PropertyCurvatureList",
    "Part::PropertyShapeCache", "Part::PropertyShapeHistory", "Part::PropertyShapeStore",
    "PartDesign::PropertySheetModel",
    "Points::PropertyCurvatureList",
    "TechDraw::PropertyCenterLineList", "TechDraw::PropertyCosmeticEdgeList",
    "TechDraw::PropertyCosmeticVertexList", "TechDraw::PropertyGeomFormatList",
    "TechDraw::PropertyHatchLines", "TechDraw::PropertyProjectedGeometry",
    # Of the sheet, which is
    "Spreadsheet::PropertyColumnWidths", "Spreadsheet::PropertyRowHeights",
    "Spreadsheet::PropertySheet",
}


def modules():
    found = {}
    for name in MODULES:
        try:
            found[name] = __import__(name)
        except ImportError:
            pass
    return found


def samples(test, doc, mods):
    """By type a value, or what makes it of the object and the name"""
    attached = test.path("attached.txt")
    with open(attached, "w", encoding="utf-8") as file:
        file.write("attached")
    look = FreeCAD.Material()
    look.DiffuseColor = (0.2, 0.4, 0.6)
    box, target = Part.makeBox(1, 2, 3), doc.Target
    place = FreeCAD.Placement(V(1, 2, 3), FreeCAD.Rotation(V(0, 0, 1), 30))
    face = (target, ["Face1"])
    told = {
        "App::PropertyAppearance": look, "App::PropertyAppearanceList": [look, look],
        "App::PropertyBool": True, "App::PropertyBoolList": [True, False, True],
        "App::PropertyColor": (0.2, 0.4, 0.6, 0.0),
        "App::PropertyColorList": [(0.2, 0.4, 0.6, 0.0), (1.0, 0.0, 0.0, 0.0)],
        "App::PropertyFile": attached, "App::PropertyFileIncluded": attached,
        "App::PropertyFileIncludedList": {"one": attached}, "App::PropertyPath": "a/path",
        "App::PropertyFloatConstraint": 2.5, "App::PropertyFloatList": [1.5, 2.5],
        "App::PropertyFont": "Sans", "App::PropertyIntPairList": [(1, 2), (3, 4)],
        "App::PropertyInteger": 7, "App::PropertyIntegerConstraint": 7,
        "App::PropertyIntegerList": [1, 2, 3], "App::PropertyIntegerSet": [1, 2, 3],
        "App::PropertyMap": {"key": "value"}, "App::PropertyMatrix": place.toMatrix(),
        "App::PropertyMatrixList": [place.toMatrix()], "App::PropertyPercent": 30,
        "App::PropertyPlacement": place, "App::PropertyPlacementList": [place, place],
        "App::PropertyPythonObject": {"key": [1, 2]}, "App::PropertyRotation": place.Rotation,
        "App::PropertyString": "a < text", "App::PropertyStringIncluded": "a text\nof two lines",
        "App::PropertyStringList": ["one", "two"],
        "App::PropertyUUID": str(uuid.UUID(int=5)), "App::PropertyVectorList": [V(1, 2, 3), V(4)],
        "Mesh::PropertyNormalList": [V(1, 0, 0), V(0, 1, 0)],
        "Points::PropertyNormalList": [V(1, 0, 0), V(0, 1, 0)],
        "Points::PropertyGreyValueList": [0.25, 0.5],
        "Part::PropertyPartShape": box, "Part::PropertyTopoShapeList": [box, Part.makeSphere(2)],
        "Part::PropertyGeometryList": [Part.LineSegment(V(), V(1, 2, 0)), Part.Circle()],
        "Part::PropertyFilletEdges": [(1, 1.0, 1.5)],
        "Part::PropertyFilletSegments": [("Edge1", [(0.25, 1.5, 0.5), (0.75, 2.5, 0.0)])],
        "Part::PropertyChamferEdges": [("Edge1", 1.0, 2.0), ("Edge2", 1.5)],
        "Part::PropertyFilletCorners": {"Vertex1": (0.5, {"Edge1": 1.5})},
    }
    for name in doc.Target.supportedProperties():
        if re.match(r"App::Property(X?Link|Placement)(Child|Global|Hidden|Link)?$", name):
            told.setdefault(name, target)
        elif re.match(r"App::PropertyLinkList|App::PropertyXLinkList$", name):
            told[name] = [target, doc.Other]
        elif re.match(r"App::PropertyX?LinkSub(Child|Global|Hidden)?$", name):
            told[name] = face
        elif re.match(r"App::PropertyX?LinkSubList", name):
            told[name] = [face, (doc.Other, ["Edge1"])]
    # Known where something else has loaded its module, as in the whole suite
    told["Inspection::PropertyDistanceList"] = [1.5, 2.5]
    if "Mesh" in mods:
        told["Mesh::PropertyMeshKernel"] = mods["Mesh"].createBox(1, 2, 3)
        told["Mesh::PropertyMaterial"] = {
            "binding": 2, "ambientColor": [(1.0, 0.0, 0.0, 0.0)],
            "diffuseColor": [(0.0, 1.0, 0.0, 0.0)], "specularColor": [(0.0, 0.0, 1.0, 0.0)],
            "emissiveColor": [(0.0, 0.0, 0.0, 0.0)], "shininess": [0.5], "transparency": [0.25]}
    if "Points" in mods:
        cloud = mods["Points"].Points()
        cloud.addPoints([(1, 2, 3), (4, 5, 6)])
        told["Points::PropertyPointKernel"] = cloud
    if "Fem" in mods:
        mesh = mods["Fem"].FemMesh()
        for at in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)):
            mesh.addNode(*[float(x) for x in at])
        mesh.addVolume([1, 2, 3, 4])
        told["Fem::PropertyFemMesh"] = mesh
    if "Path" in mods:
        told["Path::PropertyPath"] = mods["Path"].Path("G0 X1 Y2\nG1 X3 Y4 F100")
    if "Robot" in mods:
        told["Robot::PropertyTrajectory"] = mods["Robot"].Trajectory([
            mods["Robot"].Waypoint(place, "LIN", 'the "first"'),
            mods["Robot"].Waypoint(FreeCAD.Placement(V(7, 8, 9), FreeCAD.Rotation()), "PTP", "P2")])
    if "Sketcher" in mods:
        told["Sketcher::PropertyConstraintList"] = [
            mods["Sketcher"].Constraint("DistanceX", 0, 2.5)]
    return told


def says(obj, name):
    value = getattr(obj, name)
    kind = obj.getTypeIdOfProperty(name)
    if kind in ("Part::PropertyPartShape",):
        value = [value]
        kind = "Part::PropertyTopoShapeList"
    if kind == "Part::PropertyTopoShapeList":
        return [(s.ShapeType, len(s.Faces), round(s.Volume, 6)) for s in value if not s.isNull()]
    if kind == "Mesh::PropertyMeshKernel":
        points, facets = value.Topology
        return [tuple(round(x, 5) for x in p) for p in points], facets
    if kind == "Points::PropertyPointKernel":
        return [tuple(p) for p in value.Points]
    if kind == "Fem::PropertyFemMesh":
        return sorted((n, tuple(p)) for n, p in value.Nodes.items()), value.VolumeCount
    if kind == "Path::PropertyPath":
        return value.toGCode()
    if kind == "Robot::PropertyTrajectory":
        return [(p.Name, p.Type, tuple(round(x, 5) for x in p.Pos.Base),
                 round(p.Pos.Rotation.Angle, 5)) for p in value.Waypoints]
    if kind in ("App::PropertyFileIncluded",):
        with open(value, "rb") as file:
            return file.read()
    if kind == "App::PropertyFileIncludedList":
        found = {}
        for key in value:
            with open(value[key], "rb") as file:
                found[key] = file.read()
        return found
    if kind == "Part::PropertyGeometryList":
        return [g.Content.split("id=")[0] for g in value]
    if kind == "Sketcher::PropertyConstraintList":
        return [(c.Type, c.First, c.Value) for c in value]
    if kind in ("App::PropertyAppearance", "App::PropertyAppearanceList"):
        items = [value] if hasattr(value, "DiffuseColor") else list(value)
        return [tuple(round(x, 3) for x in m.DiffuseColor) for m in items]
    text = repr(value)
    return re.sub(r"at 0x[0-9a-fA-F]+|at [0-9A-F]{8,}", "", text)


class FolderValuesTest(_Base):
    def filled(self):
        mods = modules()
        doc = self.document()
        doc.recompute()
        told = samples(self, doc, mods)
        self.names, self.without, wrong = {}, set(), []
        for kind in sorted(doc.Target.supportedProperties()):
            name = kind.replace("::", "_")
            obj = doc.addObject("App::FeaturePython", name)
            obj.addProperty(kind, "Value")
            empty = says(obj, "Value") if kind not in ("App::PropertyFileIncluded",
                                                       "Points::PropertyCurvatureList") else None
            if kind == "App::PropertyEnumeration":
                obj.Value = ["one", "two"]
                obj.Value = "two"
            elif kind in told:
                try:
                    obj.Value = told[kind]
                except Exception as error:
                    wrong.append("%s: %s" % (kind, error))
                    continue
            elif isinstance(empty, str) and re.match(r"0\.0\b", empty):
                obj.Value = 2.5
            elif isinstance(empty, str) and empty.startswith("Vector "):
                obj.Value = V(1, 2, 3)
            else:
                self.without.add(kind)
                doc.removeObject(name)
                continue
            if says(obj, "Value") == empty:
                wrong.append(kind + ": it is what it was to begin with")
                continue
            self.names[name] = says(obj, "Value")
        self.assertEqual(wrong, [])
        if "Spreadsheet" in mods:
            sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
            sheet.set("A1", "=1 + 2")
            sheet.set("B2", "text")
            sheet.setColumnWidth("A", 77)
            sheet.setRowHeight("2", 55)
        doc.recompute()
        return doc

    def compared(self, path, step):
        doc = FreeCAD.openDocument(path)
        for name, had in self.names.items():
            with self.subTest(step=step, kind=name):
                self.assertEqual(says(doc.getObject(name), "Value"), had)
        if doc.getObject("Sheet"):
            sheet = doc.Sheet
            with self.subTest(step=step, kind="Sheet"):
                self.assertEqual(
                    (sheet.A1, sheet.getContents("A1"), sheet.B2, sheet.getColumnWidth("A"),
                     sheet.getRowHeight("2")), (3, "=1 + 2", "text", 77, 55))
        return doc

    def testEveryKindOfValue(self):
        for form in ("file", "folder"):
            made = self.filled()
            path = self.path("kinds.TStd" if form == "file" else "kinds")
            if form == "folder":
                os.makedirs(path)
            made.saveAs(path)
            FreeCAD.closeDocument(made.Name)
            doc = self.compared(path, form + ", opened")
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            doc = self.compared(path, form + ", saved again")
            doc.Other.Length = 12
            for name in self.names:
                doc.getObject(name).Label2 = "edited"
            doc.recompute()
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            FreeCAD.closeDocument(self.compared(path, form + ", edited and saved").Name)
        self.assertEqual(self.without - WITHOUT, set(), "types without a value here")

    def testAFolderFromBeforeIsRead(self):
        """It has nothing for a mesh's material: that one is lost, what follows is not"""
        mods = modules()
        if "Mesh" not in mods:
            self.skipTest("made without Mesh")
        doc = self.document()
        told = samples(self, doc, mods)
        held = doc.addObject("App::FeaturePython", "Held")
        for kind, name in (("Mesh::PropertyMaterial", "Look"), ("App::PropertyInteger", "Next"),
                           ("App::PropertyAppearance", "Paint")):
            held.addProperty(kind, name)
            setattr(held, name, told[kind])
        path = self.path("before")
        os.makedirs(path)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        file = os.path.join(path, "Held.xml")
        with open(file, encoding="utf-8", newline="") as text:
            had = text.read()
        left = re.sub(r"<Material file=[^>]*/>", "", had)
        self.assertNotEqual(left, had)
        with open(file, "w", encoding="utf-8", newline="") as text:
            text.write(left)
        held = FreeCAD.openDocument(path).Held
        self.assertEqual((held.Look["binding"], held.Next, says(held, "Paint")),
                         (0, 7, [(0.2, 0.4, 0.6, 1.0)]))

    def testAMeshOfAnotherSystemIsRead(self):
        """The lines of a UNV file end as they do where it was written"""
        try:
            import Fem
        except ImportError:
            self.skipTest("made without Fem")
        mesh = samples(self, self.document(), modules())["Fem::PropertyFemMesh"]
        path = self.path("own.unv")
        mesh.write(path)
        with open(path, "rb") as file:
            text = file.read().replace(b"\r\n", b"\n")
        for name, lines in (("LF", text), ("CRLF", text.replace(b"\n", b"\r\n"))):
            with self.subTest(name):
                path = self.path(name + ".unv")
                with open(path, "wb") as file:
                    file.write(lines)
                read = Fem.read(path)
                self.assertEqual((read.NodeCount, read.VolumeCount), (4, 1))

    def document(self):
        doc = FreeCAD.newDocument("Kinds")
        doc.addObject("Part::Box", "Other")
        doc.addObject("Part::Box", "Target")
        return doc


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in FolderValuesTest.__dict__:
        setattr(FolderValuesTest, _name, None)
del _Base
