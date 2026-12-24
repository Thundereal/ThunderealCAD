# SPDX-License-Identifier: LGPL-2.1-or-later
"""Arcs of more than half a turn, and whole circles, by everything that takes
an arc from Path.Geom.edgeForCmd() (register 1031)

It took the middle of the shorter arc whatever the command, so an arc of 264
degrees, as an engraving round a shaft with a flat has it, was posted as the 96
degrees on the other side; and a circle began at its +X side, not at the tool.
"""

import math
import os
import re
import tempfile

import FreeCAD
import Part
import Path
import Path.Dressup.Boundary as Boundary
import Path.Base.Language as PathLanguage
import Path.Dressup.Gui.AxisMap as AxisMap
import Path.Dressup.Gui.LeadInOut as LeadInOut
import Path.Dressup.Gui.ZCorrect as ZCorrect
import Path.Dressup.Tags as Tags
import Path.Main.Job as PathJob
import Path.Op.Custom as Custom
import Path.Op.Deburr as Deburr
import Path.Post.Utils as PostUtils
import PathSimulator
from CAMTests.PathTestUtils import PathTestBase
from FreeCAD import Vector
from Path.Post.scripts import dxf_post, svg_post

CENTER = Vector(30, 30, 5)
RADIUS = 12


def at(degrees, center=CENTER, radius=RADIUS):
    a = math.radians(degrees)
    return center + Vector(math.cos(a), math.sin(a), 0) * radius


def turned(points, center=CENTER):
    """How far the points go round the center in degrees, G3's way above 0"""
    total = 0
    for p, q in zip(points, points[1:]):
        a, b = p - center, q - center
        total += math.atan2(a.x * b.y - a.y * b.x, a.x * b.x + a.y * b.y)
    return math.degrees(total)


class TestPathArcsAllTheWay(PathTestBase):
    """(start, command, degrees): the arcs every test cuts"""

    ARCS = [(48, "G3", 264), (-48, "G2", 264), (90, "G2", 360), (180, "G3", 360), (0, "G3", 90)]

    def setUp(self):
        self.doc = FreeCAD.newDocument("ArcsAllTheWay")
        box = self.doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(60, 60, 10)
        self.job = PathJob.Create("Job", [box], None)
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        self.folder.cleanup()

    def operation(self, start, name, degrees):
        way = -1 if name == "G2" else 1
        begin, end = at(start), at(start + way * degrees)
        if degrees == 360:
            end = begin
        op = Custom.Create("Op", parentJob=self.job)
        op.Gcode = [
            "G0 Z20",
            f"G0 X{begin.x:.9f} Y{begin.y:.9f}",
            "G1 Z5 F100",
            f"{name} X{end.x:.9f} Y{end.y:.9f} Z5 "
            f"I{CENTER.x - begin.x:.9f} J{CENTER.y - begin.y:.9f} F200",
            "G0 Z20",
        ]
        for prop, height in (("SafeHeight", 15), ("ClearanceHeight", 20)):
            if not hasattr(op, prop):
                op.addProperty("App::PropertyDistance", prop)
            setattr(op, prop, height)
        self.doc.recompute()
        return op, begin, way * degrees

    def each(self, check):
        for arc in self.ARCS:
            with self.subTest(arc=arc):
                check(*self.operation(*arc))

    def dressup(self, module, base):
        obj = self.doc.addObject("Path::FeaturePython", "Dressup")
        module.ObjectDressup(obj)
        obj.Base = base
        self.job.Operations.Group = self.job.Operations.Group + [obj]
        return obj

    @staticmethod
    def cut(path):
        """The points a path of lines and arcs cuts at depth, arcs by their middle too"""
        points, pos = [], Vector()
        for cmd in path.Commands:
            end = Path.Geom.commandEndPoint(cmd, pos)
            if cmd.Name in Path.Geom.CmdMoveArc:
                i, j = cmd.Parameters.get("I", 0), cmd.Parameters.get("J", 0)
                center, way = pos + Vector(i, j, 0), -1 if cmd.Name == "G2" else 1
                a0 = math.atan2(-j, -i)
                turn = way * (math.atan2(end.y - center.y, end.x - center.x) - a0) % math.tau
                if (end - pos).Length < 1e-6:
                    turn = math.tau
                for n in range(1, 9):
                    a = a0 + way * turn * n / 8
                    points.append(center + Vector(math.cos(a), math.sin(a), 0) * math.hypot(i, j))
            elif cmd.Name in Path.Geom.CmdMoveStraight:
                points.append(end)
            pos = end
        return points

    def checkCut(self, points, begin, degrees, off=0.12):
        points = [p for p in points if abs(p.z - begin.z) < off]
        self.assertAlmostEqual(degrees, turned(points), delta=1)
        self.assertLess(points[0].distanceToPoint(begin), off)
        for p in points:
            self.assertAlmostEqual(RADIUS, math.hypot(p.x - CENTER.x, p.y - CENTER.y), delta=off)

    def test_edge(self):
        """The way of the command, from its start to its end, however far and small"""
        for radius in (0.05, 0.5, 5, 500):
            for start in (0, 37, 90, 143, 180, 217, 270, 323):
                for name, way in (("G2", -1), ("G3", 1)):
                    for degrees in (1, 45, 90, 179, 180, 181, 270, 359, 360):
                        for rise in (0, -1, 1):
                            with self.subTest(r=radius, a=start, cmd=name, deg=degrees, z=rise):
                                self.edge(radius, start, name, way * degrees, rise)

    def edge(self, radius, start, name, degrees, rise):
        begin = at(start, radius=radius)
        end = at(start + degrees, radius=radius) if abs(degrees) < 360 else Vector(begin)
        end.z += rise
        offset = CENTER - begin
        cmd = Path.Command(name, {"X": end.x, "Y": end.y, "Z": end.z, "I": offset.x, "J": offset.y})
        edge = Path.Geom.edgeForCmd(cmd, begin)
        first, last = edge.ParameterRange
        points = [edge.valueAt(first + (last - first) * n / 32) for n in range(33)]
        self.assertCoincide(begin, points[0])
        self.assertCoincide(end, points[-1])
        self.assertAlmostEqual(degrees, turned(points), delta=0.01)
        for n, p in enumerate(points):
            self.assertAlmostEqual(
                radius, math.hypot(p.x - CENTER.x, p.y - CENTER.y), delta=1e-4 * max(1, radius)
            )
            self.assertAlmostEqual(begin.z + rise * n / 32, p.z, delta=1e-4)

    def test_edge_shorter_than_a_micron(self):
        """It is not a circle, and one too flat for three points is its chord"""
        for radius in (0.05, 5, 500, 5000):
            for length in (2e-6, 1e-5, 1e-4, 1e-3):
                for name, way in (("G2", -1), ("G3", 1)):
                    begin = Vector(radius, 0, 0)
                    a = way * length / radius
                    end = Vector(radius * math.cos(a), radius * math.sin(a), 0)
                    cmd = Path.Command(name, {"X": end.x, "Y": end.y, "I": -radius})
                    with self.subTest(radius=radius, length=length, name=name):
                        edge = Path.Geom.edgeForCmd(cmd, begin)
                        self.assertAlmostEqual(length, edge.Length, delta=length / 100)

    def test_edge_circle_with_an_end_not_quite_its_start(self):
        """Computed, turned, converted or rounded, a circle's ends were never found
        more than 1e-12 mm apart, on either side; the shortest arc was 5e-5"""
        for gap in (0, 1e-12, -1e-12, 1e-9, -1e-9):
            for name, way in (("G2", -1), ("G3", 1)):
                with self.subTest(gap=gap, name=name):
                    cmd = Path.Command(name, {"X": 12, "Y": gap, "I": -12, "J": 0})
                    edge = Path.Geom.edgeForCmd(cmd, Vector(12, 0, 0))
                    points = edge.discretize(20)
                    self.assertAlmostEqual(way * 360, turned(points, Vector()), delta=0.01)

    def test_arc_that_rounds_to_a_circle(self):
        """An arc of 0.00005 mm written with 3 places ends where it starts, and that
        is a whole circle to a machine. Deburr had them at nearly straight corners"""
        corners = [Vector(0, 0, 0), Vector(90, 0, 0)]
        corners += [Vector(90 - 10 * i, 50 - 3e-4 * i * i, 0) for i in range(9)]
        corners += [Vector(0, 49.9, 0), Vector(0, 0, 0)]
        part = Part.Face(Part.makePolygon(corners)).extrude(Vector(0, 0, 10))
        self.doc.Box.Shape = part
        self.doc.recompute()
        model = self.job.Model.Group[0]
        edges = [
            f"Edge{i + 1}"
            for i, e in enumerate(model.Shape.Edges)
            if e.BoundBox.ZMin > 9.99 and e.BoundBox.ZLength < 1e-6
        ]
        op = Deburr.Create("Deburr", parentJob=self.job)
        op.Base = [(model, edges)]
        self.doc.recompute()
        pos, arcs, moves = Vector(), 0, 0
        for cmd in op.Path.Commands:
            if cmd.Name not in Path.Geom.CmdMoveAll:
                continue
            end = Path.Geom.commandEndPoint(cmd, pos)
            moves += 1
            if cmd.Name in Path.Geom.CmdMoveArc:
                arcs += 1
                self.assertNotEqual(
                    (round(pos.x, 3), round(pos.y, 3)), (round(end.x, 3), round(end.y, 3)), cmd
                )
            pos = end
        self.assertGreater(arcs, 2)
        self.assertGreater(moves, 15)

    def test_cmds_for_short_edges(self):
        """Up to 0.01 mm an arc is a line; longer, or a circle, it stays what it is"""
        for radius in (0.02, 0.8, 100):
            for length, name in ((1e-4, "G1"), (0.009, "G1"), (0.011, "G2"), (None, "G2")):
                turn = 2 * math.pi if length is None else length / radius
                circle = Part.Circle(Vector(), Vector(0, 0, -1), radius)
                for flip in (False, True):
                    with self.subTest(radius=radius, length=length, flip=flip):
                        edge = Part.Edge(circle, 1, 1 + turn)
                        cmds = Path.Geom.cmdsForEdge(edge, flip=flip)
                        self.assertEqual(
                            [name.replace("2", "3") if flip else name], [c.Name for c in cmds]
                        )
                        end = edge.valueAt(edge.FirstParameter if flip else edge.LastParameter)
                        self.assertCoincide(end, Vector(cmds[0].x, cmds[0].y, cmds[0].z))

    def test_split_arcs(self):
        def check(op, begin, degrees):
            path = PostUtils.splitArcs(op.Path)
            self.assertFalse([c for c in path.Commands if c.Name in Path.Geom.CmdMoveArc])
            self.checkCut(self.cut(path), begin, degrees)

        self.each(check)

    def test_axis_map(self):
        def check(op, begin, degrees):
            obj = self.dressup(AxisMap, op)
            obj.Radius = 45
            self.doc.recompute()
            back = []
            for cmd in obj.Path.Commands:
                params = cmd.Parameters
                if "A" in params:
                    params["Y"] = math.radians(params.pop("A")) * 45
                back.append(Path.Command(cmd.Name, params))
            self.checkCut(self.cut(Path.Path(back)), begin, degrees)

        self.each(check)

    def test_z_correction(self):
        probe = os.path.join(self.folder.name, "probe.txt")
        with open(probe, "w") as data:
            data.writelines(f"{x} {y} 0\n" for x in (0, 20, 40, 60) for y in (0, 20, 40, 60))

        def check(op, begin, degrees):
            obj = self.dressup(ZCorrect, op)
            obj.probefile = probe
            self.doc.recompute()
            self.checkCut(self.cut(obj.Path), begin, degrees)

        self.each(check)

    def test_boundary(self):
        """What lies inside x < 25 stays, the way it was. It never ended at a circle"""

        def check(op, begin, degrees):
            obj = Boundary.Create(op)
            stock = self.doc.addObject("Part::Feature", "Boundary")
            stock.Shape = Part.makeBox(75, 200, 60, Vector(-50, -50, -20))
            obj.Stock = stock
            self.doc.recompute()
            edges = [e for w in Path.Geom.wiresForPath(obj.Path) for e in w.Edges]
            arcs = [e for e in edges if isinstance(e.Curve, Part.Circle)]
            inside = 2 * math.degrees(math.acos(5 / RADIUS)) if abs(degrees) > 90 else 0
            length = sum(e.Length for e in arcs)
            self.assertAlmostEqual(math.radians(inside) * RADIUS, length, delta=0.01)
            for edge in arcs:
                self.assertEqual(degrees > 0, turned(edge.discretize(20)) > 0)
                self.assertLess(edge.BoundBox.XMax, 25.001)

        self.each(check)

    def test_holding_tags(self):
        def check(op, begin, degrees):
            obj = Tags.Create(op)
            self.doc.recompute()
            self.assertTrue(obj.isValid())
            points = [p for w in Path.Geom.wiresForPath(obj.Path) for p in w.discretize(400)]
            points = [p for p in points if p.distanceToPoint(Vector(begin.x, begin.y, p.z)) > 1e-6]
            points = [Vector(begin)] + points + ([Vector(begin)] if abs(degrees) == 360 else [])
            self.checkCut(points, begin, degrees)

        self.each(check)

    def test_dxf(self):
        def check(op, begin, degrees):
            name = os.path.join(self.folder.name, "arc.dxf")
            dxf_post.export([op], name, "")
            with open(name) as dxf:
                lines = [line.strip() for line in dxf]
            data = dict(zip(lines[0::2], lines[1::2]))
            if abs(degrees) == 360:
                self.assertIn("CIRCLE", lines)
                return
            self.assertIn("ARC", lines)
            length = (float(data["51"]) - float(data["50"])) % 360
            self.assertAlmostEqual(abs(degrees), length, delta=0.1)

        self.each(check)

    def test_svg(self):
        post = svg_post.Svg.__new__(svg_post.Svg)

        def check(op, begin, degrees):
            wire = Path.Geom.wiresForPath(op.Path)[0]
            text = post.wire_to_svg_path(wire, 0, 0, 0, 0)
            pos = [float(v) for v in re.match(r"M (\S+) (\S+)", text).groups()]
            total = 0
            for large, sweep, x, y in re.findall(r"A \S+ \S+ 0 (\d) (\d) (\S+) (\S+)", text):
                points = [Vector(pos[0], -pos[1], 0), Vector(float(x), -float(y), 0)]
                angle = abs(turned(points))
                self.assertEqual("0", large)
                total += angle if sweep == "0" else -angle
                pos = [float(x), float(y)]
            self.assertAlmostEqual(degrees, total, delta=0.1)

        self.each(check)

    def test_length(self):
        for start, name, degrees in self.ARCS + [(0, "G3", 1e-4), (0, "G2", 359.9999)]:
            with self.subTest(start=start, name=name, degrees=degrees):
                begin, way = at(start), -1 if name == "G2" else 1
                end = begin if degrees == 360 else at(start + way * degrees)
                offset = CENTER - begin
                cmd = Path.Command(name, {"X": end.x, "Y": end.y, "I": offset.x, "J": offset.y})
                move = PathLanguage.Maneuver.InstructionFromCommand(cmd, begin)
                self.assertAlmostEqual(degrees, math.degrees(move.arcAngle()), delta=1e-6)
                self.assertAlmostEqual(
                    math.radians(degrees) * RADIUS, move.pathLength(), delta=1e-6
                )

    def test_lead_in_that_follows(self):
        """Comes down along the way it cuts, also along a circle"""

        def check(op, begin, degrees):
            if degrees in (90, -90):
                return  # shorter than the way down
            for prop, value in (("Side", "Outside"), ("Direction", "CW" if degrees < 0 else "CCW")):
                op.addProperty("App::PropertyString", prop)
                setattr(op, prop, value)
            for style in ("ArcZFollow", "LineZFollow"):
                obj = self.doc.addObject("Path::FeaturePython", "LeadIn")
                LeadInOut.ObjectDressup(obj, op)
                obj.Proxy.setup(obj)
                obj.StyleIn = obj.StyleOut = style
                self.doc.recompute()
                self.assertTrue(obj.isValid())
                points = self.cut(obj.Path)
                self.assertGreater(abs(turned(points)), abs(degrees))
                self.assertEqual(degrees > 0, turned(points) > 0)
                for p in points:
                    away = math.hypot(p.x - CENTER.x, p.y - CENTER.y)
                    if abs(degrees) == 360:
                        self.assertAlmostEqual(RADIUS, away, delta=0.01)

        self.each(check)

    def test_simulator(self):
        """What the simulator takes away round a circle, and round a part of one"""
        stock = Part.makeBox(60, 60, 10)
        for name, way in (("G2", -1), ("G3", 1)):
            for start, degrees in ((90, 360), (0, 360), (48, 264), (0, 90)):
                with self.subTest(name=name, start=start, degrees=degrees):
                    sim = PathSimulator.PathSim()
                    sim.BeginSimulation(stock=stock, resolution=0.25)
                    sim.SetToolShape(Part.makeCylinder(2, 20), 0.05)
                    begin = at(start)
                    end = begin if degrees == 360 else at(start + way * degrees)
                    offset = CENTER - begin
                    sim.ApplyCommand(
                        FreeCAD.Placement(begin, FreeCAD.Rotation()),
                        Path.Command(
                            name, {"X": end.x, "Y": end.y, "Z": 5, "I": offset.x, "J": offset.y}
                        ),
                    )
                    points = [p.Vector for mesh in sim.GetResultMesh() for p in mesh.Points]
                    cut = [
                        p for p in points if 4.9 < p.z < 5.1 and 0.5 < p.x < 59 and 0.5 < p.y < 59
                    ]
                    seen = {
                        round(math.degrees(math.atan2(p.y - 30, p.x - 30)) / 10) % 36 for p in cut
                    }
                    self.assertAlmostEqual(degrees / 10, len(seen), delta=3)
