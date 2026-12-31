# SPDX-License-Identifier: LGPL-2.1-or-later
"""Solid.offsetFaces() gives the solid with its faces moved, or says that it cannot.

Register 1624. Where the kernel did not get to the end, what there was of it was given back: an
empty solid, or one that is not valid, and no error.

Claims: a face of a box, two of it by different ways, the step of an L and the top of a box with
a hole are moved, and the volume is right. Of a face moved through the one behind it comes a
sound solid or a Part.OCCError with a reason, and never a solid that is empty or not valid. Faces
that go on into each other smoothly, as two halves of a top or a top and its round, are moved by
the same distance, or it is refused: the kernel moves them as one, by the way of one of them, or
not at all. Where they meet at an angle, as at a chamfer or an upright round, each is moved by
itself. What is no face, in a list or in a dictionary, is a TypeError.
"""

import math
import unittest

import FreeCAD
import Part

V = FreeCAD.Vector


def top(solid, z):
    """The planar face at that height which looks up"""
    (face,) = [face for face in solid.Faces if abs(face.CenterOfMass.z - z) < 1e-6
               and face.normalAt(*face.Surface.parameter(face.CenterOfMass)).z > 0.9]
    return face


class OffsetFacesTest(unittest.TestCase):
    def assertSolid(self, shape, volume):
        self.assertFalse(shape.isNull())
        self.assertTrue(shape.isValid())
        self.assertAlmostEqual(shape.Volume, volume, 4)

    def testAFaceOfABox(self):
        box = Part.makeBox(10, 20, 30)
        for by in (2, -4):
            self.assertSolid(box.offsetFaces((top(box, 30),), by), 10 * 20 * (30 + by))

    def testTwoFacesByDifferentWays(self):
        box = Part.makeBox(10, 20, 30)
        (side,) = [face for face in box.Faces if abs(face.CenterOfMass.x - 10) < 1e-6]
        self.assertSolid(box.offsetFaces({top(box, 30): 2.0, side: 3.0}), 13 * 20 * 32)

    def testTheStepOfAnL(self):
        ell = Part.makeBox(20, 10, 20).cut(Part.makeBox(10, 10, 10, V(10, 0, 10)))
        (solid,) = ell.Solids
        self.assertSolid(solid.offsetFaces((top(solid, 10),), 3), 3000 + 10 * 10 * 3)

    def testWhatIsNoFace(self):
        box = Part.makeBox(10, 20, 30)
        for other in (box.Edges[0], box, Part.Shape(), "Face1"):
            with self.subTest(other=repr(other)):
                for args in (([top(box, 30), other], 1.0), ({top(box, 30): 1.0, other: 2.0},)):
                    with self.assertRaisesRegex(TypeError, "is not a face"):
                        box.offsetFaces(*args)

    def testTheTopOfABoxWithAHole(self):
        cut = Part.makeBox(20, 20, 10).cut(Part.makeCylinder(3, 10, V(10, 10, 0)))
        (solid,) = cut.Solids
        for by in (2, -2):
            self.assertSolid(solid.offsetFaces((top(solid, 10),), by),
                             (400 - 9 * math.pi) * (10 + by))

    def testWhatTheKernelMayNotManage(self):
        box = Part.makeBox(10, 20, 30)
        for by in (-30.0, -40.0):
            with self.subTest(by=by):
                try:
                    got = box.offsetFaces((top(box, 30),), by)
                except Part.OCCError as e:
                    self.assertRegex(str(e), "Moving the faces failed: .+")
                else:
                    self.assertFalse(got.isNull())
                    self.assertTrue(got.isValid())

    def halves(self, placed):
        """A box of 2000 whose top is two faces of 100, one beside the other, and these"""
        edge = Part.makeBox(10, 10, 10, V(0, 0, 10)).Faces[4]
        split = Part.makeBox(20, 10, 10).generalFuse([edge])[0].Solids[0]
        which = [i for i, face in enumerate(split.Faces) if abs(face.CenterOfMass.z - 10) < 1e-6]
        self.assertEqual(len(which), 2)
        if placed:
            split.Placement = FreeCAD.Placement(V(3, 4, 5), FreeCAD.Rotation(V(1, 2, 3), 40))
        return split, [split.Faces[i] for i in which]

    def testTwoHalvesOfATop(self):
        for placed in (False, True):
            split, (one, other) = self.halves(placed)
            with self.subTest(placed=placed):
                self.assertSolid(split.offsetFaces((one, other), 1), 2200)
                self.assertSolid(split.offsetFaces([one, other, one], -2), 1600)
                self.assertSolid(split.offsetFaces({one: 1.5, other: 1.5}), 2300)
                for args in (((one,), 1), ([other, other], -1), ({one: 1.0, other: 2.0},)):
                    with self.assertRaisesRegex(Part.OCCError, "smoothly.*Refine shape"):
                        split.offsetFaces(*args)

    def rounded(self):
        """A box of 10 by 20 by 30 with a round of 2 between its top and a side, and these"""
        box = Part.makeBox(10, 20, 30)
        (edge,) = [edge for edge in box.Edges
                   if edge.CenterOfMass.isEqual(V(10, 10, 30), 1e-6)]
        solid = box.makeFillet(2, [edge]).Solids[0]
        (round_,) = [face for face in solid.Faces if isinstance(face.Surface, Part.Cylinder)]
        (side,) = [face for face in solid.Faces if abs(face.CenterOfMass.x - 10) < 1e-6]
        return solid, top(solid, 30), side, round_

    def testATopAndItsRound(self):
        solid, up, side, round_ = self.rounded()
        self.assertSolid(solid.offsetFaces((up, side, round_), 1),
                         20 * (11 * 31 - (4 - math.pi) * 9 / 4))
        for faces in ((up,), (side,), (round_,), (up, side), (up, round_)):
            with self.subTest(faces=len(faces)):
                with self.assertRaisesRegex(Part.OCCError, "smoothly") as told:
                    solid.offsetFaces(faces, 1)
                self.assertNotIn("Refine", str(told.exception))
        # One that has none of it
        (other,) = [face for face in solid.Faces if abs(face.CenterOfMass.x) < 1e-6]
        self.assertSolid(solid.offsetFaces((other,), 1), solid.Volume + 20 * 30)

    def testAtAnAngleEachIsMovedByItself(self):
        box = Part.makeBox(10, 20, 30)
        (edge,) = [edge for edge in box.Edges
                   if edge.CenterOfMass.isEqual(V(10, 10, 30), 1e-6)]
        solid = box.makeChamfer(2, [edge]).Solids[0]
        self.assertSolid(solid.offsetFaces((top(solid, 30),), 1), 20 * (10 * 31 - 4.5))
        (edge,) = [edge for edge in box.Edges if edge.CenterOfMass.isEqual(V(10, 20, 15), 1e-6)]
        solid = box.makeFillet(2, [edge]).Solids[0]
        self.assertSolid(solid.offsetFaces((top(solid, 30),), 1), (200 - (4 - math.pi)) * 31)
