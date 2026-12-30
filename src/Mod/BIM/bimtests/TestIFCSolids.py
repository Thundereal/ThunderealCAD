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

    def __init__(self):
        self.lines = []
        self.products = []
        self.origin = self.add("IFCAXIS2PLACEMENT3D(%s,$,$)", self.point(0, 0, 0))
        self.context = self.add(
            "IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,%s,$)", self.origin
        )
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

    def product(self, name, *items):
        shape = self.representation(*items)
        shape = self.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))", shape)
        guid = "1YvctVUKr0kugbFTf53%03d" % len(self.products)
        text = "IFCBUILDINGELEMENTPROXY('%s',$,'%s',$,$,%s,%s,$,$)"
        self.products.append(self.add(text, guid, name, self.place, shape))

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


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestIFCSolids(unittest.TestCase):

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
