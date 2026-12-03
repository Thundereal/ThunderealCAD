# SPDX-License-Identifier: LGPL-2.1-or-later

# A flow through time past a cylinder (docs/FluidSimulation.md sec 14.11),
# for every backend that runs one: at a Reynolds number of 100 the flow
# behind it does not settle -- eddies leave its two sides in turn, and how
# often is a number measured many times over (the Strouhal number, the
# cylinder's width over the stream's speed and the time between two eddies
# of one side: 0.164 to 0.165 in a stream without walls, Williamson 1989).

import os

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed

WIDTH = 10.0  # mm, across the cylinder
VISCOSITY = 1.0e-6  # m^2/s, the fluid's, over its density


def sheddingStudy(
    doc, reynolds=100.0, before=40.0, after=110.0, half=40.0, cell=1.0, off=0.0, cells=3.0
):
    """A cylinder across a channel along x, its axis along y at x 0 and z
    'off': the channel 'before' long up to the axis and 'after' behind it,
    'half' high each way, 'cells' cells deep. The fluid slides along every
    face of the channel -- the cylinder alone holds it -- and comes in
    through a lid at the first end. Returns the study and the stream's
    speed in mm/s."""
    vector = App.Vector
    wall = 2.0
    deep = cells * cell
    speed = reynolds * VISCOSITY / (WIDTH * 1.0e-3) * 1000.0
    space = Part.makeBox(before + after, deep, 2.0 * half, vector(-before, 0, -half)).cut(
        Part.makeCylinder(WIDTH / 2.0, deep + 2.0, vector(0, -1, off), vector(0, 1, 0))
    )
    block = doc.addObject("Part::Feature", "Block")
    block.Shape = Part.makeBox(
        before + after, deep + 2 * wall, 2 * half + 2 * wall, vector(-before, -wall, -half - wall)
    ).cut(space)
    first = doc.addObject("Part::Feature", "First")
    first.Shape = Part.makeBox(
        wall, deep + 2 * wall, 2 * half + 2 * wall, vector(-before - wall, -wall, -half - wall)
    )
    last = doc.addObject("Part::Feature", "Last")
    last.Shape = Part.makeBox(
        wall, deep + 2 * wall, 2 * half + 2 * wall, vector(after, -wall, -half - wall)
    )

    def faceAt(obj, x):
        for i, face in enumerate(obj.Shape.Faces):
            box = face.BoundBox
            if abs(box.XMin - x) < 1e-9 and abs(box.XMax - x) < 1e-9:
                return "Face%d" % (i + 1)
        raise AssertionError("no face at x %g" % x)

    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Flow in time"
    study.Walls = [block, first, last]
    study.Resolution = cell
    # the channel's own four faces: the flat ones of the block that run its
    # length and are not its outside
    slid = []
    for i, face in enumerate(block.Shape.Faces):
        box = face.BoundBox
        inside = abs(box.YMin) < deep + 1e-6 and abs(box.YMax) < deep + 1e-6
        inside = inside and abs(box.ZMin) < half + 1e-6 and abs(box.ZMax) < half + 1e-6
        if face.Surface.TypeId == "Part::GeomPlane" and inside and box.XLength > before:
            slid.append("Face%d" % (i + 1))
    study.Slides = [(block, tuple(slid))]
    inlet = FluidPlayback.addInlet(study, first, faceAt(first, -before), speed)
    inlet.Density = App.Units.Quantity(1000.0, "kg/m^3")
    inlet.Viscosity = App.Units.Quantity(1000.0 * VISCOSITY, "Pa*s")
    FluidPlayback.addOutlet(study, last, faceAt(last, after))
    doc.recompute()
    return study, speed


def gapStudy(doc, gap, cell=0.5, neck=0.0):
    """A channel along x, 40 mm long and 10 high, three cells deep, with a
    plate 2 mm thick across it at x 18 that leaves a gap that high (mm) at
    the floor: a steady flow in at the first end and out at the last, the
    fluid sliding along the channel's two sides. With a neck (mm): a
    pocket 10 mm long and 5 high under the channel's roof past the plate,
    walled off 1 mm thick, open to the channel by a slot that wide in its
    floor."""
    vector = App.Vector
    wall, deep, half, length = 2.0, 3.0 * cell, 5.0, 40.0
    space = Part.makeBox(length, deep, 2 * half, vector(0, 0, -half)).cut(
        Part.makeBox(2.0, deep + 2, 2 * half, vector(18, -1, -half + gap))
    )
    if neck > 0.0:
        shell = Part.makeBox(12.0, deep + 2, 6.0, vector(24, -1, -1)).cut(
            Part.makeBox(10.0, deep + 2, 5.0, vector(25, -1, 0))
        )
        space = space.cut(shell.cut(Part.makeBox(neck, deep + 2, 1.0, vector(30, -1, -1))))
    block = doc.addObject("Part::Feature", "Block")
    block.Shape = Part.makeBox(
        length, deep + 2 * wall, 2 * half + 2 * wall, vector(0, -wall, -half - wall)
    ).cut(space)
    first = doc.addObject("Part::Feature", "First")
    first.Shape = Part.makeBox(
        wall, deep + 2 * wall, 2 * half + 2 * wall, vector(-wall, -wall, -half - wall)
    )
    last = doc.addObject("Part::Feature", "Last")
    last.Shape = Part.makeBox(
        wall, deep + 2 * wall, 2 * half + 2 * wall, vector(length, -wall, -half - wall)
    )

    def faceAt(obj, x):
        for i, face in enumerate(obj.Shape.Faces):
            box = face.BoundBox
            if abs(box.XMin - x) < 1e-9 and abs(box.XMax - x) < 1e-9:
                return "Face%d" % (i + 1)
        raise AssertionError("no face at x %g" % x)

    study = doc.addObject("Fluid::Study", "Study")
    study.Analysis = "Steady flow"
    study.Walls = [block, first, last]
    study.Resolution = cell
    slid = []
    for i, face in enumerate(block.Shape.Faces):
        box = face.BoundBox
        if (
            face.Surface.TypeId == "Part::GeomPlane"
            and box.YLength < 1e-9
            and -1e-6 < box.YMin < deep + 1e-6
        ):
            slid.append("Face%d" % (i + 1))
    study.Slides = [(block, tuple(slid))]
    inlet = FluidPlayback.addInlet(study, first, faceAt(first, 0.0), 10.0)
    inlet.Density = App.Units.Quantity(1000.0, "kg/m^3")
    inlet.Viscosity = App.Units.Quantity(0.01, "Pa*s")
    FluidPlayback.addOutlet(study, last, faceAt(last, length))
    doc.recompute()
    return study


def acrossBehind(frames, place):
    """The fluid's speed across the stream (along z, m/s) at the cell
    nearest a place, mm, at each frame that keeps the fluid inside, and
    those frames' times, s."""
    import numpy

    times, speeds = [], []
    for index in frames.inside:
        cells, flow, _pressure = frames.insideOf(index)
        near = numpy.argmin(((cells - numpy.asarray(place, dtype=numpy.float32)) ** 2).sum(axis=1))
        times.append(frames.times[index])
        speeds.append(float(flow[near, 2]))
    return numpy.array(times), numpy.array(speeds)


def risings(times, values):
    """The times at which the values go from under their mean to over it."""
    values = values - values.mean()
    found = []
    for i in range(1, len(values)):
        if values[i - 1] < 0.0 <= values[i]:
            share = -values[i - 1] / (values[i] - values[i - 1])
            found.append(float(times[i - 1] + share * (times[i] - times[i - 1])))
    return found


class Shedding:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"]:
            self.skipTest(f"no {self.BACKEND} on this machine")
        if not found.get("Unsteady"):
            self.skipTest(f"{self.BACKEND} runs no flow through time")
        self.doc = App.newDocument("FluidShedding")

    def tearDown(self):
        if hasattr(self, "doc"):
            App.closeDocument(self.doc.Name)

    def test_a_channel_one_layer_of_cells_fits_is_refused_in_plain_words(self):
        # two cells deep: whole cells are laid across the box, one layer of
        # them is in the channel and the mesher throws every cell of it
        # away. The solver would fail next with "Unable to set reference
        # cell for field p"; the run stops at the mesh, saying why
        study, _speed = sheddingStudy(self.doc, before=20.0, after=30.0, half=15.0, cells=2.0)
        study.Backend = self.BACKEND
        study.TimeEnd = 1.0
        study.OutputInterval = 0.5
        self.doc.recompute()
        self.assertNotEqual(study.run(), 0)
        self.assertIn("too thin for cells of this size", study.Status)
        self.assertIn("Use smaller cells", study.Status)
        self.assertNotIn("reference cell", study.Status)

    def test_a_gap_the_cells_close_is_refused_in_plain_words(self):
        # a gap one cell high under a plate: no cell is in it, the mesh is
        # the outlet's side alone, and the solver would fail next with "No
        # matching patches: (inlet0)"; the run stops at the mesh, saying why
        study = gapStudy(self.doc, 0.5)
        study.Backend = self.BACKEND
        self.assertNotEqual(study.run(), 0)
        self.assertIn("the mesh has no face of", study.Status)
        self.assertIn("Inlet", study.Status)
        self.assertIn("Use smaller cells", study.Status)
        self.assertNotIn("matching patches", study.Status)
        App.closeDocument(self.doc.Name)
        # six cells high, it runs
        self.doc = App.newDocument("FluidShedding")
        study = gapStudy(self.doc, 3.0)
        study.Backend = self.BACKEND
        self.assertEqual(study.run(), 0, study.Status)

    def test_a_pocket_the_cells_cut_off_is_refused_in_plain_words(self):
        # a pocket open to the channel by a slot half a cell wide: the
        # mesh is the channel without it, and the run would go on as if
        # the pocket were no part of the fluid's space
        study = gapStudy(self.doc, 3.0, neck=0.25)
        study.Backend = self.BACKEND
        self.assertNotEqual(study.run(), 0)
        self.assertIn("of the fluid's space", study.Status)
        self.assertIn("is left out", study.Status)
        self.assertIn("Use smaller cells", study.Status)
        App.closeDocument(self.doc.Name)
        # a slot four cells wide, and the pocket is in the mesh
        self.doc = App.newDocument("FluidShedding")
        study = gapStudy(self.doc, 3.0, neck=2.0)
        study.Backend = self.BACKEND
        self.assertEqual(study.run(), 0, study.Status)

    def test_eddies_leave_a_cylinder_in_turn_as_often_as_measured(self):
        import numpy

        study, speed = sheddingStudy(self.doc)
        # the fluid's force on the cylinder -- all it touches of the block
        # that it does not slide along -- with the stream and across it
        pushed = backendNamed(self.BACKEND).get("Forces")
        if pushed:
            block = self.doc.getObject("Block")
            FluidPlayback.addForceMonitor(study, block, App.Vector(1, 0, 0))
            FluidPlayback.addForceMonitor(study, block, App.Vector(0, 0, 1))
        study.Backend = self.BACKEND
        study.TimeEnd = 64.0
        study.OutputInterval = 0.5
        self.doc.recompute()
        model = study.buildModel()
        self.assertEqual(model["Analysis"], "Unsteady")
        # the channel's four faces are slid along: 150 long, 80 high and 3
        # deep, less the cylinder's two ends
        slid = 2 * (150.0 * 3.0) + 2 * (150.0 * 80.0 - numpy.pi * 25.0)
        self.assertAlmostEqual(model["Domain"]["Slides"] * 1.0e6, slid, delta=1.0)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertFalse(results["Steady"])
        self.assertEqual(results["Kind"], "Fields")
        frames = FluidPlayback.Frames(study)
        # a frame each half second, the fluid inside kept with every one
        # after the start's
        self.assertEqual(len(frames), 129)
        self.assertAlmostEqual(frames.times[-1], 64.0, places=6)
        self.assertEqual(list(frames.inside), list(range(1, 129)))

        # what comes in is the speed over the face -- the face slid along
        # is meshed to its place -- and it leaves
        (_i, _ik, _ip, came), (_o, _ok, _op, left) = frames.openingsAt(128)
        self.assertAlmostEqual(came, speed * 1.0e-3 * 240.0e-6, delta=0.01 * came)
        self.assertAlmostEqual(left, came, delta=1.0e-3 * came)

        # two widths behind the cylinder the fluid goes across the stream
        # one way, then the other: not at first, from rest, and by the
        # end as fast as two thirds of the stream
        times, across = acrossBehind(frames, (2.0 * WIDTH, 1.5, 0.0))
        self.assertLess(numpy.abs(across[times < 5.0]).max(), 0.05 * speed * 1.0e-3)
        late = times > 44.0
        self.assertGreater(across[late].max(), 0.4 * speed * 1.0e-3)
        self.assertLess(across[late].min(), -0.4 * speed * 1.0e-3)
        # and how often is the measured number: 0.164 in a stream without
        # walls, more in a channel 8 widths high. 0.178 on these cells, 10
        # across the cylinder.
        ups = risings(times[late], across[late])
        self.assertGreaterEqual(len(ups), 3, ups)
        period = float(numpy.diff(ups).mean())
        strouhal = WIDTH * 1.0e-3 / (period * speed * 1.0e-3)
        self.assertGreater(strouhal, 0.16)
        self.assertLess(strouhal, 0.20)

        if pushed:
            # the cylinder's round face, 3 deep
            (round_,) = model["Domain"]["Forced"]
            self.assertAlmostEqual(round_ * 1.0e6, numpy.pi * WIDTH * 3.0, delta=0.1)
            at = numpy.array(results["MonitorTimes"])
            drag, lift = (numpy.array(monitor["Values"]) for monitor in results["Monitors"])
            # a value a step of the solver: many between two frames
            self.assertGreater(len(at), 4 * len(frames))
            # over the stream's pressure on the cylinder's face: the drag
            # coefficient, 1.52 here where a stream without walls has
            # some 1.35, and the lift's, swinging 0.42 each way about
            # nothing
            unit = 0.5 * 1000.0 * (speed * 1.0e-3) ** 2 * (WIDTH * 1.0e-3) * 3.0e-3
            settled = at > 44.0
            self.assertGreater(drag[settled].mean() / unit, 1.4)
            self.assertLess(drag[settled].mean() / unit, 1.65)
            self.assertGreater(lift[settled].max() / unit, 0.3)
            self.assertLess(lift[settled].min() / unit, -0.3)
            self.assertLess(abs(lift[settled].mean()) / unit, 0.1)
            # the lift turns as often as the eddies leave
            turns = risings(at[settled], lift[settled])
            self.assertGreaterEqual(len(turns), 3, turns)
            self.assertAlmostEqual(float(numpy.diff(turns).mean()) / period, 1.0, delta=0.05)

        # the solver's steps are kept with the frames: as long as cells of
        # 1 mm and the fastest fluid allow, or nearly, and nothing is said
        steps = results["Steps"]
        self.assertEqual(len(steps), 129)
        self.assertEqual(steps[0], (0.0, 0.0))
        taken, even = FluidPlayback.stepHeld(results)
        self.assertGreater(taken, 0.5 * even)
        self.assertLessEqual(taken, 0.5 + 1.0e-9)
        if pushed:
            # 64 s is short of the cycle: the force across still gains 4% of
            # its swing over the run's last eighth, and that is said (sec
            # 14.24); nothing else is
            (said,) = FluidPlayback.doubts(results)
            self.assertIn("still changing", said)
        else:
            self.assertEqual(FluidPlayback.doubts(results), [])
        # the cells' centres are in the file once, not with every frame:
        # four numbers a cell and frame, where seven were 28 bytes
        cells = len(frames.insideOf(128)[0])
        self.assertLess(os.path.getsize(study.Results), 20 * cells * 128)

        # tracers let go before the cylinder and carried from frame to
        # frame are swept to both sides of its wake
        seeds = [[-2.0 * WIDTH, 1.5, z] for z in (-3.0, -1.0, 1.0, 3.0)]
        streaks = FluidPlayback.Streaks(frames, seeds, 1.0)
        points, _speeds = streaks.at(128)
        behind = points[points[:, 0] > 3.0 * WIDTH]
        self.assertGreater(len(behind), 40)
        self.assertGreater(behind[:, 2].max(), 0.5 * WIDTH)
        self.assertLess(behind[:, 2].min(), -0.5 * WIDTH)

        # kept with the document
        import tempfile

        cells = len(frames.insideOf(64)[0])
        path = os.path.join(tempfile.mkdtemp(), "shedding.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        again = FluidPlayback.Frames(self.doc.getObject("Study"))
        self.assertEqual(len(again), 129)
        self.assertEqual(len(again.insideOf(64)[0]), cells)
        self.assertFalse(again.steady)
