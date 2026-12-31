#***************************************************************************
#*   Copyright (c) 2011 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
#*                                                                         *
#*   This program is free software; you can redistribute it and/or modify  *
#*   it under the terms of the GNU Lesser General Public License (LGPL)    *
#*   as published by the Free Software Foundation; either version 2 of     *
#*   the License, or (at your option) any later version.                   *
#*   for detail see the LICENCE text file.                                 *
#*                                                                         *
#*   This program is distributed in the hope that it will be useful,       *
#*   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
#*   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
#*   GNU Library General Public License for more details.                  *
#*                                                                         *
#*   You should have received a copy of the GNU Library General Public     *
#*   License along with this program; if not, write to the Free Software   *
#*   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
#*   USA                                                                   *
#*                                                                         *
#***************************************************************************

import unittest
import ArchiveMembers

import FreeCAD
import Part
from parttests.occt_fork import needsOCCTFork
import math
import TestSketcherApp

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-pdtest-")
tearDownModule = _temp.remove

class TestPocket(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestPocket")

    def testPocketDimensionCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'PadSketch')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Pad.Reversed = 1
        self.Doc.recompute()
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket.Shape.Volume, 75.0)

    def testStartOffset(self):
        # upstream bcc3e296fa: the offset goes into the material
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.PadSketch = self.Doc.addObject("Sketcher::SketchObject", "PadSketch")
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Pad.Reversed = 1
        self.Doc.recompute()

        self.PocketSketch = self.Doc.addObject("Sketcher::SketchObject", "PocketSketch")
        self.Body.addObject(self.PocketSketch)
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.StartType = "Offset"
        self.Pocket.StartOffset = 0.5
        self.Pocket.Length = 0.25
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket.Shape.Volume, 93.75)

        # Up to a face, from the moved start
        bottom = min(
            range(1, len(self.Pad.Shape.Faces) + 1),
            key=lambda index: self.Pad.Shape.Faces[index - 1].CenterOfMass.z,
        )
        self.Pocket.Type = "UpToFace"
        self.Pocket.UpToFace = (self.Pad, [f"Face{bottom}"])
        self.Doc.recompute()
        self.assertTrue(self.Pocket.isValid())
        self.assertAlmostEqual(self.Pocket.Shape.Volume, 87.5)

    def testPocketThroughAllCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'PadSketch')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Pad.Reversed = 1
        self.Doc.recompute()
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Doc.recompute()
        self.PocketSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch1)
        self.PocketSketch1.MapMode = 'FlatFace'
        self.PocketSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch1, (2.5, -0.75), (5, 0.50))
        self.Doc.recompute()
        self.Pocket001 = self.Doc.addObject("PartDesign::Pocket", "Pocket001")
        self.Body.addObject(self.Pocket001)
        self.Pocket001.Profile = self.PocketSketch1
        self.Pocket001.Type = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket001.Shape.Volume, 62.5)

    def testPocketToFirstCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'PadSketch')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Pad.Reversed = 1
        self.Doc.recompute()
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Doc.recompute()
        self.PocketSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch1)
        self.PocketSketch1.MapMode = 'FlatFace'
        self.PocketSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch1, (2.5, -1), (5, 1))
        self.Doc.recompute()
        self.Pocket001 = self.Doc.addObject("PartDesign::Pocket", "Pocket001")
        self.Body.addObject(self.Pocket001)
        self.Pocket001.Profile = self.PocketSketch1
        self.Pocket001.Type = 2
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket001.Shape.Volume, 62.5)

    def testPocketToFaceCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'PadSketch')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Pad.Reversed = 1
        self.Doc.recompute()
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Doc.recompute()
        self.PocketSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch1)
        self.PocketSketch1.MapMode = 'FlatFace'
        self.PocketSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch1, (0, -1), (10, 1))
        self.Doc.recompute()
        self.Pocket001 = self.Doc.addObject("PartDesign::Pocket", "Pocket001")
        self.Body.addObject(self.Pocket001)
        self.Pocket001.Profile = self.PocketSketch1
        self.Pocket001.Type = 3
        # Handle face-naming inconsistency in OCC < 7
        self.FaceNumber = 7
        self.Pocket001.UpToFace = (self.Pocket, ["Face"+str(self.FaceNumber)])
        self.Doc.recompute()
        while (('Invalid' in self.Pocket001.State or round(self.Pocket001.Shape.Volume, 7) != 50.0) and self.FaceNumber < 11):
            self.FaceNumber += 1
            self.Pocket001.UpToFace = (self.Pocket, ["Face"+str(self.FaceNumber)])
            self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket001.Shape.Volume, 50.0)

    # needs the fork's BRepFeat_Form: an empty result up to a face (d0ad46e75a,
    # e8e2758d6f); measured with upstream's TKFeat alone in the fork's set
    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPocketToCurvedFaceFromHollow(self):
        # upstream issue 16690: a pocket sketched inside a pipe, up to one of
        # its cylinders, cut beyond the face instead of up to it
        import Part
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        self.PadSketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 10))
        self.PadSketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 8))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 30
        self.Doc.recompute()
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        self.PocketSketch.MapMode = 'FlatFace'
        self.PocketSketch.Support = (self.Doc.XZ_Plane, [''])
        self.PocketSketch.addGeometry(Part.Circle(FreeCAD.Vector(0, 15, 0), FreeCAD.Vector(0, 0, 1), 3))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Type = 3 # UpToFace
        faces = {}
        for i, face in enumerate(self.Pad.Shape.Faces):
            if isinstance(face.Surface, Part.Cylinder):
                faces[round(face.Surface.Radius)] = "Face%d" % (i + 1)
        padVolume = self.Pad.Shape.Volume
        for reversed_ in (False, True):
            self.Pocket.Reversed = reversed_
            # through the wall: a hole of radius 3 in a 2 mm wall
            self.Pocket.UpToFace = (self.Pad, [faces[10]])
            self.Doc.recompute()
            self.assertAlmostEqual(padVolume - self.Pocket.Shape.Volume, 57.38, places=1)
            # up to the inside of the wall: nothing to remove
            self.Pocket.UpToFace = (self.Pad, [faces[8]])
            self.Doc.recompute()
            self.assertAlmostEqual(self.Pocket.Shape.Volume, padVolume, places=1)

    def testThroughAllWithTaper(self):
        """A taper through all goes through all (upstream d52260b2f4); the
        taper path took Length, so it cut only Length deep."""
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        box = self.Body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = 40
        box.Height = 30
        self.Doc.recompute()
        sketch = self.Body.newObject("Sketcher::SketchObject", "Square")
        sketch.Support = (box, ["Face6"])
        sketch.MapMode = "FlatFace"
        TestSketcherApp.CreateRectangleSketch(sketch, (15, 15), (10, 10))
        self.Doc.recompute()
        pocket = self.Body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = sketch
        pocket.Length = 5
        pocket.TaperAngle = 5
        pocket.Type = "ThroughAll"
        self.Doc.recompute()
        self.assertIn("Up-to-date", pocket.State)
        self.assertFalse(pocket.getPropertyStatus("TaperAngle"))
        # a frustum from 10 x 10 at the top, widening 30 * tan(5 deg) a side
        bottom = 10 + 2 * 30 * math.tan(math.radians(5))
        removed = 30 / 3 * (100 + bottom ** 2 + 10 * bottom)
        self.assertAlmostEqual(40 * 40 * 30 - pocket.Shape.Volume, removed, delta=0.5)

    # needs the fork's BRepFeat_Form: an empty result up to a face (d0ad46e75a,
    # e8e2758d6f); measured with upstream's TKFeat alone in the fork's set
    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPocketUpToShape(self):
        """A pocket up to a shape (upstream 309dd6e30d): the Pocket had no
        such Type."""
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        box = self.Body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 40
        plate = self.Doc.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 60
        plate.Height = 1
        plate.Placement.Base = FreeCAD.Vector(-10, -10, 14)
        self.Doc.recompute()
        sketch = self.Body.newObject("Sketcher::SketchObject", "SketchPocket")
        sketch.MapMode = "Deactivated"
        sketch.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 40), FreeCAD.Rotation())
        TestSketcherApp.CreateRectangleSketch(sketch, (10, 10), (10, 10))
        self.Doc.recompute()
        pocket = self.Body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = sketch
        pocket.Type = "UpToShape"
        pocket.UpToShape = [(plate, [""])]
        self.Doc.recompute()
        self.assertNotIn("Invalid", pocket.State)
        # down to the plate's top at z = 15
        self.assertAlmostEqual(box.Shape.Volume - pocket.Shape.Volume, 10 * 10 * 25)

    # needs the fork's BRepFeat_Form, as testPocketUpToShape
    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPocketUpToSeveralFacesOfThePartItself(self):
        """Up to several faces of a slot in the part: the pocket went on
        through all that lies behind the slot, and was valid (1597)."""
        shape = Part.makeBox(80, 20, 40).cut([
            Part.makeBox(20, 20, 10, FreeCAD.Vector(40, 0, 10)),
            Part.makeBox(30, 20, 10, FreeCAD.Vector(30, 0, 20)),
        ])
        block = self.Doc.addObject("Part::Feature", "Block")
        block.Shape = shape
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Body.BaseFeature = block
        self.Doc.recompute()
        base = self.Body.Group[0]
        # the near walls of the stepped slot, at x = 30 above z = 20 and at 40
        # below, and the step between them
        faces = []
        for i, face in enumerate(base.Shape.Faces, 1):
            center = face.CenterOfMass
            if abs(center.x - 30) < 1e-6 or abs(center.x - 40) < 1e-6 and abs(center.z - 15) < 1e-6:
                faces.append("Face%d" % i)
            elif abs(center.x - 35) < 1e-6 and abs(center.z - 20) < 1e-6:
                faces.append("Face%d" % i)
        self.assertEqual(len(faces), 3)
        for z in (17, 15.5, 18.5):
            sketch = self.Body.newObject("Sketcher::SketchObject", "SketchPocket")
            sketch.MapMode = "Deactivated"
            # on the block's near end, its X along the block's Y, its Y up
            sketch.Placement = FreeCAD.Placement(
                FreeCAD.Vector(0, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(1, 1, 1), 120))
            TestSketcherApp.CreateRectangleSketch(sketch, (7, z), (6, 6))
            self.Doc.recompute()
            pocket = self.Body.newObject("PartDesign::Pocket", "Pocket")
            pocket.Profile = sketch
            pocket.Type = "UpToShape"
            above = min(max(z + 6 - 20, 0), 6)
            expected = 6 * (above * 30 + (6 - above) * 40)
            for reversed_ in (False, True):
                pocket.UpToShape = [(base, faces)]
                pocket.Reversed = reversed_
                self.Doc.recompute()
                self.assertNotIn("Invalid", pocket.State, (z, reversed_))
                self.assertAlmostEqual(
                    base.Shape.Volume - pocket.Shape.Volume, expected, 4, (z, reversed_))
            self.Body.removeObject(pocket)
            self.Doc.removeObject(pocket.Name)
            self.Body.removeObject(sketch)
            self.Doc.removeObject(sketch.Name)

    def testUpstreamOperationCommon(self):
        # Upstream 4a71de647d saves the boolean as Operation, "Subtraction"
        # or "Common" for a subtractive feature, where the fork has
        # AddSubType. A file of upstream's, made here from one of ours,
        # keeps what is common.
        import os, re, tempfile, zipfile
        self.Body = self.Doc.addObject('PartDesign::Body', 'Body')
        self.PadSketch = self.Body.newObject('Sketcher::SketchObject', 'PadSketch')
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Pad = self.Body.newObject("PartDesign::Pad", "Pad")
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.PocketSketch = self.Body.newObject('Sketcher::SketchObject', 'PocketSketch')
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Pocket = self.Body.newObject("PartDesign::Pocket", "Pocket")
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Pocket.Reversed = True
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pocket.Shape.Volume, 75.0)

        folder = _temp.mkdtemp()
        ours = os.path.join(folder, "ours.FCStd")
        theirs = os.path.join(folder, "theirs.FCStd")
        self.Doc.saveAs(ours)
        operation = ('<Property name="Operation" type="App::PropertyEnumeration" status="1">\n'
                     '<Integer value="1" CustomEnum="true"/>\n'
                     '<CustomEnumList count="2">\n'
                     '<Enum value="Subtraction"/>\n<Enum value="Common"/>\n'
                     '</CustomEnumList>\n</Property>\n')
        with zipfile.ZipFile(ours) as src, zipfile.ZipFile(theirs, "w") as dst:
            for item, data in ArchiveMembers.members(ours):
                if item.filename == "Document.xml":
                    xml = data.decode("utf-8")
                    # the Pocket's AddSubType, which upstream lacks, becomes
                    # its Operation, in place so the count holds
                    start = xml.index('<Object name="Pocket"', xml.index("<ObjectData"))
                    end = xml.index("</Object>", start)
                    part = re.sub(r'<Property name="AddSubType".*?</Property>\s*',
                                  lambda m: operation, xml[start:end], count=1, flags=re.S)
                    data = (xml[:start] + part + xml[end:]).encode("utf-8")
                dst.writestr(item, data)
        doc = FreeCAD.openDocument(theirs)
        try:
            pocket = doc.getObject("Pocket")
            self.assertEqual(pocket.AddSubType, "Intersecting")
            pocket.touch()
            doc.recompute()
            self.assertNotIn("Invalid", pocket.State)
            # what the 5 x 5 pocket shares with the plate
            self.assertAlmostEqual(pocket.Shape.Volume, 25.0)
        finally:
            FreeCAD.closeDocument(doc.Name)

    def testPocketOnShellBaseCase(self):
        # A feature before the pocket whose shape is an open shell (no solid)
        # -- what a fillet left once a fix dropped its bad faces. The pocket
        # must fail, not hand back its own tool as the body.
        import Part

        class OpenBox:
            def __init__(self, obj):
                obj.Proxy = self

            def execute(self, obj):
                obj.Shape = Part.Shell(Part.makeBox(10, 10, 10).Faces[:-1])

        self.Body = self.Doc.addObject('PartDesign::Body', 'Body')
        self.Base = self.Doc.addObject('PartDesign::FeaturePython', 'OpenBox')
        OpenBox(self.Base)
        self.Body.addObject(self.Base)
        self.PocketSketch = self.Doc.addObject('Sketcher::SketchObject', 'PocketSketch')
        self.Body.addObject(self.PocketSketch)
        self.PocketSketch.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 10), FreeCAD.Rotation())
        TestSketcherApp.CreateRectangleSketch(self.PocketSketch, (2.5, 2.5), (5, 5))
        self.Doc.recompute()
        self.Pocket = self.Doc.addObject("PartDesign::Pocket", "Pocket")
        self.Body.addObject(self.Pocket)
        self.Pocket.Profile = self.PocketSketch
        self.Pocket.Length = 1
        self.Doc.recompute()
        self.assertIn('Invalid', self.Pocket.State)

    def _reopened(self, setup):
        """The document saved with \a setup applied to it, and opened again"""
        import os
        import tempfile

        setup()
        path = os.path.join(_temp.mkdtemp(), 'PartDesignTestPocket.FCStd')
        self.Doc.saveAs(path)
        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(path)
        return self.Doc

    def _fitBoxPocket(self, profile, fit):
        """A pocket 2 deep in a 10 mm box of \a profile, a face of the box"""
        body = self.Doc.addObject('PartDesign::Body', 'FitBody')
        box = body.newObject('PartDesign::AdditiveBox', 'FitBox')
        self.Doc.recompute()
        reversed_faces = ['Face%d' % (i + 1) for i, f in enumerate(box.Shape.Faces)
                          if f.Orientation == 'Reversed' and f.Surface.TypeId == 'Part::GeomPlane']
        if not reversed_faces:
            self.skipTest('the box has no reversed face')
        link = profile(body, box, reversed_faces[0])
        pocket = body.newObject('PartDesign::Pocket', 'FitPocket')
        pocket.Profile = link
        pocket.Length = 2
        pocket.Fit = fit
        self.Doc.recompute()
        self.assertNotIn('Invalid', pocket.State)
        return pocket

    # the 10 by 10 face grown by 0.5 all round, its corners rounded, 2 deep
    _grown = (100 + 4 * 10 * 0.5 + math.pi * 0.5 ** 2) * 2
    # and shrunk to 9 by 9
    _shrunk = 9 * 9 * 2

    def testFitOnAReversedFaceProfile(self):
        # entry 160 (scanner.FCStd, Pocket040): a positive Fit grows a
        # profile face, as a sketch's, whatever its orientation.
        pocket = self._fitBoxPocket(lambda body, box, face: (box, [face]), -0.5)
        # a new feature: rule 3, rule 2 with open wires fitted (entry 198)
        self.assertEqual(pocket._FitRule, 3)
        self.assertFalse(pocket._FitFlip)
        self.assertAlmostEqual(pocket.AddSubShape.Volume, self._shrunk, places=3)

        # As a feature from before the rule its file decides, and the Fit of
        # a face with no hole ran by its outline there, the flag aside: its
        # -0.5 shrank it, as now. Entry 160 read the flag as the side.
        def older():
            pocket._FitRule = 0

        pocket = self._reopened(older).getObject('FitPocket')
        self.assertEqual(pocket._FitRule, 2)
        self.assertFalse(pocket._FitFlip)
        pocket.touch()
        self.Doc.recompute()
        self.assertAlmostEqual(pocket.AddSubShape.Volume, self._shrunk, places=3)

    def testFitOnABinderOfAReversedFace(self):
        # entry 197 (scanner.FCStd, Pocket022 on Binder018): a binder's face
        # copied reversed, a Fit of 0.1 that grew it, read at the open as a
        # shrink by the face's flag; an update of the binder then shrank the
        # pocket. The side the file made is kept, whichever rule made it.
        def binder(body, box, face):
            b = body.newObject('PartDesign::SubShapeBinder', 'FitBinder')
            b.Support = [(box, face)]
            b.MakeFace = True
            self.Doc.recompute()
            self.assertEqual(b.Shape.Faces[0].Orientation, 'Reversed')
            return (b, [''])

        pocket = self._fitBoxPocket(binder, 0.5)
        self.assertAlmostEqual(pocket.AddSubShape.Volume, self._grown, places=3)

        def older():
            pocket._FitRule = 0

        pocket = self._reopened(older).getObject('FitPocket')
        self.assertEqual(pocket._FitRule, 2)
        self.assertFalse(pocket._FitFlip)
        self.Doc.getObject('FitBinder').touch()
        self.Doc.recompute()
        self.assertAlmostEqual(pocket.AddSubShape.Volume, self._grown, places=3)

        # a file of entry 160's rule, which read the flag: its pocket shrank
        def rule160():
            pocket._FitRule = 1
            pocket._FitFlip = True

        pocket = self._reopened(rule160).getObject('FitPocket')
        self.assertEqual(pocket._FitRule, 2)
        self.assertTrue(pocket._FitFlip)
        self.Doc.getObject('FitBinder').touch()
        self.Doc.recompute()
        self.assertAlmostEqual(pocket.AddSubShape.Volume, self._shrunk, places=3)

    def testFitByTheOuterWiresTurn(self):
        # entry 197: an offset runs by the outer wire's turn about the plane
        # it finds, a circle's own axis -- Pocket040's face of a hole came
        # back from a recompute turned the other way, and the same Fit of
        # -0.5 shrank it. A circle about -Z: the same face either way.
        import Part

        body = self.Doc.addObject('PartDesign::Body', 'FitBody')
        body.newObject('PartDesign::AdditiveBox', 'FitBox')
        sketch = body.newObject('Sketcher::SketchObject', 'FitSketch')
        sketch.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 10), FreeCAD.Rotation())
        sketch.addGeometry(Part.Circle(FreeCAD.Vector(5, 5, 0), FreeCAD.Vector(0, 0, -1), 3))
        pocket = body.newObject('PartDesign::Pocket', 'FitPocket')
        pocket.Profile = sketch
        pocket.Length = 2
        pocket.Fit = 0.5
        self.Doc.recompute()
        self.assertNotIn('Invalid', pocket.State)
        self.assertAlmostEqual(pocket.AddSubShape.BoundBox.XLength, 7, places=5)

        # before the rule, the turn decided: that 0.5 shrank it, and the file
        # keeps it so
        def older():
            pocket._FitRule = 0

        pocket = self._reopened(older).getObject('FitPocket')
        self.assertEqual(pocket._FitRule, 2)
        self.assertTrue(pocket._FitFlip)
        pocket.touch()
        self.Doc.recompute()
        self.assertAlmostEqual(pocket.AddSubShape.BoundBox.XLength, 5, places=5)

    def testFitWhoseSideIsNotToldFails(self):
        # entry 197: a file whose Fit side cannot be told fails, not changes
        # unseen, until Fit is changed
        pocket = self._fitBoxPocket(lambda body, box, face: (box, [face]), 0.5)
        pocket._FitRule = -1
        pocket.touch()
        self.Doc.recompute()
        self.assertIn('Invalid', pocket.State)
        pocket.Fit = 0.4
        self.assertEqual(pocket._FitRule, 2)
        self.Doc.recompute()
        self.assertNotIn('Invalid', pocket.State)
        self.assertAlmostEqual(pocket.AddSubShape.Volume,
                               (100 + 4 * 10 * 0.4 + math.pi * 0.4 ** 2) * 2, places=3)
        # the number it has, set again, is that too (register 1325)
        pocket._FitRule = -1
        pocket.touch()
        self.Doc.recompute()
        self.assertIn('Invalid', pocket.State)
        pocket.Fit = 0.4
        self.assertEqual(pocket._FitRule, 2)
        self.Doc.recompute()
        self.assertNotIn('Invalid', pocket.State)

    def tearDown(self):
        #closing doc
        FreeCAD.closeDocument("PartDesignTestPocket")
        #print ("omit closing document for debugging")
