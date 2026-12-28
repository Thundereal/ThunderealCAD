# SPDX-License-Identifier: LGPL-2.1-or-later

# Several outlines offset at once in 2D (register 1326): Shape.makeOffset2D()
# with intersection on, or of a face with holes, Part::Offset2D and a
# SubShapeBinder's Offset.
#
# They went by the way each was drawn: of a rectangle, a circle, a slot and a
# small circle side by side, two or three at a time, 168 of 240 combinations
# had some that grew as others shrank, or lost some. With an ellipse or a
# closed spline among them it failed, or ended the program: OCCT computes the
# offset of several outlines that move into the space between them from one
# medial axis of it all. Each outline is offset by itself now, and the results
# are joined where they meet.
#
# What a file holds is not made anew by opening it: _OffsetRule.

import itertools
import math
import os
import unittest

import FreeCAD as App
import Part

V = App.Vector


def polygon(points, back=False):
    points = [V(*p) for p in points]
    if back:
        points.reverse()
    return Part.makePolygon(points + points[:1])


def rectangle(x, back=False, y=0, width=30, height=20):
    return polygon([(x, y), (x + width, y), (x + width, y + height), (x, y + height)], back)


def circle(x, back=False, radius=8, y=10):
    curve = Part.Circle(V(x + radius, y, 0), V(0, 0, -1 if back else 1), radius)
    return Part.Wire(curve.toShape())


def smallCircle(x, back=False):
    return circle(x, back, 5)


def slot(x, back=False):
    a, b, c, d = V(x + 5, 0, 0), V(x + 25, 0, 0), V(x + 25, 10, 0), V(x + 5, 10, 0)
    right, left = V(x + 30, 5, 0), V(x, 5, 0)
    if back:
        edges = [
            Part.makeLine(d, c),
            Part.Arc(c, right, b).toShape(),
            Part.makeLine(b, a),
            Part.Arc(a, left, d).toShape(),
        ]
    else:
        edges = [
            Part.makeLine(a, b),
            Part.Arc(b, right, c).toShape(),
            Part.makeLine(c, d),
            Part.Arc(d, left, a).toShape(),
        ]
    return Part.Wire(edges)


def spline(x, back=False):
    curve = Part.BSplineCurve()
    points = [V(x, 10, 0), V(x + 12, 2, 0), V(x + 24, 10, 0), V(x + 12, 18, 0)]
    curve.interpolate(points, PeriodicFlag=True)
    if back:
        curve.reverse()
    return Part.Wire(curve.toShape())


def ellipse(x, back=False):
    curve = Part.Ellipse(V(x + 12, 10, 0), 12, 6)
    if back:
        curve.reverse()
    return Part.Wire(curve.toShape())


# what is drawn, how wide it is, and by how much an offset of 2 may miss that
# width plus 4: a spline's sides are no quarter circles
KINDS = {
    rectangle: (30, 0.001),
    circle: (16, 0.001),
    slot: (30, 0.001),
    smallCircle: (10, 0.001),
    spline: (24.4, 0.5),
    ellipse: (24, 0.001),
}


def together(wires, by, **kwargs):
    return Part.makeCompound(wires).makeOffset2D(by, intersection=True, **kwargs)


def widths(shape):
    """The wires' widths, from left to right"""
    # BoundBox is wide of a spline and of an ellipse's offset
    boxes = [w.optimalBoundingBox(False, False) for w in shape.Wires]
    boxes.sort(key=lambda b: (round(b.XMin, 3), b.XLength))
    return [round(b.XLength, 3) for b in boxes]


def area(wire):
    return Part.Face(wire).Area


class Combinations:
    def combinations(self, kinds, numbers):
        """How many combinations of kinds, each drawn either way, do not all
        grow by 2 and all shrink by -2, and of how many"""
        count, wrong = 0, []
        for n in numbers:
            for made in itertools.permutations(kinds, n):
                for backs in itertools.product((False, True), repeat=n):
                    count += 1
                    wires = [make(60 * i, back) for i, (make, back) in enumerate(zip(made, backs))]
                    name = ", ".join(
                        m.__name__ + (" back" if b else "") for m, b in zip(made, backs)
                    )
                    for by in (2, -2):
                        try:
                            got = widths(together(wires, by))
                        except Exception as err:
                            got = str(err)
                        if isinstance(got, str) or len(got) != n or any(
                            abs(w - KINDS[m][0] - 2 * by) > KINDS[m][1] for w, m in zip(got, made)
                        ):
                            wrong.append((name, by, got))
        return wrong, count


class Offset2DTogetherTest(Combinations, unittest.TestCase):
    """The shape function"""

    def test_whichever_way_each_is_drawn(self):
        """Two and three of a rectangle, a circle, a slot and a small circle:
        all grow, or all shrink"""
        wrong, count = self.combinations((rectangle, circle, slot, smallCircle), (2, 3))
        self.assertEqual(count, 240)
        self.assertEqual(wrong, [], "%d of 480 offsets" % len(wrong))

    def test_a_hole_in_a_face_drawn_either_way(self):
        """A plate with a circle and a rectangle cut out: it grows, and they
        shrink, or the other way round. It could not be grown at all"""
        for backs in itertools.product((False, True), repeat=3):
            plate = Part.makeFace(
                [
                    rectangle(0, backs[0], width=100, height=60),
                    circle(20, backs[1], y=30),
                    rectangle(60, backs[2], y=20, width=20),
                ],
                "Part::FaceMakerBullseye",
            )
            for by in (2, -2):
                with self.subTest(drawn=backs, by=by):
                    got = plate.makeOffset2D(by)
                    self.assertEqual(len(got.Faces), 1)
                    self.assertTrue(got.isValid())
                    self.assertEqual(widths(got), [100 + 2 * by, 16 - 2 * by, 20 - 2 * by])
                    corners = (4 - math.pi) * by * by
                    outline = (100 + 2 * by) * (60 + 2 * by) - (corners if by > 0 else 0)
                    hole = (20 - 2 * by) ** 2 - (corners if by < 0 else 0)
                    self.assertAlmostEqual(
                        got.Area, outline - hole - math.pi * (8 - by) ** 2, places=3
                    )

    def nested(self, backs):
        return [
            rectangle(0, backs[0], 0, 100, 80),
            slotted(backs[1]),
            circle(30, backs[2], 20, 40),
            rectangle(43, backs[3], 33, 14, 14),
        ]

    def test_holes_in_holes(self):
        """A plate, a slot in it, a disc in the slot and a square hole in the
        disc: every other one goes the other way"""
        for backs in itertools.product((False, True), repeat=4):
            for by in (2, -2):
                with self.subTest(drawn=backs, by=by):
                    got = together(self.nested(backs), by)
                    self.assertEqual(
                        sorted(widths(got)),
                        [14 - 2 * by, 40 + 2 * by, 80 - 2 * by, 100 + 2 * by],
                    )

    def test_in_a_turned_plane(self):
        """The same in a plane of another direction, away from the origin, by
        the wires' placement and by their curves"""
        place = App.Placement(V(-50, 20, 300), App.Rotation(V(1, 2, 3), 77))
        for backs in ((False,) * 4, (True, False, False, True)):
            for by in (2, -2):
                flat = sorted(w.Length for w in together(self.nested(backs), by).Wires)
                for how in ("placement", "curves"):
                    with self.subTest(drawn=backs, by=by, how=how):
                        wires = []
                        for wire in self.nested(backs):
                            if how == "placement":
                                wire.Placement = place
                            else:
                                wire = wire.copy()
                                wire.transformShape(place.toMatrix(), True)
                            wires.append(wire)
                        got = together(wires, by)
                        for a, b in zip(sorted(w.Length for w in got.Wires), flat):
                            self.assertAlmostEqual(a, b, places=3)
                        self.assertEqual(len(got.Wires), 4)
                        back = got.copy()
                        back.transformShape(place.inverse().toMatrix(), True)
                        self.assertAlmostEqual(back.BoundBox.ZLength, 0, places=5)
                        self.assertAlmostEqual(back.BoundBox.XMin, -by, places=4)

    def test_grown_into_one_another(self):
        """Two circles and two rectangles that meet as they grow are one
        outline each; of the circles it was one of them, with a bite out of it"""
        got = together([circle(0, radius=10), circle(24, radius=10)], 3)
        self.assertEqual(len(got.Wires), 1)
        disc = math.pi * 13**2
        both = 2 * 13**2 * math.acos(12 / 13) - 12 * math.sqrt(4 * 13**2 - 24**2)
        self.assertAlmostEqual(area(got.Wires[0]), 2 * disc - both, places=3)
        got = together([rectangle(0), rectangle(32, True)], 2)
        self.assertEqual(len(got.Wires), 1)
        self.assertAlmostEqual(got.BoundBox.XLength, 66, places=4)

    def test_holes_grown_into_one_another_and_out(self):
        """In a plate that shrinks two holes become one, and one near the edge
        opens the plate's outline"""
        plate = Part.makeFace(
            [
                rectangle(0, width=100, height=60),
                circle(20, y=30),
                circle(38, True, y=30),
                circle(82, y=30),
            ],
            "Part::FaceMakerBullseye",
        )
        got = plate.makeOffset2D(-2)
        self.assertEqual(len(got.Faces), 1)
        self.assertTrue(got.isValid())
        self.assertEqual(len(got.Wires), 2)
        self.assertEqual(sorted(widths(got)), [38, 96])

    def test_shrunk_away(self):
        """What has no room left goes, and its holes with it"""
        wires = [rectangle(0, width=3), circle(60), rectangle(120, True)]
        self.assertEqual(widths(together(wires, -2)), [12, 26])
        wires = [rectangle(0, width=12, height=12), circle(4, radius=2, y=6), rectangle(60)]
        self.assertEqual(widths(together(wires, -3.5)), [23])
        plate = [rectangle(0, width=60, height=60), circle(20, radius=1.5, y=30)]
        self.assertEqual(widths(together(plate, 2)), [64])
        with self.assertRaises(Exception):
            together([circle(0), circle(60)], -9)

    def test_comes_apart(self):
        """A dumbbell that shrinks is two, the circle beside it one. Each
        half reaches into the neck, up to where its corners are 2 away"""
        at = [(0, 0), (20, 0), (20, 9), (40, 9), (40, 0), (60, 0)]
        at += [(60, 20), (40, 20), (40, 11), (20, 11), (20, 20), (0, 20)]
        got = together([polygon(at), circle(100, True)], -2)
        half = round(20 - math.sqrt(3) - 2, 3)
        self.assertEqual(widths(got), [half, half, 12])

    def test_open_beside_closed(self):
        """An open wire becomes an outline round itself: beside the others,
        one with those it meets, and cut out of what shrinks round it. One
        beside a closed wire that shrinks was lost"""
        line = Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(30, 3, 0)])
        for wires in ([line, rectangle(60)], [rectangle(60, True), line]):
            self.assertEqual(widths(together(wires, 2)), [34, 34])
            self.assertEqual(widths(together(wires, -2)), [34, 26])
        self.assertEqual(widths(together([line, rectangle(33, y=-10)], 2)), [67])
        around = rectangle(-10, True, -10, 60, 22)
        self.assertEqual(widths(together([line, around], 2)), [64])
        self.assertEqual(widths(together([line, around], -2)), [56, 34])

    def test_one_alone(self):
        """One wire by itself, as before"""
        for kind, (width, slack) in KINDS.items():
            for back, by in itertools.product((False, True), (2, -2)):
                got = together([kind(0, back)], by)
                self.assertEqual(len(got.Wires), 1)
                self.assertAlmostEqual(widths(got)[0], width + 2 * by, delta=slack)


def slotted(back):
    """A slot of 80 x 50 in the middle of a plate of 100 x 80"""
    at = [V(35, 15, 0), V(65, 15, 0), V(65, 65, 0), V(35, 65, 0)]
    right = Part.Arc(at[1], V(90, 40, 0), at[2])
    left = Part.Arc(at[3], V(10, 40, 0), at[0])
    wire = Part.Wire(
        [Part.makeLine(at[0], at[1]), right.toShape(), Part.makeLine(at[2], at[3]), left.toShape()]
    )
    if back:
        wire.reverse()
    return wire


class Offset2DCurvesTest(Combinations, unittest.TestCase):
    """With an ellipse or a closed spline among the outlines, or open results
    beside closed wires: these ended the program"""

    def test_whichever_way_each_is_drawn(self):
        """A closed spline or an ellipse and others"""
        wrong, count = self.combinations((spline, rectangle, slot, circle, ellipse), (2,))
        self.assertEqual(count, 80)
        self.assertEqual(wrong, [], "%d of 160 offsets" % len(wrong))
        wrong, count = self.combinations((spline, rectangle, circle), (3,))
        self.assertEqual(count, 48)
        self.assertEqual(wrong, [], "%d of 96 offsets" % len(wrong))

    def test_equal_ellipses(self):
        got = together([ellipse(0), ellipse(60), ellipse(120)], 2)
        self.assertEqual(widths(got), [28, 28, 28])

    def test_splines_in_a_face(self):
        plate = Part.makeFace(
            [rectangle(0, y=-10, width=100, height=40), spline(10), spline(60, True)],
            "Part::FaceMakerBullseye",
        )
        for by in (1, -1):
            got = plate.makeOffset2D(by)
            self.assertEqual(len(got.Faces), 1)
            self.assertTrue(got.isValid())
            self.assertEqual(len(got.Wires), 3)

    def test_open_result_beside_a_closed_wire(self):
        """With open results asked for the open wire's stays open, and the
        closed wire's is closed: this, too, ended the program"""
        line = Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(30, 3, 0)])
        got = together([line, rectangle(60)], 2, openResult=True)
        self.assertEqual([w.isClosed() for w in sorted(got.Wires, key=lambda w: w.Length)],
                         [False, True])
        self.assertEqual(widths(got)[1], 34)


class Offset2DRuleTest(unittest.TestCase):
    """The features: what is in a file from before stays until a setting of
    the offset is changed"""

    # the second is drawn the other way round: grown together, OCCT leaves of
    # both but one, shrunk
    DRAWN = (rectangle(0), rectangle(60, True))
    ALIKE = (rectangle(0), rectangle(60))

    def setUp(self):
        self.doc = App.newDocument("Offset2DRule")
        self.doc.UndoMode = 1

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def offset(self, wires, by=-2, rule=None):
        source = self.doc.addObject("Part::Feature", "Source")
        source.Shape = Part.makeCompound(list(wires))
        offset = self.doc.addObject("Part::Offset2D", "Offset2D")
        offset.Source = source
        offset.Value = by
        offset.Intersection = True
        if rule is not None:
            offset._OffsetRule = rule
        self.doc.recompute()
        return source, offset

    def test_new(self):
        _source, offset = self.offset(self.DRAWN)
        self.assertEqual(offset._OffsetRule, 1)
        self.assertEqual(widths(offset.Shape), [26, 26])

    def test_from_before_and_wrong(self):
        """One shrank and one grew: it stays so, is no error, and what is
        built on it goes on"""
        source, offset = self.offset(self.DRAWN, rule=0)
        reader = self.doc.addObject("Part::Compound", "Reader")
        reader.Links = [offset]
        self.doc.recompute()
        self.assertEqual(offset._OffsetRule, -1)
        self.assertEqual(widths(offset.Shape), [26, 34])
        for obj in (offset, reader):
            self.assertTrue(obj.isValid())
            self.assertEqual(obj.State, ["Up-to-date"])
        self.assertEqual(widths(reader.Shape), [26, 34])
        # it follows its source, by the rule it has
        source.Shape = Part.makeCompound([rectangle(0), rectangle(80, True)])
        self.doc.recompute()
        self.assertEqual(offset._OffsetRule, -1)
        self.assertEqual(widths(offset.Shape), [26, 34])
        self.assertAlmostEqual(offset.Shape.BoundBox.XMax, 112, places=4)

    def test_from_before_and_right(self):
        """Made both ways and found the same: by the rule of a new one"""
        for by in (2, -2):
            _source, offset = self.offset(self.ALIKE, by, rule=0)
            self.assertEqual(offset._OffsetRule, 1)
            self.assertEqual(widths(offset.Shape), [30 + 2 * by] * 2)

    def test_from_before_and_in_another_order(self):
        """The same outlines, but the older way has them in another order,
        and their edges are found by that: as it was, and no word of it"""
        drawn = [circle(0), circle(60), rectangle(120)]
        _source, older = self.offset(drawn, 2, rule=-1)
        _source, offset = self.offset(drawn, 2, rule=0)
        self.assertEqual(offset._OffsetRule, 0)
        self.assertEqual(
            [e.CenterOfGravity for e in offset.Shape.Edges],
            [e.CenterOfGravity for e in older.Shape.Edges],
        )
        self.assertEqual(widths(offset.Shape), [20, 20, 34])

    def test_names(self):
        """Where the order is the same, so are the elements' names"""
        maps = []
        for rule in (-1, 1):
            source, offset = self.offset(self.ALIKE, -2, rule=rule)
            maps.append(offset.Shape.ElementReverseMap)
        self.assertEqual(len(maps[0]), len(offset.Shape.Vertexes))
        self.assertEqual(*maps)

    def test_from_before_and_one_alone(self):
        _source, offset = self.offset([rectangle(0)], rule=0)
        self.assertEqual(offset._OffsetRule, 0)
        self.assertEqual(widths(offset.Shape), [26])

    def test_from_before_with_a_spline(self):
        """The older way may end the program: made by the new one at once"""
        _source, offset = self.offset([spline(0), rectangle(60, True), circle(120)], 2, rule=0)
        self.assertEqual(offset._OffsetRule, 1)
        self.assertEqual(len(offset.Shape.Wires), 3)

    def test_from_before_then_with_a_spline(self):
        """By the older rule, and its source gets a spline: the older way may
        end the program now, and it is by the new one from then on"""
        source, offset = self.offset(self.DRAWN, rule=0)
        self.assertEqual(offset._OffsetRule, -1)
        source.Shape = Part.makeCompound([rectangle(0), rectangle(60, True), spline(120)])
        self.doc.recompute()
        self.assertEqual(offset._OffsetRule, 1)
        got = widths(offset.Shape)
        self.assertEqual(got[:2], [26, 26])
        self.assertAlmostEqual(got[2], KINDS[spline][0] - 4, delta=KINDS[spline][1])

    def test_from_before_then_one_alone(self):
        """By the older rule, and its source is one outline for a while:
        nothing is made by a rule then, and what comes after is looked at anew"""
        source, offset = self.offset(self.DRAWN, rule=0)
        for shapes, rule, made in (
            ([rectangle(0)], 0, [26]),
            (self.DRAWN, -1, [26, 34]),
            ([rectangle(0)], 0, [26]),
            (self.ALIKE, 1, [26, 26]),
        ):
            source.Shape = Part.makeCompound(list(shapes))
            self.doc.recompute()
            self.assertEqual(widths(offset.Shape), made)
            self.assertEqual(offset._OffsetRule, rule)

    def test_a_setting_makes_it_anew(self):
        """Any of its settings, set to another value or to the one it has, and
        undone with that"""
        for name, value in (
            ("Value", -3),
            ("Value", -2),
            ("Join", "Intersection"),
            ("Mode", "Pipe"),
            ("Intersection", True),
            ("Fill", False),
        ):
            with self.subTest(setting=name, value=value):
                _source, offset = self.offset(self.DRAWN, rule=0)
                self.assertEqual(offset._OffsetRule, -1)
                self.doc.openTransaction("Set " + name)
                setattr(offset, name, value)
                self.assertEqual(offset._OffsetRule, 1)
                self.doc.recompute()
                self.doc.commitTransaction()
                got = widths(offset.Shape)
                self.assertEqual(got[0], got[1])
                self.doc.undo()
                self.assertEqual(offset._OffsetRule, -1)
                self.assertEqual(widths(offset.Shape), [26, 34])
                self.doc.redo()
                self.assertEqual(offset._OffsetRule, 1)
                self.assertEqual(widths(offset.Shape), got)

    def test_another_property_does_not(self):
        source, offset = self.offset(self.DRAWN, rule=0)
        offset.Label = "Another"
        offset.Placement = App.Placement()
        offset.Source = source
        self.doc.recompute()
        self.assertEqual(offset._OffsetRule, -1)

    def test_a_value_by_expression_does_not(self):
        """A value that is computed is not set by anyone"""
        _source, offset = self.offset(self.DRAWN, rule=0)
        other = self.doc.addObject("App::FeaturePython", "Other")
        other.addProperty("App::PropertyFloat", "By")
        other.By = -2
        offset.setExpression("Value", "Other.By")
        self.doc.recompute()
        offset._OffsetRule = -1
        other.By = -3
        self.doc.recompute()
        self.assertEqual(offset.Value, -3)
        self.assertEqual(offset._OffsetRule, -1)

    def test_copies(self):
        """A copy has the rule of what it is a copy of"""
        _source, offset = self.offset(self.DRAWN, rule=0)
        copy = self.doc.copyObject(offset, True)
        copy = copy[-1] if isinstance(copy, (list, tuple)) else copy
        self.assertEqual(copy._OffsetRule, -1)
        self.doc.recompute()
        self.assertEqual(copy._OffsetRule, -1)
        self.assertEqual(widths(copy.Shape), [26, 34])

    def test_saved(self):
        """A file keeps it, and opening one computes nothing"""
        _source, offset = self.offset(self.DRAWN, rule=0)
        path = os.path.join(App.getTempPath(), "Offset2DRule.FCStd")
        self.doc.saveAs(path)
        path = self.doc.FileName
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        try:
            offset = self.doc.getObject("Offset2D")
            self.assertEqual(offset._OffsetRule, -1)
            self.assertEqual(widths(offset.Shape), [26, 34])
            self.assertFalse(offset.mustExecute() if hasattr(offset, "mustExecute") else False)
            self.assertEqual(offset.State, ["Up-to-date"])
        finally:
            os.remove(path)

    def plate(self, *holes):
        source = self.doc.addObject("Part::Feature", "Plate")
        outline = rectangle(0, width=100, height=60)
        source.Shape = Part.makeFace([outline, *holes], "Part::FaceMakerBullseye")
        return source

    def binder(self, by, rule=None):
        source = self.plate(rectangle(20, y=20, width=20), rectangle(60, y=20, width=20))
        binder = self.doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(source, ("Face1",))]
        binder.Offset = by
        if rule is not None:
            binder._OffsetRule = rule
        self.doc.recompute()
        return binder

    def test_binder(self):
        for by in (2, -2):
            binder = self.binder(by)
            self.assertEqual(binder._OffsetRule, 1)
            self.assertEqual(widths(binder.Shape), [100 + 2 * by, 20 - 2 * by, 20 - 2 * by])

    def test_binder_from_before(self):
        """Grown, the plate shrank and its holes grew; a setting makes it
        anew, undone with it"""
        binder = self.binder(2, rule=0)
        self.assertEqual(binder._OffsetRule, -1)
        self.assertTrue(binder.isValid())
        before = widths(binder.Shape)
        self.assertEqual(before, [96, 24, 24])
        self.doc.openTransaction("Set")
        binder.Offset = 2
        self.doc.recompute()
        self.doc.commitTransaction()
        self.assertEqual(binder._OffsetRule, 1)
        self.assertEqual(widths(binder.Shape), [104, 16, 16])
        self.doc.undo()
        self.assertEqual(binder._OffsetRule, -1)
        self.assertEqual(widths(binder.Shape), before)

    def test_binder_of_two_faces(self):
        """One face is as the file has it, by the older rule; the other has a
        spline and is made by the new one. The rule is the older one's as long
        as there is such a face"""
        squares = self.plate(rectangle(20, y=20, width=20), rectangle(60, y=20, width=20))
        curved = self.plate(spline(30))
        binder = self.doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(squares, ("Face1",)), (curved, ("Face1",))]
        binder.Offset = 2
        binder._OffsetRule = 0
        for _ in range(2):
            self.doc.recompute()
            self.assertEqual(binder._OffsetRule, -1)
            self.assertTrue(binder.isValid())
            made = [widths(f) for f in binder.Shape.Faces]
            self.assertEqual(sorted(w[0] for w in made), [96, 104])
            binder.touch()
        squares.Shape = curved.Shape
        self.doc.recompute()
        self.assertEqual(binder._OffsetRule, 1)
        self.assertEqual([widths(f)[0] for f in binder.Shape.Faces], [104, 104])
