# SPDX-License-Identifier: LGPL-2.1-or-later
"""No post makes a whole circle of a short arc, or anything else of a circle

G2 or G3 to the point where the tool is means a whole circle to a machine. An
arc of 0.0003 mm written with 3 places is one: Deburr had such arcs at corners
that are nearly straight, and every post wrote them so (register 1035).
"""

import importlib
import math
import os
import re
import tempfile

import FreeCAD
import Path
import Path.Post.Utils as PostUtils
from CAMTests import PostTestMocks
from CAMTests.PathTestUtils import PathTestBase
from FreeCAD import Vector
from Machine.models.machine import Machine, OutputUnits, Toolhead, ToolheadType
from Path.Post import UtilsArguments, UtilsParse
from Path.Post.Processor import PostProcessorFactory

SCRIPTS = list(importlib.import_module("Path.Post.scripts").__path__)[0]
# no lines and circles for a machine: drawings, a script that does not work, and
# one that has no arcs
OTHERS = ("dxf", "svg", "heidenhain_legacy", "rml_legacy")
# written with more places than 3
FINE = {"centroid_legacy": 4, "fablin_legacy": 4, "opensbp_legacy": 4, "nccad_legacy": 5}


def command(name, **params):
    return Path.Command(name, params)


def program(gap, at=20.0, radius=1.5):
    """A short arc, a whole circle and a quarter of one"""
    a = gap / radius
    return Path.Path(
        [
            command("G0", Z=20),
            command("G0", X=at, Y=at),
            command("G1", Z=-1, F=5),
            command(
                "G2",
                X=at + radius * math.sin(a),
                Y=at - radius + radius * math.cos(a),
                Z=-1,
                I=0,
                J=-radius,
                F=5,
            ),
            command("G1", X=30, Y=20, Z=-1, F=5),
            command("G2", X=30, Y=20, Z=-1, I=-5, J=0, F=5),
            command("G1", X=40, Y=20, Z=-1, F=5),
            command("G3", X=45, Y=25, Z=-1, I=0, J=5, F=5),
            command("G0", Z=20),
        ]
    )


def arcs(text, second="Y"):
    """[(line, whether it ends where the tool is, as written)] of a program"""
    x = y = mode = None
    found = []
    for line in text.splitlines():
        bare = re.sub(r"\(.*?\)|;.*", "", line.upper()).strip()
        words = bare.split(",")
        if words[0] in ("M2", "J2", "M3", "J3") and len(words) > 2:
            x, y = words[1:3]
            continue
        if words[0] == "CG":  # ShopBot
            found.append((line, words[2:4] == [x, y]))
            x, y = words[2:4]
            continue
        words = {k: float(v) for k, v in re.findall(r"([XYZIJKR])\s*(-?\d*\.?\d+)", bare)}
        motion = re.search(r"G0*([0-3])(?![\d.])", bare)
        mode = motion[1] if motion else mode
        end = words.get("X", x), words.get(second, y)
        if mode in ("2", "3") and any(k in words for k in "IJKR"):
            found.append((line, end == (x, y)))
        x, y = end
    return found


class TestPostShortArcs(PathTestBase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("ShortArcs")
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        self.folder.cleanup()

    def scripts(self, legacy):
        names = sorted(f[: -len("_post.py")] for f in os.listdir(SCRIPTS) if f.endswith("_post.py"))
        names = [n for n in names if n.endswith("_legacy") == legacy and n not in OTHERS]
        self.assertGreater(len(names), 9)
        return names

    def legacy(self, name, path, args=""):
        script = importlib.import_module(f"Path.Post.scripts.{name}_post")
        with open(os.path.join(SCRIPTS, f"{name}_post.py"), encoding="utf-8") as source:
            if '"--no-show-editor"' in source.read():
                args = "--no-show-editor " + args
        obj = self.doc.addObject("Path::Feature", "Op")
        obj.Path = path
        if name not in ("dynapath_legacy", "nccad_legacy"):
            return script.export([obj], "-", args)
        # these did not give their text back
        out = os.path.join(self.folder.name, "out.nc")
        script.export([obj], out, args)
        with open(out, encoding="utf-8") as text:
            return text.read()

    def current(self, name, path, units=OutputUnits.METRIC, doubles=True):
        job, op, _ = PostTestMocks.create_default_job_with_operation()
        post = PostProcessorFactory.get_post_processor(job, name)
        post.reinitialize()
        post._machine = Machine.create_3axis_config()
        post._machine.toolheads = [
            Toolhead(name="T", toolhead_type=ToolheadType.ROTARY, max_rpm=24000, max_power_kw=1.0)
        ]
        post.apply_configuration_bundle()
        post._machine.output.units = units
        post._machine.output.precision.axis = 3
        post._machine.output.duplicates.parameters = doubles
        op.Path = path
        return "\n".join(text for _, text in post.export2() if text)

    def check(self, text, second="Y"):
        found = arcs(text, second)
        self.assertEqual([False, True], sorted(closed for _, closed in found), found)
        return next(line for line, closed in found if closed)

    def test_scripts(self):
        for name in self.scripts(True):
            if name == "snapmaker_legacy":
                continue  # by UtilsParse, below
            with self.subTest(name=name):
                gap = 0.3 * 10 ** -FINE.get(name, 3)
                text = self.legacy(name, program(gap))
                self.check(text, "Z" if name == "philips_legacy" else "Y")

    def test_machines(self):
        for name in self.scripts(False):
            with self.subTest(name=name):
                self.check(self.current(name, program(0.0003)))
                # 0.01 mm at 0.8 inch, with 3 places
                text = self.current(name, program(0.01, at=20.32), units=OutputUnits.IMPERIAL)
                self.check(text)

    def test_circle_keeps_its_end(self):
        """A circle's X and Y are not left out as words that repeat"""
        for name in self.scripts(False):
            with self.subTest(name=name):
                circle = self.check(self.current(name, program(0.0003), doubles=False))
                self.assertRegex(circle, r"X30\.0+ Y20\.0+.* I-5")

    def test_common_parser(self):
        obj = self.doc.addObject("Path::Feature", "Op")
        for inch, doubles in ((False, True), (False, False), (True, True)):
            with self.subTest(inch=inch, doubles=doubles):
                obj.Path = program(0.01, at=20.32) if inch else program(0.0003)
                values = {}
                UtilsArguments.init_shared_values(values)
                values["UNITS"] = "G20" if inch else "G21"
                values["UNIT_FORMAT"] = "in" if inch else "mm"
                values["UNIT_SPEED_FORMAT"] = "in/min" if inch else "mm/min"
                values["AXIS_PRECISION"] = 3
                values["OUTPUT_DOUBLES"] = doubles
                gcode = []
                UtilsParse.parse_a_path(values, gcode, obj)
                self.assertIn("X", self.check("\n".join(gcode)))

    def test_uccnc_center_in_inches(self):
        text = self.legacy("uccnc_legacy", program(0.0003), "--inches")
        self.assertIn("I-0.197", self.check(text))

    def test_short_arcs_as_lines(self):
        """Only the short way between two points that are written alike"""
        start = command("G0", X=5, Y=0, Z=1)

        def names(turn, places, inch=False, z=1, name="G2"):
            a = math.radians(-turn if name == "G2" else turn)
            end = Vector(5 * math.cos(a), 5 * math.sin(a), z)
            arc = command(name, X=end.x, Y=end.y, Z=z, I=-5, J=0, F=2)
            arc.Annotations = {"note": "kept"}
            path = PostUtils.shortArcsAsLines(Path.Path([start, arc]), places, inch)
            last = path.Commands[-1]
            self.assertCoincide(end, Vector(last.x, last.y, last.z))
            self.assertEqual(2, last.Parameters["F"])
            self.assertEqual("kept", last.Annotations["note"])
            self.assertEqual(last.Name in ("G2", "G3"), "I" in last.Parameters)
            return last.Name

        for name in ("G2", "G3"):
            self.assertEqual("G1", names(0.005, 3, name=name))  # 0.0004 mm
            self.assertEqual("G1", names(0.005, 3, z=0, name=name))
            self.assertEqual("G1", names(0.2, 3, inch=True, name=name))  # 0.017 mm
            self.assertEqual("G1", names(0.05, 2, name=name))
            self.assertEqual(name, names(0.05, 3, name=name))  # 0.0044 mm
            self.assertEqual(name, names(0.005, 4, name=name))
            self.assertEqual(name, names(90, 3, name=name))
            self.assertEqual(name, names(359.999, 3, name=name))
            self.assertEqual(name, names(360, 3, name=name))
            self.assertEqual(name, names(360, 3, z=0, name=name))
        path = Path.Path([start, command("G2", X=0, Y=-5, I=-5, J=0)])
        self.assertIs(path, PostUtils.shortArcsAsLines(path, 3))
