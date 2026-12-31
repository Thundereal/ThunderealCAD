# SPDX-License-Identifier: LGPL-2.1-or-later
"""Solid.offsetFaces() gives the solid with its faces moved, or says that it cannot.

Register 1624. Where the kernel did not get to the end, what there was of it was given back: an
empty solid, or one that is not valid, and no error.

Claims: a face of a box, two of it by different ways, and the step of an L are moved, and the
volume is right; the top of a box with a round hole through it is moved, or it is a
Part.OCCError with a reason, and never a solid that is empty or not valid. What is no face, in a
list or in a dictionary, is a TypeError.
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
        """The kernel refuses it today, and may do it one day"""
        cut = Part.makeBox(20, 20, 10).cut(Part.makeCylinder(3, 10, V(10, 10, 0)))
        (solid,) = cut.Solids
        try:
            moved = solid.offsetFaces((top(solid, 10),), 2)
        except Part.OCCError as e:
            self.assertRegex(str(e), "Moving the faces failed: .+")
        else:
            self.assertSolid(moved, (400 - 9 * math.pi) * 12)
