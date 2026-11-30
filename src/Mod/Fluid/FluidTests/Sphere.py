# SPDX-License-Identifier: LGPL-2.1-or-later

# A sphere in a free stream (docs/FluidSimulation.md sec 14.20), for every
# backend that runs a steady flow and reports the force on a part: its drag
# against Schiller and Naumann's, Cd = 24 / Re (1 + 0.15 Re^0.687).

import math

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed

DIAMETER = 10.0  # mm
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 1.0e-3  # Pa s


def sphereStudy(doc, reynolds, cell):
    """A ball DIAMETER across at the origin in a stream along x at that
    Reynolds number, its cells 'cell' mm, a monitor of its drag. Returns
    the study, the stream's speed (mm/s) and the monitor."""
    ball = doc.addObject("Part::Feature", "Ball")
    ball.Shape = Part.makeSphere(DIAMETER / 2.0)
    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Walls = [ball]
    study.Resolution = cell
    speed = reynolds * VISCOSITY / DENSITY / (DIAMETER * 1e-3) * 1000.0
    stream = FluidPlayback.addFreeStream(study, speed)
    stream.Density = App.Units.Quantity(DENSITY, "kg/m^3")
    stream.Viscosity = App.Units.Quantity(VISCOSITY, "Pa*s")
    drag = FluidPlayback.addForceMonitor(study, ball, App.Vector(1, 0, 0))
    doc.recompute()
    return study, speed, drag


def dragOf(force, speed):
    """The drag coefficient of a force (N) on the ball at that speed (mm/s)."""
    u = speed * 1e-3
    return 2.0 * force / (DENSITY * u * u * math.pi * (DIAMETER * 1e-3 / 2.0) ** 2)


def schillerNaumann(reynolds):
    return 24.0 / reynolds * (1.0 + 0.15 * reynolds**0.687)


class Sphere:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found["Forces"]:
            self.skipTest(f"{self.BACKEND} runs no steady flow with forces")
        self.doc = App.newDocument("FluidSphere")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_a_spheres_drag_is_schiller_and_naumanns(self):
        """Reynolds 100, cells of 0.5 mm at the ball and 4 mm far off:
        within 5% of Schiller and Naumann's 1.09. Measured 1.119, 2.5%
        over (sec 14.20); their fit is itself within some 5% of the
        measurements it was made from."""
        study, speed, drag = sphereStudy(self.doc, 100.0, 0.5)
        study.Backend = self.BACKEND
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        force = {monitor["Object"]: monitor for monitor in results["Monitors"]}[drag]
        found = dragOf(force["Values"][-1], speed)
        self.assertAlmostEqual(found / schillerNaumann(100.0), 1.0, delta=0.05)
        # the study's own coefficient is that: over the ball's round shadow
        self.assertAlmostEqual(force["Coefficients"][-1] / found, 1.0, delta=2e-3)
        self.assertEqual(len(force["Coefficients"]), len(force["Values"]))
        row = FluidPlayback.Frames(study).monitorsAt(results["Frames"] - 1)[1]
        self.assertEqual((row[1], row[3]), ("Coefficient", ""))
        self.assertAlmostEqual(row[2], force["Coefficients"][-1], delta=1e-12)
        # the stream comes in over the box's whole face and leaves so
        into, out = results["Openings"]
        across = (2 * 5 + 1) * DIAMETER * 1e-3
        self.assertAlmostEqual(into["Flow"][-1] / (speed * 1e-3 * across**2), 1.0, delta=1e-3)
        self.assertAlmostEqual(out["Flow"][-1] / into["Flow"][-1], 1.0, delta=1e-4)
        # the Reynolds number kept is the stream's over the ball
        self.assertAlmostEqual(results["Reynolds"] / 100.0, 1.0, delta=1e-6)
        self.assertEqual(FluidPlayback.doubts(results), [])
