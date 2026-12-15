import math
import os
import tempfile
import unittest

import FreeCAD
import Part
from PySide import QtCore

from .TechDrawTestUtilities import createPageWithSVGTemplate

HERE = os.path.dirname(os.path.realpath(__file__))


class AreaDimensionTest(unittest.TestCase):
    """The Area dimension (register 542, upstream e33c983614 and its fixes):
    the area of a face of a view, net of its holes or of its outer boundary
    alone (UseActualArea), shown with a squared unit, kept on its face as the
    faces are renumbered, saved, and read from a file official FreeCAD 26.3
    made (TDTest/UpstreamAreaDimension.FCStd, saved by upstream FreeCAD
    26.3.0 20260916 running TDTest/make_upstream_area.py: a 40 x 20 plate
    with a hole of radius 5, its top face at scale 1, net 721.46 and outer
    800).

    A plate of 40 x 20 with a hole of radius 5, seen from above at scale 1."""

    NET = 800.0 - 25.0 * math.pi

    def setUp(self):
        self.doc = FreeCAD.newDocument("TDAreaDim")
        FreeCAD.setActiveDocument(self.doc.Name)
        self.page = createPageWithSVGTemplate(self.doc)
        self.plate = self.doc.addObject("Part::Feature", "Plate")
        self.plate.Shape = Part.makeBox(40, 20, 5).cut(
            Part.makeCylinder(5, 5, FreeCAD.Vector(20, 10, 0)))
        self.view = self.view_of(self.plate)

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def wait(self, ms=2000):
        """the projection and its faces are made in worker threads"""
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(ms)
        loop.exec_()

    def view_of(self, source, name="View"):
        view = self.doc.addObject("TechDraw::DrawViewPart", name)
        self.page.addView(view)
        view.Source = [source]
        view.Direction = (0.0, 0.0, 1.0)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        self.doc.recompute()
        self.wait()
        return view

    def area(self, face, actual=True, view=None):
        dim = self.doc.addObject("TechDraw::DrawViewDimension", "Area")
        dim.Type = "Area"
        dim.MeasureType = "Projected"
        dim.References2D = [(view or self.view, face)]
        dim.UseActualArea = actual
        self.page.addView(dim)
        self.doc.recompute()
        self.wait(500)
        return dim

    def face_with_outer_area(self, view, outer):
        """the face whose outer boundary encloses so much, by trying each"""
        names = ["Face%d" % i for i in range(len(view.getFaceNames()))]
        for name in names:
            dim = self.area(name, actual=False, view=view)
            value = dim.getRawValue()
            self.doc.removeObject(dim.Name)
            if abs(value - outer) < 0.01:
                return name
        self.fail("no face of outer area %s among %s" % (outer, names))

    def testTheTypesEndWithAreaAsUpstreamHasThem(self):
        dim = self.doc.addObject("TechDraw::DrawViewDimension", "Dim")
        self.assertEqual(
            dim.getEnumerationsOfProperty("Type"),
            ["Distance", "DistanceX", "DistanceY", "DistanceZ", "Radius",
             "Diameter", "Angle", "Angle3Pt", "Area"])

    def testTheNetAreaLeavesTheHoleOut(self):
        dim = self.area("Face0")
        self.assertNotIn("Invalid", dim.State)
        self.assertAlmostEqual(dim.getRawValue(), self.NET, places=2)

    def testTheOuterAreaIsTheBoundarysAlone(self):
        dim = self.area("Face0", actual=False)
        self.assertAlmostEqual(dim.getRawValue(), 800.0, places=2)

    def testTheAreaPointsGiveTheCentreAndBothAreas(self):
        dim = self.area("Face0")
        centre, filled, actual = dim.getAreaPoints()
        self.assertIsInstance(centre, FreeCAD.Vector)
        self.assertAlmostEqual(filled, 800.0, places=2)
        self.assertAlmostEqual(actual, self.NET, places=2)

    def testTheTextHasASquaredUnit(self):
        text = self.area("Face0").getText()
        self.assertTrue(text.endswith("^2") or text.endswith(chr(0xB2)), text)  # ^2 or a superscript 2

    def testAFaceWithAHoleHoldingAnIslandWithAHole(self):
        """upstream 065315d7a4: nested voids crashed; the island is its own face"""
        plate = Part.makeBox(60, 40, 5).cut(
            Part.makeCylinder(12, 5, FreeCAD.Vector(30, 20, 0)))
        island = Part.makeCylinder(8, 5, FreeCAD.Vector(30, 20, 0)).cut(
            Part.makeCylinder(4, 5, FreeCAD.Vector(30, 20, 0)))
        nested = self.doc.addObject("Part::Feature", "Nested")
        nested.Shape = Part.Compound([plate, island])
        # the wire joiner gives a face its holes; the older finders, which a
        # view read from an older file or from FreeCAD uses, give one wire a
        # face and the holes are found among the other faces
        for joiner in (True, False):
            with self.subTest(UseWireJoiner=joiner):
                view = self.view_of(nested, "NestedView")
                view.UseWireJoiner = joiner
                self.doc.recompute()
                self.wait()
                outer = self.face_with_outer_area(view, 2400.0)
                self.assertAlmostEqual(self.area(outer, view=view).getRawValue(),
                                       2400.0 - 144.0 * math.pi, places=1)
                ring = self.face_with_outer_area(view, 64.0 * math.pi)
                self.assertAlmostEqual(self.area(ring, view=view).getRawValue(),
                                       48.0 * math.pi, places=1)

    def testTheDimensionStaysOnItsFaceWhenTheFacesAreRenumbered(self):
        other = self.doc.addObject("Part::Feature", "Two")
        a = Part.makeBox(10, 10, 5)
        b = Part.makeBox(20, 10, 5, FreeCAD.Vector(30, 0, 0))
        other.Shape = Part.Compound([a, b])
        view = self.view_of(other, "TwoView")
        name = self.face_with_outer_area(view, 200.0)
        dim = self.area(name, view=view)
        self.assertAlmostEqual(dim.getRawValue(), 200.0, places=2)
        other.Shape = Part.Compound([b, a])
        view.touch()
        self.doc.recompute()
        self.wait()
        self.assertAlmostEqual(dim.getRawValue(), 200.0, places=2)

    def testSavedAndOpenedAgain(self):
        name = self.area("Face0", actual=False).Name
        path = os.path.join(tempfile.mkdtemp(), "area.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        dim = self.doc.getObject(name)
        self.assertEqual(dim.Type, "Area")
        self.assertFalse(dim.UseActualArea)
        self.doc.recompute()
        self.wait()
        self.assertAlmostEqual(dim.getRawValue(), 800.0, places=2)

    def testAFileOfficialFreeCADSavedIsReadAsArea(self):
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(os.path.join(HERE, "UpstreamAreaDimension.FCStd"))
        net, outer = self.doc.getObject("AreaNet"), self.doc.getObject("AreaOuter")
        self.assertEqual(net.Type, "Area")
        self.assertEqual(outer.Type, "Area")
        self.assertTrue(net.UseActualArea)
        self.assertFalse(outer.UseActualArea)
        self.doc.recompute()
        self.wait()
        self.assertAlmostEqual(net.getRawValue(), self.NET, places=2)
        self.assertAlmostEqual(outer.getRawValue(), 800.0, places=2)
