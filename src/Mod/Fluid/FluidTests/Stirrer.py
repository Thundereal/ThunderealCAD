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
