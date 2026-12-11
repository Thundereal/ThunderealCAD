# SPDX-License-Identifier: LGPL-2.1-or-later

# Two states of a sketch compared from Python (Sketcher.diffSketch): the same
# answers the C++ suite (SketchDiff.cpp) checks in full, read by a script.

import unittest

import FreeCAD as App
import Part
import Sketcher

V = App.Vector


def addLines(sk, count=3):
    # level and 10 long: a horizontal or a distance of 10 moves none of them
    return [
        sk.addGeometry(Part.LineSegment(V(20 * i, 0, 0), V(20 * i + 10, 0, 0)))
        for i in range(count)
    ]


def state(sk):
    """The sketch's lists now, as copies: one state to compare"""
    return (sk.Geometry, sk.Constraints, sk.ExternalGeo)


def changes(items, change):
    return [i for i in items if i["change"] == change]


class TestSketchDiff(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("SketchDiff")
        self.sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def fill(self, count=3):
        lines = addLines(self.sk, count)
        self.sk.addConstraint([Sketcher.Constraint("Horizontal", g) for g in lines])
        return lines

    def testAStateAgainstItselfIsAllTheSame(self):
        self.fill()
        r = Sketcher.diffSketch(state(self.sk), state(self.sk))
        self.assertEqual(len(r["geometry"]), 3)
        self.assertEqual(len(r["constraints"]), 3)
        for item in r["geometry"] + r["constraints"]:
            self.assertEqual(item["change"], "same", item)
        self.assertFalse(r["constraintsByOrder"])
        self.assertFalse(r["geometryByOrder"])

    def testASketchItselfIsTheStateItHoldsNow(self):
        self.fill()
        r = Sketcher.diffSketch(self.sk, state(self.sk))
        self.assertTrue(all(i["change"] == "same" for i in r["geometry"] + r["constraints"]))

    def testAMovedLineAndAnAddedDistance(self):
        a, b, c = self.fill()
        before = state(self.sk)
        self.sk.addGeometry(Part.LineSegment(V(100, 0, 0), V(110, 0, 0)))
        self.sk.addConstraint(Sketcher.Constraint("Distance", b, 10.0))
        moved = self.sk.Geometry[c]
        moved.EndPoint = V(60, 9, 0)
        geos = self.sk.Geometry
        geos[c] = moved
        r = Sketcher.diffSketch(before, (geos, self.sk.Constraints, self.sk.ExternalGeo))
        self.assertEqual(len(changes(r["geometry"], "changed")), 1, r["geometry"])
        self.assertEqual(len(changes(r["geometry"], "added")), 1, r["geometry"])
        self.assertEqual(len(changes(r["constraints"], "added")), 1, r["constraints"])
        self.assertEqual(len(changes(r["constraints"], "same")), 3, r["constraints"])
        (one,) = changes(r["geometry"], "changed")
        self.assertEqual(one["before"], c)
        self.assertEqual(one["after"], c)
        self.assertEqual(one["id"], self.sk.getGeometryId(c))
        self.assertIn("shape", one["what"])
        (added,) = changes(r["constraints"], "added")
        self.assertEqual(added["before"], -1)
        self.assertEqual(added["id"], self.sk.Constraints[added["after"]].Id)

    def testDeletingAConstraintIsOneRemovedAndTheRestTheSame(self):
        self.fill(5)
        before = state(self.sk)
        gone = self.sk.Constraints[1].Id
        self.sk.delConstraint(1)
        r = Sketcher.diffSketch(before, self.sk)
        (removed,) = changes(r["constraints"], "removed")
        self.assertEqual(removed["id"], gone)
        self.assertEqual(removed["before"], 1)
        self.assertEqual(removed["after"], -1)
        self.assertEqual(len(changes(r["constraints"], "same")), 4)
        self.assertEqual(changes(r["constraints"], "changed"), [])

    def testConstraintsWithoutIdsAreMatchedByOrderAndItSaysSo(self):
        a, b, c = self.fill()
        # constraints made in a script and in no sketch have no id yet
        loose = [Sketcher.Constraint("Horizontal", g) for g in (a, b, c)]
        r = Sketcher.diffSketch((self.sk.Geometry, loose), (self.sk.Geometry, loose))
        self.assertTrue(r["constraintsByOrder"])
        self.assertTrue(all(i["change"] == "same" for i in r["constraints"]))

    def testTheExternalGeometryListIsOptional(self):
        self.fill()
        r = Sketcher.diffSketch(
            (self.sk.Geometry, self.sk.Constraints), (self.sk.Geometry, self.sk.Constraints)
        )
        self.assertEqual(r["external"], [])

    def testWhatIsNotAStateIsRefused(self):
        with self.assertRaises(TypeError):
            Sketcher.diffSketch(1, 2)
        with self.assertRaises(TypeError):
            Sketcher.diffSketch(([1], []), ([], []))
        with self.assertRaises(TypeError):
            Sketcher.diffSketch(([], [1]), ([], []))
