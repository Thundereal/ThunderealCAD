# SPDX-License-Identifier: LGPL-2.1-or-later

"""A Filling's edges keep to their tolerances (register 744).

OCCT's filling puts each new edge's pcurve on the approximated surface with
a tolerance from the plate's error before the approximation, and its own
SameParameter samples too coarsely to see how far the pcurve strays: where
the loop's two arcs differ in height, the lower arc's edge came out with a
tolerance below its pcurve's distance from it, and Part's BOP check reported
InvalidCurveOnSurface -- on the face, on a shell sewn from it and on the
solid made of that. The loop: two lines at z=0 (y=0 and y=30, x 0..40) and
two arcs in x=0 and x=40 rising between them. OCCT's record: occ-issues
local06."""

import os
import re
import unittest

import FreeCAD as App
import Part
from FreeCAD import Vector as V

from TempFolders import TempFolders

_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove


def arc(x, h):
    return Part.Arc(V(x, 0, 0), V(x, 15, h), V(x, 30, 0)).toShape()


def feature(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def brep(shape):
    """shape's BRep text but its TShapes' flag lines (free, modified, ...),
    which the feature's own handling sets: geometry and tolerances"""
    return re.sub(r"(?m)^[01]{7}$", "flags", shape.exportBrepToString())


def problems(shape):
    """What Part's BOP check finds in shape, or empty"""
    try:
        shape.check(True)
    except Exception as e:
        return str(e).strip()
    return ""


class TestFillingTolerance(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("FillingTolerance")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def loop(self, h1, h2):
        d = self.doc
        return [
            feature(d, "L1", Part.LineSegment(V(0, 0, 0), V(40, 0, 0)).toShape()),
            feature(d, "A2", arc(40, h2)),
            feature(d, "L2", Part.LineSegment(V(0, 30, 0), V(40, 30, 0)).toShape()),
            feature(d, "A1", arc(0, h1)),
        ]

    def filling(self, name, edges):
        f = self.doc.addObject("Surface::Filling", name)
        f.BoundaryEdges = [(o, "Edge1") for o in edges]
        return f

    def testArcsOfDifferentHeights(self):
        """Arcs 6/9, 3/9 and 9/3: the face passes the BOP check"""
        for h1, h2 in ((6, 9), (3, 9), (9, 3)):
            with self.subTest(arcs="%d/%d" % (h1, h2)):
                loop = self.loop(h1, h2)
                f = self.filling("Fill", loop)
                self.doc.recompute()
                self.assertTrue(f.isValid(), f.State)
                self.assertEqual(problems(f.Shape), "")
                for o in [f] + loop:
                    self.doc.removeObject(o.Name)

    def testRightFaceUnchanged(self):
        """Arcs 9/9, where OCCT's face is right: the feature's face is
        OCCT's, its geometry and tolerances byte for byte"""
        loop = self.loop(9, 9)
        f = self.filling("Fill", loop)
        self.doc.recompute()
        mf = Part.BRepOffsetAPI.MakeFilling()
        for o in loop:
            mf.add(o.Shape.Edges[0], 0, True)
        mf.build()
        raw = Part.Compound([mf.shape()]).Faces[0]
        self.assertEqual(problems(raw), "")
        self.assertEqual(brep(f.Shape.Faces[0]), brep(raw))

    def testSewnSolidAfterAnEdit(self):
        """Four fillings sewn into a closed shell and made a solid; the arc
        at x=0 lowered from 9 to 6: the shell and the solid pass the BOP
        check, and so do they after a save and reopen"""
        loop = self.loop(9, 9)
        l1, a2, l2, a1 = loop
        b1 = feature(self.doc, "B1", Part.LineSegment(V(0, 0, 0), V(0, 30, 0)).toShape())
        b2 = feature(self.doc, "B2", Part.LineSegment(V(40, 0, 0), V(40, 30, 0)).toShape())
        faces = [
            self.filling("Top", loop),
            self.filling("Bottom", [l1, b2, l2, b1]),
            self.filling("SideA", [a1, b1]),
            self.filling("SideB", [a2, b2]),
        ]
        sew = self.doc.addObject("Surface::Sewing", "Sewing")
        sew.ShapeList = [(f, "") for f in faces]
        self.doc.recompute()
        self.assertEqual(problems(sew.Shape), "")
        a1.Shape = arc(0, 6)
        self.doc.recompute()
        shell = sew.Shape
        self.assertEqual(len(shell.Shells), 1)
        self.assertTrue(shell.Shells[0].isClosed())
        self.assertEqual(problems(faces[0].Shape), "")
        self.assertEqual(problems(shell), "")
        solid = Part.Solid(shell.Shells[0])
        self.assertTrue(solid.isValid())
        self.assertGreater(abs(solid.Volume), 0)
        self.assertEqual(problems(solid), "")

        path = os.path.join(_temp.mkdtemp(), "FillingTolerance.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        stored = self.doc.getObject("Sewing").Shape
        self.assertEqual(problems(self.doc.getObject("Top").Shape), "")
        self.assertEqual(problems(stored), "")
        self.assertEqual(problems(Part.Solid(stored.Shells[0])), "")
