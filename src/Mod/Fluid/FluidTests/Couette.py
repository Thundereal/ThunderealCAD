# SPDX-License-Identifier: LGPL-2.1-or-later

# The flow between a shaft that turns and the still bore around it
# (docs/FluidSimulation.md sec 14.34), for every backend that runs a steady
# flow: Couette's closed form, the fluid going round at A r + B / r with
# A = -w R1^2 / (R2^2 - R1^2) and B = w R1^2 R2^2 / (R2^2 - R1^2).

import math

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed

SHAFT = 5.0  # mm, its radius
BORE = 10.0  # mm, its radius
REVOLUTIONS = 60.0  # a minute
DENSITY = 1000.0  # kg/m^3
VISCOSITY = 0.01  # Pa s: a Reynolds number of 16 by the shaft's rim and radius


def couetteStudy(doc, backend, cell=0.5, region=None):
    """A shaft along y in a bore, three cells deep in y, the fluid sliding
    along the bore's two ends; the shaft's round face turning. Returns the
    study, the turning wall and the depth, mm. With a region (its radius,
    mm) the shaft's face is left a plain wall and the fluid out to that
    radius is a turning region instead, which the shaft then turns with
    (sec 14.36); the region is returned in the wall's place."""
    vector = App.Vector
    along = vector(0, 1, 0)
    wall = 2.0
    deep = 3.0 * cell
    block = doc.addObject("Part::Feature", "Block")
    block.Shape = Part.makeBox(
        2 * (BORE + wall),
        deep + 2 * wall,
        2 * (BORE + wall),
        vector(-BORE - wall, -wall, -BORE - wall),
    ).cut(Part.makeCylinder(BORE, deep, vector(0, 0, 0), along))
    shaft = doc.addObject("Part::Feature", "Shaft")
    shaft.Shape = Part.makeCylinder(SHAFT, deep, vector(0, 0, 0), along)

    def ends():
        for i, face in enumerate(block.Shape.Faces):
            box = face.BoundBox
            if (
                face.Surface.TypeId == "Part::GeomPlane"
                and box.YLength < 1e-9
                and box.XLength < 2 * BORE + 1e-6
            ):
                yield "Face%d" % (i + 1)

    round_ = [
        "Face%d" % (i + 1)
        for i, face in enumerate(shaft.Shape.Faces)
        if face.Surface.TypeId == "Part::GeomCylinder"
    ]
    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Backend = backend
    study.Walls = [block, shaft]
    study.Resolution = cell
    study.Slides = [(block, tuple(ends()))]
    if region is None:
        turning = FluidPlayback.addTurningWall(study, shaft, round_[0], REVOLUTIONS)
    else:
        swept = doc.addObject("Part::Feature", "Swept")
        swept.Shape = Part.makeCylinder(region, deep, vector(0, 0, 0), along)
        turning = FluidPlayback.addTurningRegion(study, swept, REVOLUTIONS)
    turning.Density = App.Units.Quantity(DENSITY, "kg/m^3")
    turning.Viscosity = App.Units.Quantity(VISCOSITY, "Pa*s")
    doc.recompute()
    return study, turning, deep


def goesRound(radius):
    """How fast the fluid goes round at that radius (mm), mm/s, the way
    the shaft turns."""
    rate = REVOLUTIONS * 2.0 * math.pi / 60.0
    between = BORE**2 - SHAFT**2
    return rate * SHAFT**2 * (BORE**2 / radius - radius) / between


def offCouette(frames, index):
    """The cells' speed round the axis against the closed form: the mean
    and the largest of what they are off by, over the shaft's rim speed;
    and the largest speed along the radius, over the same."""
    import numpy

    points, velocity, _pressure = frames.insideOf(index)
    points = points.astype(numpy.float64)
    velocity = velocity.astype(numpy.float64) * 1e3  # mm/s
    radius = numpy.hypot(points[:, 0], points[:, 2])
    # right-handed about +y: at +z the fluid goes along +x
    round_ = (velocity[:, 0] * points[:, 2] - velocity[:, 2] * points[:, 0]) / radius
    outwards = (velocity[:, 0] * points[:, 0] + velocity[:, 2] * points[:, 2]) / radius
    rim = goesRound(SHAFT)
    off = numpy.abs(round_ - goesRound(radius)) / rim
    return float(off.mean()), float(off.max()), float(numpy.abs(outwards).max() / rim), len(points)


class Couette:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"]:
            self.skipTest(f"{self.BACKEND} runs no steady flow")
        self.doc = App.newDocument("FluidCouette")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_the_fluid_goes_round_as_couettes(self):
        """Measured on 0.5 mm cells: off by 0.64% of the shaft's rim speed
        in the mean and 2.2% at the worst cell; 2.2% of it at the most
        along the radius (2.0%, 5.7% and 4.7% on 1 mm; 0.25%, 0.92% and
        1.6% on 0.25 mm)."""
        study, turning, _deep = couetteStudy(self.doc, self.BACKEND)
        moved = study.buildModel()["MovingWalls"][0]
        self.assertAlmostEqual(moved["Turning"], 2.0 * math.pi, delta=1e-12)
        self.assertEqual(moved["Axis"], (0.0, 1.0, 0.0))
        self.assertEqual(moved["Velocity"], (0.0, 0.0, 0.0))
        self.assertAlmostEqual(moved["Rim"], 1e-3 * goesRound(SHAFT), delta=1e-9)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        frames = FluidPlayback.Frames(study)
        mean, worst, outwards, cells = offCouette(frames, len(frames) - 1)
        self.assertGreater(cells, 1500)
        self.assertLess(mean, 0.012)
        self.assertLess(worst, 0.04)
        self.assertLess(outwards, 0.04)

    def test_what_a_turning_wall_cannot_be(self):
        study, turning, _deep = couetteStudy(self.doc, self.BACKEND)
        # a new torque monitor is about the wall's axis; with nothing
        # turning, about Z
        axis, point = FluidPlayback.torqueAxis(study)
        self.assertLess((axis - App.Vector(0, 1, 0)).Length, 1e-12)
        self.assertLess(axis.cross(point).Length, 1e-12)
        turning.Turns = False
        self.assertEqual(FluidPlayback.torqueAxis(study)[0], App.Vector(0, 0, 1))
        turning.Turns = True
        turning.Revolutions = 0.0
        with self.assertRaises(ValueError) as none:
            study.buildModel()
        self.assertIn("has no revolutions", str(none.exception))
        turning.Revolutions = -REVOLUTIONS
        self.assertAlmostEqual(
            study.buildModel()["MovingWalls"][0]["Turning"], -2.0 * math.pi, delta=1e-12
        )
        # about an axis its face is not round about, it would push the fluid
        turning.Axis = App.Vector(1, 0, 0)
        with self.assertRaises(ValueError) as across:
            study.buildModel()
        self.assertIn("is not round about its axis", str(across.exception))
        turning.Axis = App.Vector(0, 1, 0)
        turning.Centre = App.Vector(2, 0, 0)
        with self.assertRaises(ValueError) as off:
            study.buildModel()
        self.assertIn("is not round about its axis", str(off.exception))
        turning.Axis = App.Vector(0, 0, 0)
        with self.assertRaises(ValueError) as nothing:
            study.buildModel()
        self.assertIn("turns about no axis", str(nothing.exception))

    def test_the_torque_on_the_shaft_and_on_the_bore(self):
        """Measured on 0.5 mm cells against 4 pi viscosity rate R1^2 R2^2 /
        (R2^2 - R1^2) a length, 3.948e-8 N m here: on the shaft 0.08%
        under, against its turning; on the bore 0.5% under, the way the
        shaft turns (sec 14.35)."""
        study, _turning, deep = couetteStudy(self.doc, self.BACKEND)
        shaft = self.doc.getObject("Shaft")
        along = App.Vector(0, 1, 0)
        onShaft = FluidPlayback.addTorqueMonitor(study, shaft, along)
        onBore = FluidPlayback.addTorqueMonitor(study, self.doc.getObject("Block"), along)
        # about a line beside the axis: the same, the fluid pushing the
        # shaft no way in all
        beside = FluidPlayback.addTorqueMonitor(study, shaft, along, App.Vector(3, 0, 4))
        push = FluidPlayback.addForceMonitor(study, shaft, App.Vector(1, 0, 0))
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        found = {monitor["Object"]: monitor for monitor in results["Monitors"]}
        for monitor in (onShaft, onBore, beside):
            self.assertEqual(found[monitor]["Kind"], "Torque")
            self.assertEqual(found[monitor]["Unit"], "N m")
        self.assertEqual(found[push]["Kind"], "Force")
        rate = REVOLUTIONS * 2.0 * math.pi / 60.0
        closed = (
            4.0
            * math.pi
            * VISCOSITY
            * rate
            * (SHAFT * BORE) ** 2
            / (BORE**2 - SHAFT**2)
            * 1e-6
            * deep
            * 1e-3
        )
        self.assertAlmostEqual(closed, 3.948e-8, delta=1e-11)
        self.assertAlmostEqual(found[onShaft]["Values"][-1], -closed, delta=0.01 * closed)
        self.assertAlmostEqual(found[onBore]["Values"][-1], closed, delta=0.015 * closed)
        self.assertAlmostEqual(
            found[beside]["Values"][-1], found[onShaft]["Values"][-1], delta=0.001 * closed
        )
        # (the push is of the cells' unevenness: 3.4e-10 N, the shaft's drag
        # round its rim being 7.9e-6 N)
        self.assertLess(abs(found[push]["Values"][-1]), 1e-8)
        # kept with the file, and read back as what it is
        again = study.getResults()
        self.assertEqual([m["Kind"] for m in again["Monitors"]], ["Torque"] * 3 + ["Force"])

    def test_a_turning_region_turns_the_shaft(self):
        """The shaft a plain wall, the fluid out to 7.5 mm a turning region
        (sec 14.36): the same flow. Measured on 0.5 mm cells: the speed off
        by 1.0% of the rim's in the mean and 3.0% at the worst cell; the
        torque on the shaft 0.4% under, on the bore 1.2% under (2.5%, 6.4%,
        3.5% and 4.8% on 1 mm; 0.47%, 6.0%, 0.4% over and 0.6% over on
        0.25 mm)."""
        study, region, deep = couetteStudy(self.doc, self.BACKEND, region=7.5)
        along = App.Vector(0, 1, 0)
        onShaft = FluidPlayback.addTorqueMonitor(study, self.doc.getObject("Shaft"), along)
        onBore = FluidPlayback.addTorqueMonitor(study, self.doc.getObject("Block"), along)
        self.doc.recompute()
        model = study.buildModel()
        self.assertEqual(model["MovingWalls"], [])
        turned = model["TurningRegions"][0]
        self.assertEqual(turned["Source"], region.Name)
        self.assertEqual(turned["From"], (0.0, 0.0, 0.0))
        self.assertAlmostEqual(turned["To"][1], deep * 1e-3, delta=1e-12)
        self.assertAlmostEqual(turned["Radius"], 7.5e-3, delta=1e-12)
        self.assertAlmostEqual(turned["Turning"], 2.0 * math.pi, delta=1e-12)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        frames = FluidPlayback.Frames(study)
        mean, worst, outwards, cells = offCouette(frames, len(frames) - 1)
        self.assertGreater(cells, 1500)
        self.assertLess(mean, 0.02)
        self.assertLess(worst, 0.06)
        self.assertLess(outwards, 0.04)
        rate = REVOLUTIONS * 2.0 * math.pi / 60.0
        closed = (
            4.0
            * math.pi
            * VISCOSITY
            * rate
            * (SHAFT * BORE) ** 2
            / (BORE**2 - SHAFT**2)
            * 1e-6
            * deep
            * 1e-3
        )
        found = {monitor["Object"]: monitor["Values"][-1] for monitor in results["Monitors"]}
        self.assertAlmostEqual(found[onShaft], -closed, delta=0.015 * closed)
        self.assertAlmostEqual(found[onBore], closed, delta=0.03 * closed)

    def warmed(self, study, conductivity):
        """The study follows its fluid's heat, the fluid conducting that
        much (W/m/K) with water's heat capacity, its weight left alone."""
        study.Heat = True
        study.Buoyancy = False
        study.Temperature = 300.0
        study.SpecificHeat = App.Units.Quantity(4182.0, "J/kg/K")
        study.Conductivity = App.Units.Quantity(conductivity, "W/m/K")

    def heats(self, study):
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        return [wall["Heat"][-1] for wall in results["HeatedWalls"]]

    def test_heat_crosses_a_turning_region_as_it_conducts(self):
        """The shaft 10 K warmer than the bore, the fluid out to 7.5 mm a
        turning region: the fluid goes round and carries no heat across,
        so the heat is 2 pi k L dT / ln(R2 / R1). Measured with k = 60
        W/m/K (a Peclet number of 44 by the bore's radius): 0.66% over on
        0.5 mm cells, 0.11% over on 0.25 mm. With water's 0.6 (4379) the
        cells smear the heat across the round flow and it reads 16% over,
        as it does 74% over with a plain turning wall in the region's
        place (docs/FluidSimulation.md sec 14.38): not tested here."""
        conductivity = 60.0
        study, _region, deep = couetteStudy(self.doc, self.BACKEND, 0.5, 7.5)
        self.warmed(study, conductivity)
        FluidPlayback.addHeatedWall(study, self.doc.getObject("Shaft"), temperature=310.0)
        FluidPlayback.addHeatedWall(study, self.doc.getObject("Block"), temperature=300.0)
        given, taken = self.heats(study)
        closed = 2.0 * math.pi * conductivity * deep * 1e-3 * 10.0 / math.log(BORE / SHAFT)
        self.assertAlmostEqual(given, closed, delta=0.02 * closed)
        self.assertAlmostEqual(taken, -given, delta=1e-4 * closed)

    def test_a_warm_shaft_that_turns(self):
        """The shaft's round face a turning wall and held 10 K warmer than
        the bore: the one face is both. The fluid goes round and carries
        no heat across, so the heat is 2 pi k L dT / ln(R2 / R1), with
        k = 60 W/m/K as above."""
        conductivity = 60.0
        study, _wall, deep = couetteStudy(self.doc, self.BACKEND, 0.5)
        self.warmed(study, conductivity)
        FluidPlayback.addHeatedWall(study, self.doc.getObject("Shaft"), temperature=310.0)
        FluidPlayback.addHeatedWall(study, self.doc.getObject("Block"), temperature=300.0)
        given, taken = self.heats(study)
        closed = 2.0 * math.pi * conductivity * deep * 1e-3 * 10.0 / math.log(BORE / SHAFT)
        self.assertAlmostEqual(given, closed, delta=0.02 * closed)
        self.assertAlmostEqual(taken, -given, delta=1e-4 * closed)
        model = study.buildModel()
        round_ = 2.0 * math.pi * SHAFT * deep * 1e-6
        self.assertAlmostEqual(model["HeatedWalls"][0]["Area"], round_, delta=0.01 * round_)

    def test_warmth_turns_with_a_turning_region(self):
        """Everything in the region, the bore's one half 10 K warmer than
        the other: the fluid turns with the walls as one piece, so the
        warm half stays warm and the heat from half to half is the still
        fluid's. Measured (k = 60 W/m/K): 2.54593 W at 60 revolutions a
        minute against 2.54576 W at 0.6, 0.007% apart. Carried by the
        flow as one standing still sees it, the warmth would be stirred
        round and the heat many times that."""
        vector = App.Vector

        def halves(revolutions):
            doc = App.newDocument("FluidCouetteHalves")
            try:
                study, region, deep = couetteStudy(doc, self.BACKEND, 0.5, 12.0)
                region.Revolutions = revolutions
                warm = doc.getObject("Block")
                cold = doc.addObject("Part::Feature", "Cold")
                wall = 2.0

                def half(left):
                    return Part.makeBox(
                        BORE + wall,
                        deep + 2 * wall,
                        2 * (BORE + wall),
                        vector(left, -wall, -BORE - wall),
                    ).cut(Part.makeCylinder(BORE, deep, vector(0, 0, 0), vector(0, 1, 0)))

                def ends(part):
                    return tuple(
                        "Face%d" % (i + 1)
                        for i, face in enumerate(part.Shape.Faces)
                        if face.Surface.TypeId == "Part::GeomPlane"
                        and face.BoundBox.YLength < 1e-9
                        and face.BoundBox.XLength < BORE + 1e-6
                    )

                warm.Shape = half(0.0)
                cold.Shape = half(-BORE - wall)
                study.Walls = [warm, cold, doc.getObject("Shaft")]
                study.Slides = [(warm, ends(warm)), (cold, ends(cold))]
                self.warmed(study, 60.0)
                FluidPlayback.addHeatedWall(study, warm, temperature=310.0)
                FluidPlayback.addHeatedWall(study, cold, temperature=300.0)
                doc.recompute()
                self.assertEqual(study.run(), 0, study.Status)
                results = study.getResults()
                self.assertTrue(results["Settled"])
                return [wall["Heat"][-1] for wall in results["HeatedWalls"]]
            finally:
                App.closeDocument(doc.Name)

        fast, fastTaken = halves(REVOLUTIONS)
        slow, _taken = halves(REVOLUTIONS / 100.0)
        self.assertGreater(slow, 1.0)
        self.assertAlmostEqual(fast, slow, delta=0.01 * slow)
        self.assertAlmostEqual(fastTaken, -fast, delta=1e-4 * fast)

    def test_what_a_turning_region_cannot_be(self):
        study, region, _deep = couetteStudy(self.doc, self.BACKEND, region=7.5)
        swept = region.Region
        # a new torque monitor is about the region's axis
        axis, point = FluidPlayback.torqueAxis(study)
        self.assertLess((axis - App.Vector(0, 1, 0)).Length, 1e-12)
        self.assertLess(axis.cross(point).Length, 1e-12)
        region.Revolutions = 0.0
        with self.assertRaises(ValueError) as none:
            study.buildModel()
        self.assertIn("has no revolutions", str(none.exception))
        region.Revolutions = -REVOLUTIONS
        self.assertAlmostEqual(
            study.buildModel()["TurningRegions"][0]["Turning"], -2.0 * math.pi, delta=1e-12
        )
        region.Region = None
        with self.assertRaises(ValueError) as nothing:
            study.buildModel()
        self.assertIn("has no part", str(nothing.exception))
        # a box, and a cylinder with a piece out of it, are no cylinders
        region.Region = swept
        whole = swept.Shape
        swept.Shape = Part.makeBox(4, 1.5, 4, App.Vector(5.5, 0, -2))
        with self.assertRaises(ValueError) as box:
            study.buildModel()
        self.assertIn("is not a cylinder", str(box.exception))
        swept.Shape = whole.cut(Part.makeBox(4, 1.5, 4, App.Vector(5.5, 0, -2)))
        with self.assertRaises(ValueError) as cut:
            study.buildModel()
        self.assertIn("is not a cylinder", str(cut.exception))
        # one off in the solid of the walls is in no space of the fluid's
        swept.Shape = Part.makeCylinder(0.5, 1.0, App.Vector(11, -1.5, 11), App.Vector(0, 1, 0))
        with self.assertRaises(ValueError) as outside:
            study.buildModel()
        self.assertIn("is in no closed space inside the walls", str(outside.exception))
        swept.Shape = whole
        # the fluid's heat is followed in one, but not where its warmth
        # changes its weight, nor with its eddies modelled
        study.Heat = True
        study.Buoyancy = False
        self.assertTrue(study.buildModel()["Heat"])
        study.Buoyancy = True
        with self.assertRaises(ValueError) as warm:
            study.buildModel()
        self.assertIn("not run yet", str(warm.exception))
        study.Heat = False
        study.Analysis = "Free surface"
        with self.assertRaises(ValueError) as free:
            study.buildModel()
        self.assertIn("a free surface has no turning region", str(free.exception))
