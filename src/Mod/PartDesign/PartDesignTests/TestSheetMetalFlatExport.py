# SPDX-License-Identifier: LGPL-2.1-or-later

# What a flat's outline is written as (register 1696, docs/SheetMetal.md sec
# 12). A corner's relief is drawn in the flat, folded, and laid flat again,
# and comes back as splines: the files had each as 65 points, a tray's four
# corners 1170 of them, and a laser cutter drove them one by one. An edge
# that lies on a line or an arc is written as one, in DXF and SVG alike, and
# any other curve in as many lines as keep it to 0.01 mm.
#
# The tray is 120 x 80 outside, its four walls 25 high, 1.5 thick, the bends'
# inside radius 1.5, K 0.4: a flat of 164.597 x 124.597. Its corners by the
# rule's relief: Circle, Square, or None, the miter alone, whose edges over the
# bends are no arcs. A hole of 4 in its bottom.

import math
import os
import unittest

import FreeCAD
import Part
import PartDesign

from TempFolders import TempFolders

from PartDesignTests.TestSheetMetalFlat import readDXF, readSVG

from . import SheetMetalNames

_temp = TempFolders("fc-pdtest-")
tearDownModule = _temp.remove

V = FreeCAD.Vector
GAP = 1e-6
CHORD = 0.01
BA = math.pi / 2 * (1.5 + 0.4 * 1.5)
LENGTH, WIDTH = 120 - 6 + 2 * BA + 2 * 22, 80 - 6 + 2 * BA + 2 * 22


def arc(center, radius, a0, a1):
    """A piece of a contour, an arc counterclockwise from a0 to a1, in radians"""
    while a1 <= a0:
        a1 += 2 * math.pi
    at = lambda a: V(center.x + radius * math.cos(a), center.y + radius * math.sin(a), 0)
    n = 32
    return [at(a0 + (a1 - a0) * i / n) for i in range(n + 1)], radius * radius * (
        (a1 - a0) - n * math.sin((a1 - a0) / n)
    ) / 2


def piecesOfDXF(path, layer):
    """The layer's pieces: (kind, points along it, the area between an arc and
    those points, to its left)"""
    pieces = []
    for kind, on, c in readDXF(path):
        if on != layer:
            continue
        num = {k: [float(v) for v in vs] for k, vs in c.items() if k in "10 20 11 21 40 50 51"}
        if kind == "LINE":
            points = [V(num["10"][0], num["20"][0], 0), V(num["11"][0], num["21"][0], 0)]
            pieces.append((kind, points, 0))
        elif kind == "ARC":
            a0, a1 = (math.radians(num[k][0]) for k in ("50", "51"))
            pieces.append((kind, *arc(V(num["10"][0], num["20"][0], 0), num["40"][0], a0, a1)))
        elif kind == "CIRCLE":
            pieces.append((kind, [V(num["10"][0], num["20"][0], 0)], num["40"][0]))
        elif kind == "POLYLINE":
            pieces.append((kind, [], 0))
        elif kind == "VERTEX":
            pieces[-1][1].append(V(num["10"][0], num["20"][0], 0))
        else:
            raise ValueError("a %s on %s" % (kind, layer))
    return pieces


def piecesOfSVG(path, layer):
    """The same of an SVG, its Y turned up again"""
    pieces = []
    for kind, c, _ in readSVG(path)[0].get(layer, []):
        if kind == "line":
            points = [V(float(c["x" + i]), -float(c["y" + i]), 0) for i in "12"]
            pieces.append(("LINE", points, 0))
        elif kind == "circle":
            center = V(float(c["cx"]), -float(c["cy"]), 0)
            pieces.append(("CIRCLE", [center], float(c["r"])))
        elif kind == "path":
            w = c["d"].split()
            if [w[0], w[3], w[6]] != ["M", "A", "0"] or w[8] not in "01":
                raise ValueError("no arc: " + c["d"])
            a, b = V(float(w[1]), -float(w[2]), 0), V(float(w[9]), -float(w[10]), 0)
            r, large, turned = float(w[4]), w[7] == "1", w[8] == "1"
            if turned:
                a, b = b, a
            # counterclockwise from a to b: its center is to the left of a -> b,
            # of the large arc to the right
            half = (b - a) / 2
            far = math.sqrt(max(r * r - half.Length**2, 0)) * (-1 if large else 1)
            center = a + half + V(-half.y, half.x, 0).normalize() * far
            angles = [math.atan2(p.y - center.y, p.x - center.x) for p in (a, b)]
            pieces.append(("ARC", *arc(center, r, *angles)))
        elif kind == "polyline":
            points = [[float(v) for v in p.split(",")] for p in c["points"].split()]
            pieces.append(("POLYLINE", [V(x, -y, 0) for x, y in points], 0))
        else:
            raise ValueError("a %s on %s" % (kind, layer))
    return pieces


def walk(pieces):
    """Round the contour from piece to piece, each turned as it comes: its
    points, its area, and the largest gap between two pieces"""
    left = list(pieces)
    kind, points, bulge = left.pop(0)
    points, area, gap = list(points), bulge, 0
    while left:
        end = points[-1]
        i, last = min(
            ((i, last) for i in range(len(left)) for last in (0, -1)),
            key=lambda x: (left[x[0]][1][x[1]] - end).Length,
        )
        kind, more, bulge = left.pop(i)
        if last:
            more, bulge = more[::-1], -bulge
        gap = max(gap, (more[0] - end).Length)
        points += more[1:]
        area += bulge
    gap = max(gap, (points[0] - points[-1]).Length)
    area += sum(a.x * b.y - a.y * b.x for a, b in zip(points, points[1:] + points[:1])) / 2
    return points, abs(area), gap


class TestSheetMetalFlatExport(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestSheetMetalFlatExport")
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")

    def tearDown(self):
        SheetMetalNames.close(self, self.Doc)

    def tray(self, relief):
        sketch = self.Body.newObject("Sketcher::SketchObject", "Sketch")
        corners = [(0, 0), (120, 0), (120, 80), (0, 80)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(V(*a), V(*b)))
        sketch.addGeometry(Part.Circle(V(15, 15, 0), V(0, 0, 1), 2))
        plate = self.Body.newObject("PartDesign::SheetMetalBaseWall", "Plate")
        plate.Profile = sketch
        self.Doc.recompute()
        rule = plate.Rule
        rule.Thickness = 1.5
        rule.BendRadius = 1.5
        rule.KFactor = 0.4
        rule.CornerReliefShape = relief
        self.Doc.recompute()
        names = [
            "Edge%d" % (i + 1)
            for i, e in enumerate(plate.Shape.Edges)
            if len(e.Vertexes) == 2 and all(abs(v.Point.z - 1.5) < 1e-7 for v in e.Vertexes)
        ]
        self.assertEqual(len(names), 4)
        flange = self.Body.newObject("PartDesign::SheetMetalFlange", "Flange")
        flange.Edges = (plate, names)
        flange.Length = 25
        flange.LengthType = "OuterSharp"
        self.Doc.recompute()
        self.assertNotIn("Invalid", flange.State)
        return flange

    def check(self, relief):
        """The tray's two files: the outline of each closed, the size and the
        area of the flat shape, its pieces on that shape's edge. The kinds of
        its pieces, and the files"""
        flange = self.tray(relief)
        solid = flange.getSubObject("Flat").SubShapes[0].Solids[0]
        faces = [f for f in solid.Faces if all(abs(v.Point.z) < 1e-6 for v in f.Vertexes)]
        blank = sum(f.Area for f in faces) + math.pi * 4  # the hole's with it
        skin = Part.makeCompound([e for f in faces for e in f.Edges])
        folder = _temp.mkdtemp()
        kinds, files = [], []
        for suffix, read in ((".dxf", piecesOfDXF), (".svg", piecesOfSVG)):
            path = os.path.join(folder, "flat" + suffix)
            files.append(path)
            PartDesign.exportFlat(flange, path)
            what = relief + suffix
            inner = read(path, "INNER")
            self.assertEqual([k for k, _, _ in inner], ["CIRCLE"], what)
            self.assertAlmostEqual(inner[0][2], 2, places=6, msg=what)
            pieces = read(path, "OUTLINE")
            points, area, gap = walk(pieces)
            self.assertLess(gap, GAP, what)
            polylines = sum(1 for k, _, _ in pieces if k == "POLYLINE")
            xs, ys = [p.x for p in points], [p.y for p in points]
            size = sorted([max(xs) - min(xs), max(ys) - min(ys)])
            self.assertAlmostEqual(size[0], WIDTH, places=5, msg=what)
            self.assertAlmostEqual(size[1], LENGTH, places=5, msg=what)
            # a polyline may lie off by the chord's 0.01 along its curve
            self.assertAlmostEqual(
                area, blank, delta=1e-3 + polylines * 5 * CHORD, msg=what
            )
            for kind, along, _ in pieces:
                middle = along[len(along) // 2] if kind != "LINE" else (along[0] + along[1]) / 2
                self.assertLess(Part.Vertex(middle).distToShape(skin)[0], 1e-5, (what, kind))
                if kind == "POLYLINE":
                    for a, b in zip(along, along[1:]):
                        off = Part.Vertex((a + b) / 2).distToShape(skin)[0]
                        self.assertLess(off, CHORD, what)
            kinds.append(sorted(k for k, _, _ in pieces))
        self.assertEqual(kinds[0], kinds[1])
        return pieces, files

    def testCircle(self):
        """The round relief, the rule's own: lines and arcs alone, the arcs of
        the relief's radius, which covers where two bends cross"""
        pieces, files = self.check("Circle")
        self.assertEqual({k for k, _, _ in pieces}, {"LINE", "ARC"})
        arcs = [float(e[2]["40"][0]) for e in readDXF(files[0]) if e[0] == "ARC"]
        self.assertEqual(len(arcs), 18)
        for radius in arcs:
            self.assertAlmostEqual(radius, BA / math.sqrt(2), places=5)
        self.imported(files[0])

    def testSquare(self):
        """The square one: lines alone"""
        pieces, files = self.check("Square")
        self.assertEqual({k for k, _, _ in pieces}, {"LINE"})
        self.imported(files[0])

    def testNone(self):
        """No relief, the miters alone: their eight edges over the bends are
        no arcs, each in as few lines as keep it to 0.01 mm"""
        pieces, files = self.check("None")
        curves = [p for k, p, _ in pieces if k == "POLYLINE"]
        self.assertEqual({k for k, _, _ in pieces}, {"LINE", "POLYLINE"})
        self.assertEqual(len(curves), 8)
        for points in curves:
            self.assertGreater(len(points), 4)
            self.assertLess(len(points), 20)
        self.imported(files[0])

    def imported(self, path):
        """The DXF taken in by our own import: the same closed outline"""
        try:
            import Import
        except ImportError:
            self.skipTest("no Import module")
        want = walk(piecesOfDXF(path, "OUTLINE"))
        doc = FreeCAD.newDocument("PartDesignTestFlatImported", hidden=True)
        try:
            Import.readDXF(path, doc.Name)
            doc.recompute()
            edges = [
                e
                for o in doc.Objects
                if hasattr(o, "Shape") and not o.isDerivedFrom("App::Link")
                for e in o.Shape.Edges
            ]
            wires = [Part.Wire(es) for es in Part.sortEdges(edges, 1e-5)]
            outline = max(wires, key=lambda w: w.BoundBox.DiagonalLength)
            self.assertTrue(outline.isClosed())
            self.assertAlmostEqual(Part.Face(outline).Area, want[1], places=3)
        finally:
            FreeCAD.closeDocument(doc.Name)
