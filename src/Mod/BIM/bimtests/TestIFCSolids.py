# SPDX-License-Identifier: LGPL-2.1-or-later

"""A solid of an IFC file is read as one, and what is no solid is not (register 1435)

A solid made of facets came in as loose faces, with no volume: also the ones the program had
exported itself."""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import Part

from nativeifc import has_ifcopenshell

# A block's corners 0 to 7, and its sides, each seen from outside
SIDES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
INWARD = [side[::-1] for side in SIDES]
MIXED = SIDES[:3] + INWARD[3:]


def corners(x, y, z, a, b, c):
    flat = ((0, 0), (1, 0), (1, 1), (0, 1))
    return [(x + i * a, y + j * b, z + k * c) for k in (0, 1) for i, j in flat]


BLOCK = corners(0, 0, 0, 1, 2, 3)


class File:
    """An IFC file with a product for each shape, in metres"""

    def __init__(self, model="Model"):
        self.lines = []
        self.products = []
        self.origin = self.add("IFCAXIS2PLACEMENT3D(%s,$,$)", self.point(0, 0, 0))
        text = "IFCGEOMETRICREPRESENTATIONCONTEXT($,'%s',3,1.E-05,%s,$)"
        self.context = self.add(text, model, self.origin)
        self.place = self.add("IFCLOCALPLACEMENT($,%s)", self.origin)
        self.up = self.add("IFCDIRECTION((0.,0.,1.))")

    def add(self, text, *args):
        self.lines.append(text % args)
        return "#%d" % len(self.lines)

    def point(self, *at):
        return self.add("IFCCARTESIANPOINT((%s))" % ",".join(repr(float(v)) for v in at))

    def faces(self, points, sides):
        points = [self.point(*p) for p in points]
        faces = []
        for side in sides:
            loop = self.add("IFCPOLYLOOP((%s))", ",".join(points[i] for i in side))
            faces.append(self.add("IFCFACE((%s))", self.add("IFCFACEOUTERBOUND(%s,.T.)", loop)))
        return ",".join(faces)

    def facets(self, points=BLOCK, sides=SIDES):
        shell = self.add("IFCCLOSEDSHELL((%s))", self.faces(points, sides))
        return self.add("IFCFACETEDBREP(%s)", shell)

    def shell(self, kind, sides=SIDES):
        shell = self.add(kind + "((%s))", self.faces(BLOCK, sides))
        if kind == "IFCCONNECTEDFACESET":
            return self.add("IFCFACEBASEDSURFACEMODEL((%s))", shell)
        return self.add("IFCSHELLBASEDSURFACEMODEL((%s))", shell)

    def triangles(self, closed, sides=SIDES):
        points = ",".join("(%s)" % ",".join(repr(float(v)) for v in p) for p in BLOCK)
        points = self.add("IFCCARTESIANPOINTLIST3D((%s))", points)
        halves = [(s[0], s[i], s[i + 1]) for s in sides for i in (1, 2)]
        halves = ",".join("(%d,%d,%d)" % tuple(i + 1 for i in half) for half in halves)
        return self.add("IFCTRIANGULATEDFACESET(%s,$,%s,(%s),$)", points, closed, halves)

    def curve(self, *points):
        points = [self.point(*p) for p in points]
        return self.add("IFCPOLYLINE((%s))", ",".join(points + points[:1]))

    def extruded(self, a, b, c, hole=False):
        curve = self.curve((0, 0), (a, 0), (a, b), (0, b))
        if hole:
            inner = self.curve((1, 1), (1, 2), (2, 2), (2, 1))
            text = "IFCARBITRARYPROFILEDEFWITHVOIDS(.AREA.,$,%s,(%s))"
            profile = self.add(text, curve, inner)
        else:
            profile = self.add("IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,%s)", curve)
        text = "IFCEXTRUDEDAREASOLID(%s,%s,%s,%r)"
        return self.add(text, profile, self.origin, self.up, float(c))

    def less(self, one, other):
        return self.add("IFCBOOLEANRESULT(.DIFFERENCE.,%s,%s)", one, other)

    def representation(self, *items):
        text = "IFCSHAPEREPRESENTATION(%s,'Body','Body',(%s))"
        return self.add(text, self.context, ",".join(items))

    def mapped(self, *items):
        source = self.representation(*items)
        source = self.add("IFCREPRESENTATIONMAP(%s,%s)", self.origin, source)
        text = "IFCCARTESIANTRANSFORMATIONOPERATOR3D($,$,%s,1.,$)"
        return self.add("IFCMAPPEDITEM(%s,%s)", source, self.add(text, self.point(0, 0, 9)))

    def product(self, name, *items, kind="IFCBUILDINGELEMENTPROXY", more="$,$"):
        shape = self.representation(*items)
        shape = self.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))", shape)
        guid = "1YvctVUKr0kugbFTf53%03d" % len(self.products)
        text = kind + "('%s',$,'%s',$,$,%s,%s," + more + ")"
        self.products.append(self.add(text, guid, name, self.place, shape))
        return self.products[-1]

    def color(self, item, *rgb):
        color = self.add("IFCCOLOURRGB($,%r,%r,%r)", *rgb)
        style = self.add("IFCSURFACESTYLESHADING(%s)", color)
        style = self.add("IFCSURFACESTYLE($,.BOTH.,(%s))", style)
        style = self.add("IFCPRESENTATIONSTYLEASSIGNMENT((%s))", style)
        self.add("IFCSTYLEDITEM(%s,(%s),$)", item, style)
        return item

    def write(self, path, schema):
        unit = self.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
        unit = self.add("IFCUNITASSIGNMENT((%s))", unit)
        text = "IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'Project',$,$,$,$,(%s),%s)"
        project = self.add(text, self.context, unit)
        text = "IFCSITE('2YvctVUKr0kugbFTf53O9L',$,'Site',$,$,%s,$,$,.ELEMENT.,$,$,$,$,$)"
        site = self.add(text, self.place)
        self.add("IFCRELAGGREGATES('3YvctVUKr0kugbFTf53O9L',$,$,$,%s,(%s))", project, site)
        text = "IFCRELCONTAINEDINSPATIALSTRUCTURE('0ZvctVUKr0kugbFTf53O9L',$,$,$,(%s),%s)"
        self.add(text, ",".join(self.products), site)
        with open(path, "w", encoding="ascii") as file:
            file.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\n")
            file.write("FILE_NAME('','2026-12-30T00:00:00',(''),(''),'','','');\n")
            file.write("FILE_SCHEMA(('%s'));\nENDSEC;\nDATA;\n" % schema)
            for number, line in enumerate(self.lines):
                file.write("#%d=%s;\n" % (number + 1, line))
            file.write("ENDSEC;\nEND-ISO-10303-21;\n")


def write(path, schema):
    """The file, and what each product is: the volumes of its solids in m3, and its faces"""
    f = File()
    kinds = {
        "facets": ([6], 6, f.facets()),
        "facets inward": ([6], 6, f.facets(sides=INWARD)),
        "facets either way": ([6], 6, f.facets(sides=MIXED)),
        "facets, one missing": ([], 5, f.facets(sides=SIDES[:5])),
        "two": ([6, 6], 12, f.facets(), f.facets(corners(5, 0, 0, 1, 2, 3))),
        "two that touch": ([6, 6], 12, f.facets(), f.facets(corners(1, 0, 0, 1, 2, 3))),
        "two mapped": ([6, 6], 12, f.mapped(f.facets(), f.facets(corners(1, 0, 0, 1, 2, 3)))),
        "extruded": ([24], 6, f.extruded(2, 3, 4)),
        "extruded with a hole": ([11], 10, f.extruded(3, 4, 1, hole=True)),
        "extruded less facets": (
            [23],
            None,
            f.less(f.extruded(2, 3, 4), f.facets(corners(0.5, 0.5, 3, 1, 1, 2))),
        ),
        "facets less extruded": ([5], None, f.less(f.facets(), f.extruded(1, 1, 1))),
        "open shell": ([], 5, f.shell("IFCOPENSHELL", SIDES[:5])),
        "open shell, either way": ([], 5, f.shell("IFCOPENSHELL", MIXED[:5])),
        "closed surface": ([], 6, f.shell("IFCCLOSEDSHELL")),
        "faces of a surface": ([], 6, f.shell("IFCCONNECTEDFACESET")),
        "surface and solid": ([6], 12, f.shell("IFCCLOSEDSHELL"), f.facets()),
        "solid, open shell, solid": (
            [6, 24],
            17,
            f.facets(),
            f.shell("IFCOPENSHELL", SIDES[:5]),
            f.extruded(2, 3, 4),
        ),
    }
    if schema != "IFC2X3":
        # (the import one by one joins the two halves of a side of a solid)
        kinds["triangles"] = ([6], None, f.triangles(".T."))
        kinds["triangles, not said closed"] = ([6], None, f.triangles("$"))
        kinds["triangles, said open"] = ([], 12, f.triangles(".F."))
        kinds["triangles, open"] = ([], 10, f.triangles(".F.", SIDES[:5]))
    for name, kind in kinds.items():
        f.product(name, *kind[2:])
    f.write(path, schema)
    return {name: kind[:2] for name, kind in kinds.items()}


class _Base(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ifc-solids-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.before = set(FreeCAD.listDocuments())
        self.addCleanup(self.closeDocuments)

    def closeDocuments(self):
        for name in set(FreeCAD.listDocuments()) - self.before:
            FreeCAD.closeDocument(name)

    def shapes(self, doc):
        """The shapes of the products by their names, in metres"""
        shapes = {}
        for obj in doc.Objects:
            if hasattr(obj, "Shape"):
                shape = obj.Shape.copy()
                shape.scale(0.001)
                shapes[obj.Label] = shape
        return shapes

    def imported(self, path):
        from importers import importIFC

        importIFC.open(path)
        return self.shapes(FreeCAD.ActiveDocument)

    def importedOneByOne(self, path):
        import ifcopenshell
        from importers import importIFC

        doc = FreeCAD.newDocument("Solids")
        importIFC.insert(ifcopenshell.open(path), doc.Name)
        return self.shapes(doc)

    def native(self, path):
        from nativeifc import ifc_tools

        doc = FreeCAD.newDocument("Solids")
        ifc_tools.create_document_object(doc, filename=path, silent=True, shapemode=0, strategy=2)
        doc.recompute()
        return self.shapes(doc)


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestIFCSolids(_Base):

    def check(self, read):
        for schema in ("IFC2X3", "IFC4", "IFC4X3_ADD2"):
            path = os.path.join(self.dir, schema + ".ifc")
            wanted = write(path, schema)
            shapes = read(path)
            for name, (volumes, faces) in wanted.items():
                with self.subTest(schema=schema, shape=name):
                    self.assertIn(name, shapes)
                    shape = shapes[name]
                    self.assertTrue(shape.isValid())
                    # of a solid turned inward it is below zero
                    found = [solid.Volume for solid in shape.Solids]
                    self.assertEqual(len(found), len(volumes), found)
                    for one, other in zip(found, volumes):
                        self.assertAlmostEqual(one, other, 4)
                    if faces is not None:
                        self.assertEqual(len(shape.Faces), faces)

    def testImported(self):
        self.check(self.imported)

    def testImportedOneByOne(self):
        self.check(self.importedOneByOne)

    def testOpenedAsIFC(self):
        self.check(self.native)

    def testColorsOfTwoSolids(self):
        import ifcopenshell
        from nativeifc import ifc_generator

        f = File()
        red, blue = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        one, other = f.facets(), f.facets(corners(5, 0, 0, 2, 2, 3))
        f.product("two", f.color(one, *red), f.color(other, *blue))
        path = os.path.join(self.dir, "colors.ifc")
        f.write(path, "IFC2X3")
        file = ifcopenshell.open(path)
        shape, colors = ifc_generator.generate_shape(file, file.by_type("IfcBuildingElementProxy"))
        self.assertEqual([round(solid.Volume / 1e9, 4) for solid in shape.Solids], [6, 12])
        self.assertEqual(len(colors), 12)
        self.assertEqual([color[:3] for color in colors], [red] * 6 + [blue] * 6)

    def testABodyBesideAnAxis(self):
        """... in a file whose contexts do not say which is which"""
        f = File(model="Design")
        axis = f.add("IFCPOLYLINE((%s,%s))", f.point(0, 0), f.point(2, 0))
        axis = f.add("IFCSHAPEREPRESENTATION(%s,'Axis','Curve2D',(%s))", f.context, axis)
        wall = f.product("wall", f.extruded(2, 3, 4), kind="IFCWALL")
        shape = f.lines[int(wall[1:]) - 2]
        self.assertIn("IFCPRODUCTDEFINITIONSHAPE($,$,(", shape)
        f.lines[int(wall[1:]) - 2] = shape.replace("$,$,(", "$,$,(%s," % axis)
        path = os.path.join(self.dir, "axis.ifc")
        f.write(path, "IFC2X3")
        for read in (self.imported, self.importedOneByOne, self.native):
            with self.subTest(way=read.__name__):
                self.assertAlmostEqual(read(path)["wall"].Volume, 24, 4)

    def testExportedAndImported(self):
        from importers import exportIFC

        shapes = {
            "box": Part.makeBox(1000, 2000, 3000),
            "cylinder": Part.makeCylinder(500, 1000),
            "cone": Part.makeCone(500, 200, 1000),
            "lens": Part.makeSphere(1000).common(Part.makeBox(1500, 900, 1500)),
        }
        doc = FreeCAD.newDocument("Exported")
        for name, shape in shapes.items():
            doc.addObject("Part::Feature", name).Shape = shape
        doc.recompute()
        path = os.path.join(self.dir, "exported.ifc")
        exportIFC.export(doc.Objects, path)
        read = self.imported(path)
        for name, shape in shapes.items():
            with self.subTest(shape=name):
                self.assertEqual(len(read[name].Solids), 1)
                self.assertTrue(read[name].isValid())
                # a round one is of facets now
                volume = shape.Volume / 1e9
                self.assertAlmostEqual(read[name].Volume, volume, delta=0.03 * volume)


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestIFCUnread(_Base):
    """What IfcOpenShell cannot read is told to the user, by name (register 1436)"""

    UNREAD = {
        "no depth": "its shape could not be read",
        "no area": "its shape could not be read",
        "half": "a part of its shape could not be read",
        "not closed": "a solid of it does not close and is read as faces",
    }

    def setUp(self):
        super().setUp()
        self.said = []
        FreeCAD.Console.AttachObserver(self.hear)
        self.addCleanup(FreeCAD.Console.DetachObserver, self.hear)
        f = File()
        f.product("facets", f.facets())
        f.product("open shell", f.shell("IFCOPENSHELL", SIDES[:5]))
        f.product("no depth", f.extruded(1, 1, 0))
        f.product("no area", f.facets(corners(0, 0, 0, 1, 0, 0)))
        f.product("half", f.extruded(1, 1, 0), f.extruded(1, 2, 3))
        f.product("not closed", f.facets(sides=SIDES[:5]))
        guid, place = "4YvctVUKr0kugbFTf53000", f.place
        text = "IFCBUILDINGELEMENTPROXY('%s',$,'no representation',$,$,%s,$,$,$)"
        f.products.append(f.add(text, guid, place))
        self.path = os.path.join(self.dir, "unread.ifc")
        f.write(self.path, "IFC4")

    def hear(self, notifier, message, level):
        if level == "Warning" and "IFC: " in message:
            self.said.append(message.strip())

    def check(self, read, left_out=()):
        shapes = read(self.path)
        self.assertEqual(len(self.said), len(self.UNREAD), self.said)
        for name, problem in self.UNREAD.items():
            with self.subTest(shape=name):
                said = [line for line in self.said if "'%s'" % name in line]
                self.assertEqual(len(said), 1, self.said)
                self.assertIn(problem, said[0])
                self.assertEqual("there is no object of it" in said[0], name in left_out)
                self.assertEqual(name not in shapes, name in left_out)

    def testImported(self):
        self.check(self.imported, left_out=("no depth", "no area"))

    def testImportedOneByOne(self):
        self.check(self.importedOneByOne)

    def testOpenedAsIFC(self):
        self.check(self.native)
        doc = FreeCAD.ActiveDocument
        for obj in doc.Objects:
            with self.subTest(shape=obj.Label):
                problem = getattr(obj, "ShapeProblem", "")
                self.assertEqual(problem, self.UNREAD.get(obj.Label, ""))
        # Told once, not at each recompute; and it is in the saved document
        self.said.clear()
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        self.assertEqual(self.said, [])
        path = os.path.join(self.dir, "unread.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(path)
        problems = {o.Label: getattr(o, "ShapeProblem", "") for o in doc.Objects}
        self.assertEqual({k: v for k, v in problems.items() if v}, self.UNREAD)

    def testACachedShape(self):
        """An object keeps its note where its shape is taken from the cache"""
        self.native(self.path)
        doc = FreeCAD.ActiveDocument
        self.said.clear()
        for obj in doc.Objects:
            if hasattr(obj, "Proxy"):
                obj.Proxy.cached = True
            obj.touch()
        doc.recompute()
        problems = {o.Label: getattr(o, "ShapeProblem", "") for o in doc.Objects}
        self.assertEqual({k: v for k, v in problems.items() if v}, self.UNREAD)
        self.assertEqual(self.said, [])

    def testNoFalseAlarm(self):
        """Nothing is said of a space, an opening that voids nothing and a class left out"""
        settings = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
        left_out = settings.GetString("ifcSkip", "")
        self.addCleanup(settings.SetString, "ifcSkip", left_out)
        settings.SetString("ifcSkip", "IfcPlate")
        f = File()
        f.product("space", f.extruded(2, 3, 4), kind="IFCSPACE", more="$,$,$,$")
        f.product("opening", f.extruded(1, 1, 1), kind="IFCOPENINGELEMENT")
        f.product("flat opening", f.extruded(1, 1, 0), kind="IFCOPENINGELEMENT")
        f.product("plate", f.extruded(1, 1, 0), kind="IFCPLATE")
        f.write(self.path, "IFC4")
        self.imported(self.path)
        self.assertEqual(self.said, [])
        self.importedOneByOne(self.path)
        self.assertEqual(self.said, [])

    def testCutAwayByItsOpening(self):
        f = File()
        wall = f.product("wall", f.extruded(2, 3, 4), kind="IFCWALL")
        opening = f.product("opening", f.extruded(2, 3, 4), kind="IFCOPENINGELEMENT")
        guid = "5YvctVUKr0kugbFTf53000"
        f.add("IFCRELVOIDSELEMENT('%s',$,$,$,%s,%s)", guid, wall, opening)
        f.write(self.path, "IFC4")
        for read in (self.imported, self.importedOneByOne, self.native):
            with self.subTest(way=read.__name__):
                self.said.clear()
                read(self.path)
                self.assertEqual(len(self.said), 1, self.said)
                self.assertIn("its openings leave nothing of its shape", self.said[0])

    def testOneOfTwoInAMesh(self):
        """... as native IFC has it in the shape mode Coin"""
        import ifcopenshell
        from nativeifc import ifc_generator

        file = ifcopenshell.open(self.path)
        elements = file.by_type("IfcBuildingElementProxy")
        for cached in (False, True):
            problems = {}
            for element in elements:
                ifc_generator.generate_coin(file, [element], cached, problems)
            told = {element.Name: problem for element, problem in problems.items()}
            wanted = {k: v for k, v in self.UNREAD.items() if k != "not closed"}
            self.assertEqual(told, wanted)

    def testVeryMany(self):
        from importers import importIFCHelper

        f = File()
        for number in range(importIFCHelper.NAMED_PRODUCTS + 5):
            f.product("flat %d" % number, f.extruded(1, 1, 0))
        f.write(self.path, "IFC4")
        said = []

        def hear(notifier, message, level):
            if level == "Warning":
                said.append(message.strip())

        FreeCAD.Console.AttachObserver(hear)
        self.addCleanup(FreeCAD.Console.DetachObserver, hear)
        self.imported(self.path)
        self.assertEqual(len([line for line in said if "'flat " in line]), 20, said)
        self.assertEqual(len([line for line in said if "5 more objects" in line]), 1, said)


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestIFCInfrastructure(_Base):
    """A bridge with a sign that is placed along a line, in IFC4X3 (register 1438)"""

    def setUp(self):
        super().setUp()
        f = File()
        f.product("bridge", f.extruded(4, 1, 1), kind="IFCBRIDGE", more="$,$,$")
        # at 7 along the line, once 100 m aside with that; the coordinates of the last are its own
        aside = f.add("IFCAXIS2PLACEMENT3D(%s,$,$)", f.point(0, 100, 0))
        aside = f.add("IFCLOCALPLACEMENT($,%s)", aside)
        at = f.add("IFCAXIS2PLACEMENT3D(%s,$,$)", f.point(7, 0, 0))
        line = f.add("IFCPOLYLINE((%s,%s))", f.point(0, 0, 0), f.point(20, 0, 0))
        along = f.add("IFCPOINTBYDISTANCEEXPRESSION(IFCLENGTHMEASURE(7.),$,$,$,%s)", line)
        along = f.add("IFCAXIS2PLACEMENTLINEAR(%s,$,$)", along)
        ground = f.place
        for name, relative, coordinates in (
            ("sign", "$", "$"),
            ("sign aside", aside, "$"),
            ("sign aside, by coordinates", aside, at),
        ):
            f.place = f.add("IFCLINEARPLACEMENT(%s,%s,%s)", relative, along, coordinates)
            f.product(name, f.facets(), kind="IFCSIGN")
        f.place = ground
        self.path = os.path.join(self.dir, "bridge.ifc")
        f.write(self.path, "IFC4X3_ADD2")
        self.said = []
        FreeCAD.Console.AttachObserver(self.hear)
        self.addCleanup(FreeCAD.Console.DetachObserver, self.hear)

    def hear(self, notifier, message, level):
        if level in ("Warning", "Error"):
            self.said.append(message.strip())

    def check(self, read):
        shapes = read(self.path)
        for name, volume, corner in (
            ("bridge", 4, (0, 0, 0)),
            ("sign", 6, (7, 0, 0)),
            ("sign aside", 6, (7, 100, 0)),
            ("sign aside, by coordinates", 6, (7, 100, 0)),
        ):
            with self.subTest(shape=name):
                self.assertAlmostEqual(shapes[name].Volume, volume, 4)
                box = shapes[name].BoundBox
                for one, other in zip((box.XMin, box.YMin, box.ZMin), corner):
                    self.assertAlmostEqual(one, other, 4)

    def placements(self):
        import ifcopenshell

        self.file = ifcopenshell.open(self.path)
        return self.file.by_type("IfcLinearPlacement")

    def testTheFallbackOfALinearPlacement(self):
        """... for an ifcopenshell that does not find the place"""
        from importers import importIFCHelper

        found = importIFCHelper.getMappedPlacement
        self.addCleanup(setattr, importIFCHelper, "getMappedPlacement", found)
        importIFCHelper.getMappedPlacement = lambda placement: None
        places = [importIFCHelper.getPlacement(p).Base for p in self.placements()]
        self.assertEqual([tuple(p) for p in places], [(0, 0, 0), (0, 1e5, 0), (7000, 1e5, 0)])
        known = [importIFCHelper.isPlaceKnown(p) for p in self.placements()]
        self.assertEqual(known, [False, False, True])

    def testOnAGrid(self):
        """Told once for the file by native IFC, where such an object is made"""
        f = File()
        axes = []
        for tag, one, other in (("A", (3, 0), (3, 9)), ("1", (0, 4), (9, 4))):
            line = f.add("IFCPOLYLINE((%s,%s))", f.point(*one), f.point(*other))
            axes.append(f.add("IFCGRIDAXIS('%s',%s,.T.)", tag, line))
        guid = "6YvctVUKr0kugbFTf53O9L"
        f.add("IFCGRID('%s',$,$,$,$,%s,$,(%s),(%s),$,$)", guid, f.place, *axes)
        cross = f.add("IFCVIRTUALGRIDINTERSECTION((%s,%s),(0.,0.))", *axes)
        ground, f.place = f.place, f.add("IFCGRIDPLACEMENT(%s,$)", cross)
        for name in ("column", "column 2"):
            f.product(name, f.facets(), kind="IFCCOLUMN")
        f.place = f.add("IFCLOCALPLACEMENT(%s,%s)", f.place, f.origin)
        f.product("on column 2", f.facets())
        f.place = ground
        f.write(self.path, "IFC4")
        self.native(self.path)
        said = [line for line in self.said if "grid" in line]
        self.assertEqual(len(said), 1, self.said)
        self.assertIn("3 objects are placed on a grid", said[0])
        self.assertIn("column, column 2, on column 2", said[0])

    def checkClassesTold(self):
        self.assertEqual(len(self.said), 1, self.said)
        self.assertIn("IfcBridge, IfcSign", self.said[0])

    def testImported(self):
        self.check(self.imported)
        self.checkClassesTold()

    def testImportedOneByOne(self):
        self.check(self.importedOneByOne)
        self.checkClassesTold()

    def testOpenedAsIFC(self):
        from importers import importIFCHelper

        self.check(self.native)
        self.assertEqual(self.said, [])
        for obj in FreeCAD.ActiveDocument.Objects:
            with self.subTest(shape=obj.Label):
                self.assertNotIn("Invalid", obj.State)
        # The object's own place, too, not the one of the shape that is read after it
        for placement in self.placements():
            at = importIFCHelper.getPlacement(placement).Base
            self.assertAlmostEqual(at.x, 7000, 4)
            self.assertAlmostEqual(at.y, 100000 if placement.PlacementRelTo else 0, 4)
        classes = {obj.Label: getattr(obj, "Class", "") for obj in FreeCAD.ActiveDocument.Objects}
        self.assertEqual(classes["bridge"], "IfcBridge")
        self.assertEqual(classes["sign"], "IfcSign")
