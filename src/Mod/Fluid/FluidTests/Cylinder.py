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


def cylinderStudy(doc, reynolds, cell, analysis="Steady flow"):
    """A cylinder DIAMETER across, its axis along y, in a stream along x at
    that Reynolds number, the flow in the plane across the axis; its cells
    'cell' mm; monitors of its drag and of the force across the stream.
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
