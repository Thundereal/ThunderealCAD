# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2020 Antoine Lafr                                       *
# *   Copyright (c) 2025 FreeCAD Project Association                        *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************

"""Unit tests for the Draft Workbench, DraftGeomUtils module tests."""

import math
import Part
import DraftGeomUtils
from FreeCAD import Vector
from draftgeoutils import circles, geometry
from drafttests import test_base
from draftutils.messages import _msg


class TestDraftGeomUtils(test_base.DraftTestCaseNoDoc):
    """Testing the functions in the file DraftGeomUtils.py"""

    def check_wire(self, wire):
        offset_values = (2000.0, 0.0, -1000, -2000, -3000, -5500)
        for offset_start in offset_values:
            for offset_end in offset_values:
                if offset_start + offset_end > -wire.Length:
                    # print ("'start={0}, end={1}' failed".format(offset_start, offset_end))
                    try:
                        extended = DraftGeomUtils.get_extended_wire(wire, offset_start, offset_end)
                        # Test that the extended wire's length is correctly changed
                        self.assertAlmostEqual(
                            extended.Length,
                            wire.Length + offset_start + offset_end,
                            DraftGeomUtils.precision(),
                            "'start={0}, end={1}' failed".format(offset_start, offset_end),
                        )
                        if offset_start == 0.0:
                            # If offset_start is 0.0, check that the wire's start point is unchanged
                            self.assertAlmostEqual(
                                extended.OrderedVertexes[0].Point.distanceToPoint(
                                    wire.OrderedVertexes[0].Point
                                ),
                                0.0,
                                DraftGeomUtils.precision(),
                                "'start={0}, end={1}' failed".format(offset_start, offset_end),
                            )
                        if offset_end == 0.0:
                            # If offset_end is 0.0, check that the wire's end point is unchanged
                            self.assertAlmostEqual(
                                extended.OrderedVertexes[-1].Point.distanceToPoint(
                                    wire.OrderedVertexes[-1].Point
                                ),
                                0.0,
                                DraftGeomUtils.precision(),
                                "'start={0}, end={1}' failed".format(offset_start, offset_end),
                            )
                    except Exception as exc:
                        print(
                            "get_extended_wire failed for 'start={0}, end={1}'".format(
                                offset_start, offset_end
                            )
                        )
                        raise exc

    def test_get_extended_wire1(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire1"
        _msg("  Test '{}'".format(operation))

        # Build wires made with straight edges and various combination of Orientation: the wires 1-4 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 2500.0),
        ]

        edges = []
        for start, end in zip(points[:-1], points[1:]):
            edge = Part.makeLine(start, end)
            edges.append(edge)
        wire = Part.Wire(edges)
        self.check_wire(wire)

    def test_get_extended_wire2(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire2"
        _msg("  Test '{}'".format(operation))

        # Build wires made with straight edges and various combination of Orientation: the wires 1-4 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 2500.0),
        ]

        edges = []
        for start, end in zip(points[:-1], points[1:]):
            edge = Part.makeLine(end, start)
            edge.Orientation = "Reversed"
            edges.append(edge)
        wire = Part.Wire(edges)
        self.check_wire(wire)

    def test_get_extended_wire3(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire3"
        _msg("  Test '{}'".format(operation))

        # Build wires made with straight edges and various combination of Orientation: the wires 1-4 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 2500.0),
        ]

        edges = []
        for start, end in zip(points[:-1], points[1:]):
            edge = Part.makeLine(start, end)
            edge.Orientation = "Reversed"
            edges.insert(0, edge)
        wire = Part.Wire(edges)
        wire.Orientation = "Reversed"
        self.check_wire(wire)

    def test_get_extended_wire4(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire4"
        _msg("  Test '{}'".format(operation))

        # Build wires made with straight edges and various combination of Orientation: the wires 1-4 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 0.0),
            Vector(4500.0, 2000.0, 2500.0),
        ]

        edges = []
        for start, end in zip(points[:-1], points[1:]):
            edge = Part.makeLine(end, start)
            edges.insert(0, edge)
        wire = Part.Wire(edges)
        wire.Orientation = "Reversed"
        self.check_wire(wire)

    def test_get_extended_wire5(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire5"
        _msg("  Test '{}'".format(operation))

        # Build wires made with arcs and various combination of Orientation: the wires 5-8 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1000.0, 1000.0, 0.0),
            Vector(2000.0, 0.0, 0.0),
            Vector(3000.0, 0.0, 1000.0),
            Vector(4000.0, 0.0, 0.0),
        ]

        edges = []
        for start, mid, end in zip(points[:-2], points[1:-1], points[2:]):
            edge = Part.Arc(start, mid, end).toShape()
            edges.append(edge)
        wire = Part.Wire(edges)
        self.check_wire(wire)

    def test_get_extended_wire6(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire6"
        _msg("  Test '{}'".format(operation))

        # Build wires made with arcs and various combination of Orientation: the wires 5-8 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1000.0, 1000.0, 0.0),
            Vector(2000.0, 0.0, 0.0),
            Vector(3000.0, 0.0, 1000.0),
            Vector(4000.0, 0.0, 0.0),
        ]

        edges = []
        for start, mid, end in zip(points[:-2], points[1:-1], points[2:]):
            edge = Part.Arc(end, mid, start).toShape()
            edge.Orientation = "Reversed"
            edges.append(edge)
        wire = Part.Wire(edges)
        self.check_wire(wire)

    def test_get_extended_wire7(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire7"
        _msg("  Test '{}'".format(operation))

        # Build wires made with arcs and various combination of Orientation: the wires 5-8 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1000.0, 1000.0, 0.0),
            Vector(2000.0, 0.0, 0.0),
            Vector(3000.0, 0.0, 1000.0),
            Vector(4000.0, 0.0, 0.0),
        ]

        edges = []
        for start, mid, end in zip(points[:-2], points[1:-1], points[2:]):
            edge = Part.Arc(start, mid, end).toShape()
            edge.Orientation = "Reversed"
            edges.insert(0, edge)
        wire = Part.Wire(edges)
        wire.Orientation = "Reversed"
        self.check_wire(wire)

    def test_get_extended_wire8(self):
        """Test the DraftGeomUtils.get_extended_wire function."""
        operation = "DraftGeomUtils.get_extended_wire8"
        _msg("  Test '{}'".format(operation))

        # Build wires made with arcs and various combination of Orientation: the wires 5-8 are all equivalent
        points = [
            Vector(0.0, 0.0, 0.0),
            Vector(1000.0, 1000.0, 0.0),
            Vector(2000.0, 0.0, 0.0),
            Vector(3000.0, 0.0, 1000.0),
            Vector(4000.0, 0.0, 0.0),
        ]

        edges = []
        for start, mid, end in zip(points[:-2], points[1:-1], points[2:]):
            edge = Part.Arc(end, mid, start).toShape()
            edges.insert(0, edge)
        wire = Part.Wire(edges)
        wire.Orientation = "Reversed"
        self.check_wire(wire)

    def test_make_segment_face_repairs_crossed_connectors(self):
        """The segment face builder should retry with the alternate endpoint pairing."""
        operation = "DraftGeomUtils._make_segment_face crossed connectors"
        _msg("  Test '{}'".format(operation))

        edge1 = Part.makeLine(Vector(10369.55, 6924.675, 0), Vector(10077.45, 6924.675, 0))
        edge2 = Part.makeLine(Vector(10175.875, 7118.35, 0), Vector(10271.125, 7118.35, 0))

        default_start = Part.LineSegment(edge1.Vertexes[0].Point, edge2.Vertexes[0].Point).toShape()
        default_end = Part.LineSegment(edge1.Vertexes[-1].Point, edge2.Vertexes[-1].Point).toShape()
        default_face = Part.Face(
            Part.Wire(edge1.Edges + [default_start] + edge2.Edges + [default_end])
        )
        self.assertTrue(
            default_start.section(default_end).Vertexes,
            "The default connector pairing should reproduce the crossed-strip case.",
        )
        self.assertFalse(default_face.isValid(), "The default face should be invalid.")

        fixed_face = DraftGeomUtils.bind(edge1, edge2)
        self.assertIsNotNone(fixed_face, "The repaired segment face should be created.")
        self.assertTrue(fixed_face.isValid(), "The repaired segment face should be valid.")
        self.assertAlmostEqual(
            fixed_face.Area,
            37510.005625,
            places=2,
            msg="The repaired segment face area is incorrect.",
        )

    def test_mirror_point_on_the_edge(self):
        """A point on the mirror line is its own mirror."""
        operation = "draftgeoutils.geometry.mirror"
        _msg("  Test '{}'".format(operation))

        line = Part.makeLine(Vector(0, 0, 0), Vector(10, 0, 0))
        on_line = Vector(4, 0, 0)
        self.assertTrue(
            geometry.mirror(on_line, line).isEqual(on_line, 1e-7),
            "A point on the mirror line should mirror onto itself.",
        )
        self.assertTrue(
            geometry.mirror(Vector(4, 3, 0), line).isEqual(Vector(4, -3, 0), 1e-7),
            "A point off the mirror line should be reflected across it.",
        )

    def test_find_perpendicular_takes_any_list_of_edges(self):
        """findPerpendicular takes a shape's Edges, a list or a tuple of edges, or the shape."""
        operation = "draftgeoutils.geometry.findPerpendicular"
        _msg("  Test '{}'".format(operation))

        # Draft_Offset passes the wire's Shape.Edges, a Part.ShapeList (769)
        wire = Part.makePolygon([Vector(0, 10, 0), Vector(30, 10, 0), Vector(30, 30, 0)])
        point = Vector(15, 5, 0)
        for label, edges in (
            ("Shape.Edges", wire.Edges),
            ("list", list(wire.Edges)),
            ("tuple", tuple(wire.Edges)),
            ("the wire", wire),
        ):
            result = geometry.findPerpendicular(point, edges)
            self.assertIsNotNone(result, "No perpendicular found from {}.".format(label))
            self.assertTrue(
                result[0].isEqual(Vector(0, 5, 0), 1e-7),
                "Wrong perpendicular from {}: {}".format(label, result[0]),
            )
            self.assertEqual(result[1], 0, "Wrong edge index from {}.".format(label))

    def test_circle_from_1_line_2_points(self):
        """Both circles touch the line and pass through both points."""
        operation = "draftgeoutils.circles.circlefrom1Line2Points"
        _msg("  Test '{}'".format(operation))

        line = Part.makeLine(Vector(0, 0, 0), Vector(10, 0, 0))
        p1, p2 = Vector(2, 2, 0), Vector(4, 4, 0)
        result = circles.circlefrom1Line2Points(line, p1, p2)
        self.assertIsNotNone(result, "Two circles are expected.")
        self.assertEqual(len(result), 2, "Two circles are expected.")
        for circle in result:
            self.assertAlmostEqual(
                abs(circle.Center.y),
                circle.Radius,
                places=7,
                msg="The circle should be tangent to the line.",
            )
            for point in (p1, p2):
                self.assertAlmostEqual(
                    circle.Center.distanceToPoint(point),
                    circle.Radius,
                    places=7,
                    msg="The circle should pass through both points.",
                )
        self.assertEqual(sorted(round(c.Radius, 7) for c in result), [2.0, 10.0])

    def test_circle_from_2_lines_1_point(self):
        """The circles touch both lines and pass through the point, wherever that is.

        And whichever way each of the lines is drawn.
        """
        operation = "draftgeoutils.circles.circlefrom2Lines1Point"
        _msg("  Test '{}'".format(operation))

        def line(*ends):
            return Part.makeLine(*[Vector(x, y, 0) for x, y in ends])

        def distance(edge, point):
            start, end = [v.Point for v in edge.Vertexes]
            return (point - start).cross((end - start).normalize()).Length

        across = line((0, 0), (100, 0))
        up = line((0, 0), (0, 100))
        slope = line((100, 0), (0, 100))
        beside = line((0, 40), (100, 40))
        # on the bisector of the triangle's corner at (100, 0)
        on = (100 - 50 * math.cos(math.pi / 8), 50 * math.sin(math.pi / 8))
        for label, edge1, edge2, point, count in (
            ("in the corner", across, up, (30, 24), 2),
            ("on the corner's bisector", across, up, (30, 30), 2),
            ("in the next quarter", across, up, (-30, 24), 2),
            ("on the next quarter's bisector", across, up, (-30, 30), 2),
            ("in the opposite quarter", across, up, (-30, -24), 2),
            ("on the opposite quarter's bisector", across, up, (-30, -30), 2),
            ("in the last quarter", across, up, (30, -24), 2),
            ("on the last quarter's bisector", across, up, (30, -30), 2),
            ("on a line", across, up, (30, 0), 2),
            ("on the other line", across, up, (0, 30), 2),
            ("where the lines cross", across, up, (0, 0), 0),
            ("in a triangle", across, slope, (60, 10), 2),
            ("on a triangle's bisector", across, slope, on, 2),
            ("between parallel lines", across, beside, (30, 10), 2),
            ("midway between parallel lines", across, beside, (30, 20), 2),
            ("on one of two parallel lines", across, beside, (30, 40), 1),
            ("outside of parallel lines", across, beside, (30, 60), 0),
            ("twice the same line", across, line((20, 0), (60, 0)), (30, 10), 0),
        ):
            point = Vector(point[0], point[1], 0)
            for turned in ((False, False), (True, False), (False, True), (True, True)):
                lines = [
                    line(*[(v.X, v.Y) for v in (edge.Vertexes[::-1] if turn else edge.Vertexes)])
                    for edge, turn in zip((edge1, edge2), turned)
                ]
                with self.subTest(label, turned=turned):
                    result = circles.circlefrom2Lines1Point(lines[0], lines[1], point) or []
                    self.assertEqual(len(result), count, "Wrong number of circles.")
                    for circle in result:
                        for measured, what in (
                            (distance(lines[0], circle.Center), "touch the first line"),
                            (distance(lines[1], circle.Center), "touch the second line"),
                            (circle.Center.distanceToPoint(point), "pass through the point"),
                        ):
                            self.assertAlmostEqual(
                                measured, circle.Radius, 6, "The circle should {}.".format(what)
                            )
                    if count == 2:
                        apart = result[0].Center.distanceToPoint(result[1].Center)
                        self.assertGreater(apart, 1, "The same circle twice.")

    def test_circle_from_point_on_the_line_and_radius(self):
        """A point lying on the line gives one circle on either side of it."""
        operation = "draftgeoutils.circles.circleFromPointLineRadius"
        _msg("  Test '{}'".format(operation))

        line = Part.makeLine(Vector(0, 0, 0), Vector(10, 0, 0))
        point = Vector(5, 0, 0)
        result = circles.circleFromPointLineRadius(point, line, 3)
        self.assertIsNotNone(result, "Two circles are expected.")
        self.assertEqual(len(result), 2, "Two circles are expected.")
        centers = sorted((c.Center.x, c.Center.y, c.Center.z) for c in result)
        self.assertEqual(centers, [(5.0, -3.0, 0.0), (5.0, 3.0, 0.0)])
        for circle in result:
            self.assertAlmostEqual(circle.Radius, 3.0, places=7)
            self.assertAlmostEqual(
                circle.Center.distanceToPoint(point),
                circle.Radius,
                places=7,
                msg="The circle should pass through the point.",
            )


# suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestDraftGeomUtils)
# unittest.TextTestRunner().run(suite)
