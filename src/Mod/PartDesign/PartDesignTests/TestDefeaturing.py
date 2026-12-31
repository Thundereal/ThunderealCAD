# SPDX-License-Identifier: LGPL-2.1-or-later

import unittest

import FreeCAD
import Part


class TestDefeaturing(unittest.TestCase):
    """PartDesign::Defeaturing (upstream c70d9b2992): the picked faces of the
    base go, and the solid is healed where they were."""

    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestDefeaturing")
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Box = self.Body.newObject("PartDesign::AdditiveBox", "Box")
        self.Box.Length = self.Box.Width = self.Box.Height = 10
        self.Doc.recompute()

    def faceWhere(self, feature, test):
        faces = [i for i, f in enumerate(feature.Shape.Faces, 1) if test(f)]
        self.assertEqual(len(faces), 1)
        return "Face%d" % faces[0]

    def testHole(self):
        cylinder = self.Body.newObject("PartDesign::SubtractiveCylinder", "Cylinder")
        cylinder.Radius = 2
        cylinder.Height = 10
        cylinder.Placement.Base = FreeCAD.Vector(5, 5, 0)
        self.Doc.recompute()
        self.assertLess(cylinder.Shape.Volume, 1000 - 100)
        side = self.faceWhere(cylinder, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (cylinder, [side])
        self.Doc.recompute()
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1000, places=6)
        self.assertEqual(len(defeat.Shape.Faces), 6)
        # the element map carries through: the box's faces keep their history
        self.assertGreater(defeat.Shape.ElementMapSize, 0)
        self.assertEqual(self.Body.Tip, defeat)

    def testFillet(self):
        fillet = self.Body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (self.Box, ["Edge1"])
        fillet.Radius = 2
        self.Doc.recompute()
        self.assertLess(fillet.Shape.Volume, 1000)
        rounded = self.faceWhere(fillet, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (fillet, [rounded])
        self.Doc.recompute()
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1000, places=6)

    def testNothingPicked(self):
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (self.Box, [])
        self.Doc.recompute()
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1000, places=6)

    def testFollowsTheBase(self):
        # parametric: the hole moves, the defeaturing still takes it off
        cylinder = self.Body.newObject("PartDesign::SubtractiveCylinder", "Cylinder")
        cylinder.Radius = 2
        cylinder.Height = 10
        cylinder.Placement.Base = FreeCAD.Vector(5, 5, 0)
        self.Doc.recompute()
        side = self.faceWhere(cylinder, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (cylinder, [side])
        self.Doc.recompute()
        cylinder.Placement.Base = FreeCAD.Vector(4, 6, 0)
        self.Box.Length = 12
        self.Doc.recompute()
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1200, places=6)

    def testHoverLightsWhatChanged(self):
        # docs/HandsOnQueue.md entry 248: a square blind hole, its bottom
        # and one side picked. The tree hover lights the feature's own
        # elements (getGeneratedElements): the top face it made whole, not
        # the whole shape. OCCT rebuilds every face, so its history calls
        # all six modified; the four sides and the bottom are as they were.
        hole = self.Body.newObject("PartDesign::SubtractiveBox", "Hole")
        hole.Length = hole.Width = 6
        hole.Height = 4
        hole.Placement.Base = FreeCAD.Vector(2, 2, 6)
        self.Doc.recompute()
        bottom = self.faceWhere(hole, lambda f: abs(f.CenterOfMass.z - 6) < 1e-6)
        side = self.faceWhere(
            hole, lambda f: abs(f.CenterOfMass.x - 2) < 1e-6 and f.Area < 30)
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (hole, [bottom, side])
        self.Doc.recompute()
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1000, places=6)
        own = defeat.getGeneratedElements()
        top = self.faceWhere(defeat, lambda f: abs(f.CenterOfMass.z - 10) < 1e-6)
        self.assertEqual([n for n in own if n.startswith("Face")], [top])
        self.assertEqual(len([n for n in own if n.startswith("Edge")]), 4)
        self.assertEqual(len([n for n in own if n.startswith("Vertex")]), 4)
        # the hole's own are its five faces, as before
        self.assertEqual(len([n for n in hole.getGeneratedElements()
                              if n.startswith("Face")]), 5)

    def testShapeDefeaturing(self):
        # Shape.defeaturing() maps its elements too
        shape = self.Box.Shape.copy()
        cyl = Part.makeCylinder(2, 10, FreeCAD.Vector(5, 5, 0))
        holed = shape.cut(cyl)
        side = [f for f in holed.Faces if f.Surface.TypeId == "Part::GeomCylinder"][0]
        healed = holed.defeaturing([side])
        self.assertAlmostEqual(healed.Volume, 1000, places=6)
        self.assertGreater(healed.ElementMapSize, 0)

    def testWhatCannotBeRemovedIsSaid(self):
        """The sides of a box never meet above its top: the kernel left it, warned, and the
        box came back as if all was well (register 1574)"""
        top = self.faceWhere(self.Box, lambda f: abs(f.CenterOfMass.z - 10) < 1e-6)
        defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
        defeat.Base = (self.Box, [top])
        self.Doc.recompute()
        self.assertIn("Invalid", defeat.State)
        self.assertIn("Nothing was removed", defeat.getStatusString())
        self.assertIn(top, defeat.getStatusString())
        with self.assertRaisesRegex(Exception, "Nothing was removed.*" + top):
            self.Box.Shape.defeaturing([self.Box.Shape.getElement(top)])

    def testWhatIsLeftBesideWhatIsRemovedIsSaid(self):
        """A blind hole goes, the bottom of the box cannot: the shape without the hole, and a
        warning that names the face"""
        hole = self.Body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius = 2
        hole.Height = 4
        hole.Placement.Base = FreeCAD.Vector(5, 5, 6)
        self.Doc.recompute()
        side = self.faceWhere(hole, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        end = self.faceWhere(hole, lambda f: abs(f.CenterOfMass.z - 6) < 1e-6)
        bottom = self.faceWhere(hole, lambda f: abs(f.CenterOfMass.z) < 1e-6)
        said = []

        def told(_who, text, level):
            if level == "Warning":
                said.append(text)

        FreeCAD.Console.AttachObserver(told)
        try:
            defeat = self.Body.newObject("PartDesign::Defeaturing", "Defeaturing")
            defeat.Base = (hole, [side, end, bottom])
            self.Doc.recompute()
        finally:
            FreeCAD.Console.DetachObserver(told)
        self.assertNotIn("Invalid", defeat.State)
        self.assertAlmostEqual(defeat.Shape.Volume, 1000, places=6)
        mine = [text for text in said if "Not removed" in text]
        self.assertEqual(len(mine), 1, said)
        self.assertIn(bottom, mine[0])
        self.assertNotIn(side, mine[0])

    def tearDown(self):
        FreeCAD.closeDocument("PartDesignTestDefeaturing")
