# SPDX-License-Identifier: LGPL-2.1-or-later

# A flat paddle turning in a round tank (docs/FluidSimulation.md sec 14.36),
# for every backend that runs a steady flow: the paddle stands in a turning
# region and turns with it. There is no closed form; what has to hold is
# that the fluid turns the tank as hard as it holds the paddle back, and
# that where the region ends between the paddle and the tank changes
# little.

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed

TANK = 10.0  # mm, its radius
PADDLE = 6.0  # mm, from the axis to its tip
THICK = 1.0  # mm
REVOLUTIONS = 60.0  # a minute
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 0.01  # Pa s: a Reynolds number of 23 by the tip's speed and radius


def stirrerStudy(doc, backend, cell=0.5, region=8.0, into=None):
    """A paddle along x turning about y in a round tank, three cells deep
    in y, the fluid sliding along the tank's two ends; the fluid out to the
    region's radius (mm) a turning region. The tank and the paddle are
    made in the assembly `into` when one is given. Returns the study, the
    region, the monitors of the torque on the paddle and on the tank about
    the axis, and the depth, mm."""
    vector = App.Vector
    along = vector(0, 1, 0)
    wall = 2.0
    deep = 3.0 * cell
    make = doc.addObject if into is None else into.newObject
    block = make("Part::Feature", "Tank")
    block.Shape = Part.makeBox(
        2 * (TANK + wall),
        deep + 2 * wall,
        2 * (TANK + wall),
        vector(-TANK - wall, -wall, -TANK - wall),
    ).cut(Part.makeCylinder(TANK, deep, vector(0, 0, 0), along))
    paddle = make("Part::Feature", "Paddle")
    paddle.Shape = Part.makeBox(2 * PADDLE, deep, THICK, vector(-PADDLE, 0, -THICK / 2))
    swept = doc.addObject("Part::Feature", "Swept")
    swept.Shape = Part.makeCylinder(region, deep, vector(0, 0, 0), along)
    ends = [
        "Face%d" % (i + 1)
        for i, face in enumerate(block.Shape.Faces)
        if face.Surface.TypeId == "Part::GeomPlane"
        and face.BoundBox.YLength < 1e-9
        and face.BoundBox.XLength < 2 * TANK + 1e-6
    ]
    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Backend = backend
    study.Walls = [block, paddle]
    study.Resolution = cell
    study.Slides = [(block, tuple(ends))]
    turning = FluidPlayback.addTurningRegion(study, swept, REVOLUTIONS)
    turning.Density = App.Units.Quantity(DENSITY, "kg/m^3")
    turning.Viscosity = App.Units.Quantity(VISCOSITY, "Pa*s")
    onPaddle = FluidPlayback.addTorqueMonitor(study, paddle, along)
    onTank = FluidPlayback.addTorqueMonitor(study, block, along)
    doc.recompute()
    return study, turning, onPaddle, onTank, deep


class Stirrer:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"]:
            self.skipTest(f"{self.BACKEND} runs no steady flow")
        self.doc = App.newDocument("FluidStirrer")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def torques(self, region):
        study, _turning, onPaddle, onTank, deep = stirrerStudy(self.doc, self.BACKEND, 0.5, region)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        found = {monitor["Object"]: monitor["Values"][-1] for monitor in results["Monitors"]}
        # for a metre of depth, N
        return found[onPaddle] / (deep * 1e-3), found[onTank] / (deep * 1e-3)

    def test_the_tank_is_turned_as_hard_as_the_paddle_is_held(self):
        """Measured on 0.5 mm cells, the region out to 8 mm: on the paddle
        -2.601e-5 N m a metre of depth, against its turning; on the tank
        1.3% more, the way the paddle turns (-2.648e-5 and 1.0% on 1 mm,
        -2.711e-5 and 1.8% on 0.25 mm)."""
        onPaddle, onTank = self.torques(8.0)
        self.assertAlmostEqual(onPaddle, -2.60e-5, delta=0.05 * 2.60e-5)
        self.assertAlmostEqual(onTank, -onPaddle, delta=0.03 * abs(onPaddle))

    def test_where_the_region_ends_changes_little(self):
        """Measured on 0.5 mm cells: the paddle held back by 2.523e-5 N m a
        metre with the region out to 7 mm and 2.686e-5 to 9 mm, 3% under
        and over the 8 mm one's (2.664e-5 and 2.784e-5 on 0.25 mm, 2% under
        and 3% over)."""
        inner, _tank = self.torques(7.0)
        App.closeDocument(self.doc.Name)
        self.doc = App.newDocument("FluidStirrer")
        outer, _tank = self.torques(9.0)
        self.assertLess(inner, 0.0)
        self.assertLess(abs(outer - inner), 0.10 * abs(inner))

    def test_through_time_the_cells_turn(self):
        """Through time the region's cells turn with the paddle (sec
        14.44). A flat paddle in a round tank looks the same from the
        paddle whenever it is looked at, so once the flow has come round
        the torques are the steady study's. Measured on 0.5 mm cells over
        the last quarter second of 2: on the paddle -2.637e-5 N m a metre,
        1.4% over the steady -2.601e-5; on the tank 4.6% under the
        paddle's (2.2% and 2.9% on 0.25 mm). The paddle's goes 3% either
        way as the cells pass each other."""
        import numpy

        study, _turning, onPaddle, onTank, deep = stirrerStudy(self.doc, self.BACKEND, 0.5, 8.0)
        study.Analysis = "Flow in time"
        study.TimeEnd = 2.0
        study.OutputInterval = 0.125
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertEqual(FluidPlayback.doubts(results), [])
        times = numpy.array(results["MonitorTimes"])
        late = times > 1.75
        self.assertGreater(int(late.sum()), 20)
        found = {
            monitor["Object"]: numpy.array(monitor["Values"])[late] / (deep * 1e-3)
            for monitor in results["Monitors"]
        }
        paddle = float(found[onPaddle].mean())
        tank = float(found[onTank].mean())
        self.assertAlmostEqual(paddle, -2.60e-5, delta=0.05 * 2.60e-5)
        self.assertAlmostEqual(tank, -paddle, delta=0.02 * abs(paddle))
        self.assertLess(float(numpy.ptp(found[onPaddle])), 0.04 * abs(paddle))
        # the paddle's faces are where it has turned to in each frame: an
        # eighth of a turn on between two, its tip 6 mm out
        frames = FluidPlayback.Frames(study)
        last = len(frames) - 1
        self.assertEqual(last, 16)
        now, _triangles, _pressure = frames.field(last)
        before, _triangles, _pressure = frames.field(last - 1)
        self.assertEqual(len(now), len(before))
        moved = numpy.abs(now - before).max(axis=1)
        self.assertGreater(float(moved.max()), 3.0)
        # and the tank's are where they were
        out = (now[:, 0] ** 2 + now[:, 2] ** 2) ** 0.5 > TANK - 0.3
        self.assertGreater(int(out.sum()), 50)
        self.assertLess(float(moved[out].max()), 1e-3)
        # the cells inside turn too: as many in each frame, not where they were
        cells, _velocity, _inside = frames.insideOf(last)
        earlier, _velocity, _inside = frames.insideOf(last - 1)
        self.assertEqual(len(cells), len(earlier))
        self.assertGreater(float(numpy.abs(cells - earlier).max()), 3.0)

    def test_through_time_a_rim_a_cell_from_the_tank_is_refused(self):
        """Through time the turning cells slide past the still ones at the
        region's rim, and with one cell between the rim and a wall they
        cannot (sec 14.53: the solver stopped on a division by zero). The
        study is refused before any mesh is made; as a steady flow, whose
        cells stand, it is taken."""
        study, _turning, _onPaddle, _onTank, _deep = stirrerStudy(
            self.doc, self.BACKEND, 0.5, 9.5
        )
        study.Analysis = "Flow in time"
        study.TimeEnd = 0.5
        study.OutputInterval = 0.125
        self.doc.recompute()
        self.assertNotEqual(study.run(), 0)
        self.assertIn("less than two cells lie between a turning region's rim", study.Status)
        self.assertIn("the cells 0.5 mm", study.Status)
        self.assertIn("Use smaller cells", study.Status)
        study.Analysis = "Steady flow"
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)

    def test_through_time_a_paddle_in_a_turbulent_pipe(self):
        """A turning region through time with the eddies modelled (sec
        14.52): a flat paddle turning 6000 times a minute about the axis
        of a pipe whose water goes at 3 m/s (a Reynolds number of 30000).
        Measured on 0.5 mm cells: held back by 1.027e-4 N m in the mean
        from 0.012 s on to 0.05 s, going 2.5% either way; as a steady flow
        by 1.031e-4. Here only its first 6 ms: from 4 ms on by 1.13e-4."""
        import numpy

        study, onPaddle = paddleInAPipe(self.doc, self.BACKEND)
        study.Analysis = "Flow in time"
        study.TimeEnd = 0.006
        study.OutputInterval = 0.002
        self.doc.recompute()
        self.assertEqual(study.buildModel()["Turbulence"], "KOmegaSST")
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertEqual(results["Turbulence"], "KOmegaSST")
        times = numpy.array(results["MonitorTimes"])
        late = times > 0.004
        self.assertGreater(int(late.sum()), 20)
        (held,) = [m["Values"] for m in results["Monitors"] if m["Object"] == onPaddle]
        mean = float(numpy.array(held)[late].mean())
        self.assertLess(mean, -1.0e-4)
        self.assertGreater(mean, -1.25e-4)


def paddleInAPipe(doc, backend):
    """Pipe.py's pipe, 100 mm of it, its water at 3 m/s with the eddies
    modelled; a flat paddle 6 mm square and 1 thick on its axis in a
    turning region 8 mm across. Returns the study and the monitor of the
    torque on the paddle about the axis."""
    from FluidTests.Pipe import pipeStudy

    vector = App.Vector
    study, inlet, _outlet = pipeStudy(doc, 100.0, 3000.0, 1000.0, 1.0e-3)
    study.Turbulence = "k-omega SST"
    study.Resolution = 0.5
    study.Backend = backend
    paddle = doc.addObject("Part::Feature", "Paddle")
    paddle.Shape = Part.makeBox(6, 6, 1, vector(40, -3, -0.5))
    swept = doc.addObject("Part::Feature", "Swept")
    swept.Shape = Part.makeCylinder(4, 10, vector(38, 0, 0), vector(1, 0, 0))
    study.Walls = list(study.Walls) + [paddle]
    turning = FluidPlayback.addTurningRegion(study, swept, 6000.0)
    turning.Density = inlet.Density
    turning.Viscosity = inlet.Viscosity
    onPaddle = FluidPlayback.addTorqueMonitor(study, paddle, vector(1, 0, 0))
    doc.recompute()
    return study, onPaddle
