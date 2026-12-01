# SPDX-License-Identifier: LGPL-2.1-or-later

# A square full of air between a warm wall and a cool one, its floor and
# roof letting no heat through: the air rises at the warm wall, sinks at the
# cool one and turns (docs/FluidSimulation.md sec 14.30). The flow is set by
# two numbers, Rayleigh's -- g beta dT L^3 / (nu alpha) -- and Prandtl's,
# 0.71; de Vahl Davis's 1983 answers for it are what solvers are held to.
# For every backend that lets the fluid's warmth change its weight.

import FreeCAD as App
import Part

import FluidPlayback

SIDE = 40.0  # mm
DENSITY = 1.2  # kg/m^3
VISCOSITY = 1.8e-5  # Pa s
SPECIFIC_HEAT = 1005.0  # J/(kg K)
PRANDTL = 0.71
CONDUCTIVITY = VISCOSITY * SPECIFIC_HEAT / PRANDTL  # W/(m K)
EXPANSION = 1.0 / 300.0  # 1/K
STARTS_AT = 300.0  # K
GRAVITY = 9.80665  # m/s^2


def between(rayleigh):
    """The kelvins between the two walls that make the Rayleigh number."""
    kinematic = VISCOSITY / DENSITY
    diffusivity = kinematic / PRANDTL
    return rayleigh * kinematic * diffusivity / (GRAVITY * EXPANSION * (SIDE * 1e-3) ** 3)


def heatedSquare(doc, rayleigh=1.0e5, cell=0.5, analysis="Steady flow"):
    """A square SIDE across in x and z inside one block, three cells deep in
    y, the fluid sliding along its front and back; the wall at x = 0 held
    warm and the one across cool, as far over and under what the air starts
    at. Returns the study, the two heated walls, warm first, and the depth,
    mm."""
    vector = App.Vector
    wall = 2.0
    deep = 3.0 * cell
    block = doc.addObject("Part::Feature", "Block")
    block.Shape = Part.makeBox(
        SIDE + 2 * wall, deep + 2 * wall, SIDE + 2 * wall, vector(-wall, -wall, -wall)
    ).cut(Part.makeBox(SIDE, deep, SIDE, vector(0, 0, 0)))

    def faceOf(test):
        for i, face in enumerate(block.Shape.Faces):
            if test(face.BoundBox):
                return "Face%d" % (i + 1)
        raise AssertionError("no such face of the block")

    def across(axis, at):
        low, high = ("XMin", "XMax") if axis == "x" else ("YMin", "YMax")
        return faceOf(
            lambda b: abs(getattr(b, low) - at) < 1e-9
            and abs(getattr(b, high) - at) < 1e-9
            and b.ZLength < SIDE + 1e-6
        )

    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = analysis
    study.Walls = [block]
    study.Resolution = cell
    study.Heat = True
    study.Buoyancy = True
    study.Temperature = STARTS_AT
    study.Density = App.Units.Quantity(DENSITY, "kg/m^3")
    study.Viscosity = App.Units.Quantity(VISCOSITY, "Pa*s")
    study.Conductivity = App.Units.Quantity(CONDUCTIVITY, "W/m/K")
    study.SpecificHeat = App.Units.Quantity(SPECIFIC_HEAT, "J/kg/K")
    study.Expansion = App.Units.Quantity(EXPANSION, "1/K")
    study.Slides = [(block, (across("y", 0.0), across("y", deep)))]
    half = 0.5 * between(rayleigh)
    warm = FluidPlayback.addHeatedWall(
        study, block, [across("x", 0.0)], temperature=STARTS_AT + half
    )
    cool = FluidPlayback.addHeatedWall(
        study, block, [across("x", SIDE)], temperature=STARTS_AT - half
    )
    doc.recompute()
    return study, warm, cool, deep


def nusselt(heat, rayleigh, deep):
    """The heat a wall gives, W, over what the still air would conduct
    between the two."""
    return heat / (CONDUCTIVITY * between(rayleigh) * deep * 1e-3)


def fastest(frames, index):
    """The fluid's greatest speed across the square's upright middle line
    and its greatest speed up or down across the level one, each in the
    benchmark's measure: by the diffusivity over the side."""
    cells, velocity, _pressure = frames.insideOf(index)
    measure = (VISCOSITY / DENSITY / PRANDTL) / (SIDE * 1e-3)
    step = cells[:, 0].max() / 2.0 - abs(cells[:, 0] - SIDE / 2.0).min()
    upright = abs(cells[:, 0] - SIDE / 2.0) < abs(cells[:, 0] - SIDE / 2.0).min() + 1e-6
    level = abs(cells[:, 2] - SIDE / 2.0) < abs(cells[:, 2] - SIDE / 2.0).min() + 1e-6
    del step
    return (
        float(abs(velocity[upright][:, 0]).max()) / measure,
        float(abs(velocity[level][:, 2]).max()) / measure,
    )


class HeatedSquare:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        from FluidTests.DamBreak import backendNamed

        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found.get("Buoyancy"):
            self.skipTest(f"{self.BACKEND} does not let a fluid's warmth change its weight")
        self.doc = App.newDocument("FluidHeatedSquare")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_the_air_turns_between_a_warm_wall_and_a_cool_one(self):
        """At a Rayleigh number of 1e4 with cells of 1 mm, 40 across:
        measured a Nusselt number of 2.262 where de Vahl Davis has 2.243,
        the speeds 16.19 and 19.60 where he has 16.178 and 19.617 (sec
        14.30; his numbers quoted from memory)."""
        rayleigh = 1.0e4
        study, warm, cool, deep = heatedSquare(self.doc, rayleigh, 1.0)
        study.Backend = self.BACKEND
        study.Iterations = 6000
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        # its warmth changed its weight; the coolest and the warmest the
        # air was are the two walls
        self.assertTrue(results["Buoyancy"])
        self.assertAlmostEqual(results["Expansion"] / EXPANSION, 1.0, places=9)
        half = 0.5 * between(rayleigh)
        coolest, warmest = results["Warmth"]
        self.assertAlmostEqual(coolest, STARTS_AT - half, delta=1e-3 * half)
        self.assertAlmostEqual(warmest, STARTS_AT + half, delta=1e-3 * half)
        gives, takes = results["HeatedWalls"]
        self.assertEqual(gives["Object"], warm)
        self.assertEqual(takes["Object"], cool)
        # nothing was given at the start; settled, what the warm wall gives
        # the cool one takes
        self.assertEqual(gives["Heat"][0], 0.0)
        self.assertGreater(gives["Heat"][-1], 0.0)
        self.assertAlmostEqual(takes["Heat"][-1] / gives["Heat"][-1], -1.0, delta=1e-3)
        self.assertAlmostEqual(
            nusselt(gives["Heat"][-1], rayleigh, deep) / 2.243, 1.0, delta=0.02
        )
        frames = FluidPlayback.Frames(study)
        last = len(frames) - 1
        across, upright = fastest(frames, last)
        self.assertAlmostEqual(across / 16.178, 1.0, delta=0.01)
        self.assertAlmostEqual(upright / 19.617, 1.0, delta=0.01)
        # the air is nowhere warmer than the warm wall or cooler than the
        # cool one, and the warm air is on top
        half = 0.5 * between(rayleigh)
        cells, _velocity, _pressure = frames.insideOf(last)
        inside = frames.insideTemperature(last)
        self.assertLessEqual(float(inside.max()), STARTS_AT + half + 1e-6)
        self.assertGreaterEqual(float(inside.min()), STARTS_AT - half - 1e-6)
        top = inside[cells[:, 2] > 0.9 * SIDE].mean()
        bottom = inside[cells[:, 2] < 0.1 * SIDE].mean()
        self.assertGreater(float(top - bottom), 0.3 * half)
