# SPDX-License-Identifier: LGPL-2.1-or-later
"""Upstream's spreadsheet and SVG fixes, ported (543).

  - port of upstream 7a0b93cabe (Ryan Kembrey): a spreadsheet view moved the next
    column on by the width of the column's last cell, so a merge in that row shifted
    every later column;
  - port of upstream 4d90e1655a (wandererfan): a cell with no horizontal alignment
    lost its text;
  - port of upstream c6774cf3c7 (ayyazatfieldforce): the SVG of a cubic B-spline was
    an approximation of it, which flattened a corrugated one, and an edge with no polygon and no line, such as an
    offset curve, was left out;
  - port of upstream 5535c1bd0b (Dan Taylor): an outline of a single closed edge,
    such as a circle, was not found.
"""
import math
import re
import unittest

import FreeCAD
import Part

import TechDraw
from .TechDrawTestUtilities import createPageWithSVGTemplate

V = FreeCAD.Vector


def column_rects(svg, view, col):
    """The rects of one column group of a spreadsheet view's SVG."""
    m = re.search(r'<g id="%s_col%s">(.*?)</g>' % (re.escape(view), col), svg, re.S)
    if not m:
        return []
    return [float(x) for x in re.findall(r'<rect x="([-0-9.e]+)"', m.group(1))]


def path_points(svg, samples=8):
    """Points along an exported path made of M, C and L parts."""
    d = svg.split('d="', 1)[1].split('"', 1)[0]
    tokens = re.findall(r"[MCLQ]|-?\d+(?:\.\d+)?(?:e[-+]?\d+)?", d)
    out = []
    cur = None
    i = 0
    cmd = None
    while i < len(tokens):
        if tokens[i] in "MCLQ":
            cmd = tokens[i]
            i += 1
            continue
        if cmd == "M":
            cur = V(float(tokens[i]), float(tokens[i + 1]), 0)
            out.append(cur)
            i += 2
            cmd = "L"
        elif cmd == "L":
            cur = V(float(tokens[i]), float(tokens[i + 1]), 0)
            out.append(cur)
            i += 2
        elif cmd == "C":
            p1 = V(float(tokens[i]), float(tokens[i + 1]), 0)
            p2 = V(float(tokens[i + 2]), float(tokens[i + 3]), 0)
            p3 = V(float(tokens[i + 4]), float(tokens[i + 5]), 0)
            for k in range(1, samples + 1):
                t = k / samples
                s = 1 - t
                out.append(cur * (s ** 3) + p1 * (3 * s * s * t) + p2 * (3 * s * t * t)
                           + p3 * (t ** 3))
            cur = p3
            i += 6
        else:
            i += 1
    return out


class UpstreamSpreadsheetAndSvgTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TDSheetSvg")
        FreeCAD.setActiveDocument(self.doc.Name)

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def sheetView(self, sheet):
        page = createPageWithSVGTemplate(self.doc)
        view = self.doc.addObject("TechDraw::DrawViewSpreadsheet", "Sheet")
        view.Source = sheet
        page.addView(view)
        self.doc.recompute()
        return view

    def testMergedCellKeepsTheNextColumnInPlace(self):
        """7a0b93cabe: a merge in a column's last row does not shift the next column"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Data")
        sheet.setColumnWidth("A", 100)
        sheet.setColumnWidth("B", 150)
        for cell, text in (("A1", "a"), ("B1", "b"), ("C1", "c"), ("A2", "merged")):
            sheet.set(cell, text)
        sheet.mergeCells("A2:B2")
        self.doc.recompute()
        view = self.sheetView(sheet)
        view.CellEnd = "C2"
        self.doc.recompute()
        svg = view.Symbol
        b = column_rects(svg, view.Name, "B")
        self.assertTrue(b, "column B has no cells")
        self.assertAlmostEqual(b[0], 100.0, places=3,
                               msg="column B starts at %s, not after column A (100)" % b[0])

    def testCellWithNoHorizontalAlignmentShowsItsText(self):
        """4d90e1655a: a cell aligned only vertically still shows its text"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Data")
        sheet.set("A1", "plain")
        sheet.set("A2", "toponly")
        sheet.setAlignment("A2", "top")
        self.doc.recompute()
        view = self.sheetView(sheet)
        view.CellEnd = "A2"
        self.doc.recompute()
        svg = view.Symbol
        self.assertIn(">plain</text>", svg)
        self.assertIn(">toponly</text>", svg, "the top-aligned cell's text is missing")

    def testWavyBSplineFollowsItsCurve(self):
        """c6774cf3c7: a corrugated cubic B-spline's SVG follows it"""
        # 150 waves: more spans than the old re-approximation's 100 segments, which
        # flattened it (0.55 mm off); the numbers are written to 6 digits
        pts = [V(i * 0.5, 2 * math.sin(i * math.pi / 2), 0) for i in range(601)]
        curve = Part.BSplineCurve()
        curve.interpolate(pts)
        edge = curve.toShape()
        svg = TechDraw.exportSVGEdges(edge)
        self.assertIn(" C", svg, svg[:200])
        points = path_points(svg, 4)[::3]
        worst = max(edge.distToShape(Part.Vertex(p))[0] for p in points)
        self.assertLess(worst, 0.01, "the exported path is %g off the curve" % worst)

    def testOffsetCurveIsExported(self):
        """c6774cf3c7: an edge with no polygon and no line is not left out"""
        arc = Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0, 3)
        edge = Part.OffsetCurve(arc, 2, V(0, 0, 1)).toShape()
        svg = TechDraw.exportSVGEdges(edge)
        self.assertIn('d="', svg, "the offset curve was left out")
        points = path_points(svg)
        self.assertGreater(len(points), 2, svg)
        worst = max(edge.distToShape(Part.Vertex(p))[0] for p in points)
        self.assertLess(worst, 0.2, "the exported path is %g off the curve" % worst)

    def testCircleIsAnOutline(self):
        """5535c1bd0b: a single closed edge is an outline"""
        circle = Part.makeCircle(10)
        wire = TechDraw.findOuterWire([circle])
        self.assertIsNotNone(wire, "findOuterWire found no outline in a circle")
        self.assertAlmostEqual(wire.Length, circle.Length, places=6)
        wires = TechDraw.edgeWalker([circle], True)
        self.assertTrue(wires, "edgeWalker found no wire in a circle")
        outline = TechDraw.findShapeOutline(Part.makeCylinder(10, 5), 1.0, V(0, 0, 1))
        self.assertIsNotNone(outline, "findShapeOutline found no outline of a cylinder")
        self.assertAlmostEqual(outline.Length, circle.Length, places=3)


if __name__ == "__main__":
    unittest.main()
