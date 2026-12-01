# SPDX-License-Identifier: LGPL-2.1-or-later

# Warm fluid in a pipe that stands against gravity, open at both ends to
# surroundings as warm as the fluid began (docs/FluidSimulation.md sec
# 14.33), for every backend whose fluid's warmth changes its weight: the
# column is lighter than the surroundings beside it by
# density x expansion x kelvins x g x height, the draft -- which is what
# pushing the fluid up it takes less, and what draws the fluid in when
# nothing pushes.

import math

import FreeCAD as App

import FluidPlayback
from FluidTests.DamBreak import backendNamed
from FluidTests.Pipe import RADIUS, pipeStudy

HEIGHT = 100.0  # mm, the pipe's length: it lies along x, gravity against x
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 0.01  # Pa s
SPECIFIC_HEAT = 4000.0  # J/(kg K)
CONDUCTIVITY = 0.6  # W/(m K)
EXPANSION = 6.5e-4  # 1/K
SURROUNDINGS = 300.0  # K
COMES_AT = 310.0  # K
GRAVITY = 9806.65  # mm/s^2
SPEED = 20.0  # mm/s, of the pipe the fluid is pushed along
DRAFT = (
    DENSITY * GRAVITY * 1e-3 * HEIGHT * 1e-3 * EXPANSION * (COMES_AT - SURROUNDINGS)
)  # Pa: 6.374
# What a pipe's flow loses from rest outside it to its end, over the
# friction of a flow with its shape: 2.33 times the flow's mean pressure of
# motion (the figure quoted from memory, between 2.24 and 2.33 in what is
# published)
ENTRY = 2.33


def chimney(doc, backend, comesAt, speed=None):
    """The pipe of Pipe.py standing against gravity: the fluid comes in at
    its foot at that temperature -- at that speed, or drawn in at the
    surroundings' pressure -- and leaves at its top at the surroundings'.
    Returns the study."""
    study, inlet, _outlet = pipeStudy(doc, HEIGHT, SPEED, DENSITY, VISCOSITY)
    if speed is None:
        inlet.Given = "Pressure"
        inlet.Pressure = App.Units.Quantity(0.0, "Pa")
    else:
        inlet.Velocity = App.Units.Quantity(speed, "mm/s")
    inlet.Temperature = comesAt
    study.Backend = backend
    study.Resolution = 1.0
    study.Iterations = 3000
    study.Heat = True
    study.Buoyancy = True
    study.Gravity = App.Vector(-GRAVITY, 0, 0)
    study.Temperature = SURROUNDINGS
    study.SpecificHeat = App.Units.Quantity(SPECIFIC_HEAT, "J/kg/K")
    study.Conductivity = App.Units.Quantity(CONDUCTIVITY, "W/m/K")
    study.Expansion = App.Units.Quantity(EXPANSION, "1/K")
    doc.recompute()
    return study


def drawnSpeed():
    """The mean speed the draft makes, mm/s: where the friction of the
    pipe's flow, 32 viscosity speed height / diameter^2, and what its
    entry loses are the draft."""
    wide = 2.0 * RADIUS * 1e-3
    friction = 32.0 * VISCOSITY * HEIGHT * 1e-3 / wide**2
    entry = 0.5 * ENTRY * DENSITY
    return 1e3 * (-friction + math.sqrt(friction**2 + 4.0 * entry * DRAFT)) / (2.0 * entry)


class Chimney:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found.get("Buoyancy"):
            self.skipTest(f"{self.BACKEND} runs no steady flow moved by its warmth")
        self.docs = []

    def tearDown(self):
        for doc in getattr(self, "docs", []):
            App.closeDocument(doc.Name)

    def ran(self, comesAt, speed=None):
        doc = App.newDocument("FluidChimney")
        self.docs.append(doc)
        study = chimney(doc, self.BACKEND, comesAt, speed)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        into, out = results["Openings"]
        return into, out

    def test_a_warm_column_takes_less_to_push(self):
        """Measured: 6.8016 Pa at the foot as warm as the surroundings,
        0.4273 Pa warm -- 6.37430 less, the draft being 6.37432."""
        coolIn, coolOut = self.ran(SURROUNDINGS, SPEED)
        warmIn, warmOut = self.ran(COMES_AT, SPEED)
        self.assertAlmostEqual(DRAFT, 6.37432, delta=1e-5)
        # the pressures are over the surroundings' at the same height: the
        # top's is what it is held at, whatever the fluid's warmth
        self.assertAlmostEqual(coolOut["Pressure"][-1], 0.0, delta=1e-9)
        self.assertAlmostEqual(warmOut["Pressure"][-1], 0.0, delta=1e-9)
        self.assertAlmostEqual(warmOut["Temperature"][-1], COMES_AT, delta=1e-6)
        self.assertAlmostEqual(coolIn["Flow"][-1], warmIn["Flow"][-1], delta=1e-12)
        self.assertGreater(coolIn["Pressure"][-1], 6.0)
        self.assertAlmostEqual(
            coolIn["Pressure"][-1] - warmIn["Pressure"][-1], DRAFT, delta=1e-3 * DRAFT
        )

    def test_the_draft_alone_draws_the_fluid_in(self):
        """Measured 18.72 mm/s on these cells (18.69 on cells half the
        size), the pipe-flow formula giving 18.65."""
        into, out = self.ran(COMES_AT)
        self.assertAlmostEqual(out["Pressure"][-1], 0.0, delta=1e-9)
        self.assertAlmostEqual(into["Flow"][-1], out["Flow"][-1], delta=1e-6 * out["Flow"][-1])
        # over the area the cells give the pipe: the same pipe pushed at
        # SPEED carries 1.56715e-06 m^3/s
        area = 1.56715e-06 / (SPEED * 1e-3)
        speed = 1e3 * out["Flow"][-1] / area
        self.assertAlmostEqual(drawnSpeed(), 18.65, delta=0.01)
        self.assertAlmostEqual(speed, drawnSpeed(), delta=0.01 * drawnSpeed())
        # the fluid at the foot is still outside and moving inside: its
        # pressure there under the surroundings' by its motion's
        self.assertLess(into["Pressure"][-1], -0.15)
        self.assertGreater(into["Pressure"][-1], -0.25)
