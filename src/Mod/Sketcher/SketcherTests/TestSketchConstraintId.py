# SPDX-License-Identifier: LGPL-2.1-or-later

# A constraint's Id (docs/ConstraintIds.md), as Python sees it: given by the
# sketch, unique in it, read-only. The C++ suite (ConstraintId.cpp) covers the
# rest -- edits, undo, save, stored values, copies.

import unittest

import FreeCAD as App
import Part
import Sketcher

V = App.Vector


def addLines(sk, count=3):
    return [
        sk.addGeometry(Part.LineSegment(V(20 * i, 0, 0), V(20 * i + 10, 5, 0)))
        for i in range(count)
    ]


class TestSketchConstraintId(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("SketchConstraintId")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def assertGivenAndUnique(self, ids):
        self.assertTrue(all(i > 0 for i in ids), ids)
        self.assertEqual(len(set(ids)), len(ids), ids)

    def testEveryConstraintHasAnIdOfItsOwn(self):
        sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        a, b, c = addLines(sk)
        sk.addConstraint(
            [
                Sketcher.Constraint("Horizontal", a),
                Sketcher.Constraint("Distance", b, 10.0),
                Sketcher.Constraint("Horizontal", c),
            ]
        )
        self.assertGivenAndUnique([c.Id for c in sk.Constraints])

    def testTheIdIsReadOnly(self):
        sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        (a,) = addLines(sk, 1)
        sk.addConstraint(Sketcher.Constraint("Horizontal", a))
        con = sk.Constraints[0]
        with self.assertRaises((AttributeError, TypeError)):
            con.Id = 42

    def testAConstraintNotInASketchHasNone(self):
        self.assertEqual(Sketcher.Constraint("Horizontal", 0).Id, 0)

    def testAConstraintReadOffTheSketchAndAddedIsNew(self):
        sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        a, b = addLines(sk, 2)
        sk.addConstraint(
            [Sketcher.Constraint("Horizontal", a), Sketcher.Constraint("Horizontal", b)]
        )
        before = [c.Id for c in sk.Constraints]
        sk.addConstraint(sk.Constraints[0])
        after = [c.Id for c in sk.Constraints]
        self.assertEqual(after[:2], before)
        self.assertGivenAndUnique(after)

    def testA3DSketchGivesIdsOfItsOwn(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        a, b = (
            sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(9, 0.5, 0.3))),
            sk.addGeometry(Part.LineSegment(V(9, 0.5, 0.3), V(9.4, 0.2, 18))),
        )
        sk.addConstraint(
            [
                Sketcher.Constraint("Coincident", a, 2, b, 1),
                Sketcher.Constraint("Distance", a, 10.0),
            ]
        )
        self.assertGivenAndUnique([c.Id for c in sk.Constraints])
