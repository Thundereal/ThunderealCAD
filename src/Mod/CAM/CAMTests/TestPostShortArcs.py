# SPDX-License-Identifier: LGPL-2.1-or-later
"""No post makes a whole circle of a short arc, or anything else of a circle, and
none leaves out a word that does not stay, or converts one that is no length

G2 or G3 to the point where the tool is means a whole circle to a machine. An
arc of 0.0003 mm written with 3 places is one: Deburr had such arcs at corners
that are nearly straight, and every post wrote them so (register 1035). The rest
was found by comparing the words of all posts (register 1037).
"""

import importlib
import math
import os
import re
import tempfile
import unittest.mock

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

    @staticmethod
    def has(name, option):
        with open(os.path.join(SCRIPTS, f"{name}_post.py"), encoding="utf-8") as source:
            return f'"{option}"' in source.read()

    def legacy(self, name, path, args=""):
        # its options stay from one run to the next
        script = importlib.reload(importlib.import_module(f"Path.Post.scripts.{name}_post"))
        if self.has(name, "--no-show-editor"):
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

    def test_scripts_leaving_words_out(self):
        """The center of an arc is its own, also if it is that of the arc before; a
        circle keeps its X and Y, though not with fanuc, whose way that is"""
        path = Path.Path(
            [
                command("G0", X=20, Y=12),
                command("G1", Z=-1, F=7),
                command("G3", X=24, Y=8, Z=-1, I=4, J=0, F=7),
                command("G1", X=30, Y=8, Z=-1, F=7),
                command("G3", X=34, Y=4, Z=-1, I=4, J=0, F=7),
                command("G3", X=34, Y=4, Z=-1, I=4, J=0, F=7),
            ]
        )
        names = [n for n in self.scripts(True) if self.has(n, "--axis-modal")]
        self.assertIn("linuxcnc_legacy", names)
        for name in names + ["fanuc_legacy", "uccnc_legacy"]:
            if name == "dynapath_4060_legacy":
                continue  # the centers are absolute
            with self.subTest(name=name):
                text = self.legacy(name, path, "--axis-modal" if name in names else "")
                found = [line for line in text.splitlines() if re.search(r"I4\.0+ J0\.0+", line)]
                self.assertEqual(3, len(found), text)
                self.assertRegex(found[1], r"X34\.0+ Y4\.0+")
                if name != "fanuc_legacy":
                    self.assertRegex(found[2], r"X34\.0+ Y4\.0+")

    def test_time_is_no_length(self):
        """The dwell of G4 and G82 in seconds, by the inch too"""
        path = Path.Path(
            [
                command("G0", X=5, Y=6),
                command("G0", Z=20),
                command("G4", P=2.5),
                command("G98"),
                command("G82", X=25, Y=6, Z=-7, R=2, P=1.5, F=3),
                command("G80"),
            ]
        )
        for name in self.scripts(False) + self.scripts(True):
            if name in ("snapmaker_legacy", "opensbp", "opensbp_legacy"):
                continue  # by the common parser; no such words
            legacy = name.endswith("_legacy")
            if legacy and not (self.has(name, "--inches") and self.has(name, "P")):
                continue
            if name in ("dynapath_4060_legacy", "masso_g3"):
                continue  # the word is L; in milliseconds, below
            for inch in (False, True):
                with self.subTest(name=name, inch=inch):
                    if legacy:
                        text = self.legacy(name, path, "--inches" if inch else "")
                    else:
                        units = OutputUnits.IMPERIAL if inch else OutputUnits.METRIC
                        text = self.current(name, path, units)
                    self.assertRegex(text, r"G4 [PS]2\.50*\b")
                    self.assertRegex(text, r"(G82 .*|G4 )[PS]1\.50*\b")

    def test_no_drill_cycle_where_none_is_known(self):
        """G73 is written out as G81 to G83 are, for controls without drill cycles:
        "no canned cycles" (github.com/gnea/grbl/wiki), none in Marlin's index
        (marlinfw.org/docs/gcode)"""
        path = Path.Path(
            [
                command("G0", X=5, Y=6, Z=20),
                command("G98"),
                command("G73", X=25, Y=6, Z=-7, R=2, Q=4, F=3),
                command("G80"),
                command("G0", Z=30),
            ]
        )
        for name in ("grbl_legacy", "estlcam_legacy", "marlin_legacy", "rrf_legacy"):
            with self.subTest(name=name):
                text = re.sub(r"\(.*?\)", "", self.legacy(name, path))
                self.assertNotRegex(text, r"\bG(73|8[0-3])\b")
                self.assertRegex(text, r"G0 X25\.000 Y6\.000")
                feeds = re.findall(r"G1 .*?Z(-?[\d.]+)", text)
                self.assertEqual([-2, -6, -7], [float(z) for z in feeds], text)
                # down to R, between two feeds up a little, to R, out as G98 has it
                rapids = [float(z) for z in re.findall(r"G0 .*?Z(-?[\d.]+)", text)]
                last = len(rapids) - 1 - rapids[::-1].index(30)
                self.assertEqual([2, -1.8, -5.8, 2, 20], rapids[last - 5 : last], text)
                self.assertNotRegex(text, r"F0(\.0*)?\b")

    def test_masso_waits_in_milliseconds(self):
        path = Path.Path(
            [
                command("G0", X=5, Y=6),
                command("G0", Z=20),
                command("G4", P=2.5),
                command("G98"),
                command("G82", X=25, Y=6, Z=-7, R=2, P=1.5, F=3),
                command("G80"),
            ]
        )
        for units in (OutputUnits.METRIC, OutputUnits.IMPERIAL):
            text = self.current("masso_g3", path, units)
            self.assertRegex(text, r"G4 P2500\b")
            self.assertRegex(text, r"G82 .*P1500\b")

    def test_dwell_without_time_is_told(self):
        """Where the word of the control is not known, the user is"""
        said = []

        for name in ("dynapath_legacy", "fablin_legacy", "philips_legacy", "opensbp_legacy"):
            for seconds in (2.5, None):
                with self.subTest(name=name, seconds=seconds):
                    del said[:]
                    with unittest.mock.patch.object(PostUtils, "FreeCAD") as app:
                        app.Console.PrintWarning = said.append
                        dwell = [command("G4", P=seconds)] if seconds else []
                        self.legacy(name, Path.Path([command("G0", X=5)] + dwell))
                    self.assertEqual(1 if seconds else 0, len(said))
                    if said:
                        self.assertIn("2.5 s", said[0])
                        self.assertIn(name, said[0])

    def test_estlcam_says_its_unit(self):
        for args, unit in (("", "mm"), ("--inches", "in")):
            text = self.legacy("estlcam_legacy", program(0.0003), args)
            self.assertIn(f"(Units: {unit})", text)

    def test_opensbp_helix_goes_down(self):
        path = Path.Path(
            [
                command("G0", X=5, Y=0, Z=20),
                command("G1", X=5, Y=0, Z=1, F=5),
                command("G2", X=-5, Y=0, Z=-1, I=-5, J=0, F=5),
                command("G2", X=5, Y=0, Z=-3, I=5, J=0, F=5),
                command("G2", X=-5, Y=0, Z=-3, I=-5, J=0, F=5),
                command("G3", X=5, Y=0, Z=0, I=5, J=0, F=5),
            ]
        )
        for args, unit in (("", 1), ("--inches", 25.4)):
            text = self.legacy("opensbp_legacy", path, args)
            found = [line.split(",") for line in text.splitlines() if line.startswith("CG")]
            self.assertEqual(["1", "1", "1", "-1"], [words[7] for words in found])
            self.assertEqual([9, 9, 8, 9], [len(words) for words in found], text)
            for words, plunge in ((found[0], 2), (found[1], 2), (found[3], -3)):
                self.assertAlmostEqual(plunge / unit, float(words[8]), delta=1e-4)

    def test_philips_circle(self):
        text = self.legacy("philips_legacy", program(0.0003))
        self.assertIn("G3 X30.000 Z20.000", self.check(text, "Z"))

    def test_centroid_dwell(self):
        text = self.legacy("centroid_legacy", Path.Path([command("G4", P=2.5)]))
        self.assertIn("G4 P2.5", text)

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

    def test_uccnc_drilling(self):
        """The feed in mm/min in every hole, not in mm/s from the second on"""
        holes = [command("G81", X=x, Y=6, Z=-7, R=2, F=3) for x in (5, 15, 25)]
        path = Path.Path(holes + [command("G73", X=35, Y=6, Z=-7, R=2, Q=1.25, F=3)])
        text = self.legacy("uccnc_legacy", path)
        found = [line for line in text.splitlines() if re.match("G81|G73", line)]
        self.assertEqual(4, len(found))
        for line in found:
            self.assertIn("Z-7.000 R2.000 F180.000", line)
