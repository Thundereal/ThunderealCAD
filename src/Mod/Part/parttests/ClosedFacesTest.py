# SPDX-License-Identifier: LGPL-2.1-or-later

"""Part.solidOfClosedFaces(): the solid of faces that share their edges (register 1435)"""

import unittest

import Part
from FreeCAD import Vector


def loose(*shapes, turned=()):
    """The faces of the shapes in a compound, some of them turned"""
    faces = [face for shape in shapes for face in shape.Faces]
    return Part.makeCompound([f.reversed() if i in turned else f for i, f in enumerate(faces)])


class ClosedFacesTest(unittest.TestCase):

    def check(self, faces, volume, count=1):
        self.assertEqual(len(faces.Solids), 0)
        solid = Part.solidOfClosedFaces(faces)
        self.assertIsNotNone(solid)
        self.assertEqual(solid.ShapeType, "Solid" if count == 1 else "Compound")
        self.assertEqual(len(solid.Solids), count)
        self.assertEqual(len(solid.Faces), len(faces.Faces))
        self.assertTrue(solid.isValid())
        for each in solid.Solids:
            self.assertGreater(each.Volume, 0)
        self.assertAlmostEqual(solid.Volume, volume, 6)

    def testFlatFaces(self):
        box = Part.makeBox(1, 2, 3)
        self.check(loose(box), 6)
        self.check(loose(box, turned=range(6)), 6)
        for one in range(6):
            self.check(loose(box, turned=(one,)), 6)
        self.check(loose(box, turned=(0, 2, 5)), 6)
        # away from the origin
        self.check(loose(box.translated(Vector(-50, 70, 900)), turned=range(6)), 6)

    def testAHole(self):
        shape = Part.makeBox(4, 4, 4).cut(Part.makeBox(1, 1, 9, Vector(1, 1, -1)))
        self.check(loose(shape), 60)
        self.check(loose(shape, turned=range(len(shape.Faces))), 60)

    def testCurvedFaces(self):
        for shape in (Part.makeCylinder(1, 2), Part.makeSphere(1), Part.makeTorus(3, 1)):
            self.check(loose(shape), shape.Volume)
            self.check(loose(shape, turned=range(len(shape.Faces))), shape.Volume)

    def testTouchingItself(self):
        """Two blocks on a plate that meet in an edge: it has four faces"""
        base = Part.makeBox(2, 2, 1)
        blocks = [Part.makeBox(1, 1, 1, Vector(at, at, 1)) for at in (0, 1)]
        shape = base.fuse(blocks).removeSplitter()
        uses = {}
        for face in shape.Faces:
            for edge in face.Edges:
                uses[edge.hashCode()] = uses.get(edge.hashCode(), 0) + 1
        self.assertIn(4, uses.values())
        self.check(loose(shape), 6)
        self.check(loose(shape, turned=range(len(shape.Faces))), 6)
        self.check(loose(shape, turned=(1, 3)), 6)

    def testSeveral(self):
        self.check(loose(Part.makeBox(1, 1, 1), Part.makeBox(2, 1, 1, Vector(5, 0, 0))), 3, 2)

    def testNoSolid(self):
        box = Part.makeBox(1, 2, 3)
        within = Part.makeBox(4, 4, 4, Vector(-1, -1, -1))
        for name, shape in (
            ("open", Part.makeCompound(box.Faces[:5])),
            ("one inside the other", loose(box, within)),
            ("edges of their own", Part.makeCompound([face.copy() for face in box.Faces])),
            ("no faces", Part.makeCompound(box.Edges)),
            ("nothing", Part.Shape()),
        ):
            with self.subTest(shape=name):
                self.assertIsNone(Part.solidOfClosedFaces(shape))
