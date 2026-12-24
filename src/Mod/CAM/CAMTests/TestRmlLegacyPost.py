# SPDX-License-Identifier: LGPL-2.1-or-later
"""rml_legacy has no arcs and writes them as short lines: the right way round,
all the way round, and down with the depth (register 1020)"""

import math
import re

import Path
import CAMTests.PathTestUtils as PathTestUtils
from Path.Post.scripts import rml_legacy_post as post


class TestRmlLegacyPost(PathTestUtils.PathTestBase):
    @staticmethod
    def points(*commands):
        """Where the tool is taken while cutting, in mm"""
        code = post.parse(Path.Path([Path.Command(*c) for c in commands]).toGCode())
        lines = re.findall(r"^Z(-?\d+),(-?\d+),(-?\d+);$", code, re.M)
        return [tuple(int(v) / 40 for v in line) for line in lines]

    def test_arcs_go_the_way_of_the_command(self):
        for start in ((20, 0), (0, 20), (-20, 0), (12, -16)):
            for name, way in (("G2", -1), ("G3", 1)):
                for degrees in (1, 90, 180, 200, 270, 350, 360):
                    for depth in (0, -1):
                        with self.subTest(start=start, name=name, degrees=degrees, depth=depth):
                            self.arc(start, name, way * degrees, depth)

    def arc(self, start, name, degrees, depth):
        x, y = start
        cos, sin = (f(math.radians(degrees)) for f in (math.cos, math.sin))
        end = {"X": x * cos - y * sin, "Y": x * sin + y * cos, "Z": depth}
        points = self.points(("G1", {"X": x, "Y": y, "Z": 0}), (name, {**end, "I": -x, "J": -y}))
        turned = 0
        for (a, b, _), (c, d, _) in zip(points, points[1:]):
            turned += math.degrees(math.atan2(a * d - b * c, a * c + b * d))
            self.assertAlmostEqual(20, math.hypot((a + c) / 2, (b + d) / 2), delta=0.06)
        self.assertAlmostEqual(degrees, turned, delta=0.3)
        self.assertAlmostEqual(end["X"], points[-1][0], delta=0.03)
        self.assertAlmostEqual(end["Y"], points[-1][1], delta=0.03)
        depths = [p[2] for p in points]
        self.assertEqual(sorted(depths, reverse=True), depths)
        self.assertEqual(depth, depths[-1])

    def test_an_axis_not_named_stays(self):
        """A plunge is G1 with Z alone: it was left out"""
        points = self.points(
            ("G0", {"X": 5, "Y": 6}), ("G1", {"Z": -2}), ("G1", {"X": 8}), ("G1", {"Y": 9})
        )
        self.assertEqual([(5, 6, -2), (8, 6, -2), (8, 9, -2)], points)

    def test_drilling_with_a_note_on_the_command(self):
        """The drilling operation writes notes after the words: no file came of it"""
        hole = Path.Command("G81", {"X": 5, "Y": 6, "Z": -2, "R": 1})
        hole.Annotations = {"operation": "drilling"}
        self.assertIn(";", Path.Path([hole]).toGCode())
        self.assertIn("Z200,240,-80;", post.parse(Path.Path([hole]).toGCode()))
