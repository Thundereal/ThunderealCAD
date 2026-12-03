# SPDX-License-Identifier: LGPL-2.1-or-later

# The heat a pipe's wall gives a steady flow along it
# (docs/FluidSimulation.md sec 14.27), for every backend that follows the
# fluid's heat: where the flow and its temperature have taken their shape,
# the Nusselt number of a wall held at one temperature is 3.657, and under
# a wall giving the same heat all along the fluid's mixed temperature is
# 7/24 q R / k over the axis's -- which is a Nusselt number of 48/11, 4.364.

import math

import FreeCAD as App

import FluidPlayback
from FluidTests.DamBreak import backendNamed
from FluidTests.Pipe import RADIUS, SPEED, pipeStudy

LENGTH = 200.0  # mm
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 0.01  # Pa s: a Reynolds number of 100
SPECIFIC_HEAT = 4000.0  # J/(kg K)
CONDUCTIVITY = 40.0  # W/(m K): a Prandtl number of 1
COMES_AT = 300.0  # K
# on the axis, past where the temperature has its shape (some 5 diameters
# at this Reynolds and Prandtl number)
PLACES = (120.0, 140.0, 160.0, 180.0)  # mm


def heatedPipe(doc, backend):
    """The pipe of Pipe.py 200 mm long with the fluid's heat followed:
    the study, its tube, the names of the tube's inner faces and a
    temperature monitor at each of PLACES."""
    study, inlet, _outlet = pipeStudy(doc, length=LENGTH, viscosity=VISCOSITY)
    study.Backend = backend
    study.Resolution = 0.5
    study.Heat = True
    study.Temperature = COMES_AT
    study.Conductivity = App.Units.Quantity(CONDUCTIVITY, "W/m/K")
    study.SpecificHeat = App.Units.Quantity(SPECIFIC_HEAT, "J/kg/K")
    inlet.Temperature = COMES_AT
    tube = doc.getObject("Tube")
    inner = [
        "Face%d" % (i + 1)
        for i, face in enumerate(tube.Shape.Faces)
        if face.Surface.TypeId == "Part::GeomCylinder"
        and abs(face.Surface.Radius - RADIUS) < 1e-6
    ]
    monitors = [
        FluidPlayback.addMonitor(study, "Temperature", App.Vector(x, 0, 0)) for x in PLACES
    ]
    return study, tube, inner, monitors


class HeatedPipe:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found["Heat"]:
            self.skipTest(f"{self.BACKEND} follows no heat in a steady flow")
        self.doc = App.newDocument("FluidHeatedPipe")
        self.study, self.tube, self.inner, self.monitors = heatedPipe(self.doc, self.BACKEND)

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def ran(self):
        self.doc.recompute()
        self.assertEqual(self.study.run(), 0, self.study.Status)
        results = self.study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        found = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        for monitor in self.monitors:
            self.assertEqual(found[monitor]["Unit"], "K")
            self.assertEqual(found[monitor]["Kind"], "Temperature")
        into, out = results["Openings"]
        return results, [found[monitor]["Values"][-1] for monitor in self.monitors], into, out

    def test_a_wall_held_at_a_temperature(self):
        """Measured 3.665 between each two of the places (sec 14.27)."""
        held = 310.0
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=held)
        _results, axis, into, out = self.ran()
        self.assertAlmostEqual(into["Temperature"][-1], COMES_AT, delta=1e-6)
        # the fluid warms towards the wall and does not pass it
        self.assertGreater(out["Temperature"][-1], axis[-1])
        self.assertLess(out["Temperature"][-1], held)
        # What the wall's temperature is over the fluid's falls along the
        # pipe by the Nusselt number: d ln(theta) / dx = -Nu pi alpha / Q
        diffusivity = self.study.buildModel()["Diffusivity"]
        self.assertAlmostEqual(
            diffusivity / (CONDUCTIVITY / DENSITY / SPECIFIC_HEAT), 1.0, delta=1e-9
        )
        # the temperature is kept with the frames: on the faces the fluid
        # touches, the heated wall's at what it is held at and the inlet's
        # at what comes in; and of the fluid inside, between the two
        self.assertTrue(_results["Heat"])
        frames = FluidPlayback.Frames(self.study)
        self.assertTrue(frames.heat)
        last = len(frames) - 1
        points, _triangles, _pressure = frames.field(last)
        warmth = frames.temperatures(last)
        self.assertEqual(len(warmth), len(points))
        radius = (points[:, 1] ** 2 + points[:, 2] ** 2) ** 0.5
        ring = warmth[(radius > RADIUS - 0.05) & (points[:, 0] > 1.0) & (points[:, 0] < LENGTH - 1.0)]
        self.assertGreater(len(ring), 100)
        self.assertAlmostEqual(float(ring.min()), held, delta=0.01)
        self.assertAlmostEqual(float(ring.max()), held, delta=0.01)
        self.assertAlmostEqual(float(warmth.min()), COMES_AT, delta=0.01)
        cells, _velocity, _inside = frames.insideOf(last)
        inside = frames.insideTemperature(last)
        self.assertEqual(len(inside), len(cells))
        # (measured 0.011 K under at the least, of the 10 K between them;
        # with a convection scheme that is not limited, 0.24 K)
        self.assertGreaterEqual(float(inside.min()), COMES_AT - 0.05)
        self.assertLessEqual(float(inside.max()), held + 0.05)
        # a cut along the pipe has it too, and on the axis what the monitors have
        cut = frames.section(last, App.Vector(100, 0, 0), App.Vector(0, 1, 0))
        self.assertEqual(len(cut.temperature), len(cut))
        for x, centre in zip(PLACES, axis):
            near = (abs(cut.points[:, 0] - x) < 0.6) & (abs(cut.points[:, 2]) < 0.6)
            self.assertGreater(int(near.sum()), 0)
            self.assertAlmostEqual(float(cut.temperature[near].mean()), centre, delta=0.05)
        self.assertEqual(frames.openingsWarmth(last), [into["Temperature"][-1], out["Temperature"][-1]])
        flow = out["Flow"][-1]
        # what the wall gives the fluid is what the fluid leaves with
        (given,) = _results["HeatedWalls"]
        self.assertEqual(frames.wallsHeat(last), [(given["Object"].Label, given["Heat"][-1])])
        left = DENSITY * SPECIFIC_HEAT * flow * (out["Temperature"][-1] - COMES_AT)
        self.assertGreater(left, 0.0)
        # (measured 1.9% over with cells of 0.5 mm, sec 14.29)
        self.assertAlmostEqual(given["Heat"][-1] / left, 1.0, delta=0.03)
        for k in range(len(PLACES) - 1):
            fall = math.log((held - axis[k + 1]) / (held - axis[k]))
            nusselt = -flow / (math.pi * diffusivity) * fall / ((PLACES[k + 1] - PLACES[k]) * 1e-3)
            self.assertAlmostEqual(nusselt / 3.657, 1.0, delta=0.01)

    def test_the_force_on_the_heated_wall(self):
        """The tube held at a temperature and its drag asked: the flow's
        weight is left alone, so the drag is the pipe's of Pipe.py, by
        the pressure the fluid loses less what its motion takes."""
        held = 310.0
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=held)
        along = FluidPlayback.addForceMonitor(self.study, self.tube, App.Vector(1, 0, 0))
        across = FluidPlayback.addForceMonitor(self.study, self.tube, App.Vector(0, 0, 1))
        results, _axis, into, out = self.ran()
        found = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        self.assertEqual((found[along]["Kind"], found[along]["Unit"]), ("Force", "N"))
        face = math.pi * (RADIUS * 1e-3) ** 2
        lost = (into["Pressure"][-1] - out["Pressure"][-1]) * face
        taken = DENSITY * (SPEED * 1e-3) ** 2 * face / 3.0
        drag = found[along]["Values"][-1]
        self.assertAlmostEqual(drag / (lost - taken), 1.0, delta=0.015)
        self.assertLess(abs(found[across]["Values"][-1]), 1e-4 * drag)
        # and the wall's heat is had as without the force
        (given,) = results["HeatedWalls"]
        left = DENSITY * SPECIFIC_HEAT * out["Flow"][-1] * (out["Temperature"][-1] - COMES_AT)
        self.assertAlmostEqual(given["Heat"][-1] / left, 1.0, delta=0.03)

    def test_a_wall_giving_heat(self):
        """Measured within 0.7% at each place, the heat that leaves with
        the fluid 0.1% under what the wall gives (sec 14.27)."""
        flux = 50.0  # W/m^2
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, heatFlux=flux)
        model = self.study.buildModel()
        (wall,) = model["HeatedWalls"]
        self.assertEqual(wall["Given"], "Heat flux")
        self.assertAlmostEqual(wall["HeatFlux"], flux, delta=1e-9)
        # the pipe's inner face, as its flat pieces have it
        area = wall["Area"]
        self.assertAlmostEqual(
            area / (2.0 * math.pi * RADIUS * LENGTH * 1e-6), 1.0, delta=0.005
        )
        _results, axis, into, out = self.ran()
        flow = out["Flow"][-1]
        carries = DENSITY * SPECIFIC_HEAT * flow  # W/K
        # all the wall gives leaves with the fluid
        left = carries * (out["Temperature"][-1] - into["Temperature"][-1])
        self.assertAlmostEqual(left / (flux * area), 1.0, delta=0.01)
        # and the wall is found to give what it was told to
        (given,) = _results["HeatedWalls"]
        self.assertAlmostEqual(given["Heat"][-1] / (flux * area), 1.0, delta=0.01)
        # the fluid's mixed temperature at a place, by the heat given up to
        # it, is over the axis's by 7/24 q R / k
        over = 7.0 / 24.0 * flux * RADIUS * 1e-3 / CONDUCTIVITY
        for x, centre in zip(PLACES, axis):
            mixed = COMES_AT + flux * area * (x / LENGTH) / carries
            self.assertAlmostEqual((mixed - centre) / over, 1.0, delta=0.03)


# A turbulent flow's heat (sec 14.32): water at 3 m/s, a Reynolds number of
# 30000 as in Pipe.py's turbulent pipe, 30 widths long.
FAST = 3.0  # m/s
LONG = 300.0  # mm
WATER_VISCOSITY = 1.0e-3  # Pa s
WATER_HEAT = 4182.0  # J/(kg K)
WATER_CONDUCTIVITY = 0.6  # W/(m K): a Prandtl number of 6.97


def gnielinski(reynolds, prandtl):
    """The Nusselt number of a long smooth pipe's turbulent flow by
    Gnielinski's formula, with Petukhov's friction factor (both written
    from memory, sec 14.32)."""
    friction = (0.79 * math.log(reynolds) - 1.64) ** -2
    return (
        friction / 8.0 * (reynolds - 1000.0) * prandtl
        / (1.0 + 12.7 * math.sqrt(friction / 8.0) * (prandtl ** (2.0 / 3.0) - 1.0))
    )


def turbulentHeatedPipe(doc, backend, conductivity=WATER_CONDUCTIVITY):
    """Pipe.py's turbulent pipe with the fluid's heat followed: the study,
    its tube and the names of the tube's inner faces."""
    study, inlet, _outlet = pipeStudy(doc, LONG, FAST * 1000.0, DENSITY, WATER_VISCOSITY)
    study.Backend = backend
    study.Turbulence = "k-omega SST"
    study.Resolution = 1.0
    study.Heat = True
    study.Temperature = COMES_AT
    study.Conductivity = App.Units.Quantity(conductivity, "W/m/K")
    study.SpecificHeat = App.Units.Quantity(WATER_HEAT, "J/kg/K")
    inlet.Temperature = COMES_AT
    tube = doc.getObject("Tube")
    inner = [
        "Face%d" % (i + 1)
        for i, face in enumerate(tube.Shape.Faces)
        if face.Surface.TypeId == "Part::GeomCylinder"
        and abs(face.Surface.Radius - RADIUS) < 1e-6
    ]
    return study, tube, inner


class TurbulentHeatedPipe:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found["Heat"]:
            self.skipTest(f"{self.BACKEND} follows no heat in a steady flow")
        self.doc = App.newDocument("FluidTurbulentHeatedPipe")
        self.study, self.tube, self.inner = turbulentHeatedPipe(self.doc, self.BACKEND)

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def ran(self):
        self.doc.recompute()
        model = self.study.buildModel()
        self.assertEqual(model["Turbulence"], "KOmegaSST")
        self.assertTrue(model["Heat"])
        self.assertEqual(self.study.run(), 0, self.study.Status)
        results = self.study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(results["Turbulence"], "KOmegaSST")
        self.assertTrue(results["Heat"])
        self.assertFalse(results["Buoyancy"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        # it settled by the temperature too
        fields, _marks, _rows = FluidPlayback.residualsOf(results["Residuals"])
        self.assertEqual(fields, ["U", "p_rgh", "k", "omega", "T"])
        into, out = results["Openings"]
        self.assertAlmostEqual(into["Temperature"][-1], COMES_AT, delta=1e-6)
        (given,) = results["HeatedWalls"]
        carries = DENSITY * WATER_HEAT * out["Flow"][-1]  # W/K
        return model, results, given["Heat"][-1], carries, out["Temperature"][-1]

    def test_a_wall_held_at_a_temperature(self):
        """Measured (sec 14.32): the wall gives 0.03% under what the fluid
        leaves with; the Nusselt number over the whole pipe 211, where
        Gnielinski's formula has 212 for a long pipe."""
        held = 310.0
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=held)
        model, results, given, carries, leaves = self.ran()
        self.assertGreater(leaves, COMES_AT + 0.5)
        self.assertLess(leaves, held)
        # what the wall gives the fluid is what the fluid leaves with
        self.assertAlmostEqual(given / (carries * (leaves - COMES_AT)), 1.0, delta=0.005)
        # the Nusselt number over the pipe, by how far the fluid has come
        # towards the wall's temperature: ln(theta in / theta out) =
        # Nu pi alpha L / Q
        diffusivity = model["Diffusivity"]
        flow = carries / (DENSITY * WATER_HEAT)
        nusselt = (
            flow / (math.pi * diffusivity * LONG * 1e-3)
            * math.log((held - COMES_AT) / (held - leaves))
        )
        reynolds = results["Reynolds"]
        prandtl = WATER_VISCOSITY / DENSITY / diffusivity
        self.assertAlmostEqual(prandtl, 6.97, delta=0.01)
        self.assertAlmostEqual(nusselt / gnielinski(reynolds, prandtl), 1.0, delta=0.03)
        # in layers it would be 3.66
        self.assertGreater(nusselt, 100.0)
        # the pressure it is shown with is the plain one: what the pipe
        # loses, as Pipe.py's turbulent pipe has it
        self.assertGreater(results["Openings"][0]["Pressure"][-1], 1000.0)

    def test_through_time_the_wall_gives_what_it_gives_steady(self):
        """Through time with the eddies modelled (sec 14.52) the fluid's
        heat is followed by the same solver's kind. Measured, from the
        fluid at rest at 300 K: after 0.2 s the wall gives 1122.4 W, the
        steady study's 1122.3 W, and the fluid leaves with what it gives
        to 0.003%."""
        held = 310.0
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=held)
        self.study.Analysis = "Flow in time"
        self.study.TimeEnd = 0.2
        self.study.OutputInterval = 0.02
        self.doc.recompute()
        model = self.study.buildModel()
        self.assertEqual(model["Turbulence"], "KOmegaSST")
        self.assertTrue(model["Heat"])
        self.assertEqual(self.study.run(), 0, self.study.Status)
        results = self.study.getResults()
        self.assertEqual(results["Turbulence"], "KOmegaSST")
        self.assertEqual(FluidPlayback.doubts(results), [])
        _into, out = results["Openings"]
        (given,) = results["HeatedWalls"]
        heat = given["Heat"]
        # it has come to rest: the last tenth of the time changes nothing
        self.assertAlmostEqual(heat[-2] / heat[-1], 1.0, delta=1e-3)
        leaves = out["Temperature"][-1]
        flow = out["Flow"][-1]
        self.assertAlmostEqual(
            heat[-1] / (DENSITY * WATER_HEAT * flow * (leaves - COMES_AT)), 1.0, delta=0.005
        )
        diffusivity = model["Diffusivity"]
        nusselt = (
            flow / (math.pi * diffusivity * LONG * 1e-3)
            * math.log((held - COMES_AT) / (held - leaves))
        )
        prandtl = WATER_VISCOSITY / DENSITY / diffusivity
        self.assertAlmostEqual(
            nusselt / gnielinski(results["Reynolds"], prandtl), 1.0, delta=0.03
        )

    def test_a_wall_giving_heat(self):
        """Measured (sec 14.32): the wall found giving what it was told to
        the last figure kept, the fluid leaving with 0.06% less."""
        flux = 20000.0  # W/m^2
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, heatFlux=flux)
        model, _results, given, carries, leaves = self.ran()
        (wall,) = model["HeatedWalls"]
        told = flux * wall["Area"]
        self.assertAlmostEqual(given / told, 1.0, delta=0.01)
        self.assertAlmostEqual(carries * (leaves - COMES_AT) / told, 1.0, delta=0.01)
