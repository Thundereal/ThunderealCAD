# SPDX-License-Identifier: LGPL-2.1-or-later

# The kept frames as playback reads them, and a frame in a scene graph
# (docs/FluidSimulation.md sec 11.4).

import unittest

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.TestStudy import FluidCase, G


class TestFrames(FluidCase):
    def test_no_results(self):
        frames = FluidPlayback.Frames(self.study)
        self.assertFalse(frames.valid)
        self.assertEqual(len(frames), 0)
        self.assertEqual(frames.indexAt(0.1), -1)

    def test_frames_by_time(self):
        self.assertEqual(self.study.run(), 0)
        frames = FluidPlayback.Frames(self.study)
        self.assertTrue(frames.valid)
        self.assertEqual(len(frames), 9)
        self.assertEqual(frames.kind, "Particles")
        self.assertEqual(frames.backend, "FreeFall")
        # the last frame at or before a time
        self.assertEqual(frames.indexAt(-1.0), 0)
        self.assertEqual(frames.indexAt(0.0), 0)
        self.assertEqual(frames.indexAt(0.049), 0)
        self.assertEqual(frames.indexAt(0.05), 1)
        self.assertEqual(frames.indexAt(0.2), 4)
        self.assertEqual(frames.indexAt(9.0), 8)

    def test_points_and_monitors(self):
        self.assertEqual(self.study.run(), 0)
        frames = FluidPlayback.Frames(self.study)
        points, triangles = frames.frame(4)
        self.assertIsNone(triangles)
        self.assertEqual(points.shape, (250, 3))
        drop = 0.5 * G * 0.2**2 * 1000.0
        self.assertAlmostEqual(float(points[:, 2].max()), 490.0 - drop, delta=2e-3)
        self.height.Label = "Level at the wall"
        rows = frames.monitorsAt(4)
        self.assertEqual(rows[0][0], "Level at the wall")
        self.assertEqual(rows[0][1], "Height")
        self.assertAlmostEqual(rows[0][2], 500.0 - drop, delta=1e-6)
        self.assertEqual(rows[0][3], "mm")
        self.assertEqual(rows[1][1], "Pressure")
        self.assertEqual(rows[1][3], "Pa")

    def test_particles_wrapped(self):
        # 250 particles 20 mm apart, a block 100 x 100 x 200: the surface
        # around them is closed and holds about the block
        import numpy

        self.assertEqual(self.study.run(), 0)
        frames = FluidPlayback.Frames(self.study)
        points, triangles, normals, spray = frames.surface(4)
        # a block at rest: none of it is spray
        self.assertEqual(spray.shape, (0, 3))
        self.assertEqual(normals.shape, points.shape)
        self.assertGreater(len(triangles), 100)
        self.assertLess(int(triangles.max()), len(points))
        lengths = numpy.linalg.norm(normals, axis=1)
        self.assertAlmostEqual(float(lengths.min()), 1.0, delta=1e-4)
        self.assertAlmostEqual(float(lengths.max()), 1.0, delta=1e-4)
        # closed: every edge once each way
        edges = numpy.concatenate(
            [triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]
        )
        there = set(map(tuple, edges.tolist()))
        self.assertEqual(len(there), len(edges))
        self.assertTrue(all((b, a) in there for a, b in there))
        a, b, c = (points[triangles[:, k]].astype(numpy.float64) for k in range(3))
        volume = float(numpy.einsum("ij,ij->i", a, numpy.cross(b, c)).sum()) / 6.0
        # less the rounding of its edges, much on a block five particles wide
        self.assertAlmostEqual(volume / (100.0 * 100.0 * 200.0), 0.95, delta=0.07)
        # the particles are inside it by half their spacing
        particles, _none = frames.frame(4)
        self.assertAlmostEqual(float(points[:, 2].max() - particles[:, 2].max()), 10.0, delta=1.5)


class TestDoubts(unittest.TestCase):
    """What the panel says of a run whose account of its energy does not
    hold."""

    @staticmethod
    def results(**changed):
        energy = {
            "Judged": True,
            "Rose": False,
            "Rise": 0.0,
            "RiseLimit": 0.1,
            "Lagged": False,
            "Made": 0.02,
            "MadeLimit": 0.2,
        }
        energy.update(changed)
        return {"Energy": energy}

    def test_nothing_against_a_run_that_holds(self):
        self.assertEqual(FluidPlayback.doubts(self.results()), [])
        # nor one that kept no account, or too short a one, or no results
        self.assertEqual(FluidPlayback.doubts({}), [])
        self.assertEqual(FluidPlayback.doubts(None), [])
        self.assertEqual(FluidPlayback.doubts(self.results(Judged=False, Lagged=True)), [])

    def test_the_lag_and_the_rise_each_say_so(self):
        (lag,) = FluidPlayback.doubts(self.results(Lagged=True, Made=0.3))
        self.assertIn("30%", lag)
        self.assertIn("20%", lag)
        self.assertIn("mechanism", lag)
        (rise,) = FluidPlayback.doubts(self.results(Rose=True, Rise=0.5))
        self.assertIn("50%", rise)
        self.assertIn("10%", rise)
        both = FluidPlayback.doubts(self.results(Lagged=True, Made=0.3, Rose=True, Rise=0.5))
        self.assertEqual(both, [lag, rise])


class TestSteadyDoubts(unittest.TestCase):
    """What the panel says of a steady flow that had not settled."""

    def test_a_flow_that_settled_has_nothing_against_it(self):
        self.assertEqual(FluidPlayback.doubts({"Steady": True, "Settled": True}), [])
        # nor has a run through time, which settles to nothing
        self.assertEqual(FluidPlayback.doubts({"Steady": False, "Settled": False}), [])

    def test_one_that_did_not_says_so(self):
        (found,) = FluidPlayback.doubts({"Steady": True, "Settled": False, "Times": [0.0, 2000.0]})
        self.assertIn("2000", found)
        self.assertIn("settled", found)

    @staticmethod
    def residuals(fields, marks, rows):
        import numpy

        return {
            "Fields": fields,
            "Marks": marks,
            "Count": len(rows),
            "Rows": numpy.array(rows, dtype=numpy.float64).tobytes(),
        }

    def test_residuals_falling_say_how_many_more_steps(self):
        """As the cavity on 0.5 mm cells (sec 14.16): its p falling tenfold
        every 400 steps, at 1e-5 after 2000 and held to 1e-7 -- some 800
        more settle it; its U long settled."""
        rows = [(step, 1e-9, 1e-3 * 10 ** (-(step - 1200) / 400.0)) for step in range(1, 2001)]
        found = self.residuals(["U", "p"], [1e-8, 1e-7], rows)
        (field,) = FluidPlayback.settling(found)
        self.assertEqual(field.name, "p")
        self.assertAlmostEqual(field.value, 1e-5, delta=1e-9)
        self.assertAlmostEqual(field.tenfold, 400.0, delta=1.0)
        self.assertAlmostEqual(field.more, 800.0, delta=2.0)
        self.assertFalse(field.stalled)
        (said,) = FluidPlayback.doubts(
            {"Steady": True, "Settled": False, "Times": [0.0, 2000.0], "Residuals": found}
        )
        self.assertIn("2000", said)
        self.assertIn("tenfold in some 400 steps", said)
        self.assertIn("800 more", said)
        # the steps to give it in all, rounded up to a 500
        self.assertIn("3000", said)

    def test_residuals_that_stopped_falling_say_more_steps_will_not_do(self):
        """The pipe with layers at its walls (sec 14.15): omega standing at
        1.6e-4, held to 1e-6, the rest under their marks."""
        rows = [
            (step, 1e-7, 1e-6, 1e-7, 1.6e-4 * (1.0 + 0.1 * (step % 7) / 7.0))
            for step in range(1, 3001)
        ]
        found = self.residuals(["U", "p", "k", "omega"], [1e-6, 1e-5, 1e-6, 1e-6], rows)
        (field,) = FluidPlayback.settling(found)
        self.assertEqual(field.name, "omega")
        self.assertTrue(field.stalled)
        self.assertIsNone(field.more)
        (said,) = FluidPlayback.doubts(
            {"Steady": True, "Settled": False, "Times": [0.0, 3000.0], "Residuals": found}
        )
        self.assertIn("omega", said)
        self.assertIn("stopped falling", said)
        self.assertNotIn("more steps should", said)

    def test_a_field_that_settled_or_too_few_steps_say_nothing_of_it(self):
        found = self.residuals(["U", "p"], [1e-8, 1e-7], [(1.0, 1e-9, 1e-8), (2.0, 1e-9, 1e-8)])
        self.assertEqual(FluidPlayback.settling(found), [])
        # results of before residuals were kept, or of none
        self.assertEqual(FluidPlayback.settling(None), [])
        self.assertEqual(FluidPlayback.settling(self.residuals([], [], [])), [])


class TestWarmthDoubts(unittest.TestCase):
    """What the panel says of a fluid whose warmth changed its weight by
    more than the way it was reckoned holds for (sec 14.31)."""

    @staticmethod
    def results(**changed):
        results = {
            "Steady": True,
            "Settled": True,
            "Heat": True,
            "Buoyancy": True,
            "Expansion": 3.4e-3,
            "Warmth": (290.0, 310.0),
        }
        results.update(changed)
        return results

    def test_nothing_against_a_small_change(self):
        # 6.8% of its weight between the coolest and the warmest
        self.assertEqual(FluidPlayback.doubts(self.results()), [])
        # nor of a fluid whose warmth did not change its weight, or of
        # results that kept no temperatures
        self.assertEqual(
            FluidPlayback.doubts(self.results(Buoyancy=False, Warmth=(290.0, 390.0))), []
        )
        self.assertEqual(FluidPlayback.doubts(self.results(Warmth=None)), [])
        self.assertEqual(FluidPlayback.doubts({"Steady": True, "Settled": True}), [])

    def test_a_great_change_says_so(self):
        (said,) = FluidPlayback.doubts(self.results(Warmth=(290.0, 340.0)))
        self.assertIn("50 K", said)
        self.assertIn("17%", said)
        self.assertIn("10%", said)
        self.assertEqual(FluidPlayback.warmthDoubts(self.results(Warmth=(290.0, 340.0))), [said])
        # through time too
        (again,) = FluidPlayback.doubts(self.results(Steady=False, Warmth=(290.0, 340.0)))
        self.assertEqual(again, said)


class TestVideoPlan(unittest.TestCase):
    """What Save Video makes of a study's frames (sec 14.56)."""

    def test_a_picture_a_frame_at_the_rate_play_shows_them(self):
        # a liquid's frames 0.02 s apart: fifty a second, as the run was
        plan = FluidPlayback.videoPlan([0.0, 0.02, 0.04], False, "Surface", False)
        self.assertEqual(plan, {"Mode": "Frames", "Count": 3, "Rate": 50})
        # never over sixty, nor under one
        self.assertEqual(
            FluidPlayback.videoPlan([0.0, 0.001, 0.002], False, "Particles", False)["Rate"], 60
        )
        self.assertEqual(
            FluidPlayback.videoPlan([0.0, 5.0], False, "Particles", False)["Rate"], 1
        )
        # a flow's fields no slower than ten a second, as Play has them
        self.assertEqual(FluidPlayback.videoPlan([0.0, 0.5, 1.0], False, "Fields", False)["Rate"], 10)
        self.assertEqual(
            FluidPlayback.videoPlan([0.0, 0.0002, 0.0004], False, "Fields", False)["Rate"], 60
        )
        # one frame alone is a video of one picture
        self.assertEqual(
            FluidPlayback.videoPlan([0.0], False, "Fields", False),
            {"Mode": "Frames", "Count": 1, "Rate": 10},
        )

    def test_a_steady_run(self):
        # its frames are steps: five a second
        steps = [0.0, 50.0, 100.0, 127.0]
        self.assertEqual(
            FluidPlayback.videoPlan(steps, True, "Fields", False),
            {"Mode": "Frames", "Count": 4, "Rate": 5},
        )
        # with its tracers shown the frame stays and the tracers go on:
        # six rounds of them, a round the ticks between two let go at a seed
        self.assertEqual(
            FluidPlayback.videoPlan(steps, True, "Fields", True),
            {"Mode": "Tracers", "Count": 240, "Rate": 25},
        )
        self.assertEqual(FluidPlayback.videoPlan(steps, True, "Fields", True, 10)["Count"], 60)
        # through time the tracers are each frame's own: a picture a frame
        self.assertEqual(
            FluidPlayback.videoPlan([0.0, 0.1], False, "Fields", True)["Mode"], "Frames"
        )

    def test_a_rate_chosen(self):
        # a run of a few thousandths of a second is over at once as Play
        # has it: the pictures a second can be chosen for the video
        times = [0.0, 0.0002, 0.0004]
        self.assertEqual(FluidPlayback.videoPlan(times, False, "Fields", False, rate=10)["Rate"], 10)
        self.assertEqual(FluidPlayback.videoPlan(times, True, "Fields", False, rate=25)["Rate"], 25)
        # none chosen is Play's
        self.assertEqual(FluidPlayback.videoPlan(times, False, "Fields", False, rate=0)["Rate"], 60)
        # the tracers of a steady flow go on at the panel's own ticks
        self.assertEqual(FluidPlayback.videoPlan(times, True, "Fields", True, rate=10)["Rate"], 25)


    def test_the_labels_keep_their_length(self):
        # through time: every time with the same decimals, every step of
        # the solver too, so the label does not jump from picture to picture
        labels = FluidPlayback.videoLabels(
            [0.0, 13.75, 14.0, 99.5, 109.8], [0.0, 0.062, 0.05, 0.05, 0.0621], False
        )
        self.assertEqual(
            labels,
            [
                "0.00 s",
                "13.75 s, the solver's step 0.062 s",
                "14.00 s, the solver's step 0.050 s",
                "99.50 s, the solver's step 0.050 s",
                "109.80 s, the solver's step 0.062 s",
            ],
        )
        # whole seconds stay whole; a very small step in powers of ten
        labels = FluidPlayback.videoLabels([0.0, 1.0, 2.0], [], False)
        self.assertEqual(labels, ["0 s", "1 s", "2 s"])
        labels = FluidPlayback.videoLabels([0.0, 0.0002, 0.0004], [0.0, 8.31e-06, 7.4e-06], False)
        self.assertEqual(labels[1:], [
            "0.0002 s, the solver's step 8.3e-06 s",
            "0.0004 s, the solver's step 7.4e-06 s",
        ])
        # a steady run counts steps
        self.assertEqual(FluidPlayback.videoLabels([0.0, 50.0, 113.0], [], True)[-1], "step 113")


class TestFlowDoubts(unittest.TestCase):
    """What the panel says of a steady flow whose Reynolds number, or whose
    cells at the walls, do not go with the way its eddies were had."""

    @staticmethod
    def results(**changed):
        results = {"Steady": True, "Settled": True, "Turbulence": "Laminar", "Reynolds": 10.0}
        results.update(changed)
        return results

    def test_a_slow_flow_in_layers_has_nothing_against_it(self):
        self.assertEqual(FluidPlayback.doubts(self.results()), [])
        # nor results made before the number was kept
        self.assertEqual(FluidPlayback.doubts(self.results(Reynolds=0.0)), [])
        self.assertEqual(FluidPlayback.doubts({"Steady": True, "Settled": True}), [])
        # nor a turbulent one that is fast, its wall cells in the model's range
        fast = self.results(Turbulence="KOmegaSST", Reynolds=1.0e5, WallUnits=(15.0, 124.0, 84.0))
        self.assertEqual(FluidPlayback.doubts(fast), [])
        # a run through time with no eddies modelled is not asked: it has
        # its own, as far as its cells show them
        self.assertEqual(FluidPlayback.doubts({"Steady": False, "Reynolds": 1.0e6}), [])

    def test_through_time_the_eddies_modelled_are_asked_the_same(self):
        # sec 14.51: wall cells too fine for the wall model, a flow too
        # slow for eddies -- each said as of a steady flow
        fine = {
            "Steady": False,
            "Turbulence": "KOmegaSST",
            "Reynolds": 3.0e4,
            "WallUnits": (7.0, 41.0, 27.0),
        }
        (found,) = FluidPlayback.flowDoubts(fine)
        self.assertIn("27", found)
        slow = dict(fine, Reynolds=500.0, WallUnits=None)
        (found,) = FluidPlayback.flowDoubts(slow)
        self.assertIn("laminar", found)
        well = dict(fine, WallUnits=(15.0, 124.0, 84.0))
        self.assertEqual(FluidPlayback.flowDoubts(well), [])

    def test_a_flow_still_changing_at_its_end_is_said(self):
        """A flow through time whose force still grows in swing, or still
        drifts, when the run ends; not one that swings as it swung, nor one
        at rest (sec 14.24)."""
        import math

        class Named:
            Label = "Across"

        def results(values, more=None):
            monitors = [{"Object": Named(), "Unit": "N", "Values": values}]
            if more is not None:
                monitors.append({"Object": None, "Source": "Drag", "Unit": "N", "Values": more})
            return {"Steady": False, "Steps": [(0.01, 0.01)] * 4, "Monitors": monitors}

        count = 800
        even = [math.sin(0.3 * i) for i in range(count)]
        self.assertEqual(FluidPlayback.doubts(results(even)), [])
        self.assertLess(FluidPlayback.cycleChange(even, 1.0), 0.01)
        # at rest, and with a second force that is nothing beside the first
        self.assertEqual(FluidPlayback.doubts(results([2.0] * count)), [])
        ripple = [1.0e-4 * i / count for i in range(count)]
        self.assertEqual(FluidPlayback.doubts(results([2.0] * count, ripple)), [])
        # the swing still growing: a tenth higher over the last eighth
        growing = [(1.0 + 0.8 * i / count) * math.sin(0.3 * i) for i in range(count)]
        (said,) = FluidPlayback.doubts(results(growing))
        self.assertIn("still changing", said)
        self.assertIn("Across", said)
        self.assertAlmostEqual(FluidPlayback.cycleChange(growing, 1.8), 0.1 / 1.8, delta=0.01)
        # drifting with no swing; the one named is the one that moved most
        drifting = [1.0 + 0.5 * i / count for i in range(count)]
        (said,) = FluidPlayback.doubts(results(even, drifting))
        self.assertIn("Drag", said)
        # a steady flow's steps are asked of its solver, not of this
        steady = results(growing)
        steady["Steady"] = True
        steady["Settled"] = True
        self.assertEqual(FluidPlayback.doubts(steady), [])
        # too few samples to say, and results with no steps kept
        self.assertEqual(FluidPlayback.doubts(results(growing[:30])), [])
        self.assertIsNone(FluidPlayback.cycleChange(growing[:30], 1.0))
        unkept = results(growing)
        unkept["Steps"] = []
        self.assertEqual(FluidPlayback.doubts(unkept), [])
        # the module's own, which a run going on is judged by (sec 14.26):
        # each on the scale of its kind, None with nothing to say
        import FluidApp

        self.assertEqual(FluidPlayback.CYCLE_WITHIN, 0.02)
        self.assertEqual(FluidPlayback.CYCLE_SAMPLES, 40)
        both = FluidApp.cycleChanges([even, ripple], [0, 0])
        self.assertLess(both[1], 1.0e-3)
        late = max(abs(v) for v in even[count // 2 :])
        self.assertAlmostEqual(both[0], FluidPlayback.cycleChange(even, late), places=12)
        self.assertGreater(FluidApp.cycleChanges([even, ripple], [0, 1])[1], 0.02)
        self.assertEqual(FluidApp.cycleChanges([growing[:30], [0.0] * count], [0, 1]), [None, None])

    def test_steps_held_by_one_cell_are_said(self):
        # steps as long as the cells allow, or nearly: nothing
        even = {"Steady": False, "Steps": [(0.0, 0.0)] + [(0.057, 0.067)] * 20}
        self.assertEqual(FluidPlayback.doubts(even), [])
        self.assertEqual(FluidPlayback.stepHeld(even), (0.057, 0.067))
        # nor of results that kept no steps
        self.assertEqual(FluidPlayback.doubts({"Steady": False, "Steps": []}), [])
        self.assertIsNone(FluidPlayback.stepHeld({"Steady": False}))
        # short steps at the start, from rest, are not the run's
        started = {"Steady": False, "Steps": [(0.005, 0.5)] * 5 + [(0.057, 0.067)] * 20}
        self.assertEqual(FluidPlayback.doubts(started), [])
        # a tenth of what the cells allow: a cell far smaller than the rest
        held = {"Steady": False, "Steps": [(0.0, 0.0)] + [(0.0053, 0.058)] * 20}
        (found,) = FluidPlayback.doubts(held)
        self.assertIn("0.0053", found)
        self.assertIn("0.058", found)
        self.assertIn("11 times", found)

    def test_a_fast_flow_taken_as_in_layers_says_so(self):
        (found,) = FluidPlayback.doubts(self.results(Reynolds=100000.0))
        self.assertIn("100000", found)
        self.assertIn("turbulent", found)

    def test_a_slow_flow_taken_as_turbulent_says_so(self):
        slow = self.results(Turbulence="KOmegaSST", Reynolds=500.0, WallUnits=None)
        (found,) = FluidPlayback.doubts(slow)
        self.assertIn("500", found)
        self.assertIn("laminar", found)

    def test_wall_cells_too_fine_say_so_and_by_how_much(self):
        fine = self.results(Turbulence="KOmegaSST", Reynolds=3.0e4, WallUnits=(7.0, 41.0, 27.0))
        (found,) = FluidPlayback.doubts(fine)
        self.assertIn("27", found)
        self.assertIn("2.2 times", found)
        # and too coarse
        coarse = self.results(
            Turbulence="KOmegaSST", Reynolds=1.0e6, WallUnits=(272.0, 1915.0, 1370.0)
        )
        (found,) = FluidPlayback.doubts(coarse)
        self.assertIn("1370", found)
        self.assertIn("2.7 times finer", found)
        # a laminar flow has no wall model to be out of range
        self.assertEqual(FluidPlayback.doubts(self.results(WallUnits=(1.0, 2.0, 1.5))), [])

    def test_wall_layers_are_held_to_their_own_range(self):
        # layers at the walls put the first cell under a wall unit: that is
        # what they are for, and nothing is said of it -- the faces they
        # did not reach (the most) neither
        layered = self.results(
            Turbulence="KOmegaSST",
            Reynolds=3.0e4,
            WallUnits=(0.1, 74.0, 0.6),
            WallLayers=17,
            FirstLayer=2.0e-6,
        )
        self.assertEqual(FluidPlayback.doubts(layered), [])
        # over a wall unit in the mean the layers are too thick for the flow
        # there was: the friction was 3% to 5% under at one
        thick = dict(layered, WallUnits=(0.5, 74.0, 2.5))
        (found,) = FluidPlayback.doubts(thick)
        self.assertIn("2.5", found)
        self.assertIn("layers", found)
        # and the wall model's range is not theirs
        self.assertEqual(FluidPlayback.doubts(dict(layered, WallUnits=(0.1, 2.0, 0.9))), [])


class TestColors(unittest.TestCase):
    """A field's values as colours: blue the least, red the most."""

    def test_the_ends_and_between(self):
        import numpy

        values = numpy.array([0.0, 50.0, 100.0, -20.0, 300.0], dtype=numpy.float32)
        colors = FluidPlayback.colorsOf(values, 0.0, 100.0)
        self.assertEqual(colors.shape, (5, 3))
        self.assertEqual(colors.dtype, numpy.float32)
        low, middle, high, under, over = colors
        self.assertGreater(low[2], low[0])
        self.assertGreater(high[0], high[2])
        self.assertGreater(middle[1], max(middle[0], middle[2]))
        # what is past an end has the end's colour
        self.assertEqual(tuple(under), tuple(low))
        self.assertEqual(tuple(over), tuple(high))
        # all of one value: no range to spread over, and no fault
        flat = FluidPlayback.colorsOf(values, 5.0, 5.0)
        self.assertEqual(flat.shape, (5, 3))
        self.assertTrue(numpy.isfinite(flat).all())

    def test_the_range_of_a_field(self):
        import numpy

        values = numpy.array([3.0, -1.0, 7.5], dtype=numpy.float32)
        self.assertEqual(FluidPlayback.rangeOf(values), (-1.0, 7.5))
        self.assertEqual(FluidPlayback.rangeOf(values[:0]), (0.0, 0.0))

    def test_what_went_through(self):
        # 7.854e-6 m^3/s is 7.854 ml/s
        self.assertEqual(FluidPlayback.flowText(7.854e-6), "7.854 ml/s")
        self.assertEqual(FluidPlayback.flowText(2.5e-3), "2.5 l/s")
        self.assertEqual(FluidPlayback.flowText(0.0), "0 ml/s")


def flatCut():
    """A cut across z, 4 x 2 mm on a grid of 1 mm: the flow along x, as
    fast (m/s) as it is far along y (mm)."""
    import numpy

    grid = numpy.array([[i, j] for j in range(3) for i in range(5)], dtype=numpy.int32)
    points = numpy.array([[i, j, 0.0] for i, j in grid], dtype=numpy.float32)
    velocity = numpy.array([[float(j), 0.0, 0.0] for _i, j in grid], dtype=numpy.float32)
    triangles = numpy.array([[0, 1, 6], [0, 6, 5]], dtype=numpy.int32)
    outline = numpy.array([[0, 0, 0], [4, 0, 0], [4, 0, 0], [4, 2, 0]], dtype=numpy.float32)
    pressure = numpy.arange(15, dtype=numpy.float32)
    return FluidPlayback.Cut(
        points, triangles, velocity, pressure, outline, grid, 1.0, (0, 0, 0), (0, 0, 1)
    )


def twoPaths():
    """A path of five points along x and one of three along y, a point
    each ms."""
    import numpy

    points = numpy.array(
        [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [4, 0, 0], [0, 1, 0], [0, 2, 0], [0, 3, 0]],
        dtype=numpy.float32,
    )
    speeds = numpy.array([1, 1, 2, 2, 1, 3, 3, 3], dtype=numpy.float32)
    return FluidPlayback.Paths(points, speeds, numpy.array([0, 5, 8], dtype=numpy.int32), 0.001)


class TestCutArrows(unittest.TestCase):
    """How far apart a cut's arrows are."""

    def test_arrows_on_the_largest_squares_corners(self):
        import numpy

        cut = flatCut()
        # 5 points along: some thirty arrows would be each point
        self.assertEqual(FluidPlayback.arrowsEvery(cut), 1)
        self.assertEqual(FluidPlayback.arrowsEvery(cut, 2), 2)
        # where the far cells' squares are 4 steps a side, only their
        # corners are had everywhere: whole squares apart
        cut.coarsest = 4
        self.assertEqual(FluidPlayback.arrowsEvery(cut), 4)
        cut.grid = cut.grid * 40
        self.assertEqual(FluidPlayback.arrowsEvery(cut), 8)
        self.assertEqual(FluidPlayback.arrowsEvery(cut, 16), 12)
        none = FluidPlayback.Cut(
            numpy.zeros((0, 3), dtype=numpy.float32),
            numpy.zeros((0, 3), dtype=numpy.int32),
            numpy.zeros((0, 3), dtype=numpy.float32),
            numpy.zeros(0, dtype=numpy.float32),
            numpy.zeros((0, 3), dtype=numpy.float32),
            numpy.zeros((0, 2), dtype=numpy.int32),
            1.0,
            (0, 0, 0),
            (0, 0, 1),
        )
        self.assertEqual(FluidPlayback.arrowsEvery(none), 1)


class TestTracers(unittest.TestCase):
    """Tracers in a steady flow: where they are let go, where they are at a
    tick, and the faces they are seen before."""

    def test_the_tracers_at_a_tick(self):
        paths = twoPaths()
        self.assertEqual(len(paths), 2)
        self.assertEqual(paths.longest(), 5)
        # one let go each third tick: at tick 0 those 0 and 3 points along
        points, speeds = paths.at(0, 3)
        self.assertEqual(points.tolist(), [[0, 0, 0], [3, 0, 0], [0, 1, 0]])
        self.assertEqual(speeds.tolist(), [1.0, 2.0, 3.0])
        # a tick on each has gone a point
        points, _speeds = paths.at(1, 3)
        self.assertEqual(points.tolist(), [[1, 0, 0], [4, 0, 0], [0, 2, 0]])
        # and after three ticks it is as it was
        self.assertEqual(paths.at(3, 3)[0].tolist(), paths.at(0, 3)[0].tolist())
        # every tick: all of them
        self.assertEqual(len(paths.at(7, 1)[0]), 8)
        # no more than two on a path at once: the path of five points has
        # one let go each third tick (5 over 2, rounded up), the path of
        # three each second
        self.assertEqual(
            paths.at(0, 1, 2)[0].tolist(), [[0, 0, 0], [3, 0, 0], [0, 1, 0], [0, 3, 0]]
        )
        self.assertEqual(paths.at(1, 1, 2)[0].tolist(), [[1, 0, 0], [4, 0, 0], [0, 2, 0]])
        # a path short enough is as without
        self.assertEqual(paths.at(0, 3, 2)[0].tolist(), paths.at(0, 3)[0].tolist())

    def test_the_paths_as_lines(self):
        import numpy

        paths = twoPaths()
        points, counts = paths.lines()
        self.assertEqual(len(points), 8)
        self.assertEqual(counts.tolist(), [5, 3])
        # a path of one point is no line; no paths, none
        one = FluidPlayback.Paths(
            paths.points[:6], paths.speeds[:6], numpy.array([0, 5, 6], dtype=numpy.int32), 0.001
        )
        points, counts = one.lines()
        self.assertEqual((len(points), counts.tolist()), (5, [5]))
        none = FluidPlayback.Paths(
            paths.points[:0], paths.speeds[:0], numpy.zeros(0, dtype=numpy.int32), 0.0
        )
        self.assertEqual((len(none), none.longest(), len(none.at(0, 2)[0])), (0, 0, 0))
        self.assertEqual(len(none.lines()[1]), 0)

    def test_tracers_carried_through_time(self):
        import numpy

        class Along:
            """Four frames a second apart, the last three with the fluid
            inside: a box from x 0 to 10 mm, all of it going 2 mm/s along
            x, then 1 mm/s along y."""

            inside = [1, 2, 3]
            times = [0.0, 1.0, 2.0, 3.0]
            asked = []

            def flow(self, index):
                return (0.002, 0.0, 0.0) if index < 2 else (0.0, 0.001, 0.0)

            def insideOf(self, index):
                cells = numpy.zeros((1, 3), numpy.float32)
                return cells, numpy.array([self.flow(index)], numpy.float32), cells[:, 0]

            def paths(self, index, seeds, interval=0.0, most=2000):
                self.asked.append((index, most))
                points, starts = [], [0]
                flow = numpy.array(self.flow(index)) * 1000.0
                for seed in numpy.asarray(seeds, dtype=numpy.float64).reshape(-1, 3):
                    for k in range(most):
                        at = seed + flow * interval * k
                        if not 0.0 <= at[0] <= 10.0:
                            break
                        points.append(at)
                    starts.append(len(points))
                points = numpy.array(points, numpy.float32).reshape(-1, 3)
                return FluidPlayback.Paths(
                    points,
                    numpy.full(len(points), numpy.linalg.norm(self.flow(index)), numpy.float32),
                    numpy.array(starts, numpy.int32),
                    interval,
                )

        frames = Along()
        streaks = FluidPlayback.Streaks(frames, [[1.0, 0.0, 0.0], [9.0, 0.0, 0.0]], 1.0)
        # the frame without the fluid inside has none
        self.assertEqual(len(streaks.at(0)[0]), 0)
        # the first with it: the seeds themselves
        points, speeds = streaks.at(1)
        self.assertEqual(points.tolist(), [[1, 0, 0], [9, 0, 0]])
        self.assertEqual(speeds.tolist(), [numpy.float32(0.002)] * 2)
        # a frame on: the first seed's tracer 2 mm along, the second's
        # gone out of the fluid, and a new one at each seed
        points, _speeds = streaks.at(2)
        numpy.testing.assert_allclose(points, [[3, 0, 0], [1, 0, 0], [9, 0, 0]], atol=1e-5)
        # carried in steps of half a cell at the fastest: four of them, or
        # five as the speed is rounded
        self.assertTrue({(1, 5), (1, 6)} & set(frames.asked), frames.asked)
        # the next frame's flow is another: by the flow of the frame left
        points, speeds = streaks.at(3)
        numpy.testing.assert_allclose(
            points, [[3, 1, 0], [1, 1, 0], [9, 1, 0], [1, 0, 0], [9, 0, 0]], atol=1e-5
        )
        self.assertEqual(speeds.tolist(), [numpy.float32(0.001)] * 5)
        # asked again nothing is followed again; asked first of the last
        # frame, the ones before are found on the way
        count = len(frames.asked)
        streaks.at(3), streaks.at(2)
        self.assertEqual(len(frames.asked), count)
        again = FluidPlayback.Streaks(frames, [[1.0, 0.0, 0.0], [9.0, 0.0, 0.0]], 1.0)
        numpy.testing.assert_allclose(again.at(3)[0], points, atol=1e-5)
        # no seeds, no tracers
        self.assertEqual(len(FluidPlayback.Streaks(frames, [], 1.0).at(3)[0]), 0)

    def test_seeds_at_an_inlet(self):
        import numpy

        # cells 1 mm apart from x 0.5 to 9.5, four across; the fluid goes
        # along x but for one cell of the first layer, which goes back
        points = numpy.array(
            [[0.5 + i, 0.5 + j, 0.5] for i in range(10) for j in range(4)], dtype=numpy.float32
        )
        velocity = numpy.tile(numpy.array([1.0, 0.0, 0.0], dtype=numpy.float32), (40, 1))
        velocity[3] = (-1.0, 0.0, 0.0)
        seeds = FluidPlayback.seedsAt(points, velocity, (0, 2, 0.5), (1, 0, 0), 1.0, 10)
        self.assertEqual(seeds.tolist(), [[0.5, 0.5, 0.5], [0.5, 1.5, 0.5], [0.5, 2.5, 0.5]])
        # thinned evenly to as many as asked, the ends kept
        seeds = FluidPlayback.seedsAt(points, velocity, (0, 2, 0.5), (1, 0, 0), 1.0, 2)
        self.assertEqual(seeds.tolist(), [[0.5, 0.5, 0.5], [0.5, 2.5, 0.5]])
        # the plane the other way about: nothing comes in there
        self.assertEqual(
            len(FluidPlayback.seedsAt(points, velocity, (0, 2, 0.5), (-1, 0, 0), 1.0, 10)), 0
        )

    def test_seeds_along_a_line_of_sight(self):
        import numpy

        # cells 1 mm apart: a slab from z 0.5 to 9.5, four by four across
        points = numpy.array(
            [[0.5 + i, 0.5 + j, 0.5 + k] for i in range(4) for j in range(4) for k in range(10)],
            dtype=numpy.float32,
        )
        # looking down z through the slab's middle: tracers all the way
        # through the fluid, evenly, the first and last cells' depths kept
        seeds = FluidPlayback.seedsAlong(points, (2.0, 2.0, 50.0), (0, 0, -1), 1.0, 4)
        self.assertEqual(seeds.dtype, numpy.float32)
        self.assertEqual(seeds.tolist(), [[2, 2, 9.5], [2, 2, 6.5], [2, 2, 3.5], [2, 2, 0.5]])
        # fewer cells than asked for: one at each
        seeds = FluidPlayback.seedsAlong(points, (2.0, 2.0, 50.0), (0, 0, -1), 1.0, 40)
        self.assertEqual(len(seeds), 10)
        # the direction need not be of length one
        seeds = FluidPlayback.seedsAlong(points, (2.0, 2.0, 50.0), (0, 0, -7), 1.0, 4)
        self.assertEqual(seeds[0].tolist(), [2, 2, 9.5])
        # past the fluid's side: none
        self.assertEqual(
            FluidPlayback.seedsAlong(points, (9.0, 2.0, 50.0), (0, 0, -1), 1.0, 4).shape, (0, 3)
        )
        self.assertEqual(
            FluidPlayback.seedsAlong(points[:0], (2.0, 2.0, 50.0), (0, 0, -1), 1.0, 4).shape,
            (0, 3),
        )

    def test_seeds_at_a_place_on_a_plane(self):
        import numpy

        points = numpy.array(
            [[0.5 + i, 0.5 + j, 0.5 + k] for i in range(4) for j in range(4) for k in range(10)],
            dtype=numpy.float32,
        )
        # where a line of sight meets a plane
        place = FluidPlayback.sightOnPlane((2.0, 2.0, 50.0), (0, 0, -1), (0, 0, 5.0), (0, 0, 1))
        self.assertEqual(tuple(place), (2.0, 2.0, 5.0))
        place = FluidPlayback.sightOnPlane((0.0, 2.0, 7.0), (1, 0, -1), (0, 0, 5.0), (0, 0, -1))
        self.assertEqual(tuple(place), (2.0, 2.0, 5.0))
        # along the plane, or with the plane behind: nowhere
        self.assertIsNone(
            FluidPlayback.sightOnPlane((2.0, 2.0, 50.0), (1, 0, 0), (0, 0, 5.0), (0, 0, 1))
        )
        self.assertIsNone(
            FluidPlayback.sightOnPlane((2.0, 2.0, 50.0), (0, 0, 1), (0, 0, 5.0), (0, 0, 1))
        )
        # the place and one a cell from it each way in the plane
        seeds = FluidPlayback.seedsAbout(points, (2.0, 2.0, 5.0), (0, 0, 1), 1.0)
        self.assertEqual(len(seeds), 5)
        self.assertEqual(seeds[0].tolist(), [2, 2, 5])
        self.assertTrue((seeds[:, 2] == 5.0).all())
        self.assertEqual(
            sorted(round(float(d), 5) for d in numpy.abs(seeds[1:] - seeds[0]).sum(axis=1)),
            [1.0, 1.0, 1.0, 1.0],
        )
        # at the fluid's edge only those in it; off it, none
        seeds = FluidPlayback.seedsAbout(points, (0.2, 2.0, 5.0), (0, 0, 1), 1.0)
        self.assertEqual(len(seeds), 4)
        self.assertEqual(
            FluidPlayback.seedsAbout(points, (9.0, 2.0, 5.0), (0, 0, 1), 1.0).shape, (0, 3)
        )

    def test_the_faces_seen_from_inside(self):
        import numpy

        # a tetrahedron wound outwards
        points = numpy.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=numpy.float32)
        triangles = numpy.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]], dtype=numpy.int32)
        # looking down z: the floor faces away, the three above it do not
        kept = FluidPlayback.facingAway(points, triangles, (0, 0, -1))
        self.assertEqual(kept.tolist(), [[0, 2, 1]])
        # looking up: the slanted one only
        kept = FluidPlayback.facingAway(points, triangles, (0, 0, 1))
        self.assertEqual(kept.tolist(), [[1, 2, 3]])
        self.assertEqual(len(FluidPlayback.facingAway(points, triangles[:0], (0, 0, 1))), 0)


class TestCuts(unittest.TestCase):
    """A cut through the fluid: what is left of the faces, and the arrows."""

    def test_the_faces_behind_a_plane(self):
        import numpy

        points = numpy.array(
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 5], [1, 0, 5], [0, 1, 5]],
            dtype=numpy.float32,
        )
        triangles = numpy.array([[0, 1, 2], [3, 4, 5], [0, 1, 3]], dtype=numpy.int32)
        # across z at 2: the face under it stays, the one over it and the
        # one through it go
        kept = FluidPlayback.behind(points, triangles, (0, 0, 2), (0, 0, 1))
        self.assertEqual(kept.tolist(), [[0, 1, 2]])
        # seen from the other side: the other one
        kept = FluidPlayback.behind(points, triangles, (0, 0, 2), (0, 0, -1))
        self.assertEqual(kept.tolist(), [[3, 4, 5]])

    def test_how_fast(self):
        speed = FluidPlayback.speedOf([[3.0, 4.0, 0.0], [0.0, 0.0, 0.0]])
        self.assertEqual(speed.tolist(), [5.0, 0.0])
        self.assertEqual(flatCut().speed().tolist()[5:7], [1.0, 1.0])

    def test_arrows_of_the_flow(self):
        cut = flatCut()
        # every second point each way: x 0, 2, 4 at y 0 and 2 -- and the
        # fluid stands still at y 0, so three
        points, lines = FluidPlayback.arrowsOf(cut, 2, 1.5)
        self.assertEqual(len(lines), 3 * 7)
        self.assertEqual(len(points), 3 * 4)
        self.assertEqual(lines[:7].tolist(), [0, 3, -1, 6, 3, 9, -1])
        # the fastest is as long as asked, along the flow
        self.assertEqual(points[0].tolist(), [0.0, 2.0, 0.0])
        self.assertEqual(points[3].tolist(), [1.5, 2.0, 0.0])
        # its head: two strokes back from the tip, either side, in the plane
        left, right = points[6], points[9]
        self.assertAlmostEqual(float(left[0]), 1.05, places=5)
        self.assertAlmostEqual(float(left[1] + right[1]), 4.0, places=5)
        self.assertNotAlmostEqual(float(left[1]), 2.0, places=2)
        self.assertEqual(float(left[2]), 0.0)
        # every point: the ten that move
        points, lines = FluidPlayback.arrowsOf(cut, 1, 1.0)
        self.assertEqual(len(lines), 10 * 7)
        # none of nothing, and none of no length
        self.assertEqual(len(FluidPlayback.arrowsOf(cut, 1, 0.0)[1]), 0)
        import numpy

        still = flatCut()
        still.velocity = numpy.zeros_like(still.velocity)
        self.assertEqual(len(FluidPlayback.arrowsOf(still, 1, 1.0)[1]), 0)

    def test_a_flow_straight_through_the_plane(self):
        import numpy

        cut = flatCut()
        cut.velocity = numpy.array([[0.0, 0.0, 2.0]] * 15, dtype=numpy.float32)
        points, lines = FluidPlayback.arrowsOf(cut, 4, 1.0)
        self.assertEqual(len(lines), 2 * 7)
        self.assertTrue(numpy.isfinite(points).all())
        self.assertEqual(points[2].tolist(), [0.0, 0.0, 1.0])

    def test_the_plane_across_a_box(self):
        base, normal = FluidPlayback.cutPlane((0, -5, -5), (100, 5, 5), 0, 0.25)
        self.assertEqual(tuple(base), (25.0, 0.0, 0.0))
        self.assertEqual(tuple(normal), (1.0, 0.0, 0.0))
        base, normal = FluidPlayback.cutPlane((0, -5, -5), (100, 5, 5), 2, 0.5)
        self.assertEqual(tuple(base), (50.0, 0.0, 0.0))
        self.assertEqual(tuple(normal), (0.0, 0.0, 1.0))
        # never on the box's very end
        base, _normal = FluidPlayback.cutPlane((0, -5, -5), (100, 5, 5), 0, 1.0)
        self.assertLess(base[0], 100.0)
        self.assertGreater(base[0], 99.0)


class TestSetUp(FluidCase):
    def test_active_study(self):
        self.assertEqual(FluidPlayback.activeStudy(), self.study)
        self.assertEqual(FluidPlayback.activeStudy([self.fluid]), self.study)
        self.assertEqual(FluidPlayback.studyOf(self.height), self.study)
        self.assertIsNone(FluidPlayback.studyOf(self.water))
        other = FluidPlayback.makeStudy(self.doc, [self.floor])
        # two studies and none selected: nobody's guess
        self.assertIsNone(FluidPlayback.activeStudy())
        self.assertEqual(FluidPlayback.activeStudy([other]), other)
        self.assertEqual(other.Walls, [self.floor])

    def test_solids_only(self):
        sheet = self.doc.addObject("Part::Plane", "Sheet")
        self.doc.recompute()
        got = FluidPlayback.solidsOf([self.floor, sheet, self.study, self.fluid, self.water])
        self.assertEqual(got, [self.floor, self.water])

    def test_add_fluid_and_monitor(self):
        study = FluidPlayback.makeStudy(self.doc, [self.floor])
        fluid = FluidPlayback.addFluid(study, self.water)
        monitor = FluidPlayback.addMonitor(study, "Pressure", App.Vector(1, 2, 3))
        self.assertEqual(study.Group, [fluid, monitor])
        self.assertEqual(fluid.Volume, self.water)
        self.assertEqual(monitor.Kind, "Pressure")
        self.assertEqual(monitor.Point, App.Vector(1, 2, 3))
        study.Backend = "FreeFall"
        study.Resolution = 20
        self.assertEqual(study.buildModel()["Monitors"], 1)
        self.assertEqual(study.run(), 0)


class TestMovedParts(FluidCase):
    """A block the fluid moves, put where a frame has it and back
    (docs/FluidSimulation.md sec 12, S4): on the test data it falls 110 to
    the space's floor."""

    def addBlock(self):
        self.block = self.doc.addObject("Part::Box", "Block")
        self.block.Length, self.block.Width, self.block.Height = 50, 50, 50
        self.block.Placement.Base = App.Vector(200, 75, 100)
        return self.block

    def run_with(self, block):
        self.body = FluidPlayback.addBody(self.study, block, 600.0)
        self.assertEqual(self.body.Part, block)
        self.assertAlmostEqual(self.body.Density.getValueAs("kg/m^3").Value, 600.0, delta=1e-9)
        self.assertIn(self.body, self.study.Group)
        self.doc.recompute()
        self.assertEqual(self.study.run(), 0, self.study.Status)
        return FluidPlayback.Frames(self.study)

    def test_moved_and_put_back(self):
        block = self.addBlock()
        frames = self.run_with(block)
        self.assertEqual(frames.bodies, [block])
        fall = 0.5 * G * 0.1**2 * 1000.0
        self.assertAlmostEqual(frames.motions(2)[0].Base.z, -fall, delta=1e-9)
        moved = FluidPlayback.MovedParts(frames)
        moved.show(2)
        self.assertAlmostEqual(block.Placement.Base.z, 100.0 - fall, delta=1e-9)
        self.assertAlmostEqual(block.Placement.Base.x, 200.0, delta=1e-9)
        # from where it stood, not from where the last frame put it
        moved.show(8)
        self.assertAlmostEqual(block.Placement.Base.z, -10.0, delta=1e-9)
        moved.show(0)
        self.assertAlmostEqual(block.Placement.Base.z, 100.0, delta=1e-9)
        moved.show(8)
        moved.restore()
        self.assertEqual(block.Placement.Base, App.Vector(200, 75, 100))
        # and the study is of the model it ran
        self.assertFalse(self.study.isStale())
        # put back, it stays: nothing is kept of the frames
        moved.restore()
        self.assertEqual(block.Placement.Base, App.Vector(200, 75, 100))

    def test_a_part_inside_a_turned_group(self):
        # the block in a group that is turned a quarter about x and set
        # aside: the model's down is not the block's own
        block = self.addBlock()
        group = self.doc.addObject("App::Part", "Group")
        group.Placement = App.Placement(
            App.Vector(10, 0, 300), App.Rotation(App.Vector(1, 0, 0), 90)
        )
        group.addObject(block)
        self.doc.recompute()
        start = block.getGlobalPlacement()
        own = block.Placement
        self.assertNotEqual(start.Base, own.Base)
        frames = self.run_with(block)
        moved = FluidPlayback.MovedParts(frames)
        moved.show(2)
        fall = frames.motions(2)[0].Base.z
        self.assertLess(fall, -10.0)
        now = block.getGlobalPlacement()
        self.assertAlmostEqual(now.Base.z, start.Base.z + fall, delta=1e-9)
        self.assertAlmostEqual(now.Base.x, start.Base.x, delta=1e-9)
        self.assertAlmostEqual(now.Base.y, start.Base.y, delta=1e-9)
        self.assertTrue(now.Rotation.isSame(start.Rotation, 1e-12))
        moved.restore()
        self.assertTrue(block.Placement.isSame(own, 1e-12))

    def test_nothing_moved(self):
        self.assertEqual(self.study.run(), 0)
        frames = FluidPlayback.Frames(self.study)
        self.assertEqual(frames.bodies, [])
        self.assertEqual(frames.motions(1), [])
        moved = FluidPlayback.MovedParts(frames)
        moved.show(1)
        moved.restore()


class TestFrameView(unittest.TestCase):
    def setUp(self):
        try:
            from pivy import coin
        except ImportError:
            self.skipTest("pivy is not installed")
        self.coin = coin
        self.parent = coin.SoSeparator()
        self.parent.ref()

    def tearDown(self):
        self.parent.unref()

    def test_particles_then_fewer(self):
        import numpy

        view = FluidPlayback.FrameView(self.parent)
        points = numpy.arange(30, dtype=numpy.float32).reshape(10, 3)
        self.assertTrue(view.show(points))
        self.assertEqual(self.parent.getNumChildren(), 1)
        self.assertEqual(view.count(), 10)
        self.assertEqual(view.points.numPoints.getValue(), 10)
        self.assertEqual(view.switch.whichChild.getValue(), 0)
        self.assertEqual(tuple(view.coords.point[7].getValue()), (21.0, 22.0, 23.0))
        # a frame with fewer: none of the last one's left over
        self.assertTrue(view.show(points[:4]))
        self.assertEqual(self.parent.getNumChildren(), 1)
        self.assertEqual(view.count(), 4)
        self.assertEqual(view.points.numPoints.getValue(), 4)
        self.assertTrue(view.show(numpy.zeros((0, 3), dtype=numpy.float32)))
        self.assertEqual(view.count(), 0)
        view.remove()
        self.assertEqual(self.parent.getNumChildren(), 0)

    def test_surface(self):
        import numpy

        view = FluidPlayback.FrameView(self.parent)
        points = numpy.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=numpy.float32)
        triangles = numpy.array([[0, 1, 2], [0, 2, 3]], dtype=numpy.int32)
        self.assertTrue(view.show(points, triangles))
        self.assertEqual(view.switch.whichChild.getValue(), 1)
        index = [view.faces.coordIndex[i] for i in range(view.faces.coordIndex.getNum())]
        self.assertEqual(index, [0, 1, 2, -1, 0, 2, 3, -1])
        # and back to particles
        self.assertTrue(view.show(points))
        self.assertEqual(view.switch.whichChild.getValue(), 0)
        view.remove()

    def test_a_field_is_coloured_by_its_values(self):
        import numpy

        view = FluidPlayback.FrameView(self.parent)
        points = numpy.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=numpy.float32)
        triangles = numpy.array([[0, 1, 2], [0, 2, 3]], dtype=numpy.int32)
        values = numpy.array([0.0, 10.0, 20.0, 5.0], dtype=numpy.float32)
        self.assertTrue(view.showField(points, triangles, values, 0.0, 20.0))
        self.assertEqual(view.switch.whichChild.getValue(), view.FIELD)
        self.assertEqual(view.field.coordIndex.getNum(), 8)
        self.assertEqual(view.colors.diffuseColor.getNum(), 4)
        want = FluidPlayback.colorsOf(values, 0.0, 20.0)
        for got, expected in zip(view.colors.diffuseColor[2].getValue(), want[2]):
            self.assertAlmostEqual(got, float(expected), places=5)
        # the other shapes keep nothing, and a surface after it none of it
        self.assertEqual(view.faces.coordIndex.getNum(), 0)
        self.assertTrue(view.show(points, triangles))
        self.assertEqual(view.switch.whichChild.getValue(), view.SURFACE)
        self.assertEqual(view.field.coordIndex.getNum(), 0)
        view.remove()

    def test_a_cut_is_drawn_with_its_outline_and_arrows(self):
        view = FluidPlayback.CutView(self.parent)
        cut = flatCut()
        arrows = FluidPlayback.arrowsOf(cut, 2, 1.5)
        self.assertTrue(view.show(cut, cut.speed(), 0.0, 2.0, arrows))
        self.assertEqual(view.count(), 15)
        self.assertEqual(view.faces.coordIndex.getNum(), 8)
        self.assertEqual(view.colors.diffuseColor.getNum(), 15)
        want = FluidPlayback.colorsOf(cut.speed(), 0.0, 2.0)
        for got, expected in zip(view.colors.diffuseColor[12].getValue(), want[12]):
            self.assertAlmostEqual(got, float(expected), places=5)
        # the outline: two pieces of two ends
        self.assertEqual(view.edgeCoords.point.getNum(), 4)
        self.assertEqual([view.edges.numVertices[k] for k in range(2)], [2, 2])
        self.assertEqual(view.arrowCount(), 3)
        # drawn again without arrows: none are left
        self.assertTrue(view.show(cut, cut.pressure, 0.0, 14.0))
        self.assertEqual(view.arrowCount(), 0)
        self.assertEqual(view.count(), 15)
        view.remove()
        self.assertEqual(view.count(), 0)

    def test_tracers_are_drawn_with_their_paths(self):
        view = FluidPlayback.TracerView(self.parent)
        paths = twoPaths()
        self.assertTrue(view.showPaths(paths))
        self.assertEqual(view.lineCount(), 2)
        self.assertEqual([view.lines.numVertices[k] for k in range(2)], [5, 3])
        points, speeds = paths.at(0, 3)
        self.assertTrue(view.show(points, speeds, 0.0, 3.0))
        self.assertEqual(view.count(), 3)
        want = FluidPlayback.colorsOf(speeds, 0.0, 3.0)
        for got, expected in zip(view.colors.diffuseColor[2].getValue(), want[2]):
            self.assertAlmostEqual(got, float(expected), places=5)
        # the next tick's replace them; none, and none are left
        self.assertTrue(view.show(*paths.at(1, 5), 0.0, 3.0))
        self.assertEqual(view.count(), 2)
        self.assertTrue(view.show(points[:0], speeds[:0], 0.0, 3.0))
        self.assertEqual(view.count(), 0)
        self.assertTrue(view.showPaths(None))
        self.assertEqual(view.lineCount(), 0)
        view.remove()
        self.assertEqual(view.count(), 0)

    def test_body(self):
        import numpy

        view = FluidPlayback.FrameView(self.parent)
        points = numpy.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=numpy.float32)
        triangles = numpy.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]], dtype=numpy.int32)
        normals = numpy.array([[-1, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=numpy.float32)
        self.assertTrue(view.show(points, triangles, normals))
        self.assertEqual(view.switch.whichChild.getValue(), view.BODY)
        self.assertEqual(view.body.coordIndex.getNum(), 16)
        self.assertEqual(view.normals.vector.getNum(), 4)
        self.assertEqual(tuple(view.normals.vector[3].getValue()), (0.0, 0.0, 1.0))
        self.assertEqual(view.mist.numPoints.getValue(), 0)
        # with its spray: so many points of mist
        spray = numpy.array([[5, 5, 5], [6, 5, 5], [7, 5, 5]], dtype=numpy.float32)
        self.assertTrue(view.show(points, triangles, normals, spray))
        self.assertEqual(view.mist.numPoints.getValue(), 3)
        self.assertEqual(tuple(view.mistCoords.point[2].getValue()), (7.0, 5.0, 5.0))
        # a surface with no normals after it: the body keeps nothing, and
        # no spray is left
        self.assertTrue(view.show(points, triangles[:2]))
        self.assertEqual(view.switch.whichChild.getValue(), view.SURFACE)
        self.assertEqual(view.body.coordIndex.getNum(), 0)
        self.assertEqual(view.mist.numPoints.getValue(), 0)
        self.assertEqual(view.faces.coordIndex.getNum(), 8)
        view.remove()


class TestTurnedParts(unittest.TestCase):
    """The walls in a turning region, turned in the view with a run through
    time (docs/FluidSimulation.md sec 14.48): the paddle of Stirrer.py at 60
    revolutions a minute about y."""

    class Kept:
        """What MovedParts reads of the kept frames."""

        def __init__(self, study, steady):
            self.study = study
            self.valid = True
            self.steady = steady
            self.times = [0.0, 0.25, 0.5]
            self.bodies = []

        def __len__(self):
            return len(self.times)

        def motions(self, index):
            return []

    def setUp(self):
        from FluidTests.Stirrer import stirrerStudy

        self.doc = App.newDocument("FluidTurnedParts")
        self.study = stirrerStudy(self.doc, "OpenFOAM")[0]
        self.tank = self.doc.getObject("Tank")
        self.paddle = self.doc.getObject("Paddle")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def tip(self):
        return self.paddle.Placement.multVec(App.Vector(6, 0, 0))

    def test_through_time_the_paddle_turns_and_is_put_back(self):
        self.study.Analysis = "Flow in time"
        self.doc.recompute()
        moved = FluidPlayback.MovedParts(self.Kept(self.study, False))
        # a quarter of a turn, right-handed about y: x goes to -z
        moved.show(1)
        self.assertLess((self.tip() - App.Vector(0, 0, -6)).Length, 1e-9)
        self.assertEqual(self.tank.Placement, App.Placement())
        # from where it stood, not from where the last frame put it
        moved.show(2)
        self.assertLess((self.tip() - App.Vector(-6, 0, 0)).Length, 1e-9)
        moved.show(0)
        self.assertLess((self.tip() - App.Vector(6, 0, 0)).Length, 1e-9)
        moved.show(1)
        moved.restore()
        self.assertEqual(self.paddle.Placement, App.Placement())
        self.assertFalse(self.doc.getObject("Swept").Placement != App.Placement())

    def test_a_settled_flow_is_of_one_moment(self):
        # the flow at one moment of the turn: nothing turns in the picture
        moved = FluidPlayback.MovedParts(self.Kept(self.study, True))
        moved.show(1)
        self.assertEqual(self.paddle.Placement, App.Placement())

    def test_what_reaches_past_the_region_stands(self):
        # a paddle longer than the region is wide is no part of it
        self.study.Analysis = "Flow in time"
        self.doc.getObject("Swept").Shape = Part.makeCylinder(
            4.0, 1.5, App.Vector(0, 0, 0), App.Vector(0, 1, 0)
        )
        self.doc.recompute()
        moved = FluidPlayback.MovedParts(self.Kept(self.study, False))
        moved.show(1)
        self.assertEqual(self.paddle.Placement, App.Placement())

    def test_a_shaft_out_of_the_regions_end_turns_with_its_blades(self):
        self.study.Analysis = "Flow in time"
        self.paddle.Shape = self.paddle.Shape.fuse(
            Part.makeCylinder(0.5, 5.0, App.Vector(0, 0, 0), App.Vector(0, 1, 0))
        )
        moved = FluidPlayback.MovedParts(self.Kept(self.study, False))
        moved.show(1)
        self.assertLess((self.tip() - App.Vector(0, 0, -6)).Length, 1e-9)
        moved.restore()
        self.assertEqual(self.paddle.Placement, App.Placement())

