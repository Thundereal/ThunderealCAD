# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch whose file has no shape of it keeps its place when opened (register 1717).

The shape of a sketch is made by its recompute. A file saved before the first
one has none, and it is made as the file is opened: at the origin, and the
sketch's Placement was then taken from it.
"""

import os
import unittest

import FreeCAD as App
import Part

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (Mod/Test/TempFolders.py)
_temp = TempFolders("fc-sketchtest-")
tearDownModule = _temp.remove

PLACE = App.Placement(App.Vector(1, 2, 7), App.Rotation(App.Vector(1, 1, 0), 40))
CENTRE = App.Vector(3, 4, 0)  # of the circle, in the sketch
TOL = 1e-9


class TestSketchSavedUncomputed(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("SketchSavedUncomputed")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def sketch(self, inBody, attached):
        if inBody:
            body = self.doc.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            plane = [f for f in body.Origin.OriginFeatures if f.Role == "XZ_Plane"][0]
        else:
            sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
            plane = self.doc.addObject("Part::Plane", "Support")
            self.doc.recompute([plane])
        sketch.addGeometry(Part.Circle(CENTRE, App.Vector(0, 0, 1), 2), False)
        if attached:
            sketch.AttachmentSupport = (plane, [""] if inBody else ["Face1"])
            sketch.MapMode = "FlatFace"
            sketch.AttachmentOffset = PLACE
            # Its place at once, as the attachment's panel does it
            sketch.positionBySupport()
        else:
            sketch.Placement = PLACE
        return sketch

    def reopen(self, extension):
        path = os.path.join(_temp.mkdtemp(), "Sketch" + extension)
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        return self.doc.Sketch

    def touched(self):
        return sorted(o.Name for o in self.doc.Objects if "Touched" in o.State)

    def assertPlaced(self, sketch, place):
        self.assertTrue(sketch.Placement.isSame(place, TOL), (sketch.Placement, place))
        self.assertFalse(sketch.Shape.isNull())
        self.assertTrue(sketch.Shape.Placement.isSame(place, TOL), (sketch.Shape.Placement, place))
        at = sketch.Shape.Edges[0].Curve.Center
        self.assertTrue(at.isEqual(place.multVec(CENTRE), 1e-7), (at, place.multVec(CENTRE)))

    def cases(self):
        for inBody in (False, True):
            for attached in (False, True):
                for extension in (".FCStd", ".TStd"):
                    yield inBody, attached, extension

    def solidOn(self, sketch, inBody):
        if inBody:
            solid = self.doc.Body.newObject("PartDesign::Pad", "Solid")
            solid.Profile = sketch
            solid.Length = 6
        else:
            solid = self.doc.addObject("Part::Extrusion", "Solid")
            solid.Base = sketch
            solid.DirMode = "Normal"
            solid.LengthFwd = 6
            solid.Solid = True
        return solid

    def testPlaceIsKept(self):
        for inBody, attached, extension in self.cases():
            with self.subTest(inBody=inBody, attached=attached, extension=extension):
                sketch = self.sketch(inBody, attached)
                self.assertTrue(sketch.Shape.isNull())
                place = App.Placement(sketch.Placement)
                self.assertFalse(place.isIdentity())
                before = self.touched()
                sketch = self.reopen(extension)
                self.assertPlaced(sketch, place)
                self.assertEqual(self.touched(), before)
                # and what is made on it stands there
                solid = self.solidOn(sketch, inBody)
                self.doc.recompute()
                self.assertPlaced(sketch, place)
                self.assertTrue(solid.isValid())
                middle = place.multVec(CENTRE + App.Vector(0, 0, 3))
                self.assertTrue(
                    solid.Shape.Solids[0].CenterOfMass.isEqual(middle, 1e-6),
                    (solid.Shape.Solids[0].CenterOfMass, middle),
                )
                self.tearDown()
                self.setUp()

    def testShapeGoneFromAComputedOne(self):
        """A file that lost the shape of a sketch it once had"""
        for inBody, attached, extension in self.cases():
            with self.subTest(inBody=inBody, attached=attached, extension=extension):
                sketch = self.sketch(inBody, attached)
                self.doc.recompute()
                place = App.Placement(sketch.Placement)
                sketch.Shape = Part.Shape()
                self.assertTrue(sketch.Placement.isSame(place, TOL))
                sketch.purgeTouched()
                sketch = self.reopen(extension)
                self.assertPlaced(sketch, place)
                self.assertEqual(self.touched(), [])
                self.tearDown()
                self.setUp()

    def testUnplacedStaysAtTheOrigin(self):
        sketch = self.sketch(False, False)
        sketch.Placement = App.Placement()
        self.assertPlaced(self.reopen(".FCStd"), App.Placement())
