# SPDX-License-Identifier: LGPL-2.1-or-later

"""The shipped example files whose Draft points were single precision.

Three PropertyVectorList entries -- ArchDetail's Line and Wire, EngineBlock's
BSpline001 -- held their points as single-precision floats followed by as many
zero bytes, with no Single marker, so every reader took them as doubles: the
Wire and the B-spline failed to recompute ("<class 'Part.Wire'> returned a
result with an exception set", "Standard_ConstructionError"). The entries were
rewritten as doubles of the same values; these tests open both files as
installed and read the points back.
"""

import os
import unittest

import FreeCAD as App
from FreeCAD import Vector


def _example(name):
    return os.path.join(App.getResourceDir(), "examples", name)


class DraftExampleFiles(unittest.TestCase):
    """The shipped examples' Draft points read back as they were drawn."""

    def _open(self, name):
        path = _example(name)
        if not os.path.exists(path):
            self.skipTest("no examples installed: %s" % path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        return doc

    def _close_to(self, a, b, tol=1e-3):
        return (a - b).Length < tol

    def test_arch_detail_line_and_wire(self):
        doc = self._open("ArchDetail.FCStd")
        line = doc.getObject("Line")
        self.assertEqual(len(line.Points), 2)
        self.assertTrue(self._close_to(line.Points[0], Vector(-275, -107, 0)), line.Points)
        self.assertTrue(self._close_to(line.Points[1], Vector(-275, 107, 0)), line.Points)
        wire = doc.getObject("Wire")
        self.assertEqual(len(wire.Points), 6)
        self.assertTrue(self._close_to(wire.Points[0], Vector(-269.759, 0, 656.622)), wire.Points)
        self.assertTrue(self._close_to(wire.Points[-1], Vector(31.344, 0, 671.711)), wire.Points)
        for obj in (line, wire):
            obj.touch()
            self.assertTrue(obj.recompute(), (obj.Name, obj.State))
            self.assertFalse(obj.Shape.isNull(), obj.Name)
            self.assertNotIn("Invalid", obj.State, obj.Name)

    def test_engine_block_bspline(self):
        doc = self._open("EngineBlock.FCStd")
        spline = doc.getObject("BSpline001")
        pts = spline.Points
        self.assertEqual(len(pts), 36)
        self.assertTrue(spline.Closed)
        self.assertTrue(all(abs(p.z - 110) < 1e-3 for p in pts), [p.z for p in pts])
        self.assertTrue(self._close_to(pts[0], Vector(10, 0, 110)), pts[0])
        spline.touch()
        self.assertTrue(spline.recompute(), spline.State)
        self.assertFalse(spline.Shape.isNull())
        self.assertNotIn("Invalid", spline.State)
        self.assertTrue(spline.Shape.Edges[0].isClosed())


if __name__ == "__main__":
    unittest.main()
