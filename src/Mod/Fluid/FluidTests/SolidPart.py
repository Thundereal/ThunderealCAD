# SPDX-License-Identifier: LGPL-2.1-or-later

# Heat through a solid part (docs/FluidSimulation.md sec 14.55), for every
# backend that follows the heat of a steady flow: a liquid flowing under a
# slab, where the heat goes straight across the two as through two slabs;
# and the heated pipe of HeatedPipe.py with its tube conducting, against
# that pipe with the tube's inner face held.

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed
from FluidTests.HeatedPipe import heatedPipe

LONG = 200.0  # mm
HIGH = 10.0  # the liquid's layer
THICK = 10.0  # the slab on it
FLOOR = 320.0  # K
TOP = 300.0
LIQUID = 40.0  # W/(m K)
SLAB = 10.0


def faceAt(part, axis, at):
    """The name of the part's flat face square to that axis at that place."""
    for i, face in enumerate(part.Shape.Faces):
        box = face.BoundBox
        low, high = ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))[axis]
        if abs(low - at) < 1e-9 and abs(high - at) < 1e-9:
            return "Face%d" % (i + 1)
    raise AssertionError("no face of %s at %g" % (part.Name, at))


def slabStudy(doc, backend, cell=0.5, speed=5.0):
    """A channel along x, the liquid 10 mm high between a floor held at
    320 K and a slab 10 mm thick whose top is held at 300 K; three cells
    deep, the liquid sliding along the two sides. The liquid is the heated
    pipe's (a Prandtl number of 1, 40 W/(m K)), coming in at 300 K and
    `speed` mm/s. Returns the study, the slab, its solid part, and the two
    heated walls (the floor's, the slab's top's)."""
    vector = App.Vector
    deep = 3.0 * cell
    whole = HIGH + THICK + 2.0

    def box(name, x, y, z, at):
        part = doc.addObject("Part::Feature", name)
        part.Shape = Part.makeBox(x, y, z, at)
        return part

    floor = box("Floor", LONG, deep, 2, vector(0, 0, -2))
    slab = box("Slab", LONG, deep, THICK, vector(0, 0, HIGH))
    front = box("Front", LONG, 2, whole, vector(0, -2, -2))
    back = box("Back", LONG, 2, whole, vector(0, deep, -2))
    first = box("First", 2, deep + 4, whole, vector(-2, -2, -2))
    last = box("Last", 2, deep + 4, whole, vector(LONG, -2, -2))
    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Backend = backend
    study.Walls = [floor, slab, front, back, first, last]
    study.Resolution = cell
    study.Slides = [(front, (faceAt(front, 1, 0),)), (back, (faceAt(back, 1, deep),))]
    inlet = FluidPlayback.addInlet(study, first, faceAt(first, 0, 0), speed)
    inlet.Density = App.Units.Quantity(1000.0, "kg/m^3")
    inlet.Viscosity = App.Units.Quantity(0.01, "Pa*s")
    inlet.Temperature = TOP
    FluidPlayback.addOutlet(study, last, faceAt(last, 0, LONG))
    study.Heat = True
    study.Temperature = TOP
    study.Conductivity = App.Units.Quantity(LIQUID, "W/m/K")
    study.SpecificHeat = App.Units.Quantity(4000.0, "J/kg/K")
    below = FluidPlayback.addHeatedWall(study, floor, [faceAt(floor, 2, 0)], temperature=FLOOR)
    solid = FluidPlayback.addSolidPart(study, slab, SLAB)
    above = FluidPlayback.addHeatedWall(
        study, slab, [faceAt(slab, 2, HIGH + THICK)], temperature=TOP
    )
    doc.recompute()
    return study, slab, solid, below, above


class SolidPart:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"] or not found["Heat"]:
            self.skipTest(f"{self.BACKEND} follows no heat in a steady flow")
        self.doc = App.newDocument("FluidSolidPart")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_a_liquid_under_a_slab(self):
        """Where the temperature has its shape the flow is along the lines
        of even temperature, and the heat goes straight across the liquid
        and the slab: 16000 W/m^2, the temperature falling 400 K/m in the
        liquid from the floor's 320 K. Measured 150 mm in, 2.5, 5 and
        7.5 mm up: 319.016, 318.002 and 316.990 K where the closed form
        has 319, 318 and 317; the liquid leaves at 318.0001 K, the mean of
        its layer's."""
        study, _slab, solid, _below, _above = slabStudy(self.doc, self.BACKEND)
        places = [(150.0, 2.5), (150.0, 5.0), (150.0, 7.5)]
        for x, z in places:
            FluidPlayback.addMonitor(study, "Temperature", App.Vector(x, 0.75, z))
        self.doc.recompute()
        model = study.buildModel()
        (part,) = model["Solids"]
        self.assertEqual(part["Object"], solid)
        self.assertAlmostEqual(part["Conductivity"], SLAB, places=9)
        # the face the liquid touches the slab by, and the slab's size
        self.assertAlmostEqual(part["Area"], LONG * 1.5 * 1e-6, delta=1e-12)
        self.assertAlmostEqual(part["Volume"], LONG * 1.5 * THICK * 1e-9, delta=1e-15)
        floor, top = model["HeatedWalls"]
        self.assertNotIn("Solid", floor)
        self.assertEqual(top["Solid"], 0)
        self.assertAlmostEqual(top["Area"], LONG * 1.5 * 1e-6, delta=1e-12)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        # the backend ends the run by its residuals
        self.assertTrue(results["Settled"])
        self.assertEqual(FluidPlayback.doubts(results), [])
        for monitor, (_x, z) in zip(results["Monitors"], places):
            self.assertAlmostEqual(monitor["Values"][-1], FLOOR - 400.0 * z * 1e-3, delta=0.03)
        into, out = results["Openings"]
        self.assertAlmostEqual(into["Temperature"][-1], TOP, delta=1e-6)
        self.assertAlmostEqual(out["Temperature"][-1], 318.0, delta=0.01)
        # the floor gives heat, the slab's top takes some of it: less than
        # the 4.8 W of a slab with the temperature's shape all along, the
        # liquid coming in cold
        given, taken = (wall["Heat"][-1] for wall in results["HeatedWalls"])
        self.assertGreater(given, 0.0)
        self.assertLess(taken, -3.5)
        self.assertGreater(taken, -4.8)

    def test_a_pipe_whose_tube_conducts(self):
        """The heated pipe with its tube a solid part of 4000 W/(m K), the
        tube's outer face held at 310 K: the inner face is then within
        0.02 K of it, and the study is the one with the inner face held,
        by another solver. Measured: 307.456 W into the tube where that
        study's wall gives the liquid 307.368 W; the liquid leaves at
        309.5915 K against 309.5974 K."""
        study, tube, _inner, _monitors = heatedPipe(self.doc, self.BACKEND)
        outer = [
            "Face%d" % (i + 1)
            for i, face in enumerate(tube.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder" and abs(face.Surface.Radius - 7.0) < 1e-6
        ]
        FluidPlayback.addSolidPart(study, tube, 4000.0)
        FluidPlayback.addHeatedWall(study, tube, outer, temperature=310.0)
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        (wall,) = results["HeatedWalls"]
        self.assertAlmostEqual(wall["Heat"][-1] / 307.368, 1.0, delta=0.003)
        _into, out = results["Openings"]
        self.assertAlmostEqual(out["Temperature"][-1], 309.597, delta=0.02)

    def test_what_is_not_run_with_it_yet(self):
        """Through time, and with the eddies modelled: said in plain words
        before any mesh is made."""
        study, _slab, _solid, _below, _above = slabStudy(self.doc, self.BACKEND)
        study.Turbulence = "k-omega SST"
        self.doc.recompute()
        self.assertNotEqual(study.run(), 0)
        self.assertIn("not run yet with the flow's eddies modelled", study.Status)
        study.Turbulence = "Laminar"
        study.Analysis = "Flow in time"
        study.TimeEnd = 1.0
        study.OutputInterval = 0.1
        self.doc.recompute()
        self.assertNotEqual(study.run(), 0)
        self.assertIn("as a steady flow only so far", study.Status)
