# SPDX-License-Identifier: LGPL-2.1-or-later

"""Element references in documents written in either encoding of indexed
names survive an edit: upstream FreeCAD hashes a name's trailing index apart
from its text, this fork did not by default until 2026-10, and a document's
string hasher now keeps the encoding it was written in.

Both fixtures hold the same five bodies, each the TestLoft two-pad base with a
feature on a named element of the upper pad: a loft between two of its faces,
a pocket and a pad from sketches attached to faces, a fillet on a face and a
chamfer on an edge. FaceRefs_v1-1-4.FCStd was made by FreeCAD 1.1.4, and
FaceRefs_fork_whole_names.FCStd by this fork before the change. Neither file
says which encoding it used; the table shows it.

Both are older files besides: their element names are of element map version
15, where an edge the kernel tells nothing of was named from one face and its
place among that face's edges (docs/TopoNamingEnhance.md sec 9). Such a file
asks for its recompute at load, and is recomputed here before it is edited,
as the prompt has the user do.
"""

import os
import tempfile
import unittest

import FreeCAD
import Part

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-pdtest-")
tearDownModule = _temp.remove

FIXTURES = os.path.join(os.path.dirname(__file__), "Fixtures")

# (feature, property) of every element reference in the fixtures
REFERENCES = [
    ("Loft_loft", "Profile"),
    ("Loft_loft", "Sections"),
    ("SkTop_pocket", "AttachmentSupport"),
    ("SkSide_pad", "AttachmentSupport"),
    ("Fillet_fillet", "Base"),
    ("Chamfer_chamfer", "Base"),
]


class TestNameEncoding(unittest.TestCase):
    def setUp(self):
        self.Doc = None

    def tearDown(self):
        if self.Doc:
            FreeCAD.closeDocument(self.Doc.Name)

    def open(self, name):
        self.Doc = FreeCAD.openDocument(os.path.join(FIXTURES, name))
        return self.Doc

    def subNames(self):
        names = []
        for feature, prop in REFERENCES:
            value = getattr(self.Doc.getObject(feature), prop)
            for _obj, subs in value if isinstance(value, list) else [value]:
                names += list(subs) if isinstance(subs, (list, tuple)) else [subs]
        return names

    def migrate(self):
        """The recompute an older file asks for at load: every shape made
        again as it is, and every reference found by where its element is"""
        pending = [obj for obj in self.Doc.Objects if "MigrationPending" in obj.State]
        self.assertTrue(pending, "an older file asks for its recompute")
        self.Doc.recompute()
        for obj in self.Doc.Objects:
            self.assertNotIn("MigrationPending", obj.State, obj.Name)
            self.assertNotIn("Invalid", obj.State, obj.Name)
        for name in self.subNames():
            self.assertFalse(name.startswith("?"), "missing reference %s" % name)

    def editAndCheck(self, volumes):
        """Lengthen both pads of every body, which moves every referenced
        element, and check each reference still finds its element"""
        self.migrate()
        for obj in self.Doc.Objects:
            if obj.Name.startswith("PadA_"):
                obj.Length = 14
            elif obj.Name.startswith("PadB_"):
                obj.Length = 12
        self.Doc.recompute()
        names = self.subNames()
        self.assertEqual(len(names), len(REFERENCES))
        for name in names:
            self.assertFalse(name.startswith("?"), "missing reference %s" % name)
        for feature, volume in volumes.items():
            obj = self.Doc.getObject(feature)
            self.assertNotIn("Invalid", obj.State, feature)
            self.assertTrue(obj.Shape.isValid(), feature)
            self.assertAlmostEqual(obj.Shape.Volume, volume, places=3, msg=feature)

    def testUpstreamFileKeepsItsReferences(self):
        """A document from upstream indexes names, and edits like upstream:
        the volumes are FreeCAD 1.1.4's for the same edit"""
        self.open("FaceRefs_v1-1-4.FCStd")
        self.assertTrue(self.Doc.Hasher.IndexedNames)
        self.editAndCheck(
            {
                "Loft_loft": 12276.1647,
                "Pocket_pocket": 11560.9649,
                "Pad_pad": 11711.7613,
                "Fillet_fillet": 11670.1179,
                "Chamfer_chamfer": 11664.9420,
            }
        )

    def testForkFileKeepsItsReferences(self):
        """A document this fork wrote with whole names keeps them. Its loft
        is on another face than the upstream file's (the fork numbers the
        pad's faces differently), hence the other loft volume. The loft's
        volume is the fork's integral, taken span by span on its B-spline
        faces; upstream's reads 12238.1843"""
        self.open("FaceRefs_fork_whole_names.FCStd")
        self.assertFalse(self.Doc.Hasher.IndexedNames)
        self.editAndCheck(
            {
                "Loft_loft": 12238.1739,
                "Pocket_pocket": 11560.9649,
                "Pad_pad": 11711.7613,
                "Fillet_fillet": 11670.1179,
                "Chamfer_chamfer": 11664.9420,
            }
        )

    def testEncodingIsSaved(self):
        """Saved again, a document keeps its encoding, now stored"""
        for name, indexed in (
            ("FaceRefs_fork_whole_names.FCStd", False),
            ("FaceRefs_v1-1-4.FCStd", True),
        ):
            self.open(name)
            path = os.path.join(_temp.folder(), "PartDesignTestNameEncoding.FCStd")
            self.Doc.saveAs(path)
            FreeCAD.closeDocument(self.Doc.Name)
            self.Doc = FreeCAD.openDocument(path)
            self.assertEqual(self.Doc.Hasher.IndexedNames, indexed, name)
            FreeCAD.closeDocument(self.Doc.Name)
            self.Doc = None
            os.remove(path)

    def testNewDocumentTakesThePreference(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestNameEncoding")
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.assertEqual(self.Doc.Hasher.IndexedNames, param.GetBool("HashIndexedName", True))


class TestNameEncodingAcrossDocuments(unittest.TestCase):
    """A binder in a document that indexes names, bound to a pad in one that
    does not. The binder's names are built on string ids of its own document,
    "#22;:X;BND...", whose digits a hasher indexing names took for an element
    index (upstream 275e534a5b): the names then changed at every recompute
    and were saved naming ids the document never kept."""

    def setUp(self):
        self.names = []
        self.files = []

    def tearDown(self):
        for name in reversed(self.names):
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        for path in self.files:
            if os.path.exists(path):
                os.remove(path)

    def newDocument(self, name, indexed):
        doc = FreeCAD.newDocument(name)
        doc.Hasher.IndexedNames = indexed
        self.names.append(doc.Name)
        return doc

    def save(self, doc):
        path = os.path.join(_temp.folder(), doc.Name + ".FCStd")
        doc.saveAs(path)
        self.files.append(path)
        return path

    @staticmethod
    def elementMaps(binders):
        return [b.Shape.ElementMap for b in binders]

    def makePad(self, doc):
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
        sketch.AttachmentSupport = (plane, [""])
        sketch.MapMode = "FlatFace"
        corners = [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(20, 0, 0),
            FreeCAD.Vector(20, 10, 0),
            FreeCAD.Vector(0, 10, 0),
        ]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]), False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        doc.recompute()
        return pad

    def testBinderNamesAreStable(self):
        source = self.newDocument("PartDesignTestNameEncodingSource", False)
        pad = self.makePad(source)
        doc = self.newDocument("PartDesignTestNameEncodingBinder", True)
        # A face each: a whole shape is bound as a child map, which hashes
        # no name of its own
        binders = []
        for i in range(len(pad.Shape.Faces)):
            binder = doc.addObject("PartDesign::SubShapeBinder", "Binder%d" % i)
            binder.Support = [(pad, ["Face%d" % (i + 1)])]
            binders.append(binder)
        doc.recompute()
        built = self.elementMaps(binders)
        self.assertTrue(all(built))

        for binder in binders:
            binder.touch()
        doc.recompute()
        self.assertEqual(self.elementMaps(binders), built, "names changed by a recompute")

        self.save(source)
        path = self.save(doc)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(path)
        binders = [doc.getObject(b) for b in ["Binder%d" % i for i in range(len(built))]]
        self.assertEqual(self.elementMaps(binders), built, "names changed by a reload")
        for binder in binders:
            binder.touch()
        doc.recompute()
        self.assertEqual(
            self.elementMaps(binders), built, "names changed by a recompute after reload"
        )


class TestNameIndexReadBack(unittest.TestCase):
    """A body whose sketch has twenty edges, padded, pocketed and filleted,
    in a document that indexes names: each side of the pad is found in the
    later features by the name it had in an earlier one, and it alone.

    The sides are one string and a number, the edge's number in the sketch.
    Each later feature names a side by that name hashed again, and the number
    of such a name was read back in decimal where the name spells it in hex:
    the tenth side's history led to the sixteenth's name, the fifteenth's to
    none (register 1024)."""

    SIDES = 20

    def setUp(self):
        import math

        self.maxDiff = None
        self.doc = FreeCAD.newDocument("PartDesignTestNameIndexReadBack")
        self.doc.Hasher.IndexedNames = True
        body = self.doc.addObject("PartDesign::Body", "Body")
        plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = (plane, [""])
        sketch.MapMode = "FlatFace"
        step = 2 * math.pi / self.SIDES
        corners = [
            FreeCAD.Vector(20 * math.cos(step * i), 20 * math.sin(step * i), 0)
            for i in range(self.SIDES)
        ]
        for i in range(self.SIDES):
            sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % self.SIDES]), False)
        self.pad = body.newObject("PartDesign::Pad", "Pad")
        self.pad.Profile = sketch
        self.pad.Length = 10
        # A hole through the middle and a fillet on its rim: no side is touched
        hole = body.newObject("Sketcher::SketchObject", "HoleSketch")
        hole.AttachmentSupport = (plane, [""])
        hole.MapMode = "FlatFace"
        hole.addGeometry(Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 3), False)
        self.pocket = body.newObject("PartDesign::Pocket", "Pocket")
        self.pocket.Profile = hole
        self.pocket.Type = "ThroughAll"
        self.pocket.Midplane = True
        self.doc.recompute()
        rim = [
            "Edge%d" % (i + 1)
            for i, edge in enumerate(self.pocket.Shape.Edges)
            if edge.Curve.TypeId == "Part::GeomCircle"
            and abs(edge.Vertexes[0].Point.z - 10) < 1e-6
        ]
        self.fillet = body.newObject("PartDesign::Fillet", "Fillet")
        self.fillet.Base = (self.pocket, rim)
        self.fillet.Radius = 1
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    @staticmethod
    def sides(feature):
        """The faces that stand on the sketch's outline, by their place"""
        found = {}
        for i, face in enumerate(feature.Shape.Faces):
            centre = face.CenterOfMass
            if abs(centre.z - 5) < 1e-6 and face.Surface.TypeId == "Part::GeomPlane":
                found[(round(centre.x, 5), round(centre.y, 5))] = "Face%d" % (i + 1)
        return found

    def testTheBodyHasItsSides(self):
        for feature in (self.pad, self.pocket, self.fillet):
            self.assertTrue(feature.isValid(), feature.Name)
            self.assertEqual(len(self.sides(feature)), self.SIDES, feature.Name)
        hole = self.pad.Shape.Volume - self.pocket.Shape.Volume
        self.assertAlmostEqual(hole, 90 * 3.141592653589793, 6)
        self.assertLess(self.fillet.Shape.Volume, self.pocket.Shape.Volume)

    def testASideIsFoundByTheNameItHad(self):
        wrong = []
        steps = ((self.pad, self.pocket), (self.pad, self.fillet), (self.pocket, self.fillet))
        for earlier, later in steps:
            now = self.sides(later)
            for place, face in sorted(self.sides(earlier).items()):
                name = earlier.Shape.getElementMappedName(face)
                got = sorted(index for _, index in Part.getRelatedElements(later, name))
                if got != [now[place]]:
                    asked = "%s.%s in %s" % (earlier.Name, face, later.Name)
                    wrong.append("%s: %s, not %s" % (asked, got, [now[place]]))
        self.assertEqual(wrong, [])

    def testASidesHistoryNamesTheSideItWas(self):
        """What a side's name says it was in the feature before is the name
        that side has there."""
        wrong = []
        for earlier, later in ((self.pad, self.pocket), (self.pocket, self.fillet)):
            was = self.sides(earlier)
            for place, face in sorted(self.sides(later).items()):
                history = Part.getElementHistory(later, face, True, False)
                found = [name for obj, name, _between in history if obj == earlier]
                expected = earlier.Shape.getElementMappedName(was[place])
                if found[:1] != [expected]:
                    asked = "%s.%s" % (later.Name, face)
                    was = "%s of %s" % (found[:1], earlier.Name)
                    wrong.append("%s: %s, not %s" % (asked, was, expected))
        self.assertEqual(wrong, [])
