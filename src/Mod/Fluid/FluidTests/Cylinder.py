# SPDX-License-Identifier: LGPL-2.1-or-later

# A cylinder across a free stream in a plane (docs/FluidSimulation.md sec
# 14.22), for every backend that runs a steady flow and reports the force
# on a part: its drag at a Reynolds number of 20, where the flow is steady,
# against Dennis and Chang's 2.045 (J. Fluid Mech. 42, 1970; second-hand, as
# other papers' tables quote it: the paper itself was not read).

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed

DIAMETER = 10.0  # mm
LENGTH = 6.0  # mm: three of the cells far off
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 1.0e-3  # Pa s
DENNIS_CHANG = {20.0: 2.045, 40.0: 1.522}


def cylinderStudy(doc, reynolds, cell, analysis="Steady flow", wake=0.0, wakeCell=0.0):
    """A cylinder DIAMETER across, its axis along y, in a stream along x at
    that Reynolds number, the flow in the plane across the axis; its cells
    'cell' mm, and those of its wake 'wakeCell' for 'wake' diameters
    downstream; monitors of its drag and of the force across the stream.
    Returns the study, the stream's speed (mm/s) and the two monitors."""
    rod = doc.addObject("Part::Feature", "Rod")
    rod.Shape = Part.makeCylinder(DIAMETER / 2.0, LENGTH, App.Vector(0, 0, 0), App.Vector(0, 1, 0))
    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = analysis
    study.Walls = [rod]
    study.Resolution = cell
    speed = reynolds * VISCOSITY / DENSITY / (DIAMETER * 1e-3) * 1000.0
    stream = FluidPlayback.addFreeStream(study, speed, flat="Y")
    stream.Density = App.Units.Quantity(DENSITY, "kg/m^3")
    stream.Viscosity = App.Units.Quantity(VISCOSITY, "Pa*s")
    stream.FarCell = 2.0
    stream.Wake = wake
    stream.WakeCell = wakeCell
    drag = FluidPlayback.addForceMonitor(study, rod, App.Vector(1, 0, 0))
    lift = FluidPlayback.addForceMonitor(study, rod, App.Vector(0, 0, 1))
    doc.recompute()
    return study, speed, drag, lift


class Cylinder:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found["Forces"]:
            self.skipTest(f"{self.BACKEND} runs no steady flow with forces")
        self.doc = App.newDocument("FluidCylinder")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_a_cylinders_drag_is_dennis_and_changs(self):
        """Reynolds 20, cells of 0.5 mm at the cylinder and 2 mm far off,
        the box 20 diameters upstream and to the sides: within 3% of 2.045.
        Measured 2.058 (sec 14.22); with the box 5 diameters off, 2.36."""
        study, _speed, drag, lift = cylinderStudy(self.doc, 20.0, 0.5)
        study.Backend = self.BACKEND
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        monitors = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        self.assertAlmostEqual(
            monitors[drag]["Coefficients"][-1] / DENNIS_CHANG[20.0], 1.0, delta=0.03
        )
        # a steady flow about a round cylinder pushes it to neither side
        self.assertLess(abs(monitors[lift]["Coefficients"][-1]), 0.01)
        self.assertAlmostEqual(results["Reynolds"] / 20.0, 1.0, delta=1e-6)
        self.assertEqual(FluidPlayback.doubts(results), [])

    def test_a_cylinders_wake_has_finer_cells(self):
        """The wake kept at 1 mm for 5 diameters: between 2 and 5 diameters
        downstream and 8 mm to each side there are the cells of 1 mm that
        fill it, where cells of 2 mm would be an eighth as many; the drag is
        what it was (sec 14.23)."""
        study, _speed, drag, _lift = cylinderStudy(self.doc, 20.0, 0.5, wake=5.0, wakeCell=1.0)
        study.Backend = self.BACKEND
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        frames = FluidPlayback.Frames(study)
        points = frames.insideOf(frames.inside[-1])[0]
        there = (points[:, 0] > 20.0) & (points[:, 0] < 50.0) & (abs(points[:, 2]) < 8.0)
        # five layers through the box's 6 mm: the cells at its two flat faces
        # are half as thick again as the rest (sec 14.13)
        self.assertAlmostEqual(int(there.sum()) / (30.0 * 16.0 * 5.0), 1.0, delta=0.05)
        monitors = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        self.assertAlmostEqual(
            monitors[drag]["Coefficients"][-1] / DENNIS_CHANG[20.0], 1.0, delta=0.03
        )

    def test_a_run_goes_on_until_its_flow_is_at_rest(self):
        """Reynolds 20 through time from rest, given 5 s and 200 at most
        (sec 14.26): at 5 s the drag coefficient is 2.72 and falling, and
        the run goes on, to 99.5 s when measured, the drag then 2.079. Given
        12 s at most it ends there."""
        if not backendNamed(self.BACKEND)["Unsteady"]:
            self.skipTest(f"{self.BACKEND} runs no flow through time")
        study, _speed, drag, _lift = cylinderStudy(self.doc, 20.0, 0.5, "Flow in time")
        study.Backend = self.BACKEND
        study.TimeEnd = 5.0
        study.TimeMost = 200.0
        study.OutputInterval = 0.5
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        ended = results["MonitorTimes"][-1]
        self.assertGreater(ended, 40.0)
        self.assertLess(ended, 160.0)
        # the frames go on with it, the last where it ended
        self.assertAlmostEqual(results["Times"][-1], ended, delta=1e-6)
        monitors = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        self.assertAlmostEqual(
            monitors[drag]["Coefficients"][-1] / DENNIS_CHANG[20.0], 1.0, delta=0.03
        )
        self.assertEqual(FluidPlayback.doubts(results), [])

        study.TimeMost = 12.0
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertAlmostEqual(results["MonitorTimes"][-1], 12.0, delta=1e-6)

    def test_a_cylinders_drag_in_a_leaning_stream(self):
        """The stream 30 degrees up from x: a round cylinder's drag along
        the stream is what it is in a stream along x, and nothing pushes it
        across. Measured 2.071 and 0.005, 2.058 and -0.002 along x (sec
        14.25)."""
        import math

        study, _speed, drag, lift = cylinderStudy(self.doc, 20.0, 0.5)
        (stream,) = [obj for obj in study.Group if obj.isDerivedFrom("Fluid::FreeStream")]
        lean = math.radians(30.0)
        stream.Direction = App.Vector(math.cos(lean), 0, math.sin(lean))
        drag.Direction = App.Vector(math.cos(lean), 0, math.sin(lean))
        lift.Direction = App.Vector(-math.sin(lean), 0, math.cos(lean))
        study.Backend = self.BACKEND
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        monitors = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        self.assertAlmostEqual(
            monitors[drag]["Coefficients"][-1] / DENNIS_CHANG[20.0], 1.0, delta=0.03
        )
        self.assertLess(abs(monitors[lift]["Coefficients"][-1]), 0.02)
        # what comes in by the two faces leaves by the other two
        frames = FluidPlayback.Frames(study)
        flows = [flow for (_obj, _kind, _pressure, flow) in frames.openingsAt(len(frames) - 1)]
        self.assertEqual(len(flows), 4)
        self.assertAlmostEqual(sum(flows[2:]) / sum(flows[:2]), 1.0, delta=1e-3)
        self.assertEqual(FluidPlayback.doubts(results), [])
