# SPDX-License-Identifier: LGPL-2.1-or-later
"""Upstream's scale and placement fixes, ported (543): the rows that need no GUI.

  - port of upstream 4718c46170 (tetektoza): a DXF export mirrored a view's cosmetic
    edges, which are not stored upside down as its projected edges are, so a cosmetic
    line or a centre line came out mirrored about the view's middle. A cosmetic line
    drawn over a trapezoid's long side exports onto that side, and a centre line
    between the side's ends crosses it at its middle. (A box hides it: its mirror
    image of an edge is its other edge.)
"""
import os
import tempfile
import unittest

import FreeCAD

import TechDraw
from .TechDrawTestUtilities import createPageWithSVGTemplate


def dxf_lines(path):
    """The LINE entities of a DXF file, as ((x1, y1), (x2, y2))."""
    with open(path, encoding="utf-8", errors="replace") as f:
        rows = [r.strip() for r in f.read().split("\n")]
    out = []
    i = 0
    while i < len(rows) - 1:
        if rows[i] == "0" and rows[i + 1] == "LINE":
            codes = {}
            j = i + 2
            while j < len(rows) - 1 and rows[j] != "0":
                codes[rows[j]] = rows[j + 1]
                j += 2
            out.append(((float(codes["10"]), float(codes["20"])),
                        (float(codes["11"]), float(codes["21"]))))
            i = j
        else:
            i += 1
    return out


def same_line(a, b, tol=1e-6):
    def close(p, q):
        return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol
    return (close(a[0], b[0]) and close(a[1], b[1])) or (close(a[0], b[1]) and close(a[1], b[0]))


class UpstreamScaleAndPlacementTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TDScalePlace")
        FreeCAD.setActiveDocument(self.doc.Name)
        import Part
        # a trapezoid, 40 long at the bottom and 20 at the top: the two long sides of
        # the view are told apart by their lengths, which a mirror does not change
        wire = Part.makePolygon([FreeCAD.Vector(-20, -10, 0), FreeCAD.Vector(20, -10, 0),
                                 FreeCAD.Vector(10, 10, 0), FreeCAD.Vector(-10, 10, 0),
                                 FreeCAD.Vector(-20, -10, 0)])
        self.box = self.doc.addObject("Part::Feature", "Trapezoid")
        self.box.Shape = Part.Face(wire).extrude(FreeCAD.Vector(0, 0, 5))
        self.doc.recompute()
        self.page = createPageWithSVGTemplate(self.doc)
        self.tmp = tempfile.mkdtemp(prefix="td-scale-place-")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def testDxfCosmeticsOnTheirEdge(self):
        """4718c46170: cosmetics export onto the edge they were drawn over"""
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(view)
        view.Source = [self.box]
        view.Direction = FreeCAD.Vector(0, 0, 1)
        view.X = 100
        view.Y = 80
        self.doc.recompute()
        # the long side
        edge = None
        i = 0
        while True:
            try:
                e = view.getEdgeByIndex(i)
            except ValueError:
                break
            if e is None:
                break
            p, q = e.Vertexes[0].Point, e.Vertexes[1].Point
            if abs(p.y - q.y) < 1e-9 and abs(e.Length - 40) < 1e-6:
                edge = e
                break
            i += 1
        self.assertIsNotNone(edge, "no long side")
        p, q = edge.Vertexes[0].Point, edge.Vertexes[1].Point
        names = []
        i = 0
        while True:
            try:
                v = view.getVertexByIndex(i)
            except ValueError:
                break
            if v is None:
                break
            if (v.Point - p).Length < 1e-9 or (v.Point - q).Length < 1e-9:
                names.append("Vertex%d" % i)
            i += 1
        self.assertEqual(len(names), 2, names)
        path = os.path.join(self.tmp, "model.dxf")
        TechDraw.writeDXFView(view, path)
        model = dxf_lines(path)
        view.makeCosmeticLine(p, q)
        view.makeCenterLine(names, 0)
        self.doc.recompute()
        path = os.path.join(self.tmp, "cosmetics.dxf")
        TechDraw.writeDXFView(view, path)
        # the export is the model's lines again, then the two cosmetics
        lines = dxf_lines(path)[len(model):]
        self.assertEqual(len(lines), 2, lines)
        cosmetic, centre = lines

        longSide = [m for m in model if abs(m[0][1] - m[1][1]) < 1e-6
                    and abs(abs(m[0][0] - m[1][0]) - 40) < 1e-6]
        self.assertEqual(len(longSide), 1, model)
        longSide = longSide[0]
        self.assertTrue(same_line(cosmetic, longSide),
                        "the cosmetic line %s is not on the long side %s" % (cosmetic, longSide))
        # a centre line between two points (mode 0) crosses their join at its middle
        middle = ((centre[0][0] + centre[1][0]) / 2, (centre[0][1] + centre[1][1]) / 2)
        self.assertAlmostEqual(middle[1], longSide[0][1], places=6,
                               msg="the centre line %s does not cross the long side %s"
                               % (centre, longSide))


if __name__ == "__main__":
    unittest.main()
