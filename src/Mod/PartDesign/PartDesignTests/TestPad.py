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

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD
from parttests.occt_fork import needsOCCTFork
import Part
from FreeCAD import Base
import TestSketcherApp

class TestPad(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestPad")

    def testBoxCase(self):
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject','SketchPad')
        TestSketcherApp.CreateSlotPlateSet(self.PadSketch)
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad","Pad")
        self.Pad.Profile = self.PadSketch
        self.Doc.recompute()
        self.assertEqual(len(self.Pad.Shape.Faces), 6)

    def testOpenProfileSaysSo(self):
        # Where open wires are what makes no face, the error says it, and not
        # that the face maker's "result shape is null"
        def line(sketch, *points):
            for start, end in zip(points, points[1:]):
                sketch.addGeometry(
                    Part.LineSegment(Base.Vector(*start, 0), Base.Vector(*end, 0))
                )

        said = "The profile is not closed."
        bent = ((20, 0), (29, 0), (29, 9))
        cases = (
            # what is drawn, the error with several faces allowed, and as one
            ("a line", (((0, 0), (9, 0)),), said, said),
            ("three sides", (((0, 0), (9, 0), (9, 9), (0, 9)),), said, said),
            ("two open", (((0, 0), (9, 0), (9, 9)), bent), said, said),
            # the open wire is passed over, or stops it
            ("one of each", (((0, 0), (9, 0), (9, 9), (0, 0)), bent), "Valid", said),
            ("closed", (((0, 0), (9, 0), (9, 9), (0, 0)),), "Valid", "Valid"),
        )
        for name, runs, several, single in cases:
            sketch = self.Doc.addObject("Sketcher::SketchObject", "Sketch")
            for run in runs:
                line(sketch, *run)
            for multi, expected in ((True, several), (False, single)):
                with self.subTest(profile=name, AllowMultiFace=multi):
                    pad = self.Doc.addObject("PartDesign::Pad", "Pad")
                    pad.Profile = sketch
                    pad.AllowMultiFace = multi
                    self.Doc.recompute()
                    self.assertEqual(pad.getStatusString(), expected)
        # not closed is not said of what is closed and fails for another reason
        sketch = self.Doc.addObject("Sketcher::SketchObject", "Empty")
        pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        self.Doc.recompute()
        self.assertFalse(pad.isValid())
        self.assertNotEqual(pad.getStatusString(), said)

    def testSketchOnPlane(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject','SketchPad')
        self.PadSketch.Support = (self.Doc.XY_Plane, [''])
        self.PadSketch.MapMode = 'FlatFace'
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateSlotPlateSet(self.PadSketch)
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad","Pad")
        self.Pad.Profile = self.PadSketch
        self.Body.addObject(self.Pad)
        self.Doc.recompute()
        self.assertEqual(len(self.Pad.Shape.Faces), 6)

    def testStartOffsetAndReference(self):
        # upstream bcc3e296fa
        self.PadSketch = self.Doc.addObject("Sketcher::SketchObject", "SketchPad")
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (1, 1))
        self.Doc.recompute()

        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Pad.Profile = self.PadSketch
        self.Pad.StartType = "Offset"
        self.Pad.StartOffset = 2
        self.Pad.Length = 3
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 2.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 5.0)

        reference = self.Doc.addObject("Part::Feature", "Reference")
        outer = Part.makeCylinder(2, 1, Base.Vector(0, 0, 10))
        inner = Part.makeCylinder(1, 1, Base.Vector(0, 0, 10))
        reference.Shape = outer.cut(inner)
        top_face = max(
            range(1, len(reference.Shape.Faces) + 1),
            key=lambda index: reference.Shape.Faces[index - 1].CenterOfMass.z,
        )
        self.Pad.StartReference = (reference, [f"Face{top_face}"])
        self.Pad.StartType = "Reference"
        self.Pad.StartOffset = 2
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 13.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 16.0)

    def testStartOffsetForTwoSidedAndSymmetricPad(self):
        # upstream bcc3e296fa
        self.PadSketch = self.Doc.addObject("Sketcher::SketchObject", "SketchPad")
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (1, 1))
        self.Doc.recompute()

        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Pad.Profile = self.PadSketch
        self.Pad.StartType = "Offset"
        self.Pad.StartOffset = 2
        self.Pad.SideType = "Two sides"
        self.Pad.Length = 1
        self.Pad.Length2 = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 1.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 3.0)

        self.Pad.SideType = "Symmetric"
        self.Pad.Length = 4
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 0.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 4.0)

    def testStartOffsetReversedTaperedAndBySketch(self):
        # The start moves along the extrusion, so a reversed pad starts below
        self.PadSketch = self.Doc.addObject("Sketcher::SketchObject", "SketchPad")
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Pad.Profile = self.PadSketch
        self.Pad.StartType = "Offset"
        self.Pad.StartOffset = 2
        self.Pad.Length = 3
        self.Pad.Reversed = True
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, -5.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, -2.0)

        # A taper builds by another path; it starts at the offset too
        self.Pad.Reversed = False
        self.Pad.TaperAngle = 10
        self.Doc.recompute()
        self.assertTrue(self.Pad.Shape.isValid())
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 2.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 5.0)

        # A sketch is its placement's plane, plus the offset
        self.Pad.TaperAngle = 0
        reference = self.Doc.addObject("Sketcher::SketchObject", "Reference")
        reference.Placement = FreeCAD.Placement(Base.Vector(0, 0, 7), FreeCAD.Rotation())
        self.Pad.StartType = "Reference"
        self.Pad.StartReference = (reference, [""])
        self.Pad.StartOffset = -1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 6.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 9.0)

        # Back to the profile: the offset is kept but not used
        self.Pad.StartType = "Profile plane"
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMin, 0.0)
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 3.0)
        self.assertTrue(self.Pad.getPropertyStatus("StartReference").count("ReadOnly"))

    def testPadToFirstCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        # Make first offset cube Pad
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 1), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Doc.recompute()
        # Make second pad on different plane and pad to first
        self.PadSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad1')
        self.Body.addObject(self.PadSketch1)
        self.PadSketch1.MapMode = 'FlatFace'
        self.PadSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PadSketch1, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad1 = self.Doc.addObject("PartDesign::Pad", "Pad1")
        self.Body.addObject(self.Pad1)
        self.Pad1.Profile = self.PadSketch1
        self.Pad1.Type = 2
        self.Pad1.Reversed = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad1.Shape.Volume, 2.0)

    def testPadtoLastCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        # Make first offset cube Pad
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0.5, 1), (0.5, 2))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Doc.recompute()
        # Make second pad on different plane and pad to first
        self.PadSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad1')
        self.Body.addObject(self.PadSketch1)
        self.PadSketch1.MapMode = 'FlatFace'
        self.PadSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PadSketch1, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad1 = self.Doc.addObject("PartDesign::Pad", "Pad1")
        self.Body.addObject(self.Pad1)
        self.Pad1.Profile = self.PadSketch1
        self.Pad1.Type = 1
        self.Pad1.Reversed = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad1.Shape.Volume, 3.0)

    def testPadToFaceCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        # Make first offset cube Pad
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 1), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Doc.recompute()
        # Make second pad on different plane and pad to face on first
        self.PadSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad1')
        self.Body.addObject(self.PadSketch1)
        self.PadSketch1.MapMode = 'FlatFace'
        self.PadSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PadSketch1, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad1 = self.Doc.addObject("PartDesign::Pad", "Pad1")
        self.Body.addObject(self.Pad1)
        self.Pad1.Profile = self.PadSketch1
        self.Pad1.Type = 3
        self.Pad1.UpToFace = (self.Pad, ["Face3"])
        self.Pad1.Reversed = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad1.Shape.Volume, 2.0)

    def testPadTwoDimensionsCase(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        # Make first offset cube Pad
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 1), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 1
        self.Doc.recompute()
        # Make second pad on different plane and pad to face on first
        self.PadSketch1 = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad1')
        self.Body.addObject(self.PadSketch1)
        self.PadSketch1.MapMode = 'FlatFace'
        self.PadSketch1.Support = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PadSketch1, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad1 = self.Doc.addObject("PartDesign::Pad", "Pad1")
        self.Body.addObject(self.Pad1)
        self.Pad1.Profile = self.PadSketch1
        self.Pad1.Type = 4
        self.Pad1.Length = 1.0
        self.Pad1.Length2 = 2.0
        self.Pad1.Reversed = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad1.Shape.Volume, 4.0)

    def testSketchOnDatumPlane(self):
        # upstream 0b4e01047f
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.DatumPlane = self.Doc.addObject('PartDesign::Plane','DatumPlane')
        self.DatumPlane.AttachmentSupport = (self.Doc.XY_Plane, [''])
        self.DatumPlane.MapMode = 'FlatFace'
        self.Body.addObject(self.DatumPlane)
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject','SketchPad')
        self.PadSketch.AttachmentSupport = (self.DatumPlane, [''])
        self.PadSketch.MapMode = 'FlatFace'
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateSlotPlateSet(self.PadSketch)
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad","Pad")
        self.Pad.Profile = self.PadSketch
        self.Body.addObject(self.Pad)
        self.Doc.recompute()
        self.assertEqual(len(self.Pad.Shape.Faces), 6)

    def testPadToPlaneCustomDir(self):
        # upstream 490d6c5abc: the parallel check is against the direction,
        # not the sketch normal
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 1), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Type = 3 # UpToFace
        self.Pad.UseCustomVector = True
        self.Pad.Direction = FreeCAD.Vector(0,1,1)
        self.Pad.UpToFace = (self.Doc.XZ_Plane, [''])
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.Volume, 1.5)

    def testPadToConcaveCase(self):
        # upstream 8b9f5bdc4f: up to the first face, which is the inside of
        # a half ring and so concave seen from the sketch
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.RevolutionSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.RevolutionSketch)
        TestSketcherApp.CreateRectangleSketch(self.RevolutionSketch, (9, 0), (10, 5))
        self.Doc.recompute()
        self.Revolution = self.Doc.addObject("PartDesign::Revolution", "Revolution")
        self.Body.addObject(self.Revolution)
        self.Revolution.Profile = self.RevolutionSketch
        self.Revolution.ReferenceAxis = (self.RevolutionSketch, ['V_Axis'])
        self.Revolution.Angle = 180
        self.Doc.recompute()
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        self.Doc.recompute()
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (1, 1))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Type = 2 # UpToFirst
        self.Pad.Reversed = True
        self.Doc.recompute()
        self.assertAlmostEqual(self.Pad.Shape.Volume, 2208.0963, places=4)

    def testUpToMovedLCSPlane(self):
        """Up to a plane of a moved coordinate system (upstream 194ec0820c):
        the plane was taken at its own local placement, in the sketch."""
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        lcs = self.Doc.addObject("App::LocalCoordinateSystem", "LCS")
        lcs.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 20), FreeCAD.Rotation())
        self.Doc.recompute()
        xy = [f for f in lcs.OriginFeatures if f.Role == "XY_Plane"][0]
        sketch = self.Body.newObject("Sketcher::SketchObject", "Square")
        sketch.Support = ([f for f in self.Body.Origin.OriginFeatures
                           if f.Role == "XY_Plane"][0], [""])
        sketch.MapMode = "FlatFace"
        TestSketcherApp.CreateRectangleSketch(sketch, (0, 0), (10, 10))
        self.Doc.recompute()
        pad = self.Body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Type = "UpToFace"
        pad.UpToFace = (xy, [""])
        self.Doc.recompute()
        self.assertIn("Up-to-date", pad.State)
        self.assertAlmostEqual(pad.Shape.BoundBox.ZMax, 20)
        self.assertAlmostEqual(pad.Shape.Volume, 2000)

    # needs the fork's BRepFeat_Form: an empty result up to a face (d0ad46e75a,
    # e8e2758d6f); measured with upstream's TKFeat alone in the fork's set
    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToShape(self):
        """Up to one face, several, or a whole shape (upstream 309dd6e30d,
        8b9f5bdc4f): the pad stops at the nearest; the Type was offered and
        failed with "Unknown method 'UpToShape'"."""
        plate = self.Doc.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 10
        plate.Height = 1
        plate.Placement.Base = FreeCAD.Vector(20, 0, 30)
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        sketch = self.Body.newObject("Sketcher::SketchObject", "SketchPad")
        TestSketcherApp.CreateRectangleSketch(sketch, (20, 0), (10, 10))
        self.Doc.recompute()
        pad = self.Body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Type = "UpToShape"
        bottom = [i for i, f in enumerate(plate.Shape.Faces, 1)
                  if abs(f.CenterOfMass.z - 30) < 1e-6][0]
        top = [i for i, f in enumerate(plate.Shape.Faces, 1)
               if abs(f.CenterOfMass.z - 31) < 1e-6][0]
        for faces in (["Face%d" % bottom], ["Face%d" % bottom, "Face%d" % top], [""]):
            pad.UpToShape = [(plate, faces)]
            self.Doc.recompute()
            self.assertNotIn("Invalid", pad.State, faces)
            self.assertAlmostEqual(pad.Shape.Volume, 3000, msg=faces)
            self.assertAlmostEqual(pad.Shape.BoundBox.ZMax, 30, msg=faces)
        # one face can be offset, as an up to face; several cannot
        pad.Offset = 1
        self.Doc.recompute()
        self.assertIn("Invalid", pad.State)
        pad.UpToShape = [(plate, ["Face%d" % bottom])]
        self.Doc.recompute()
        self.assertNotIn("Invalid", pad.State)
        self.assertAlmostEqual(pad.Shape.BoundBox.ZMax, 31)

    @staticmethod
    def _planes(shape, axis, *places):
        """The names of the flat faces that lie across the axis at the places"""
        names = []
        for i, face in enumerate(shape.Faces, 1):
            if abs(abs(getattr(face.normalAt(0, 0), axis)) - 1) < 1e-9 and any(
                abs(getattr(face.CenterOfMass, axis) - place) < 1e-6 for place in places
            ):
                names.append("Face%d" % i)
        return names

    def _wallsWithStep(self):
        """A floor with a wall at each end, 40 apart, the far one with a step
        of 10 in it up to z = 25"""
        shape = Part.makeBox(60, 20, 10).fuse([
            Part.makeBox(10, 20, 40),
            Part.makeBox(10, 20, 40, FreeCAD.Vector(50, 0, 0)),
            Part.makeBox(10, 20, 15, FreeCAD.Vector(40, 0, 10)),
        ]).removeSplitter()
        base = self.Doc.addObject("Part::Feature", "Walls")
        base.Shape = shape
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Body.BaseFeature = base
        self.Doc.recompute()
        return self.Body.Group[0]

    def _barFromWall(self, walls, z, across=(7, 6)):
        """A pad's sketch on the near wall: from z to z + 6, and across from
        and how wide"""
        sketch = self.Body.newObject("Sketcher::SketchObject", "SketchBar")
        sketch.MapMode = "Deactivated"
        # its X along the walls' Y, its Y up
        sketch.Placement = FreeCAD.Placement(
            FreeCAD.Vector(10, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(1, 1, 1), 120))
        TestSketcherApp.CreateRectangleSketch(sketch, (across[0], z), (across[1], 6))
        self.Doc.recompute()
        pad = self.Body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        return pad

    def _padFromWallTo(self, target, chosen, profile, refused=None):
        """The volume a pad adds, from a wall that ends at x = 10 to the chosen
        faces of another shape; the profile's circles lie round (10, 10, 25).
        Or the pad is refused, and says so."""
        wall = self.Doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makeBox(10, 20, 40)
        other = self.Doc.addObject("Part::Feature", "Other")
        other.Shape = target
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Body.BaseFeature = wall
        sketch = self.Body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.MapMode = "Deactivated"
        sketch.Placement = FreeCAD.Placement(
            FreeCAD.Vector(10, 10, 25), FreeCAD.Rotation(FreeCAD.Vector(1, 1, 1), 120))
        for radius in profile:
            sketch.addGeometry(Part.Circle(
                FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), radius), False)
        self.Doc.recompute()
        pad = self.Body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Type = "UpToShape"
        pad.UpToShape = [(other, chosen)]
        self.Doc.recompute()
        if refused:
            self.assertIn("Invalid", pad.State)
            self.assertIn(refused, pad.getStatusString())
            added = None
        else:
            self.assertNotIn("Invalid", pad.State)
            added = pad.Shape.Volume - wall.Shape.Volume
        name = self.Doc.Name
        FreeCAD.closeDocument(name)
        self.Doc = FreeCAD.newDocument(name)
        return added

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToTheTwoSidesOfASlab(self):
        """The near side stops the pad, whether its middle meets the slab or
        looks through a hole in it (1597)."""
        slab = Part.makeBox(5, 40, 60, FreeCAD.Vector(30, -10, 0))
        holed = slab.cut(Part.makeCylinder(
            2, 60, FreeCAD.Vector(0, 10, 25), FreeCAD.Vector(1, 0, 0)))
        for name, target, profile in (("disc", slab, (3,)), ("ring", slab, (5, 3)),
                                      ("ring over a hole", holed, (5, 3))):
            area = math.pi * (profile[0] ** 2 - sum(r ** 2 for r in profile[1:]))
            sides = self._planes(target, "x", 30, 35) + self._planes(target, "y", 30)
            self.assertEqual(len(sides), 3)
            for chosen in (sides, [""]):
                added = self._padFromWallTo(target, chosen, profile)
                self.assertAlmostEqual(added, area * 20, 4, (name, chosen))

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToThreeWallsThatMeetAtItsMiddle(self):
        """The pad's middle meets the walls at x = 30, 40 and 55 in the one
        point they have in common: each stops its part of the pad (1597)."""
        target = Part.makeBox(10, 40, 60, FreeCAD.Vector(55, -10, 0)).fuse([
            Part.makeBox(25, 40, 25, FreeCAD.Vector(30, -10, 0)),
            Part.makeBox(15, 20, 35, FreeCAD.Vector(40, -10, 25)),
        ]).removeSplitter()
        chosen = (self._planes(target, "x", 30, 40, 55) + self._planes(target, "z", 25)
                  + self._planes(target, "y", 10))
        self.assertEqual(len(chosen), 5)
        added = self._padFromWallTo(target, chosen, (3,))
        self.assertAlmostEqual(added, 9 * math.pi * (20 / 2 + 30 / 4 + 45 / 4), 4)

    @staticmethod
    def _channel(near, far):
        """A floor with a wall across it at x = 30, 5 thick, from y = near to
        far, and one at x = 50 over its whole width"""
        return Part.makeBox(40, 40, 10, FreeCAD.Vector(25, -10, 0)).fuse([
            Part.makeBox(5, far - near, 50, FreeCAD.Vector(30, near, 10)),
            Part.makeBox(10, 40, 50, FreeCAD.Vector(50, -10, 10)),
        ]).removeSplitter()

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToTheFirstOfTwoWalls(self):
        """The pad's middle goes into the first wall, out of it and into the
        second, all chosen with the floor between: it ends at the first, as wide
        as the channel or not (1597)."""
        for near, far in ((-10, 30), (4, 16)):
            target = self._channel(near, far)
            chosen = (self._planes(target, "x", 30, 50) + self._planes(target, "x", 35)
                      + self._planes(target, "z", 10))
            added = self._padFromWallTo(target, chosen, (3,))
            self.assertAlmostEqual(added, 9 * math.pi * 20, 4, (near, far))

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToABarAcrossTheWay(self):
        """A round bar, whole, by its round face, or with one end of it chosen
        too: the middle meets the one face twice (1597, 1598)."""
        bar = Part.makeCylinder(5, 40, FreeCAD.Vector(35, -10, 25), FreeCAD.Vector(0, 1, 0))
        disc = Part.makeCylinder(3, 25, FreeCAD.Vector(10, 10, 25), FreeCAD.Vector(1, 0, 0))
        expected = min(disc.cut(bar).Solids, key=lambda s: s.BoundBox.XMin).Volume
        around = ["Face%d" % i for i, face in enumerate(bar.Faces, 1)
                  if isinstance(face.Surface, Part.Cylinder)]
        for chosen in (around, around + self._planes(bar, "y", 30), [""]):
            added = self._padFromWallTo(bar, chosen, (3,))
            self.assertAlmostEqual(added, expected, 3, chosen)

    @staticmethod
    def _ballOfTriangles(count):
        """A ball of 2 * count * (count - 1) triangles, a point of it towards the
        wall"""

        def point(i, j):
            along, around = math.pi * i / count, 2 * math.pi * (j % count) / count
            return FreeCAD.Vector(45, 10, 25) + 12 * FreeCAD.Vector(
                math.cos(along), math.sin(along) * math.cos(around),
                math.sin(along) * math.sin(around))

        faces = []
        for i in range(count):
            for j in range(count):
                corners = [point(i, j), point(i + 1, j), point(i + 1, j + 1), point(i, j + 1)]
                if i < count - 1:
                    faces.append(Part.Face(Part.makePolygon(corners[:3] + corners[:1])))
                if i > 0:
                    faces.append(Part.Face(Part.makePolygon(
                        [corners[0], corners[2], corners[3], corners[0]])))
        shell = Part.makeShell(faces)
        shell.sewShape()
        return Part.Solid(shell)

    def _padUpToTheBall(self, count, faces):
        ball = self._ballOfTriangles(count)
        self.assertTrue(ball.isValid())
        self.assertEqual(len(ball.Faces), faces)
        start, along = FreeCAD.Vector(10, 10, 25), FreeCAD.Vector(1, 0, 0)
        for profile in ((3,), (6, 4)):
            rod = Part.makeCylinder(profile[0], 35, start, along)
            for radius in profile[1:]:
                rod = rod.cut(Part.makeCylinder(radius, 35, start, along))
            expected = min(rod.cut(ball).Solids, key=lambda s: s.BoundBox.XMin).Volume
            added = self._padFromWallTo(ball, [""], profile)
            self.assertAlmostEqual(added, expected, 3, profile)

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToABallOfManySmallFaces(self):
        """A ball of 480 triangles, whole: many a line from the profile meets
        it close to an edge (1597)."""
        self._padUpToTheBall(16, 480)

    def testPadUpToABallOfThousandsOfFaces(self):
        """A ball of 3960 triangles, whole: it ended the program, the stack full
        (1600)."""
        self._padUpToTheBall(45, 3960)

    def testPadBesideABallOfThousandsOfFaces(self):
        """The ball beside the profile's middle, only a part of the profile over
        it: refused, not a crash (1600)."""
        ball = self._ballOfTriangles(45)
        ball.translate(FreeCAD.Vector(0, 14, 0))
        self._padFromWallTo(ball, [""], (3,), refused="Unable to reach the selected shape")

    @staticmethod
    def _relief(count):
        """A block from x = 100 to 120 whose near side is a relief of count
        times count squares of 4, each two triangles"""
        V = FreeCAD.Vector

        def point(i, j):
            return V(100 + 0.8 * math.sin(i * 0.7) * math.cos(j * 0.9), i * 4, j * 4)

        def face(*points):
            return Part.Face(Part.makePolygon(list(points) + [points[0]]))

        faces = []
        for i in range(count):
            for j in range(count):
                faces.append(face(point(i, j), point(i + 1, j), point(i + 1, j + 1)))
                faces.append(face(point(i, j), point(i + 1, j + 1), point(i, j + 1)))
        far = [V(120, 0, 0), V(120, count * 4, 0), V(120, count * 4, count * 4),
               V(120, 0, count * 4)]
        faces.append(face(*far))
        steps = range(count + 1)
        for edge, first, last in (([(i, 0) for i in steps], 0, 1),
                                  ([(i, count) for i in steps], 3, 2),
                                  ([(0, j) for j in steps], 0, 3),
                                  ([(count, j) for j in steps], 1, 2)):
            faces.append(face(*[point(i, j) for i, j in edge], far[last], far[first]))
        shell = Part.makeShell(faces)
        shell.sewShape()
        return Part.Solid(shell)

    def _padOfManyUpToARelief(self, count, columns, rows, first, pitch, width, height):
        """A pad of columns times rows small rectangles up to a relief"""
        V = FreeCAD.Vector
        relief = self._relief(count)
        self.assertTrue(relief.isValid())
        size = count * 4.0
        corners = [(first[0] + i * pitch[0], first[1] + j * pitch[1])
                   for i in range(columns) for j in range(rows)]
        bars = Part.makeCompound(
            [Part.makeBox(110, width, height, V(10, y, z)) for y, z in corners])
        # as far as x = 120 less what lies in the relief
        expected = bars.Volume - bars.common(relief).Volume
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        wall = self.Doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makeBox(10, size, size)
        other = self.Doc.addObject("Part::Feature", "Other")
        other.Shape = relief
        self.Body.BaseFeature = wall
        sketch = self.Body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.MapMode = "Deactivated"
        sketch.Placement = FreeCAD.Placement(
            V(10, 0, 0), FreeCAD.Rotation(V(1, 1, 1), 120))
        box = bars.BoundBox
        self.assertAlmostEqual(box.XMin, 10)
        lines = []
        for solid in bars.Solids:
            b = solid.BoundBox
            c = [V(b.YMin, b.ZMin, 0), V(b.YMax, b.ZMin, 0), V(b.YMax, b.ZMax, 0),
                 V(b.YMin, b.ZMax, 0)]
            lines += [Part.LineSegment(c[k], c[(k + 1) % 4]) for k in range(4)]
        sketch.addGeometry(lines, False)
        self.Doc.recompute()
        pad = self.Body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Type = "UpToShape"
        pad.UpToShape = [(other, [""])]
        self.Doc.recompute()
        self.assertNotIn("Invalid", pad.State, pad.getStatusString())
        self.assertTrue(pad.Shape.isValid())
        self.assertAlmostEqual(pad.Shape.Volume - wall.Shape.Volume, expected, 3)
        self.assertLess(pad.Shape.BoundBox.XMax, 101)

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadOfManyPartsUpToManySmallFaces(self):
        """Many small rectangles up to a relief of small faces: only the faces
        next to the nearest one were kept, and the pad was refused (1597)."""
        self._padOfManyUpToARelief(16, 9, 9, (1.4, 1.4), (7.1, 7.1), 1.6, 1.4)

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadOfHundredsOfPartsUpToAThousandFaces(self):
        """300 rectangles up to a relief of 1255 faces (1597)."""
        self._padOfManyUpToARelief(
            25, 20, 15, (0.65, 0.85), (4.8, 6.5), 1.1, 1.3)

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToFacesThatDoNotStopItIsRefused(self):
        """Up to faces that leave a part of the profile without an end the pad
        says so; up to a single face it is right again (1597)."""
        wall = self.Doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makeBox(10, 20, 40)
        target = self._channel(4, 16)
        other = self.Doc.addObject("Part::Feature", "Other")
        other.Shape = target
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Body.BaseFeature = wall
        # wider than the first wall, whose sides are not chosen
        pad = self._barFromWall(wall, 22, (2, 16))
        pad.Type = "UpToShape"
        chosen = (self._planes(target, "x", 30, 50) + self._planes(target, "x", 35)
                  + self._planes(target, "z", 10))
        pad.UpToShape = [(other, chosen)]
        self.Doc.recompute()
        self.assertIn("Invalid", pad.State)
        self.assertIn("does not end at the selected faces", pad.getStatusString())
        self.assertNotIn("\n", pad.getStatusString())
        pad.UpToShape = [(other, self._planes(target, "x", 30))]
        self.Doc.recompute()
        self.assertNotIn("Invalid", pad.State)
        self.assertAlmostEqual(pad.Shape.Volume - wall.Shape.Volume, 16 * 6 * 20, 4)
        # with the sides too nothing closes the way round behind the wall
        pad.UpToShape = [(other, chosen + self._planes(target, "y", 4, 16))]
        self.Doc.recompute()
        self.assertIn("Invalid", pad.State)

    # needs the fork's BRepFeat_Form, as testPadUpToShape
    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToSeveralFacesOfThePartItself(self):
        """Up to several faces of the part the pad stands on: the pad ran on
        behind them, twice the part's size long, and was valid (1597)."""
        walls = self._wallsWithStep()
        volume = walls.Shape.Volume
        step = self._planes(walls.Shape, "z", 25)
        faces = self._planes(walls.Shape, "x", 40, 50) + step
        self.assertEqual(len(faces), 3)
        # the bar's lower and upper half end at the two walls of the step,
        # wherever its middle lies
        for z in (22, 23.5, 20):
            pad = self._barFromWall(walls, z)
            pad.Type = "UpToShape"
            above = z + 6 - 25
            expected = 6 * (above * 40 + (6 - above) * 30)
            for reversed_ in (False, True):
                pad.UpToShape = [(walls, faces)]
                pad.Reversed = reversed_
                self.Doc.recompute()
                self.assertNotIn("Invalid", pad.State, (z, reversed_))
                self.assertAlmostEqual(pad.Shape.Volume - volume, expected, 4, (z, reversed_))
                self.assertAlmostEqual(pad.Shape.BoundBox.XMax, 60, 6, (z, reversed_))
            # the one face it had all along
            pad.Reversed = False
            pad.UpToShape = [(walls, self._planes(walls.Shape, "x", 50))]
            self.Doc.recompute()
            self.assertAlmostEqual(pad.Shape.Volume - volume, expected, 4, z)
            sketch = pad.Profile[0]
            self.Body.removeObject(pad)
            self.Doc.removeObject(pad.Name)
            self.Body.removeObject(sketch)
            self.Doc.removeObject(sketch.Name)

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testPadUpToAFaceOfThePartWithItsLimits(self):
        """The part's own face, its limits not checked: the pad ran on behind
        it (1597)."""
        walls = self._wallsWithStep()
        pad = self._barFromWall(walls, 30)
        for type_ in ("UpToFace", "UpToShape"):
            pad.Type = type_
            if type_ == "UpToFace":
                pad.UpToFace = (walls, self._planes(walls.Shape, "x", 50))
            else:
                pad.UpToShape = [(walls, self._planes(walls.Shape, "x", 50))]
            for check in (True, False):
                pad.CheckUpToFaceLimits = check
                self.Doc.recompute()
                self.assertNotIn("Invalid", pad.State, (type_, check))
                self.assertAlmostEqual(
                    pad.Shape.Volume - walls.Shape.Volume, 36 * 40, 4, (type_, check))

    @needsOCCTFork("BRepFeat_Form's empty result up to a face")
    def testFilletOnTheEndOfAPadUpToSeveralFacesOfThePart(self):
        """What hangs on an edge made where the pad ends finds it again after a
        recompute and after opening (1597)."""
        walls = self._wallsWithStep()
        pad = self._barFromWall(walls, 22)
        pad.Type = "UpToShape"
        pad.UpToShape = [(walls, self._planes(walls.Shape, "x", 40, 50)
                          + self._planes(walls.Shape, "z", 25))]
        self.Doc.recompute()
        # the bar's top edge at the far wall
        ends = [i for i, e in enumerate(pad.Shape.Edges, 1)
                if abs(e.CenterOfMass.x - 50) < 1e-6 and abs(e.CenterOfMass.z - 28) < 1e-6]
        self.assertEqual(len(ends), 1)
        fillet = self.Body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, ["Edge%d" % ends[0]])
        fillet.Radius = 1
        self.Doc.recompute()
        self.assertNotIn("Invalid", fillet.State)
        added = 6 * (1 - math.pi / 4)
        self.assertAlmostEqual(fillet.Shape.Volume - pad.Shape.Volume, added, 4)
        pad.Refine = not pad.Refine
        self.Doc.recompute()
        self.assertAlmostEqual(fillet.Shape.Volume - pad.Shape.Volume, added, 4)
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "PartDesignTestPad.FCStd")
            self.Doc.saveAs(path)
            name = self.Doc.Name
            FreeCAD.closeDocument(name)
            self.Doc = FreeCAD.openDocument(path)
            for obj in self.Doc.Objects:
                obj.touch()
            self.Doc.recompute()
            fillet, pad = self.Doc.Fillet, self.Doc.Pad
            self.assertNotIn("Invalid", fillet.State)
            self.assertAlmostEqual(fillet.Shape.Volume - pad.Shape.Volume, added, 4)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def testTwoLengthsIgnoresMidplane(self):
        # A TwoLengths pad with Midplane left set from before goes Length up
        # and Length2 down, not centred (upstream 529779fb53, the test of the
        # fix taken as e20dcdaf5d)
        body = self.Doc.addObject('PartDesign::Body', 'Body')
        sketch = body.newObject('Sketcher::SketchObject', 'Sketch')
        sketch.AttachmentSupport = (self.Doc.XY_Plane, [''])
        sketch.MapMode = 'FlatFace'
        sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 10), False)
        self.Doc.recompute()
        pad = body.newObject('PartDesign::Pad', 'Pad')
        pad.Profile = sketch
        pad.Midplane = True
        pad.Length = 10
        pad.Length2 = 20
        pad.Type = 'TwoLengths'
        self.Doc.recompute()
        self.assertNotIn('Invalid', pad.State)
        box = pad.Shape.BoundBox
        self.assertAlmostEqual(box.XMin, -10)
        self.assertAlmostEqual(box.XMax, 10)
        self.assertAlmostEqual(box.ZMax, 10)
        self.assertAlmostEqual(box.ZMin, -20)

    def testOverlappingWiresPadToTheirUnion(self):
        """Two rectangles overlapping in one sketch pad to their union: the
        profile's face maker is FaceMakerUnified (upstream 7186d30f6e). With
        FaceMakerBullseye the face had no area."""
        V = FreeCAD.Vector
        body = self.Doc.addObject('PartDesign::Body', 'OverlapBody')
        sketch = body.newObject('Sketcher::SketchObject', 'OverlapSketch')
        for x0, y0, x1, y1 in ((0, 0, 20, 10), (10, 5, 30, 15)):
            pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
            for a, b in zip(pts, pts[1:] + pts[:1]):
                sketch.addGeometry(Part.LineSegment(a, b))
        self.Doc.recompute()
        pad = body.newObject('PartDesign::Pad', 'OverlapPad')
        pad.Profile = sketch
        pad.Length = 1
        self.Doc.recompute()
        self.assertTrue(pad.isValid())
        self.assertAlmostEqual(pad.Shape.Volume, 200 + 200 - 50, places=6)

    def testUndoOutOfAnErrorRecomputesIt(self):
        # Register 636: a pad put in error and the edit undone was left
        # Invalid and untouched, so no recompute ran it again
        self.Doc.UndoMode = 1
        self.PadSketch = self.Doc.addObject("Sketcher::SketchObject", "SketchPad")
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (1, 1))
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 3
        self.Doc.recompute()
        self.assertTrue(self.Pad.isValid())
        self.Doc.openTransaction("length 0")
        self.Pad.Length = 0
        self.Doc.commitTransaction()
        self.Doc.recompute()
        self.assertFalse(self.Pad.isValid())
        self.Doc.undo()
        self.assertAlmostEqual(self.Pad.Length.Value, 3.0)
        self.Doc.recompute()
        self.assertTrue(self.Pad.isValid(), self.Pad.getStatusString())
        self.assertAlmostEqual(self.Pad.Shape.BoundBox.ZMax, 3.0)
        self.Doc.redo()
        self.Doc.recompute()
        self.assertFalse(self.Pad.isValid())
        self.Doc.undo()
        self.Doc.recompute()
        self.assertTrue(self.Pad.isValid(), self.Pad.getStatusString())

    def closed(self, pad):
        """The angles, lengths and offsets the property editor greys"""
        return {n for n in ("TaperAngle", "TaperAngle2", "TaperAngleRev", "TaperInnerAngle",
                            "TaperInnerAngleRev", "Length", "Length2", "Offset", "Offset2")
                if "ReadOnly" in pad.getEditorMode(n)}

    def testTheInnerTaperFollowsAndTheOuterIsOpen(self):
        """With the inner taper automatic (the default) it is the inner angle
        that cannot be edited, not the outer one: as made, changed, opened from
        a file -- one that has the outer ones marked, as files up to 1141 do --
        and as its method is chosen, before any recompute (1141)"""

        body = self.Doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Square")
        TestSketcherApp.CreateRectangleSketch(sketch, (0, 0), (10, 10))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        self.Doc.recompute()
        one = {"TaperInnerAngle", "TaperInnerAngleRev", "TaperAngle2", "TaperAngleRev",
               "Length2", "Offset", "Offset2"}
        self.assertEqual(self.closed(pad), one)
        pad.TaperAngle = 3
        self.assertEqual(self.closed(pad), one)
        self.assertEqual(pad.TaperInnerAngle.Value, -3)
        pad.AutoTaperInnerAngle = False
        self.assertEqual(self.closed(pad), one - {"TaperInnerAngle", "TaperInnerAngleRev"})
        pad.AutoTaperInnerAngle = True
        self.assertEqual(self.closed(pad), one)
        pad.SideType = "Two sides"
        two = {"TaperInnerAngle", "TaperInnerAngleRev", "Offset", "Offset2"}
        self.assertEqual(self.closed(pad), two)
        self.Doc.recompute()
        self.assertEqual(self.closed(pad), two)
        pad.TaperAngle2 = 2
        self.assertEqual(self.closed(pad), two)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for marked in ((), ("TaperAngle", "TaperAngleRev")):
            for name in marked:
                pad.setEditorMode(name, ["ReadOnly"])
            path = os.path.join(folder, "pad%d.FCStd" % len(marked))
            self.Doc.saveCopy(path)
            doc = FreeCAD.openDocument(path)
            try:
                self.assertEqual(self.closed(doc.Pad), two, marked)
                self.assertEqual(doc.Pad.TaperInnerAngleRev.Value, -2)
            finally:
                FreeCAD.closeDocument(doc.Name)

    # Inner tolerance (register 1325)

    _HOLES = {
        # width as drawn; the rectangle and the slot the other way round too
        "rectangle": 30, "rectangle back": 30, "circle": 10, "circle back": 10,
        "large circle": 16, "slot": 30, "slot back": 30, "ellipse": 20,
    }

    def _hole(self, kind, x):
        """The geometry of a hole of _HOLES, its left end at \\a x"""
        V = FreeCAD.Vector
        back = kind.endswith("back")
        if "circle" in kind:
            r = self._HOLES[kind] / 2
            return [Part.Circle(V(x + r, 30, 0), V(0, 0, -1 if back else 1), r)]
        if kind == "ellipse":
            return [Part.Ellipse(V(x + 10, 30, 0), 10, 6)]
        if kind.startswith("rectangle"):
            at = [V(x, 20, 0), V(x + 30, 20, 0), V(x + 30, 40, 0), V(x, 40, 0)]
            if back:
                at.reverse()
            return [Part.LineSegment(at[i], at[(i + 1) % 4]) for i in range(4)]
        a, b, c, d = V(x + 5, 25, 0), V(x + 25, 25, 0), V(x + 25, 35, 0), V(x + 5, 35, 0)
        right, left = V(x + 30, 30, 0), V(x, 30, 0)
        if back:
            return [Part.LineSegment(d, c), Part.Arc(c, right, b),
                    Part.LineSegment(b, a), Part.Arc(a, left, d)]
        return [Part.LineSegment(a, b), Part.Arc(b, right, c),
                Part.LineSegment(c, d), Part.Arc(d, left, a)]

    def _plate(self, *holes, place=None):
        """A pad of a 60 high plate, \\a holes in it side by side, 20 apart"""
        V = FreeCAD.Vector
        geometry, x = [], 20
        for kind in holes:
            geometry += self._hole(kind, x)
            x += self._HOLES[kind] + 20
        at = [V(0, 0, 0), V(x, 0, 0), V(x, 60, 0), V(0, 60, 0)]
        geometry += [Part.LineSegment(at[i], at[(i + 1) % 4]) for i in range(4)]
        body = self.Doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        if place:
            sketch.Placement = place
        sketch.addGeometry(geometry, False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        return pad, x

    def _widths(self, pad):
        """The width of the plate, and of its holes from left to right"""
        self.Doc.recompute()
        self.assertTrue(pad.isValid(), pad.getStatusString())
        self.assertTrue(pad.Shape.isValid())
        shape = pad.AddSubShape.copy()
        shape.Placement = pad.Profile[0].Placement.inverse().multiply(shape.Placement)
        top = [f for f in shape.Faces if abs(f.CenterOfMass.z - 10) < 1e-6]
        self.assertEqual(len(top), 1)
        boxes = sorted((w.BoundBox for w in top[0].Wires), key=lambda b: -b.XLength)
        return [round(b.XLength, 1) for b in
                boxes[:1] + sorted(boxes[1:], key=lambda b: b.Center.x)]

    def _follow(self, *holes, place=None):
        """Each hole grows by twice a positive Inner tolerance, shrinks by a negative"""
        pad, width = self._plate(*holes, place=place)
        drawn = [self._HOLES[kind] for kind in holes]
        self.assertEqual(self._widths(pad), [width] + drawn)
        for fit in (2, -2, 0.5):
            pad.InnerFit = fit
            self.assertEqual(self._widths(pad), [width] + [w + 2 * fit for w in drawn],
                             (holes, fit))
        # with the outline's own: neither changes the other
        pad.Fit = 1
        self.assertEqual(self._widths(pad), [width + 2] + [w + 1 for w in drawn], holes)

    def testInnerFitOfACircleBesideARectangle(self):
        for holes in (("rectangle", "circle"), ("circle", "rectangle back"),
                      ("rectangle", "circle back")):
            with self.subTest(holes=holes):
                self._follow(*holes)

    def testInnerFitOfTwoCircles(self):
        self._follow("circle", "large circle")
        self._follow("circle back", "large circle")

    def testInnerFitOfACircleASlotAndAnEllipse(self):
        self._follow("circle", "slot")
        self._follow("slot back", "circle", "ellipse", "rectangle")

    def testInnerFitOnATurnedSketch(self):
        for turn in ((180, 0, 0), (30, 40, 50)):
            place = FreeCAD.Placement(FreeCAD.Vector(5, 6, 7), FreeCAD.Rotation(*turn))
            self._follow("rectangle", "circle", "slot back", place=place)

    def testInnerFitOfOneHoleOfEachKind(self):
        for kind in self._HOLES:
            with self.subTest(kind=kind):
                self._follow(kind)

    def testInnerFitWhereHolesMeetOrClose(self):
        pad, width = self._plate("circle", "large circle", "rectangle")
        # 20 apart, grown by 11 each the three are one; the area says it is
        # neither lost nor counted twice
        pad.InnerFit = 11
        self.assertEqual(self._widths(pad), [width, width - 40 + 22])
        # Two circles of 16 and 19 with their middles 33 apart, and a rounded
        # rectangle of 52 by 42 the larger one runs into
        def lens(r, s, d):
            a = 2 * math.acos((d * d + r * r - s * s) / (2 * d * r))
            b = 2 * math.acos((d * d + s * s - r * r) / (2 * d * s))
            return (r * r * (a - math.sin(a)) + s * s * (b - math.sin(b))) / 2

        # the part of the larger circle past the rectangle's side, 17 from it
        over = 2 * math.acos(17 / 19)
        area = (math.pi * (16 ** 2 + 19 ** 2) - lens(16, 19, 33)
                + 52 * 42 - (4 - math.pi) * 11 ** 2
                - 19 ** 2 * (over - math.sin(over)) / 2)
        self.assertAlmostEqual(pad.AddSubShape.Volume / 10, width * 60 - area, places=3)
        # the small one closes, the others stay
        pad.InnerFit = -6
        self.assertEqual(self._widths(pad), [width, 4, 18])
        # none is left: told, and not drawn as a plate without holes
        pad.InnerFit = -11
        self.Doc.recompute()
        self.assertFalse(pad.isValid())
        pad.InnerFit = 1
        self.assertEqual(self._widths(pad), [width, 12, 18, 32])

    def testInnerFitThatClosesAHoleSaysSo(self):
        """A hole gone from the part is told, once at a recompute (register 1325)"""
        said = []

        def hear(_who, text, _level):
            if "of its profile" in text:
                said.append(text)

        def heard():
            FreeCAD.Console.PrintLog("")
            told = [text.split(" mm ")[-1].strip() for text in said]
            del said[:]
            return told

        FreeCAD.Console.AttachObserver(hear)
        self.addCleanup(FreeCAD.Console.DetachObserver, hear)
        pad, width = self._plate("circle", "rectangle")
        pad.InnerFit = -2
        self.assertEqual(self._widths(pad), [width, 6, 26])
        self.assertEqual(heard(), [])
        pad.InnerFit = -6
        self.assertEqual(self._widths(pad), [width, 18])
        self.assertEqual(heard(), ["closes 1 of the 2 holes of its profile"])
        # A triangle 16 wide and 14 high, with room for a circle of 4.6 only: not
        # told by its size, it closes in the offset
        V = FreeCAD.Vector
        at = [V(30, 44, 0), V(46, 44, 0), V(38, 44 + 8 * math.sqrt(3), 0)]
        pad.Profile[0].addGeometry(
            [Part.LineSegment(at[i], at[(i + 1) % 3]) for i in range(3)], False)
        self.assertEqual(self._widths(pad), [width, 18])
        self.assertEqual(heard(), ["closes 2 of the 3 holes of its profile"])
        pad.InnerFit = 0
        self.assertEqual(self._widths(pad), [width, 10, 16, 30])
        self.assertEqual(heard(), [])

    def testInnerFitOfAnOlderFileStaysUntilSetAgain(self):
        pad, width = self._plate("rectangle", "circle")
        pad.InnerFit = 2
        self.assertEqual(self._widths(pad), [width, 34, 14])
        # As from before: its holes offset together, one shrunk as the other
        # grew. The file's sizes stay
        pad._InnerFitRule = 0
        pad.touch()
        older = self._widths(pad)
        self.assertNotEqual(older, [width, 34, 14])
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "older.FCStd")
        self.Doc.saveCopy(path)
        doc = FreeCAD.openDocument(path)
        try:
            self.assertEqual(doc.Pad._InnerFitRule, 0)
        finally:
            FreeCAD.closeDocument(doc.Name)
        pad.InnerFit = 2.5
        self.assertEqual(pad._InnerFitRule, 1)
        self.assertEqual(self._widths(pad), [width, 35, 15])

    def _older(self):
        """A pad whose file has it that one hole grew and the other shrank, up to date"""
        pad, width = self._plate("rectangle", "circle")
        pad.InnerFit = 2
        pad._InnerFitRule = 0
        pad.touch()
        older = self._widths(pad)
        self.assertNotEqual(older, [width, 34, 14])
        self.assertEqual(pad._InnerFitRule, 0)
        return pad, older, [width, 34, 14]

    def testInnerFitOfAnOlderFileSetToTheValueItHas(self):
        """It says "set it again": the same number does it, and one Undo has the older
        holes back"""
        pad, older, right = self._older()
        self.Doc.UndoMode = 1
        steps = self.Doc.UndoCount
        self.Doc.openTransaction("Set Inner tolerance")
        pad.InnerFit = pad.InnerFit
        self.assertEqual(pad._InnerFitRule, 1)
        self.assertIn("Touched", pad.State)
        self.assertEqual(self._widths(pad), right)
        self.Doc.commitTransaction()
        self.assertEqual(self.Doc.UndoCount, steps + 1)
        self.Doc.undo()
        self.assertEqual(pad._InnerFitRule, 0)
        self.assertEqual(self._widths(pad), older)
        self.assertEqual(pad._InnerFitRule, 0)
        self.Doc.redo()
        self.assertEqual(pad._InnerFitRule, 1)
        self.assertEqual(self._widths(pad), right)

    def testInnerFitOfAnOlderFileComputedIsNotSet(self):
        """Neither what else is set, nor a value an expression computes, has the holes
        made another way"""
        pad, older, _right = self._older()
        pad.Length = 12
        pad.Length = 10
        pad.Fit = 0
        self.assertEqual(self._widths(pad), older)
        other = self.Doc.addObject("App::FeaturePython", "Other")
        other.addProperty("App::PropertyFloat", "By")
        other.By = 2
        pad.setExpression("InnerFit", "Other.By * 1mm")
        self.assertEqual(self._widths(pad), older)
        self.assertEqual(pad._InnerFitRule, 0)
        other.By = 1
        self.Doc.recompute()
        self.assertEqual(pad.InnerFit.Value, 1)
        self.assertEqual(pad._InnerFitRule, 0)

    def tearDown(self):
        #closing doc
        FreeCAD.closeDocument("PartDesignTestPad")
        #print ("omit closing document for debugging")

