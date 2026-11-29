# SPDX-License-Identifier: LGPL-2.1-or-later

# A square cavity whose lid slides along itself (docs/FluidSimulation.md
# sec 14.16), for every backend that runs a steady flow: the fluid inside
# turns in one great eddy, and its speed along the line down the middle is
# the most often computed of all flows -- Ghia, Ghia and Shin 1982, Table I,
# as reproduced in a copy of its data (one source, not checked against the
# paper).

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed
from FluidTests.Pipe import facesArea

SIDE = 50.0  # mm
VISCOSITY = 1.0e-6  # m^2/s, the fluid's, over its density

# Table I: y over the side, then the speed along x over the lid's at Reynolds
# numbers 100 and 1000
GHIA = (
    (1.0000, 1.00000, 1.00000),
    (0.9766, 0.84123, 0.65928),
    (0.9688, 0.78871, 0.57492),
    (0.9609, 0.73722, 0.51117),
    (0.9531, 0.68717, 0.46604),
    (0.8516, 0.23151, 0.33304),
    (0.7344, 0.00332, 0.18719),
    (0.6172, -0.13641, 0.05702),
    (0.5000, -0.20581, -0.06080),
    (0.4531, -0.21090, -0.10648),
    (0.2813, -0.15662, -0.27805),
    (0.1719, -0.10150, -0.38289),
    (0.1016, -0.06434, -0.29730),
    (0.0703, -0.04775, -0.22220),
    (0.0625, -0.04192, -0.20196),
    (0.0547, -0.03717, -0.18109),
    (0.0000, 0.00000, 0.00000),
)


def cavityStudy(doc, reynolds=100.0, cell=1.0):
    """A square cavity SIDE across in x and z, three cells deep in y (the
    mesher makes two of them), the fluid sliding along its front and back; its lid a part of its own, the
    face under it moving along x. Returns the study and the lid's speed,
    mm/s."""
    vector = App.Vector
    wall = 2.0
    deep = 3.0 * cell
    speed = reynolds * VISCOSITY / (SIDE * 1.0e-3) * 1000.0
    box = doc.addObject("Part::Feature", "Box")
    box.Shape = Part.makeBox(
        SIDE + 2 * wall, deep + 2 * wall, SIDE + wall, vector(-wall, -wall, -wall)
    ).cut(Part.makeBox(SIDE, deep, SIDE + wall, vector(0, 0, 0)))
    lid = doc.addObject("Part::Feature", "Lid")
    lid.Shape = Part.makeBox(SIDE + 2 * wall, deep + 2 * wall, wall, vector(-wall, -wall, SIDE))

    def faceOf(obj, test):
        for i, face in enumerate(obj.Shape.Faces):
            if test(face.BoundBox):
                return "Face%d" % (i + 1)
        raise AssertionError("no such face of %s" % obj.Name)

    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Walls = [box, lid]
    study.Resolution = cell
    # front and back: the flow is the same in every slice across them
    slid = [
        faceOf(
            box,
            lambda b, y=y: abs(b.YMin - y) < 1e-9
            and abs(b.YMax - y) < 1e-9
            and b.XLength < SIDE + 1e-6,
        )
        for y in (0.0, deep)
    ]
    study.Slides = [(box, tuple(slid))]
    moving = FluidPlayback.addMovingWall(
        study,
        lid,
        faceOf(lid, lambda b: abs(b.ZMin - SIDE) < 1e-9 and abs(b.ZMax - SIDE) < 1e-9),
        speed,
    )
    moving.Density = App.Units.Quantity(1000.0, "kg/m^3")
    moving.Viscosity = App.Units.Quantity(1000.0 * VISCOSITY, "Pa*s")
    doc.recompute()
    return study, speed


def downTheMiddle(frames, index, speed, cell):
    """The speed along x over the lid's on the line down the middle, at
    each of Ghia's heights: the columns of cells nearest it on either side
    -- the mesh's cells are fitted to the walls' box, not to the cavity, so
    they are wherever they fall -- each column's cells the same across the
    depth meant, its value at the height taken between the cells above and
    below, and the two columns' taken between them at the middle."""
    import numpy

    cells, flow, _pressure = frames.insideOf(index)
    middle = 0.5 * SIDE
    band = numpy.abs(cells[:, 0] - middle) < 1.5 * cell
    places = numpy.round(cells[band, 0], 2)
    left = places[places <= middle].max()
    right = places[places > middle].min()
    columns = []
    for place in (left, right):
        mine = band.copy()
        mine[band] = places == place
        heights = numpy.round(cells[mine, 2], 2)
        levels = numpy.unique(heights)
        values = numpy.array([flow[mine, 0][heights == h].mean() for h in levels])
        columns.append((place, levels, values))
    found = []
    for y, _u100, _u1000 in GHIA[1:-1]:
        z = y * SIDE
        (xl, hl, vl), (xr, hr, vr) = columns
        ul = float(numpy.interp(z, hl, vl))
        ur = float(numpy.interp(z, hr, vr))
        u = ul + (ur - ul) * (middle - xl) / (xr - xl)
        found.append((y, u * 1000.0 / speed))
    return found


class Cavity:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found["Steady"]:
            self.skipTest(f"{self.BACKEND} runs no steady flow")
        self.doc = App.newDocument("FluidCavity")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_the_model_of_a_cavity(self):
        study, speed = cavityStudy(self.doc)
        model = study.buildModel()
        self.assertEqual(model["Inlets"], [])
        self.assertEqual(model["Outlets"], [])
        (lid,) = model["MovingWalls"]
        self.assertEqual(lid["Source"], study.Group[0].Name)
        # along x at the lid's speed, m/s
        self.assertAlmostEqual(lid["Velocity"][0], speed * 1e-3, delta=1e-12)
        self.assertAlmostEqual(lid["Velocity"][1], 0.0, delta=1e-12)
        self.assertAlmostEqual(lid["Velocity"][2], 0.0, delta=1e-12)
        # the cavity's top, SIDE x three cells, m^2
        self.assertAlmostEqual(lid["Area"] / (SIDE * 3.0 * 1e-6), 1.0, delta=1e-6)
        # a direction with a part across the face: that part is left out
        study.Group[0].Direction = App.Vector(1, 0, 1)
        lid = study.buildModel()["MovingWalls"][0]
        self.assertAlmostEqual(lid["Velocity"][0], speed * 1e-3, delta=1e-12)
        self.assertAlmostEqual(lid["Velocity"][2], 0.0, delta=1e-12)
        study.Group[0].Direction = App.Vector(0, 0, 1)
        with self.assertRaisesRegex(ValueError, "square to its face"):
            study.buildModel()
        study.Group[0].Direction = App.Vector(1, 0, 0)
        study.Group[0].Speed = 0
        with self.assertRaisesRegex(ValueError, "has no speed"):
            study.buildModel()

    def test_the_eddy_in_a_cavity_is_ghias(self):
        """Reynolds 100 on cells of 1 mm (49 across the 50 mm, the mesh's
        cells fitted to the walls' box): the speed down the middle within
        a hundredth of the lid's of Ghia's at every height of his table.
        Measured: within 0.005 everywhere (docs/FluidSimulation.md sec
        14.16)."""
        study, speed = cavityStudy(self.doc)
        study.Backend = self.BACKEND
        self.doc.recompute()
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        self.assertEqual(results.get("Openings", []), [])
        frames = FluidPlayback.Frames(study)
        found = downTheMiddle(frames, len(frames) - 1, speed, 1.0)
        for (y, ours), (_y, theirs, _other) in zip(found, GHIA[1:-1]):
            self.assertAlmostEqual(ours, theirs, delta=0.01, msg="at %g of the side" % y)
        # the panel has nothing against it
        self.assertEqual(FluidPlayback.doubts(results), [])
        # the lid's face is drawn with the rest, and a cut through the
        # middle has the fluid's outline whole: the six faces it touches
        last = len(frames) - 1
        self.assertAlmostEqual(
            facesArea(frames, last) / (2 * SIDE * SIDE + 4 * SIDE * 3.0), 1.0, delta=0.01
        )
        cut = frames.section(last, App.Vector(0.5 * SIDE, 1.5, 0.5 * SIDE), App.Vector(0, 1, 0))
        self.assertGreater(len(cut), 0)
        # how it settled: a row a step, every field under its mark at the
        # last, which is the run's; what the panel asks for as it runs
        # comes from the kept results after it
        kept = results["Residuals"]
        self.assertEqual(kept["Fields"], ["U", "p"])
        self.assertEqual(kept["Marks"], [1e-8, 1e-7])
        fields, marks, rows = FluidPlayback.residualsOf(kept)
        self.assertGreater(len(rows), 100)
        self.assertEqual(rows[-1, 0], frames.times[-1])
        for k, mark in enumerate(marks):
            self.assertLess(rows[-1, k + 1], mark)
        self.assertEqual(FluidPlayback.settling(kept), [])
        later = study.getResiduals(len(rows) - 2)
        self.assertEqual(later["Count"], 2)
        self.assertEqual(later["Rows"], rows[-2:].tobytes())
