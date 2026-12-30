# SPDX-License-Identifier: LGPL-2.1-or-later
"""The PMI model, headless (docs/GDandT.md sec 10.1).

A Body -- a 40 x 20 x 10 box with a through hole of radius 3 at (20, 10) --
holding an annotation set, whose annotations refer to the Body's solid
through its solid body: (Solid, "Face6"), never (Body, "Face6"), which
follows the Body's tip to whichever solid it is in (docs/GDandT.md sec 3). What is checked: the objects and their
geometry (TestModel), the rules of sec 8 both ways (TestCheck), and the
references through edits of the Body under them (TestRepair, sec 7).
"""

import math
import os
import re
import shutil
import tempfile
import unittest
import zipfile

import ArchiveMembers
import FreeCAD as App
import Part  # noqa: F401 -- the shapes' types
import PMI

try:
    import PartDesign  # noqa: F401 -- the parts the tests are of are Bodies
except ImportError:
    PartDesign = None

# The PMI module needs Part and Import only; a build without PartDesign runs
# the tests that need no Body
needs_part_design = unittest.skipIf(PartDesign is None, "PartDesign is not built")

V = App.Vector


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


TOP, BOTTOM = V(5, 5, 10), V(5, 5, 0)
LEFT, RIGHT = V(0, 5, 5), V(40, 5, 5)
FRONT, BACK = V(5, 0, 5), V(5, 20, 5)
HOLE = V(23, 10, 5)


@needs_part_design
class Base(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("PMITest")
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.box = self.doc.addObject("PartDesign::AdditiveBox", "Box")
        self.body.addObject(self.box)
        self.box.Length, self.box.Width, self.box.Height = 40, 20, 10
        self.hole = self.doc.addObject("PartDesign::SubtractiveCylinder", "Hole")
        self.body.addObject(self.hole)
        self.hole.Radius, self.hole.Height = 3, 10
        self.hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        self.set = self.doc.addObject("PMI::AnnotationSet", "PMI")
        self.body.addObject(self.set)
        self.doc.recompute()
        self.solid = self.body.SolidBodies[0]

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def add(self, kind, name, **props):
        obj = self.doc.addObject("PMI::" + kind, name)
        self.set.addObject(obj)
        for key, value in props.items():
            setattr(obj, key, value)
        return obj

    def feature(self, *points, kind="Integral", solid=None):
        solid = solid or self.solid
        subs = [face_at(solid.Shape, p) for p in points]
        return self.add("TolerancedFeature", "Feature", References=[(solid, subs)], Kind=kind)

    def recompute(self):
        self.doc.recompute()
        bad = [o.Name for o in self.doc.Objects if "Invalid" in o.State or "Error" in o.State]
        bad += [o.Name for o in self.doc.Objects if getattr(o, "Condition", "Ok") == "Invalid"]
        self.assertEqual(bad, [], "objects failed to recompute")

    def issues(self, obj=None, severity=None):
        out = []
        for o, sev, msg in PMI.check(self.set):
            if (obj is None or o == obj) and (severity is None or sev == severity):
                out.append(msg)
        return out


class TestModel(Base):
    def test_set_lives_in_the_body(self):
        # No cycle: the set names the Body by a hidden link, and its
        # annotations depend on the solid body only
        self.assertIn(self.set, self.body.Group)
        self.assertEqual(self.set.Part, self.body)
        self.assertNotIn(self.body, self.set.OutListRecursive)
        # A lone solid has a solid body once the body holds a set
        self.assertEqual(len(self.body.SolidBodies), 1)
        self.feature(TOP)
        self.recompute()

    def test_set_in_a_legacy_body_switches_solid_bodies_on(self):
        # A body from a file older than AddSolidBody has it off, and with it
        # off every solid body is taken away: the reporter, 2026-11-26, got
        # "the Body has no solid body yet" "by opening a legacy file where
        # body does not have SolidBody". A set coming in switches it on, as
        # sheet metal does
        body = self.doc.addObject("PartDesign::Body", "Legacy")
        box = self.doc.addObject("PartDesign::AdditiveBox", "LegacyBox")
        body.addObject(box)
        body.AddSolidBody = False
        self.doc.recompute()
        self.assertFalse(body.AddSolidBody)
        self.assertEqual(body.SolidBodies, [])
        made = PMI.getSet(body)
        self.assertIn(made, body.Group)
        self.assertTrue(body.AddSolidBody)
        self.recompute()
        self.assertEqual(len(body.SolidBodies), 1)

    def autoGroups(self, body=None):
        """The body's automatic groups by role, made if it has none"""
        body = body or self.body
        body.setAutoAuxGroup(True)
        return {o.Role: o for o in body.Group if o.TypeId == "PartDesign::AuxGroup" and o.Role}

    def test_the_bodys_misc_group_leaves_the_set_alone(self):
        # The user, 2026-12-23: a dimension on two vertices of a box put the
        # PMI group under Misc, and listed its members there a second time
        misc = self.autoGroups()["Misc"]
        self.assertEqual(misc.Group, [])
        feat = self.feature(TOP)
        note = self.add("Note", "Note", Feature=feat)
        values = self.body.newObject("App::VarSet", "Values")
        self.recompute()
        self.assertIn(note, self.set.Group)
        self.assertEqual(misc.Group, [values])
        # A set made in a body that has the groups
        body = self.doc.addObject("PartDesign::Body", "Second")
        misc = self.autoGroups(body)["Misc"]
        body.newObject("PartDesign::AdditiveBox", "SecondBox")
        made = PMI.getSet(body)
        self.recompute()
        self.assertEqual(misc.Group, [])
        # ... comes right behind them, before the box
        groups = [o for o in body.Group if o.TypeId == "PartDesign::AuxGroup" and o.Role]
        at = [body.Group.index(o) for o in groups]
        self.assertEqual(body.Group.index(made), max(at) + 1, [o.Name for o in body.Group])
        self.assertEqual(body.Tip.Name, "SecondBox")

    def test_the_groups_made_later_come_before_the_set(self):
        self.recompute()
        groups = self.autoGroups()
        self.recompute()
        at = [self.body.Group.index(o) for o in groups.values()]
        self.assertEqual(self.body.Group.index(self.set), max(at) + 1,
                         [o.Name for o in self.body.Group])
        self.assertEqual(self.body.Tip, self.hole)

    def test_a_file_with_the_set_listed_in_misc_is_put_right(self):
        # As files before 973 have it: Misc saved with the set and its members
        misc = self.autoGroups()["Misc"]
        # (a note: a Feature object nothing is on does not come back from a
        # file, 975)
        note = self.add("Note", "Note", Text=["NOTE"],
                        References=[(self.solid, [face_at(self.solid.Shape, TOP)])])
        values = self.body.newObject("App::VarSet", "Values")
        self.recompute()
        misc.Group = [self.set, note, values]
        folder = tempfile.mkdtemp(prefix="fc-pmi-misc-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "misc.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        misc = self.doc.getObject("Misc")
        self.assertEqual([o.Name for o in misc.Group], ["Values"])
        self.assertEqual([o.Name for o in self.doc.getObject("PMI").Group], ["Note"])

    def test_set_beside_a_shape_that_is_no_body(self):
        box = self.doc.addObject("Part::Box", "Plain")
        self.doc.recompute()
        other = self.doc.addObject("PMI::AnnotationSet", "PlainPMI")
        other.Part = box
        feat = self.doc.addObject("PMI::TolerancedFeature", "PlainTop")
        other.addObject(feat)
        feat.References = [(box, [face_at(box.Shape, V(5, 5, 10))])]
        self.recompute()
        self.assertEqual(feat.Condition, "Ok", feat.ConditionMessage)
        self.assertEqual(PMI.findSet(box), other)

    def test_set_takes_pmi_objects_only(self):
        other = self.doc.addObject("Part::Box", "Other")
        try:
            self.set.addObject(other)
        except Exception:
            pass
        self.assertNotIn(other, self.set.Group)

    def test_features_resolve(self):
        top = self.feature(TOP)
        hole = self.feature(HOLE)
        width = self.feature(LEFT, RIGHT)
        self.recompute()
        for f in (top, hole, width):
            self.assertEqual(f.Condition, "Ok", f.ConditionMessage)
        self.assertEqual(top.Shape.ShapeType, "Face")
        self.assertFalse(top.IsSize)
        self.assertTrue(hole.IsSize)
        self.assertTrue(width.IsSize)

    def test_the_length_of_one_edge(self):
        # The user, 2026-12-23: "I select an edge, it says edge length dimension is
        # not supported. We should support that" (register 972)
        def edge(*points):
            for i, e in enumerate(self.solid.Shape.Edges):
                if all(e.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
                    return "Edge%d" % (i + 1)
            self.fail("no edge at %s" % (points,))

        def length(name, *points):
            feat = self.add("TolerancedFeature", "Feature",
                            References=[(self.solid, [edge(*points)])])
            return self.add("Dimension", name, Type="CurveLength", Features=[feat])

        front = length("Front", V(5, 0, 10), V(35, 0, 10))
        rim = length("Rim", V(23, 10, 10), V(17, 10, 10))
        self.recompute()
        self.assertAlmostEqual(front.Nominal.Value, 40)
        self.assertEqual(front.EquivalentText, "40.00")
        # Drawn as a distance is, along the edge and beside the part; no leader
        along = front.Plane.Rotation.multVec(V(1, 0, 0))
        self.assertAlmostEqual(abs(along.x), 1)
        self.assertGreater(front.Presentation.BoundBox.XLength, 39.9)
        # A curved one's is said to be along the curve
        self.assertAlmostEqual(rim.Nominal.Value, 6 * math.pi)
        self.assertEqual(rim.EquivalentText, "\u231218.85")

    def upright(self, name, x, y):
        """The length of the upright edge at x, y"""
        sub = edge_at(self.solid.Shape, V(x, y, 1), V(x, y, 9))
        return self.add("Dimension", name, Type="CurveLength",
                        References=[(self.solid, [sub])])

    def test_a_length_stands_on_the_nearer_side(self):
        # Register 1144: that of an edge on the right was set down on the left,
        # its lines across the whole part
        left, right, more = (self.upright(*a) for a in (("Left", 0, 0), ("Right", 40, 0),
                                                        ("More", 40, 20)))
        top = self.add("Dimension", "Top", Type="CurveLength", References=[
            (self.solid, [edge_at(self.solid.Shape, V(1, 0, 10), V(39, 0, 10))])])
        width = self.add("Dimension", "Width", Type="Width", References=[
            (self.solid, [face_at(self.solid.Shape, p) for p in (LEFT, RIGHT)])])
        self.recompute()
        self.assertLess(left.Plane.Base.x, 0)
        self.assertGreater(right.Plane.Base.x, 40)
        for dim in (left, right, more):
            # read from the right, as ever
            self.assertTrue(dim.Plane.Rotation.multVec(V(1, 0, 0)).isEqual(V(0, 0, 1), 1e-9))
            # the value beside the part and not over it
            box = dim.Presentation.childShapes()[-1].BoundBox
            self.assertTrue(box.XMax < 0 or box.XMin > 40, (dim.Label, box))
        # A second one there goes further out, not back over the part
        self.assertGreater(more.Plane.Base.x, right.Plane.Base.x + 1)
        # As near to both sides: where it was
        up = width.Plane.Rotation.multVec(V(0, 1, 0))
        self.assertGreater((width.Plane.Base - V(20, 10, 5)).dot(up), 0)

    def test_in_a_file_from_before_it_stays_where_it_stands(self):
        dim = self.upright("Right", 40, 0)
        dim.NearerSide = False  # as such a file has it
        dim.touch()
        self.recompute()
        stood, name = dim.Plane, dim.Name
        self.assertLess(stood.Base.x, 0)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path, old = os.path.join(folder, "new.FCStd"), os.path.join(folder, "old.FCStd")
        self.doc.saveAs(path)
        with zipfile.ZipFile(old, "w") as out:
            for info, data in ArchiveMembers.members(path):
                if info.filename == "Document.xml":
                    text, n = re.subn(r'name="NearerSide"', 'name="NoSuchProperty"',
                                      data.decode("utf-8"))
                    self.assertGreater(n, 0)
                    data = text.encode("utf-8")
                out.writestr(info.filename, data)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(old)
        dim = self.doc.getObject(name)
        self.assertEqual([o.Name for o in self.doc.Objects if "Touched" in o.State], [])
        dim.touch()
        self.doc.recompute()
        self.assertTrue(dim.Plane.isSame(stood, 1e-6), dim.Plane)
        # Taken off its place and Automatic chosen again: placed as a new one
        dim.AutoPlace = False
        dim.AutoPlace = True
        self.doc.recompute()
        self.assertGreater(dim.Plane.Base.x, 40)

    def test_one_size_for_several_holes(self):
        box = Part.makeBox(60, 40, 10)
        spots = ((10, 10), (50, 10), (10, 30), (50, 30))
        for x, y in spots:
            box = box.cut(Part.makeCylinder(3, 10, V(x, y, 0)))
        box = box.cut(Part.makeCylinder(5, 10, V(30, 20, 0)))
        plain = self.doc.addObject("Part::Feature", "Plate")
        plain.Shape = box
        self.doc.recompute()
        pset = PMI.getSet(plain)

        def size(name, faces, **props):
            dim = self.doc.addObject("PMI::Dimension", name)
            pset.addObject(dim)
            dim.Features = [PMI.feature(pset, plain, faces)]
            for key, value in props.items():
                setattr(dim, key, value)
            return dim

        holes = [face_at(box, V(x + 3, y, 5)) for x, y in spots]
        rim = next("Edge%d" % (i + 1) for i, e in enumerate(box.Edges)
                   if isinstance(e.Curve, Part.Circle) and e.Curve.Center.isEqual(
                       V(10, 10, 10), 1e-6))
        four = size("Four", holes, Upper=0.1, Lower=-0.1)
        basic = size("Exact", holes[:3], Basic=True)
        radius = size("Radii", holes[:2], Type="Radius")
        one = size("One", holes[:1])
        same = size("Same", [holes[0], rim])
        self.recompute()
        self.assertEqual(four.EquivalentText, "4X \u23006.00 \u00b10.1")
        self.assertEqual(basic.EquivalentText, "3X [\u23006.00]")
        self.assertEqual(radius.EquivalentText, "2X R3.00")
        self.assertEqual(one.EquivalentText, "\u23006.00")
        # A hole with its rim is one hole
        self.assertEqual(same.EquivalentText, "\u23006.00")

    def test_a_pattern_of_holes_is_of_size(self):
        # Two more holes, one of the same size: "2X" is a pattern of features
        # of size, a hole of another size with them is not
        for name, x, r in (("Hole2", 8, 3), ("Small", 32, 2)):
            h = self.doc.addObject("PartDesign::SubtractiveCylinder", name)
            self.body.addObject(h)
            h.Radius, h.Height = r, 10
            h.Placement = App.Placement(V(x, 10, 0), App.Rotation())
        self.doc.recompute()
        two = self.feature(HOLE, V(11, 10, 5))
        mixed = self.feature(HOLE, V(34, 10, 5))
        self.recompute()
        self.assertTrue(two.IsSize)
        self.assertFalse(mixed.IsSize)

    def cut(self, kind, name, at, **dims):
        obj = self.doc.addObject("PartDesign::Subtractive" + kind, name)
        self.body.addObject(obj)
        for key, value in dims.items():
            setattr(obj, key, value)
        obj.Placement = App.Placement(at, App.Rotation())
        return obj

    def faces_where(self, test):
        shape = self.solid.Shape
        return ["Face%d" % (i + 1) for i, f in enumerate(shape.Faces) if test(f)]

    def slot(self, name, x0, x1):
        """A slot through, 4 wide across y at y = 10, its ends round"""
        self.cut("Box", name, V(x0, 8, 0), Length=x1 - x0, Width=4, Height=10)
        for i, x in enumerate((x0, x1)):
            self.cut("Cylinder", "%sEnd%d" % (name, i), V(x, 10, 0), Radius=2, Height=10)

    def test_slots_and_widths_in_a_pattern_are_of_size(self):
        self.slot("Slot", 4, 12)
        self.slot("Other", 28, 36)
        self.doc.recompute()

        def within(x0, x1):
            def test(f):
                b = f.BoundBox
                return (b.XMin > x0 - 1e-6 and b.XMax < x1 + 1e-6 and b.YMin > 8 - 1e-6
                        and b.YMax < 12 + 1e-6 and b.ZLength > 1)
            return test

        def planar(test):
            return lambda f: test(f) and f.Surface.TypeId == "Part::GeomPlane"

        one = self.faces_where(within(2, 14))
        walls = self.faces_where(planar(within(2, 14))) + self.faces_where(planar(within(26, 38)))
        # Two walls and the round ends (one may be split at its seam)
        self.assertEqual(len(walls), 4)
        self.assertGreaterEqual(len(one), 4)
        back = face_at(self.solid.Shape, BACK)
        mixed = self.faces_where(planar(within(2, 14)))[:1] + [back]

        feats = {}
        for name, subs in (("Slot", one), ("Walls", walls), ("Facing", mixed)):
            feats[name] = self.add("TolerancedFeature", name, References=[(self.solid, subs)])
        dims = {}
        for name in ("Slot", "Walls"):
            dims[name] = self.add("Dimension", name + "Width", Type="Width",
                                  Features=[feats[name]])
        self.recompute()
        # A slot, two slots' walls ("2X"): each a width; two faces facing
        # the same way are a depth, no size
        self.assertTrue(feats["Slot"].IsSize)
        self.assertTrue(feats["Walls"].IsSize)
        self.assertFalse(feats["Facing"].IsSize)
        for d in dims.values():
            self.assertAlmostEqual(d.Nominal, 4, 9)
        # Its frame is read looking down the slot, its leader to the top of
        # a wall
        gt = self.add("GeometricTolerance", "SlotPosition", Characteristic="Position",
                      Feature=feats["Slot"], Value=0.3)
        self.recompute()
        self.assertTrue(gt.Plane.Rotation.multVec(V(0, 0, 1)).isEqual(V(0, 0, 1), 1e-9),
                        gt.Plane)
        self.assertAlmostEqual(gt.Plane.Base.z, 10, 0)

    def test_a_step_is_no_width(self):
        """Two parallel planes facing the same way (a slot's wall and the
        back it faces like) are a step: the height between them is a
        distance, not a width"""
        self.slot("Slot", 4, 12)
        self.doc.recompute()
        shape = self.solid.Shape

        def wall(f):
            b = f.BoundBox
            return (f.Surface.TypeId == "Part::GeomPlane" and b.XMin > 2 and b.XMax < 14
                    and b.YLength < 1e-6 and f.normalAt(0, 0).y > 0.5)

        walls = self.faces_where(wall)
        self.assertEqual(len(walls), 1)
        back = face_at(shape, BACK)
        self.assertGreater(shape.getElement(back).normalAt(0, 0).y, 0.5)
        step = self.add("TolerancedFeature", "Step", References=[(self.solid, walls + [back])])
        width = self.add("Dimension", "StepWidth", Type="Width", Features=[step])
        self.doc.recompute()
        self.assertEqual(width.Condition, "Invalid")
        self.assertIn("step", width.ConditionMessage)

    def test_counterbored_holes_are_of_size(self):
        # The hole of the base (radius 3 at (20, 10)) bored to radius 5, 3
        # deep, and another the same at (8, 10); a third, plain
        for name, x in (("Bore", 20), ("Hole2", 8), ("Bore2", 8), ("Plain", 32)):
            if name.startswith("Bore"):
                self.cut("Cylinder", name, V(x, 10, 7), Radius=5, Height=3)
            else:
                self.cut("Cylinder", name, V(x, 10, 0), Radius=3, Height=10)
        self.doc.recompute()

        def around(x, r=5.5):
            def test(f):
                c = f.BoundBox.Center
                return (f.BoundBox.XLength < 2 * r and abs(c.x - x) < 1e-6
                        and abs(c.y - 10) < 1e-6)
            return test

        one = self.faces_where(around(20))
        both = one + self.faces_where(around(8))
        mixed = one + self.faces_where(around(32))
        self.assertEqual((len(one), len(both), len(mixed)), (3, 6, 4))
        feats = {}
        for name, subs in (("One", one), ("Both", both), ("Mixed", mixed)):
            feats[name] = self.add("TolerancedFeature", name, References=[(self.solid, subs)])
        axis = self.add("TolerancedFeature", "BoreAxis", References=[(self.solid, one)],
                        Kind="Axis")
        self.recompute()
        self.assertTrue(feats["One"].IsSize)
        self.assertTrue(feats["Both"].IsSize)
        self.assertFalse(feats["Mixed"].IsSize)
        # Its axis the hole's, whichever face comes first
        a, b = axis.Shape.Vertexes[0].Point, axis.Shape.Vertexes[1].Point
        self.assertAlmostEqual(a.x, 20, 6)
        self.assertAlmostEqual(b.y, 10, 6)

    def test_a_holes_depth(self):
        """A Depth: a counterbore's, its bore down to its floor (3), of one
        hole or a pattern of them, of its axis too; a plain hole's its
        length (10). Holes of two depths, or a face that is no hole, have
        none. Shown with the depth sign (STC-06, STC-10, docs sec 10.12)"""
        for name, x in (("Bore", 20), ("Hole2", 8), ("Bore2", 8), ("Plain", 32)):
            if name.startswith("Bore"):
                self.cut("Cylinder", name, V(x, 10, 7), Radius=5, Height=3)
            else:
                self.cut("Cylinder", name, V(x, 10, 0), Radius=3, Height=10)
        self.doc.recompute()

        def around(x, r=5.5):
            def test(f):
                c = f.BoundBox.Center
                return (f.BoundBox.XLength < 2 * r and abs(c.x - x) < 1e-6
                        and abs(c.y - 10) < 1e-6)
            return test

        one = self.faces_where(around(20))
        two = one + self.faces_where(around(8))
        plain = self.faces_where(around(32))

        def depth(name, subs, kind="Integral"):
            f = self.add("TolerancedFeature", name + "F", References=[(self.solid, subs)],
                         Kind=kind)
            return self.add("Dimension", name, Type="Depth", Features=[f], Upper=0.1,
                            Lower=-0.1)

        dims = {"One": depth("One", one), "Two": depth("Two", two),
                "Axis": depth("Axis", one, "Axis"), "Plain": depth("Plain", plain)}
        self.recompute()
        for name, value in (("One", 3), ("Two", 3), ("Axis", 3), ("Plain", 10)):
            dim = dims[name]
            self.assertEqual(dim.Condition, "Ok", (name, dim.ConditionMessage))
            self.assertAlmostEqual(dim.Nominal.Value, value, 6, name)
        self.assertEqual(dims["One"].EquivalentText, "\u21a73.00 \u00b10.1")
        mixed = depth("Mixed", one + plain)
        flat = depth("Flat", [face_at(self.solid.Shape, BOTTOM)])
        self.doc.recompute()
        self.assertEqual(mixed.Condition, "Invalid")
        self.assertIn("one depth", mixed.ConditionMessage)
        self.assertEqual(flat.Condition, "Invalid")
        self.assertIn("a hole", flat.ConditionMessage)

    def test_blind_holes_from_either_side_are_two(self):
        """Two blind holes of one size on one axis, from the top and from
        the bottom ("2X", material between): each its own depth (3), not
        the two and the gap between as one (10)"""
        self.cut("Cylinder", "Down", V(32, 10, 7), Radius=2, Height=3)
        self.cut("Cylinder", "Up", V(32, 10, 0), Radius=2, Height=3)
        self.doc.recompute()

        def around(f):
            b = f.BoundBox
            return b.XLength < 4.5 and abs(b.Center.x - 32) < 1e-6 and abs(b.Center.y - 10) < 1e-6

        subs = self.faces_where(around)
        # Two walls and two floors (a wall may be split at its seam)
        self.assertGreaterEqual(len(subs), 4)
        f = self.add("TolerancedFeature", "BothF", References=[(self.solid, subs)])
        dim = self.add("Dimension", "Both", Type="Depth", Features=[f], Upper=0.1, Lower=-0.1)
        self.recompute()
        self.assertEqual(dim.Condition, "Ok", dim.ConditionMessage)
        self.assertAlmostEqual(dim.Nominal.Value, 3, 6)

    def test_a_depth_on_its_floor(self):
        """A depth given on a counterbore's floor alone (STC-06) is of the
        bore the floor closes: the wall that runs out of it, not the hole
        below it. Saved, reopened and edited, it still is: the bores are
        found from the part, not kept from the last recompute"""
        self.cut("Cylinder", "Bore", V(8, 10, 7), Radius=5, Height=3)
        self.cut("Cylinder", "Through", V(8, 10, 0), Radius=2, Height=10)
        self.doc.recompute()
        floor = [n for n in ("Face%d" % (i + 1) for i in range(len(self.solid.Shape.Faces)))
                 if self.solid.Shape.getElement(n).Surface.TypeId == "Part::GeomPlane"
                 and abs(self.solid.Shape.getElement(n).BoundBox.ZMin - 7) < 1e-6
                 and abs(self.solid.Shape.getElement(n).BoundBox.ZMax - 7) < 1e-6]
        self.assertTrue(floor)
        f = self.add("TolerancedFeature", "FloorF", References=[(self.solid, floor)])
        dim = self.add("Dimension", "Floor", Type="Depth", Features=[f], Upper=0.1, Lower=-0.1)
        self.recompute()
        self.assertEqual(dim.Condition, "Ok", dim.ConditionMessage)
        self.assertAlmostEqual(dim.Nominal.Value, 3, 6)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "floor.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        dim = self.doc.getObject("Floor")
        dim.Upper = 0.2
        self.doc.recompute()
        self.assertEqual(dim.Condition, "Ok", dim.ConditionMessage)
        self.assertAlmostEqual(dim.Nominal.Value, 3, 6)

    def test_limits_stay_when_the_nominal_is_measured(self):
        """A dimension given as its limits keeps them: its deviations are
        about its nominal, which a file gives as the middle of the limits and
        the model measures elsewhere (10.00-10.05 on a model at 10)"""
        hole = self.feature(HOLE, kind="Axis")
        dim = self.add("Dimension", "Lim", Type="Diameter", Features=[hole], Limits=True)
        self.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 6, 6)
        # 6.00-6.05, and the hole made 6.02
        dim.Upper, dim.Lower = 0.05, 0.0
        self.hole.Radius = 3.01
        self.doc.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 6.02, 6)
        self.assertAlmostEqual(dim.Nominal.Value + dim.Upper.Value, 6.05, 6)
        self.assertAlmostEqual(dim.Nominal.Value + dim.Lower.Value, 6.0, 6)

    def test_datum_letters_past_z_and_a_feature_of_no_kind(self):
        """Past Z the letters go AA, AB, ... (Y14.5 7.11), without I, O, Q
        under ASME; a feature of a kind that is none, or on a face the solid
        has not, is refused, not made"""
        top = self.feature(TOP)
        asme = self.set.Standard.startswith("ASME")
        for i in range(23 if asme else 26):
            letter = PMI.nextDatumLetter(self.set)
            self.assertEqual(len(letter), 1)
            if asme:
                self.assertNotIn(letter, "IOQ")
            self.add("Datum", "D%d" % i, Letter=letter, Feature=top)
        self.assertEqual(PMI.nextDatumLetter(self.set), "AA")
        self.add("Datum", "DAA", Letter="AA", Feature=top)
        self.assertEqual(PMI.nextDatumLetter(self.set), "AB")
        before = len(self.doc.Objects)
        with self.assertRaises(Exception):
            PMI.feature(self.set, self.solid, ["Face1"], "NoSuchKind")
        with self.assertRaises(Exception):
            PMI.feature(self.set, self.solid, ["Face999"])
        self.assertEqual(len(self.doc.Objects), before)

    def test_a_fillet_radius(self):
        cyl = Part.makeCylinder(5, 10)
        top = [e for e in cyl.Edges if e.Curve.TypeId == "Part::GeomCircle"
               and abs(e.Vertexes[0].Point.z - 10) < 1e-9]
        part = self.doc.addObject("Part::Feature", "Filleted")
        part.Shape = cyl.makeFillet(1, top)
        faces = part.Shape.Faces
        torus = [i for i, f in enumerate(faces) if f.Surface.TypeId == "Part::GeomToroid"]
        self.assertEqual(len(torus), 1)
        pmi = self.doc.addObject("PMI::AnnotationSet", "FilletPMI")
        pmi.Part = part
        feat = self.doc.addObject("PMI::TolerancedFeature", "Fillet")
        pmi.addObject(feat)
        feat.References = [(part, ["Face%d" % (torus[0] + 1)])]
        dim = self.doc.addObject("PMI::Dimension", "R")
        pmi.addObject(dim)
        dim.Type, dim.Features = "Radius", [feat]
        self.recompute()
        self.assertAlmostEqual(dim.Nominal, 1, 9)

    def test_derived_axis_and_centre_plane(self):
        axis = self.feature(HOLE, kind="Axis")
        mid = self.feature(LEFT, RIGHT, kind="CentrePlane")
        self.recompute()
        self.assertEqual(axis.Shape.ShapeType, "Edge")
        a, b = axis.Shape.Vertexes[0].Point, axis.Shape.Vertexes[1].Point
        self.assertAlmostEqual(abs(a.z - b.z), 10, 6)
        self.assertAlmostEqual(a.x, 20, 6)
        self.assertAlmostEqual(a.y, 10, 6)
        self.assertEqual(mid.Shape.ShapeType, "Face")
        self.assertAlmostEqual(mid.Shape.CenterOfMass.x, 20, 6)
        bad = self.feature(TOP, kind="Axis")
        self.doc.recompute()
        self.assertEqual(bad.Condition, "Invalid")

    def test_dimensions_measure_the_model(self):
        hole, top, bottom = self.feature(HOLE), self.feature(TOP), self.feature(BOTTOM)
        left, width = self.feature(LEFT), self.feature(LEFT, RIGHT)
        cases = [
            ("Diameter", [hole], 6),
            ("Radius", [hole], 3),
            ("Width", [width], 40),
            ("Distance", [left, hole], 20),
            ("Distance", [top, bottom], 10),
            ("Angle", [top, left], 90),
        ]
        dims = [self.add("Dimension", "D", Type=t, Features=f) for t, f, _ in cases]
        self.recompute()
        for dim, (t, _, want) in zip(dims, cases):
            self.assertEqual(dim.Condition, "Ok", "%s: %s" % (t, dim.ConditionMessage))
            self.assertAlmostEqual(dim.Nominal.Value, want, 6, t)

    def test_a_size_is_measured_on_the_faces_of_an_axis(self):
        # The hole's feature is its axis, shared with a position tolerance;
        # its diameter is still the cylinder's
        axis = self.feature(HOLE, kind="Axis")
        dim = self.add("Dimension", "Dia", Type="Diameter", Features=[axis])
        self.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 6, 6)

    def test_find_feature_shares(self):
        top = self.feature(TOP)
        self.recompute()
        name = face_at(self.solid.Shape, TOP)
        self.assertEqual(PMI.findFeature(self.set, self.solid, [name]), top)
        self.assertIsNone(PMI.findFeature(self.set, self.solid, [face_at(self.solid.Shape, LEFT)]))
        self.assertEqual(PMI.findSet(self.body), self.set)
        self.assertEqual(PMI.findSet(self.solid), self.set)

    def test_datum_reference_frame(self):
        for letter, point in (("A", BOTTOM), ("B", LEFT), ("C", FRONT)):
            self.add("Datum", "Datum" + letter, Letter=letter, Feature=self.feature(point))
        good = self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B", "C(M)"])
        common = self.add("DatumReferenceFrame", "DRF", Compartments=["A-B"])
        self.recompute()
        self.assertEqual(good.Condition, "Ok", good.ConditionMessage)
        self.assertEqual(common.Condition, "Ok", common.ConditionMessage)
        datum = self.doc.getObject("DatumA")
        self.assertEqual(datum.Shape.ShapeType, "Face")
        for bad in (["A", "A"], ["A(Q)"], ["A", "B", "C", "A"], [], ["a"]):
            drf = self.add("DatumReferenceFrame", "Bad", Compartments=bad)
            self.doc.recompute()
            self.assertEqual(drf.Condition, "Invalid", bad)

    def test_save_and_reopen(self):
        hole = self.feature(HOLE)
        dim = self.add("Dimension", "Dia", Type="Diameter", Features=[hole], Upper=0.1)
        self.add("Datum", "DatumA", Letter="A", Feature=self.feature(BOTTOM))
        self.add("Datum", "DatumB", Letter="B", Feature=hole)
        targets = [self.add("DatumTarget", "T", TargetType="Point", Number=i + 1,
                            Target=App.Placement(p, App.Rotation(V(1, 0, 0), 180)),
                            Feature=self.feature(p))
                   for i, p in enumerate((V(5, 5, 10), V(35, 5, 10), V(20, 15, 10)))]
        self.add("Datum", "DatumC", Letter="C", Targets=targets)
        self.set.Standard = "ASME Y14.5-2018"
        self.recompute()
        shapes = {n: self.doc.getObject(n).Shape.copy() for n in ("DatumA", "DatumB", "DatumC")}
        shapes.update({t.Name: t.Shape.copy() for t in targets})
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "pmi.FCStd")
        name = hole.Name
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.set = self.doc.getObject("PMI")
        hole = self.doc.getObject(name)
        dim = self.doc.getObject("Dia")
        self.assertEqual(self.set.Standard, "ASME Y14.5-2018")
        self.assertEqual(self.set.Part, self.doc.getObject("Body"))
        # What the dimension is on is its own, and the Feature object it was
        # given by is not in the file (975)
        self.assertIsNone(hole)
        self.assertIn(dim, self.set.Group)
        # The derived geometry is back before any recompute; the simulated
        # datums too, and the targets (transient, made again)
        self.assertFalse(dim.ReferenceShape.isNull())
        for n, shape in shapes.items():
            got = self.doc.getObject(n).Shape
            self.assertFalse(got.isNull(), n)
            self.assertEqual(got.ShapeType, shape.ShapeType, n)
            self.assertTrue(got.BoundBox.isInside(shape.BoundBox.Center), n)
        self.assertAlmostEqual(dim.Nominal.Value, 6, 6)
        self.assertAlmostEqual(dim.Upper.Value, 0.1, 9)
        self.assertEqual(self.issues(dim, "Error"), [])
        self.recompute()
        self.assertEqual(dim.ReferenceCondition, "Ok")


class TestCheck(Base):
    def frame(self):
        for letter, point in (("A", BOTTOM), ("B", LEFT), ("C", FRONT)):
            self.add("Datum", "Datum" + letter, Letter=letter, Feature=self.feature(point))
        return self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B", "C"])

    def tolerance(self, characteristic, feature, **props):
        return self.add(
            "GeometricTolerance",
            "GT",
            Characteristic=characteristic,
            Feature=feature,
            Value=0.05,
            **props
        )

    def assertRule(self, obj, text):
        self.doc.recompute()
        found = [m for m in self.issues(obj, "Error") if text in m]
        self.assertTrue(found, "no error with '%s': %s" % (text, self.issues(obj)))
        self.assertEqual(obj.Condition, "Invalid")

    def assertClean(self, obj):
        self.doc.recompute()
        self.assertEqual(self.issues(obj, "Error"), [])
        self.assertEqual(obj.Condition, "Ok", obj.ConditionMessage)

    def test_form_takes_no_datums(self):
        drf = self.frame()
        top = self.feature(TOP)
        self.assertClean(self.tolerance("Flatness", top))
        self.assertRule(self.tolerance("Flatness", top, DatumSystem=drf), "takes no datums")

    def test_orientation_needs_datums(self):
        drf = self.frame()
        top = self.feature(TOP)
        self.assertRule(self.tolerance("Parallelism", top), "needs a datum reference frame")
        self.assertClean(self.tolerance("Parallelism", top, DatumSystem=drf))

    def test_position_without_datums_warns(self):
        gt = self.tolerance("Position", self.feature(HOLE, kind="Axis"), ZoneShape="Diameter")
        self.doc.recompute()
        self.assertEqual(self.issues(gt, "Error"), [])
        self.assertTrue(self.issues(gt, "Warning"))

    def test_zone_shape(self):
        drf = self.frame()
        top, axis = self.feature(TOP), self.feature(HOLE, kind="Axis")
        self.assertRule(self.tolerance("Flatness", top, ZoneShape="Diameter"), "diameter zone")
        self.assertClean(
            self.tolerance("Perpendicularity", axis, ZoneShape="Diameter", DatumSystem=drf)
        )
        self.assertRule(
            self.tolerance("Perpendicularity", top, ZoneShape="Diameter", DatumSystem=drf),
            "needs an axis",
        )

    def test_material_condition_needs_a_feature_of_size(self):
        drf = self.frame()
        self.assertClean(
            self.tolerance(
                "Position",
                self.feature(HOLE),
                ZoneShape="Diameter",
                MaterialCondition="Maximum",
                DatumSystem=drf,
            )
        )
        self.assertRule(
            self.tolerance("Parallelism", self.feature(TOP), MaterialCondition="Maximum",
                           DatumSystem=drf),
            "feature of size",
        )

    def test_zero_at_a_material_condition(self):
        drf = self.frame()
        at_mmc = self.tolerance("Position", self.feature(HOLE, kind="Axis"), ZoneShape="Diameter",
                                MaterialCondition="Maximum", DatumSystem=drf)
        at_mmc.Value = 0
        self.assertClean(at_mmc)
        plain = self.tolerance("Position", self.feature(HOLE, kind="Axis"), ZoneShape="Diameter",
                               DatumSystem=drf)
        plain.Value = 0
        self.assertRule(plain, "greater than zero")

    def test_asme_2018_has_no_concentricity(self):
        drf = self.frame()
        hole = self.feature(HOLE, kind="Axis")
        gt = self.tolerance("Concentricity", hole, DatumSystem=drf)
        self.set.Standard = "ASME Y14.5-2018"
        self.assertRule(gt, "not in ASME Y14.5-2018")
        self.set.Standard = "ASME Y14.5-2009"
        gt.touch()
        self.assertClean(gt)

    def test_datum_letters(self):
        drf = self.add("DatumReferenceFrame", "DRF", Compartments=["A", "D"])
        self.add("Datum", "A1", Letter="A", Feature=self.feature(BOTTOM))
        self.add("Datum", "A2", Letter="A", Feature=self.feature(TOP))
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(drf) if "datum D is not defined" in m])
        self.assertTrue([m for m in self.issues() if "defined twice" in m])
        self.set.Standard = "ASME Y14.5-2018"
        letter_i = self.add("Datum", "I", Letter="I", Feature=self.feature(LEFT))
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(letter_i) if "letter I" in m])
        self.assertEqual(letter_i.Condition, "Invalid")

    def test_dimension_rules(self):
        hole = self.feature(HOLE)
        basic = self.add("Dimension", "Basic", Type="Diameter", Features=[hole], Basic=True)
        self.assertClean(basic)
        basic.Upper = 0.1
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(basic) if "basic dimension" in m])
        fit = self.add("Dimension", "Fit", Type="Diameter", Features=[hole], Fit="H7")
        self.assertClean(fit)
        fit.Fit = "H77"
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(fit) if "ISO 286" in m])
        bad = self.add("Dimension", "Bad", Type="Diameter", Features=[self.feature(TOP)])
        self.doc.recompute()
        self.assertEqual(bad.Condition, "Invalid")

    def test_projected_zone_and_composite(self):
        drf = self.frame()
        hole = self.feature(HOLE, kind="Axis")
        p = self.tolerance("Position", hole, ZoneShape="Diameter", DatumSystem=drf, Modifiers=["P"])
        self.assertRule(p, "needs its length")
        p.ProjectedLength = 12
        self.assertClean(p)
        lower = self.tolerance("Perpendicularity", hole, ZoneShape="Diameter", DatumSystem=drf,
                               Composite=p)
        self.assertRule(lower, "composite")

    def test_a_composite_frame_is_drawn_as_one(self):
        """A composite frame's lower segments (ASME Y14.5 sec 10.5.1) are rows
        under its upper, flush, left edges in line, in its plane, with no
        symbol and no leader of their own: the upper's symbol cell goes on down
        them, closed under the last"""
        drf = self.frame()
        hole = self.feature(HOLE, kind="Axis")
        upper = self.tolerance("Position", hole, ZoneShape="Diameter", DatumSystem=drf,
                               ShowLeader=False)
        lowers = []
        for value in (0.02, 0.01):
            lower = self.tolerance("Position", hole, ZoneShape="Diameter", DatumSystem=drf,
                                   Composite=upper)
            lower.Value = value
            lowers.append(lower)
        for lower in lowers:
            self.assertClean(lower)
        self.assertClean(upper)
        inv = upper.Plane.inverse().toMatrix()

        def box(shape):
            s = shape.copy()
            s.transformShape(inv)
            return s.BoundBox

        h = upper.TextHeight.Value or 3.5
        rows = [box(upper.Presentation)] + [box(lower.Presentation) for lower in lowers]
        for above, below in zip(rows, rows[1:]):
            self.assertAlmostEqual(below.XMin, above.XMin, 6)
            self.assertAlmostEqual(below.YMax, above.YMin, 6)
            self.assertAlmostEqual(below.YMax - below.YMin, 2 * h, 6)
            self.assertAlmostEqual(below.ZLength, 0, 6)
        for lower in lowers:
            self.assertTrue(lower.Plane.Rotation.isSame(upper.Plane.Rotation, 1e-9))
        # Seen from below they turn as one, about the middle of all the rows:
        # each about its own, the upper read under its lowers
        mid = (rows[0].YMax + rows[-1].YMin) / 2
        for c in [upper] + lowers:
            self.assertEqual(len(c.UprightAt), 1, c.Name)
            pivot = inv.multVec(c.Plane.multVec(c.UprightAt[0]))
            self.assertAlmostEqual(pivot.y, mid, 6, c.Name)
        # No symbol below: the lower rows' strokes are lines alone
        for lower in lowers:
            kinds = {e.Curve.__class__.__name__ for e in lower.Presentation.Edges
                     if box(e).XMax <= rows[0].XMin + 2 * h + 1e-6}
            self.assertEqual(kinds, {"Line"})


class TestRepair(Base):
    def test_a_length_change_keeps_everything(self):
        width = self.feature(LEFT, RIGHT)
        dim = self.add("Dimension", "W", Type="Width", Features=[width], Upper=0.2, Lower=-0.2)
        self.recompute()
        self.box.Length = 50
        self.recompute()
        self.assertEqual(width.Condition, "Ok", width.ConditionMessage)
        self.assertAlmostEqual(dim.Nominal.Value, 50, 6)
        self.assertAlmostEqual(dim.Upper.Value, 0.2, 9)

    def test_a_feature_elsewhere_leaves_a_face_alone(self):
        left, top = self.feature(LEFT), self.feature(TOP)
        self.recompute()
        second = self.doc.addObject("PartDesign::SubtractiveCylinder", "Second")
        self.body.addObject(second)
        second.Radius, second.Height = 2, 10
        second.Placement = App.Placement(V(32, 10, 0), App.Rotation())
        self.recompute()
        # The left face is untouched; the top face is cut, by history
        self.assertEqual(left.Condition, "Ok", left.ConditionMessage)
        self.assertIn(top.Condition, ("Ok", "Remapped"), top.ConditionMessage)
        self.assertNotIn("geometry", top.ConditionMessage)
        self.assertAlmostEqual(top.Shape.CenterOfMass.z, 10, 6)

    def test_a_hole_elsewhere_leaves_a_holes_wall_alone(self):
        """A second hole elsewhere: the first hole's wall is the same face, found by the
        history of its name, and there is nothing to look at. It was told Remapped, 'by
        geometry': the wall's later names did not lead back to the one referred to
        (register 1000)"""
        wall = self.feature(HOLE)
        self.recompute()
        second = self.doc.addObject("PartDesign::SubtractiveCylinder", "Second")
        self.body.addObject(second)
        second.Radius, second.Height = 2, 10
        second.Placement = App.Placement(V(8, 10, 0), App.Rotation())
        self.recompute()
        self.assertEqual((wall.Condition, wall.ConditionMessage), ("Ok", ""))
        self.assertAlmostEqual(wall.Shape.Area, 2 * 3.141592653589793 * 3 * 10, 6)

    def test_a_fillet_remaps_by_history(self):
        top = self.feature(TOP)
        self.recompute()
        area = top.Shape.Area
        fillet = self.doc.addObject("PartDesign::Fillet", "Fillet")
        self.body.addObject(fillet)
        fillet.Base = (self.hole, [face_at(self.hole.Shape, TOP)])
        fillet.Radius = 1
        self.recompute()
        self.assertEqual(top.Condition, "Remapped", top.ConditionMessage)
        self.assertIn("history", top.ConditionMessage)
        self.assertEqual(top.Shape.ShapeType, "Face")
        self.assertLess(top.Shape.Area, area)
        self.assertAlmostEqual(top.Shape.CenterOfMass.z, 10, 6)
        # It stays remapped until the user says it is right
        self.body.touch()
        self.recompute()
        self.assertEqual(top.Condition, "Remapped")
        top.Condition = "Ok"
        self.body.touch()
        self.recompute()
        self.assertEqual(top.Condition, "Ok", top.ConditionMessage)

    def test_a_split_face_is_missing(self):
        # A slot across the top face cuts it in two: the naming history traces
        # it to both halves. Several answers are a guess a recompute does not
        # take (the user, 2026-12-13): the reference is missing, the message
        # says which and what to do, and it is drawn where it was.
        top = self.feature(TOP)
        self.recompute()
        area = top.Shape.Area
        slot = self.doc.addObject("PartDesign::SubtractiveBox", "Slot")
        self.body.addObject(slot)
        slot.Length, slot.Width, slot.Height = 2, 22, 5
        slot.Placement = App.Placement(V(30, -1, 8), App.Rotation())
        self.doc.recompute()
        self.assertEqual(top.Condition, "Broken", top.ConditionMessage)
        self.assertIn("missing", top.ConditionMessage)
        self.assertIn("pick it again", top.ConditionMessage)
        self.assertNotIn("history", top.ConditionMessage)
        self.assertAlmostEqual(top.Shape.Area, area, 6)

    def test_the_other_half_does_not_answer_for_a_half_that_is_gone(self):
        # A slot cuts the top in two and the reference is made on the right
        # half. Then a step takes that half away. The left half came of the
        # same face, and is another face: the reference was moved onto it
        # "by history" -- marked for the user to look at, but moved. A
        # recompute never guesses (the user, 2026-12-13): it is missing, and
        # drawn where it was (register 1048).
        slot = self.doc.addObject("PartDesign::SubtractiveBox", "Slot")
        self.body.addObject(slot)
        slot.Length, slot.Width, slot.Height = 2, 22, 5
        slot.Placement = App.Placement(V(30, -1, 8), App.Rotation())
        self.recompute()
        half = self.feature(V(36, 5, 10))
        self.recompute()
        self.assertEqual(half.Condition, "Ok", half.ConditionMessage)
        area = half.Shape.Area
        self.assertAlmostEqual(area, 8 * 20, 6)
        step = self.doc.addObject("PartDesign::SubtractiveBox", "Step")
        self.body.addObject(step)
        step.Length, step.Width, step.Height = 10, 22, 3
        step.Placement = App.Placement(V(32, -1, 9), App.Rotation())
        self.doc.recompute()
        self.assertEqual(half.Condition, "Broken", half.ConditionMessage)
        self.assertIn("missing", half.ConditionMessage)
        self.assertNotIn("history", half.ConditionMessage)
        self.assertAlmostEqual(half.Shape.Area, area, 6)

    def test_a_smaller_face_on_the_same_plane_is_missing(self):
        # The lid made again, smaller: its top is on the same plane, but it is not
        # the face the reference was made on. Same surface is not the same face:
        # missing, not remapped.
        lid = self.doc.addObject("PartDesign::AdditiveBox", "Lid")
        self.body.addObject(lid)
        lid.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.recompute()
        top = self.feature(V(5, 5, 20))
        self.recompute()
        self.body.removeObject(lid)
        self.doc.removeObject(lid.Name)
        again = self.doc.addObject("PartDesign::AdditiveBox", "Lid2")
        self.body.addObject(again)
        again.Length = again.Width = 8
        again.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.doc.recompute()
        self.assertEqual(top.Condition, "Broken", top.ConditionMessage)
        self.assertIn("missing", top.ConditionMessage)
        self.assertNotIn("geometry)", top.ConditionMessage)

    def test_a_face_gone_is_broken_and_kept(self):
        right = self.feature(RIGHT)
        dim = self.add("Dimension", "D", Type="Distance", Features=[self.feature(LEFT), right])
        self.recompute()
        cover = self.doc.addObject("PartDesign::AdditiveBox", "Cover")
        self.body.addObject(cover)
        cover.Length, cover.Width, cover.Height = 42, 22, 12
        cover.Placement = App.Placement(V(-1, -1, -1), App.Rotation())
        self.doc.recompute()
        self.assertEqual(right.Condition, "Broken")
        # Drawn where it was
        self.assertFalse(right.Shape.isNull())
        self.assertAlmostEqual(right.Shape.CenterOfMass.x, 40, 6)
        self.assertEqual(dim.Condition, "Broken")
        self.assertTrue([m for m in self.issues(right, "Error") if "broken" in m])

    def test_what_each_reference_was_is_kept_by_its_index(self):
        """A reference resolved to nothing keeps its place in SavedGeometry:
        the shapes alone in a compound moved each one after it onto the
        reference before it"""
        solid = self.solid
        feat = self.add("TolerancedFeature", "Feature", Kind="Integral",
                        References=[(solid, ["Face999", face_at(solid.Shape, LEFT),
                                             face_at(solid.Shape, RIGHT)])])
        self.doc.recompute()
        saved = feat.SavedGeometry.childShapes()
        self.assertEqual(len(saved), 3)
        self.assertEqual(saved[0].ShapeType, "Compound")
        self.assertEqual(len(saved[0].childShapes()), 0)
        self.assertAlmostEqual(saved[1].CenterOfMass.x, 0, 6)
        self.assertAlmostEqual(saved[2].CenterOfMass.x, 40, 6)
        # Read again by the next recompute, each its own
        self.body.touch()
        self.doc.recompute()
        saved = feat.SavedGeometry.childShapes()
        self.assertEqual(len(saved), 3)
        self.assertAlmostEqual(saved[1].CenterOfMass.x, 0, 6)
        self.assertAlmostEqual(saved[2].CenterOfMass.x, 40, 6)

    def test_a_rebuilt_feature_remaps_by_geometry(self):
        lid = self.doc.addObject("PartDesign::AdditiveBox", "Lid")
        self.body.addObject(lid)
        lid.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.recompute()
        top = self.feature(V(5, 5, 20))
        self.recompute()
        # The same lid made again, by a new feature: new names, no history
        self.body.removeObject(lid)
        self.doc.removeObject(lid.Name)
        again = self.doc.addObject("PartDesign::AdditiveBox", "Lid2")
        self.body.addObject(again)
        again.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.doc.recompute()
        self.assertEqual(top.Condition, "Remapped", top.ConditionMessage)
        self.assertIn("geometry", top.ConditionMessage)
        self.assertAlmostEqual(top.Shape.CenterOfMass.z, 20, 6)

    def test_a_second_solid_does_not_move_a_reference(self):
        # (Body, "Face6") would now be the new solid's face (the Body's shape
        # is its tip's); (Solid, "Face6") stays on this one
        top = self.feature(TOP)
        self.recompute()
        other = self.doc.addObject("PartDesign::AdditiveBox", "Other")
        self.body.addObject(other)
        other.Placement = App.Placement(V(100, 0, 0), App.Rotation())
        other.NewSolid = True
        self.recompute()
        self.assertEqual(len(self.body.SolidBodies), 2)
        self.assertIn(self.solid, self.body.SolidBodies)
        self.assertEqual(top.Condition, "Ok", top.ConditionMessage)
        self.assertAlmostEqual(top.Shape.CenterOfMass.x, 20, 6)
        self.assertAlmostEqual(top.Shape.CenterOfMass.z, 10, 6)

    def test_a_rolled_back_solid_leaves_its_annotations_alone(self):
        hole = self.feature(HOLE)
        dim = self.add("Dimension", "Dia", Type="Diameter", Features=[hole])
        self.recompute()
        refs, com = hole.References, hole.Shape.CenterOfMass
        self.body.Tip = self.box
        self.doc.recompute()
        self.assertEqual(self.solid.Tip, self.box)
        # The hole is not there at this step: nothing resolved against it,
        # nothing broken, nothing written back
        self.assertEqual(hole.Condition, "Ok", hole.ConditionMessage)
        self.assertTrue(hole.Shape.CenterOfMass.isEqual(com, 1e-9))
        self.assertAlmostEqual(dim.Nominal.Value, 6, 6)
        self.body.Tip = self.hole
        self.recompute()
        self.assertEqual(hole.Condition, "Ok", hole.ConditionMessage)
        self.assertEqual(hole.References, refs)

    def test_editing_a_tolerance_leaves_the_body_alone(self):
        # A drawing or an assembly depends on the Body; editing a tolerance
        # must not rebuild either (docs/GDandT.md sec 3). A refine of the
        # Body stands for them: it makes a new shape whenever it executes.
        downstream = self.doc.addObject("Part::Refine", "Downstream")
        downstream.Source = self.body
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness",
                      Feature=self.feature(TOP), Value=0.05)
        self.recompute()
        body, after = self.body.Shape.hashCode(), downstream.Shape.hashCode()
        gt.Value = 0.02
        self.recompute()
        self.assertEqual(self.body.Shape.hashCode(), body)
        self.assertEqual(downstream.Shape.hashCode(), after)
        # A change of the solid still goes through
        self.box.Length = 45
        self.recompute()
        self.assertNotEqual(downstream.Shape.hashCode(), after)

    def test_each_solid_has_its_own_datums(self):
        other = self.doc.addObject("PartDesign::AdditiveBox", "Other")
        self.body.addObject(other)
        other.Placement = App.Placement(V(100, 0, 0), App.Rotation())
        other.NewSolid = True
        self.recompute()
        second = [s for s in self.body.SolidBodies if s != self.solid][0]
        self.add("Datum", "A1", Letter="A", Feature=self.feature(BOTTOM))
        self.add("Datum", "A2", Letter="A", Feature=self.feature(V(105, 5, 0), solid=second))
        self.add("Datum", "B1", Letter="B", Feature=self.feature(LEFT))
        drf = self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B"])
        gt = self.add("GeometricTolerance", "GT", Characteristic="Parallelism",
                      Feature=self.feature(V(105, 5, 10), solid=second), Value=0.05,
                      DatumSystem=drf)
        self.recompute()
        msgs = [m for _, _, m in PMI.check(self.set)]
        self.assertFalse([m for m in msgs if "defined twice" in m], msgs)
        self.assertTrue([m for m in self.issues(gt, "Warning") if "datum B is on another solid" in m])


class TestPresentation(Base):
    """What an annotation looks like, drawn from its semantics (sec 6)"""

    def frame(self):
        for letter, point in (("A", BOTTOM), ("B", LEFT), ("C", FRONT)):
            self.add("Datum", "Datum" + letter, Letter=letter, Feature=self.feature(point))
        return self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B", "C(M)"])

    def test_a_frame_is_drawn_on_its_face(self):
        top = self.feature(TOP)
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness", Feature=top,
                      Value=0.05)
        self.recompute()
        shape = gt.Presentation
        self.assertFalse(shape.isNull())
        self.assertTrue(shape.Edges, "no strokes")
        self.assertTrue(shape.Faces, "no text")
        # On the top face's own plane, a little above it, read from above
        h = gt.TextHeight.Value
        self.assertAlmostEqual(gt.Plane.Rotation.multVec(V(0, 0, 1)).z, 1, 9)
        for v in shape.Vertexes:
            self.assertAlmostEqual(v.Point.z, 10 + 0.05 * h, 6)
        self.assertEqual(gt.EquivalentText, "\u23e5|0.05")

    def test_a_files_graphic_until_edited(self):
        # An imported callout is drawn as the file drew it (sec 5.1 step 3);
        # edited, it is drawn from what it says
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness",
                      Feature=self.feature(TOP), Value=0.05)
        self.recompute()
        ours = gt.Presentation.copy()
        theirs = Part.makeCircle(7, V(0, 0, 30))
        gt.ImportedGraphic = theirs
        gt.UseImported = True
        self.recompute()
        self.assertTrue(gt.UseImported)
        box = gt.Presentation.BoundBox
        self.assertAlmostEqual(box.XLength, 14, 6)
        self.assertAlmostEqual(box.ZMin, 30, 6)
        # Moving it into a view, or a recompute, is no edit
        view = self.add("View", "Top", Standard="Top", AnnotationPlane=False)
        gt.Views = [view]
        self.recompute()
        self.assertTrue(gt.UseImported)
        # An edit is: drawn from what it says again, as before the import
        gt.Value = 0.1
        self.recompute()
        self.assertFalse(gt.UseImported)
        gt.Value = 0.05
        self.recompute()
        self.assertAlmostEqual(gt.Presentation.BoundBox.XLength, ours.BoundBox.XLength, 6)

    def test_the_leader_reaches_the_feature(self):
        top = self.feature(TOP)
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness", Feature=top,
                      Value=0.05)
        self.recompute()
        face = top.Shape
        near = min(face.distToShape(Part.Vertex(v.Point))[0] for v in gt.Presentation.Vertexes)
        self.assertLess(near, 0.1 * gt.TextHeight.Value + 1e-6)

    def test_the_leader_ends_in_the_material(self):
        # The top face has the hole in its middle: the leader goes into the
        # face, not to the hole's rim
        top = self.feature(TOP)
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness", Feature=top,
                      Value=0.05)
        self.recompute()
        face = top.Shape
        end = min(gt.Presentation.Vertexes, key=lambda v: face.distToShape(v)[0]).Point
        self.assertGreater(math.hypot(end.x - 20, end.y - 10), 6, end)

    def test_a_frame_with_datums(self):
        drf = self.frame()
        gt = self.add("GeometricTolerance", "GT", Characteristic="Position",
                      Feature=self.feature(HOLE, kind="Axis"), ZoneShape="Diameter",
                      Value=0.1, MaterialCondition="Maximum", DatumSystem=drf)
        self.recompute()
        self.assertEqual(gt.EquivalentText, "\u2316|\u23000.1\u24c2|A|B|C\u24c2")
        # Four cells and more strokes than a bare frame
        self.assertGreater(len(gt.Presentation.Edges), 20)

    def test_dimension_texts(self):
        hole = self.feature(HOLE)
        dim = self.add("Dimension", "Dia", Type="Diameter", Features=[hole], Upper=0.1, Lower=-0.1)
        fit = self.add("Dimension", "Fit", Type="Diameter", Features=[hole], Fit="H7")
        basic = self.add("Dimension", "Basic", Type="Distance",
                         Features=[self.feature(LEFT), hole], Basic=True)
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)], Upper=0.2, Lower=-0.1,
                         DecimalPlaces=1)
        self.recompute()
        self.assertEqual(dim.EquivalentText, "\u23006.00 \u00b10.1")
        self.assertEqual(fit.EquivalentText, "\u23006.00 H7")
        self.assertEqual(basic.EquivalentText, "[20.00]")
        self.assertEqual(width.EquivalentText, "40.0 +0.2/-0.1")
        for d in (dim, fit, basic, width):
            self.assertTrue(d.Presentation.Faces, d.Name)

    def test_what_turns_to_read_upright(self):
        # Presentation is what stays -- a leader, extension lines -- then
        # each part the view turns to read upright, about UprightAt in the
        # plane (sec 6.5): a frame whole, a dimension its value alone
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness",
                        Feature=self.feature(TOP), Value=0.05)
        datum = self.add("Datum", "DatumA", Letter="A", Feature=self.feature(BOTTOM))
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        self.recompute()

        def local(c, shape):
            inv = c.Plane.inverse()
            pts = [inv.multVec(v.Point) for v in shape.Vertexes]
            return (min(p.x for p in pts), max(p.x for p in pts),
                    min(p.y for p in pts), max(p.y for p in pts))

        for c in (flat, datum, width):
            parts = c.Presentation.childShapes()
            self.assertEqual(len(c.UprightAt), 1, c.Name)
            self.assertEqual(len(parts), 2, c.Name)
            # The leader, or the lines, stay
            self.assertTrue(parts[0].Edges, c.Name)
            x0, x1, y0, y1 = local(c, parts[1])
            at = c.UprightAt[0]
            self.assertAlmostEqual(at.z, 0, 9)
            self.assertTrue(x0 < at.x < x1 and y0 < at.y < y1, (c.Name, at, x0, x1, y0, y1))
        # The width's value only: narrower than the 40 between its lines
        x0, x1, _, _ = local(width, width.Presentation.childShapes()[1])
        self.assertLess(x1 - x0, 20)
        # A file's graphic does not turn
        flat.ImportedGraphic = Part.makeLine(V(0, 0, 20), V(10, 0, 20))
        flat.UseImported = True
        self.recompute()
        self.assertEqual(len(flat.UprightAt), 0)

    def test_a_linear_dimension_has_extension_and_dimension_lines(self):
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        dist = self.add("Dimension", "Dist", Type="Distance",
                        Features=[self.feature(LEFT), self.feature(HOLE)])
        self.recompute()

        def segments(dim):
            return [(e.Vertexes[0].Point, e.Vertexes[-1].Point)
                    for e in dim.Presentation.Edges if len(e.Vertexes) == 2]

        def across(dim, x):
            # An extension line: along y at x
            return any(abs(a.x - x) < 1e-6 and abs(b.x - x) < 1e-6 and abs(a.y - b.y) > 1
                       for a, b in segments(dim))

        def along(dim, x0, x1):
            # The dimension line: along x from x0 to x1
            return any(abs(a.y - b.y) < 1e-6 and abs(min(a.x, b.x) - x0) < 1e-6
                       and abs(max(a.x, b.x) - x1) < 1e-6 for a, b in segments(dim))

        # Read along x in a top view, beside the part, nothing over it
        rot = width.Plane.Rotation
        self.assertAlmostEqual(rot.multVec(V(1, 0, 0)).x, 1, 9)
        self.assertAlmostEqual(rot.multVec(V(0, 0, 1)).z, 1, 9)
        self.assertTrue(across(width, 0) and across(width, 40), segments(width))
        self.assertTrue(along(width, 0, 40), segments(width))
        self.assertGreater(min(v.Point.y for v in width.Presentation.Vertexes), 20)
        self.assertEqual(width.EquivalentText, "40.00")
        # To a hole: from its axis
        self.assertTrue(across(dist, 0) and across(dist, 20), segments(dist))
        self.assertTrue(along(dist, 0, 20), segments(dist))
        # Stacked: the second is further out than the first
        self.assertGreater(dist.Plane.Base.y, width.Plane.Base.y)

    def edge(self, *middle):
        """The name of the box's edge with its middle there"""
        for i, e in enumerate(self.solid.Shape.Edges, 1):
            at = e.valueAt((e.FirstParameter + e.LastParameter) / 2)
            if (at - V(*middle)).Length < 1e-6:
                return "Edge%d" % i
        raise AssertionError("no edge at %s" % (middle,))

    def between_lines(self, dim, a, b):
        """Whether a dimension is drawn between lines from a to b: its plane runs
        along them and holds its line, as long as they are apart"""
        way = (V(*b) - V(*a)).normalize()
        x = dim.Plane.Rotation.multVec(V(1, 0, 0))
        if abs(abs(x.dot(way)) - 1) > 1e-6:
            return False
        size = (V(*b) - V(*a)).Length
        return any(len(e.Vertexes) == 2 and abs(e.Length - size) < 1e-6
                   and abs(abs((e.Vertexes[1].Point - e.Vertexes[0].Point).dot(way)) - size) < 1e-6
                   for e in dim.Presentation.childShapes()[0].Edges)

    def test_put_on_what_goes_another_way_it_is_placed_anew(self):
        # The user on stage 33: a length picked anew on an edge square to the
        # one it was on kept its plane, and was drawn as a text on a leader
        # (register 1142)
        along_x, across = (20, 0, 10), (0, 10, 10)
        upright, other_x = (0, 0, 5), (20, 20, 10)
        dim = self.add("Dimension", "Length", Type="CurveLength", Upper=0.2, Lower=-0.1,
                       DecimalPlaces=3, TextHeight=2.5,
                       References=[(self.solid, [self.edge(*along_x)])])
        self.recompute()
        self.assertTrue(self.between_lines(dim, (0, 0, 10), (40, 0, 10)))
        # moved by hand
        dim.Plane = App.Placement(V(5, -4, 0), App.Rotation()).multiply(dim.Plane)
        self.recompute()
        self.assertFalse(dim.AutoPlace)
        put = dim.Plane

        def on(*middle):
            self.assertEqual(PMI.reattach(dim, self.solid, [self.edge(*middle)]), (True, ""))

        # On one that goes the same way it stays where it was put
        on(*other_x)
        self.assertFalse(dim.AutoPlace)
        self.assertTrue(dim.Plane.isSame(put, 1e-9), dim.Plane)
        # On one square to it, and on one square to both: placed anew, between
        # its lines, automatic from then on
        for middle, a, b, size in ((across, (0, 0, 10), (0, 20, 10), 20),
                                   (upright, (0, 0, 0), (0, 0, 10), 10)):
            dim.Plane = put
            self.recompute()
            on(*middle)
            self.assertTrue(dim.AutoPlace, middle)
            self.assertAlmostEqual(dim.Nominal.Value, size, places=6)
            self.assertTrue(self.between_lines(dim, a, b), (middle, dim.Plane))
        # What it says beside its size stays
        self.assertEqual((dim.Upper.Value, dim.Lower.Value, dim.DecimalPlaces,
                          dim.TextHeight.Value), (0.2, -0.1, 3, 2.5))
        # What does not suit leaves it as it was, its place too
        dim.Plane = put
        self.recompute()
        got, why = PMI.reattach(dim, self.solid, ["Vertex1"])
        self.assertFalse(got)
        self.assertTrue(why)
        self.assertFalse(dim.AutoPlace)
        self.assertTrue(dim.Plane.isSame(put, 1e-9), dim.Plane)

        # In a PMI view: in its plane where that holds the edge, else in the
        # standard one, never on a leader
        top = self.add("View", "Top", Standard="Top")
        dim.AutoPlace = True
        dim.Views = [top]
        self.recompute()
        on(*along_x)
        on(*across)
        self.assertTrue(self.between_lines(dim, (0, 0, 10), (0, 20, 10)), dim.Plane)
        self.assertAlmostEqual(dim.Plane.Rotation.multVec(V(0, 0, 1)).z, 1, places=9)
        on(*upright)
        self.assertTrue(self.between_lines(dim, (0, 0, 0), (0, 0, 10)), dim.Plane)

    def test_a_length_is_picked_along_an_edge_only(self):
        # Put on a point or a face it was taken, with the number of the edge
        # it had been on (register 1142)
        dim = self.add("Dimension", "Length", Type="CurveLength",
                       References=[(self.solid, [self.edge(20, 0, 10)])])
        self.recompute()
        was = dim.References
        for name in ("Vertex1", face_at(self.solid.Shape, TOP)):
            got, why = PMI.reattach(dim, self.solid, [name])
            self.assertFalse(got, name)
            self.assertIn("edge", why)
            self.assertEqual(dim.References, was)
            self.assertAlmostEqual(dim.Nominal.Value, 40, places=6)
        self.assertTrue(PMI.reattach(dim, self.solid, [self.edge(0, 10, 10)])[0])
        self.assertAlmostEqual(dim.Nominal.Value, 20, places=6)

    def test_picked_onto_anything_it_fits_or_is_refused(self):
        # Every kind of dimension onto every kind of element: either it is on
        # it, as one made there, or it is refused with a reason and is as it
        # was. A number that is of nothing it is on is neither (register 1149)
        shape = self.solid.Shape
        arc = edge_at(shape, V(23, 10, 10), V(17, 10, 10))
        things = {"face": [face_at(shape, TOP)], "edge": [self.edge(20, 0, 10)], "arc": [arc],
                  "point": ["Vertex1"], "hole": [face_at(shape, HOLE)],
                  "two faces": [face_at(shape, LEFT), face_at(shape, RIGHT)],
                  "right": [face_at(shape, RIGHT)]}
        left = [(self.solid, [face_at(shape, LEFT)])]
        kinds = (("Diameter", "hole", None, {"arc", "hole"}),
                 ("Radius", "hole", None, {"arc", "hole"}),
                 ("Width", "two faces", None, {"two faces"}),
                 ("CurveLength", "edge", None, {"edge", "arc"}),
                 ("Distance", "right", left, {"arc", "hole", "right"}),
                 ("Angle", "right", [(self.solid, [face_at(shape, FRONT)])],
                  {"face", "edge", "arc", "hole", "two faces", "right"}))

        def make(kind, thing, second):
            props = {"SecondReferences": second} if second else {}
            dim = self.add("Dimension", "Dim", Type=kind,
                           References=[(self.solid, things[thing])], **props)
            self.doc.recompute()
            return dim

        for kind, home, second, fits in kinds:
            for thing in things:
                with self.subTest(kind=kind, thing=thing):
                    dim, there = make(kind, home, second), make(kind, thing, second)
                    was = (dim.References, dim.Nominal.Value, dim.Condition)
                    got, why = PMI.reattach(dim, self.solid, things[thing])
                    now = (dim.References, dim.Nominal.Value, dim.Condition)
                    self.assertEqual(got, thing in fits, why)
                    if got:
                        self.assertEqual(now, (there.References, there.Nominal.Value, "Ok"))
                    else:
                        self.assertTrue(why)
                        self.assertEqual(now, was)
                    for dim in (dim, there):
                        self.doc.removeObject(dim.Name)

    def test_a_length_whose_edge_is_gone_is_broken(self):
        # What it says then is no more a length of anything: said, and right
        # again with the edge (register 1149)
        notch = self.doc.addObject("PartDesign::SubtractiveBox", "Notch")
        self.body.addObject(notch)
        notch.Length, notch.Width, notch.Height = 5, 5, 10
        self.recompute()
        self.solid = self.body.SolidBodies[0]
        dim = self.add("Dimension", "Length", Type="CurveLength",
                       References=[(self.solid, [self.edge(5, 2.5, 10)])])
        self.recompute()
        self.assertEqual((dim.Nominal.Value, dim.Condition), (5, "Ok"))
        notch.Suppress = True
        self.doc.recompute()
        self.assertEqual(dim.Condition, "Broken")
        self.assertIn("missing", dim.ConditionMessage)
        notch.Suppress = False
        notch.Width = 8
        self.doc.recompute()
        self.assertEqual((round(dim.Nominal.Value, 6), dim.Condition), (8, "Ok"))

    def test_a_length_stands_under_no_other(self):
        # A second length on one edge was stacked under the first, in its
        # plane: put on another edge it stayed there, a text on a leader
        edge = self.edge(20, 0, 10)
        dims = [self.add("Dimension", "Length", Type="CurveLength", TextHeight=3.5,
                         References=[(self.solid, [edge])]) for _ in range(2)]
        self.recompute()
        first, second = dims
        self.assertIsNone(PMI.stackUnder(second))
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        again = self.add("Dimension", "Again", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        self.recompute()
        self.assertIsNone(PMI.stackUnder(again))
        # A diameter still stands with what is on its hole
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[self.feature(HOLE)])
        frame = self.add("GeometricTolerance", "Round", Characteristic="Cylindricity",
                         Feature=self.feature(HOLE), Value=0.05)
        self.recompute()
        self.assertEqual(PMI.stackUnder(frame), dia)
        # Side by side, a slot apart
        for d in dims:
            self.assertTrue(self.between_lines(d, (0, 0, 10), (40, 0, 10)), d.Name)
        self.assertGreater(abs(first.Plane.Base.y - second.Plane.Base.y), 3)
        # One an older version stacked comes free when it is put elsewhere,
        # in a PMI view too
        top = self.add("View", "Top", Standard="Top")
        first.Views = second.Views = [top]
        second.AttachedTo = first
        self.recompute()
        self.assertEqual(PMI.reattach(second, self.solid, [self.edge(0, 10, 10)]), (True, ""))
        self.assertIsNone(second.AttachedTo)
        self.assertTrue(self.between_lines(second, (0, 0, 10), (0, 20, 10)), second.Plane)

    def test_put_elsewhere_it_leaves_the_one_it_stood_under(self):
        # A tolerance under a diameter that was moved by hand, both on a hole,
        # put on a hole that goes another way: no more under it, nor in its
        # plane -- also where its own automatic position was off
        cross = self.doc.addObject("PartDesign::SubtractiveCylinder", "Cross")
        self.body.addObject(cross)
        cross.Radius, cross.Height = 2, 20
        cross.Placement = App.Placement(V(33, 0, 5), App.Rotation(V(1, 0, 0), -90))
        self.recompute()
        self.solid = self.body.SolidBodies[0]
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[self.feature(HOLE)])
        frame = self.add("GeometricTolerance", "Round", Characteristic="Cylindricity",
                         Feature=self.feature(HOLE), Value=0.05, AttachedTo=dia)
        self.recompute()
        dia.Plane = App.Placement(V(4, 3, 0), App.Rotation()).multiply(dia.Plane)
        frame.AutoPlace = False
        self.recompute()
        put = dia.Plane
        self.assertEqual(PMI.reattach(frame, self.solid,
                                      [face_at(self.solid.Shape, V(35, 10, 5))]), (True, ""))
        self.assertIsNone(frame.AttachedTo)
        self.assertTrue(frame.AutoPlace)
        self.assertAlmostEqual(abs(frame.Plane.Rotation.multVec(V(0, 0, 1)).y), 1, places=9)
        # The one it stood under is where it was put
        self.assertFalse(dia.AutoPlace)
        self.assertTrue(dia.Plane.isSame(put, 1e-9), dia.Plane)

    def test_a_tolerance_goes_only_where_it_applies(self):
        # Register 1151: a flatness picked onto a hole was taken, and read there
        cross = self.doc.addObject("PartDesign::SubtractiveCylinder", "Cross")
        self.body.addObject(cross)
        cross.Radius, cross.Height = 2, 20
        cross.Placement = App.Placement(V(33, 0, 5), App.Rotation(V(1, 0, 0), -90))
        self.recompute()
        self.solid = self.body.SolidBodies[0]
        shape = self.solid.Shape
        things = {"top": [face_at(shape, TOP)], "bottom": [face_at(shape, BOTTOM)],
                  "hole": [face_at(shape, HOLE)], "other hole": [face_at(shape, V(35, 10, 5))],
                  "edge": [edge_at(shape, *TOP_FRONT)], "point": [vertex_at(shape, CORNER)],
                  "two flat": [face_at(shape, TOP), face_at(shape, FRONT)],
                  # As a counterbore's hole and its floor are
                  "hole and across": [face_at(shape, TOP), face_at(shape, HOLE)],
                  "side and hole": [face_at(shape, FRONT), face_at(shape, HOLE)],
                  "hole and side": [face_at(shape, HOLE), face_at(shape, FRONT)]}
        mixed = {"side and hole", "hole and side"}
        flat = {"top", "bottom", "two flat"}
        holes = {"hole", "other hole", "hole and across"}
        self.add("Datum", "DatumA", Letter="A", Feature=self.feature(BOTTOM))
        frame = self.add("DatumReferenceFrame", "DRF", Compartments=["A"])
        for said, home, fits in (
            ({"Characteristic": "Flatness"}, "top", flat),
            ({"Characteristic": "Cylindricity"}, "hole", holes),
            ({"Characteristic": "Straightness"}, "edge", flat | holes | mixed | {"edge"}),
            # The zone and the material condition with it
            ({"Characteristic": "Position", "ZoneShape": "Diameter"}, "hole", holes),
            ({"Characteristic": "Position", "ZoneShape": "Diameter",
              "MaterialCondition": "Maximum"}, "hole", holes),
            ({"Characteristic": "Perpendicularity", "DatumSystem": frame}, "top",
             flat | holes | mixed | {"edge"}),
        ):
            for thing, subs in things.items():
                with self.subTest(said=said, thing=thing):
                    tol = self.add("GeometricTolerance", "Tol", Value=0.05,
                                   References=[(self.solid, things[home])], **said)
                    self.recompute()
                    was = (tol.References, tol.ReferenceKind, tol.Condition, tol.Plane)
                    got, why = PMI.reattach(tol, self.solid, subs)
                    self.assertEqual(got, thing in fits, why)
                    if not got:
                        self.assertIn("does not apply" if "ZoneShape" not in said else "zone",
                                      why)
                        self.assertEqual((tol.References, tol.ReferenceKind, tol.Condition), was[:3])
                        self.assertTrue(tol.Plane.isSame(was[3], 1e-9))
                    for name, value in said.items():
                        self.assertEqual(getattr(tol, name), value)
                    self.doc.removeObject(tol.Name)

    def test_a_tolerance_put_on_what_faces_another_way_is_placed_anew(self):
        step = self.doc.addObject("PartDesign::SubtractiveBox", "Step")
        self.body.addObject(step)
        step.Length, step.Width, step.Height = 6, 20, 5
        step.Placement = App.Placement(V(34, 0, 5), App.Rotation())
        self.recompute()
        self.solid = self.body.SolidBodies[0]
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Value=0.05,
                        References=[(self.solid, [face_at(self.solid.Shape, TOP)])])
        self.recompute()
        flat.Plane = App.Placement(V(3, 4, 0), App.Rotation()).multiply(flat.Plane)
        self.recompute()
        put = flat.Plane
        # Another face that looks up: where it was put
        self.assertTrue(PMI.reattach(flat, self.solid,
                                     [face_at(self.solid.Shape, V(37, 10, 5))])[0])
        self.assertFalse(flat.AutoPlace)
        self.assertTrue(flat.Plane.isSame(put, 1e-9), flat.Plane)
        # One that looks down: above the part its leader ran through it (1142)
        self.assertTrue(PMI.reattach(flat, self.solid, [face_at(self.solid.Shape, BOTTOM)])[0])
        self.assertTrue(flat.AutoPlace)
        self.assertAlmostEqual(flat.Plane.Rotation.multVec(V(0, 0, 1)).z, -1, places=9)
        self.assertLess(flat.Plane.Base.z, 1e-6)
        # One that looks another way
        self.assertTrue(PMI.reattach(flat, self.solid, [face_at(self.solid.Shape, FRONT)])[0])
        self.assertTrue(flat.AutoPlace)
        self.assertAlmostEqual(flat.Plane.Rotation.multVec(V(0, 0, 1)).y, -1, places=9)

    def test_the_planes_an_annotation_can_be_put_in(self):
        # What the panel's list offers beside the automatic plane (1114)
        def normal(plane):
            return plane.Rotation.multVec(V(0, 0, 1))

        def names(obj):
            return [name for name, plane in PMI.planes(obj)]

        def inside(obj):
            # Whether what it says is drawn inside the part: a point of its
            # frame's strokes that is
            solid = self.solid.Shape.Solids[0]
            return any(solid.isInside(v.Point, 1e-6, False)
                       for v in obj.Presentation.childShapes()[1].Vertexes)

        # A frame on a leader goes into any: on the flat faces the part has,
        # also those that look away from the plane's reader
        axes = {"Top": V(0, 0, 1), "Front": V(0, 1, 0), "Right": V(1, 0, 0)}
        for where, faces in (("top", V(0, 0, 1)), ("bottom", V(0, 0, -1)), ("left", V(-1, 0, 0)),
                             ("right", V(1, 0, 0)), ("front", V(0, -1, 0)),
                             ("back", V(0, 1, 0))):
            point = {"top": TOP, "bottom": BOTTOM, "left": LEFT, "right": RIGHT,
                     "front": FRONT, "back": BACK}[where]
            tol = self.add("GeometricTolerance", "Tol_" + where, Characteristic="Flatness",
                           Feature=self.feature(point), Value=0.05)
            self.recompute()
            choices = PMI.planes(tol)
            self.assertEqual([n for n, p in choices], ["Face", "Top", "Front", "Right"], where)
            self.assertTrue(tol.AutoPlace)
            for name, plane in choices:
                if name == "Face":
                    self.assertAlmostEqual((normal(plane) - faces).Length, 0, 6, where)
                else:
                    self.assertAlmostEqual(abs(normal(plane).dot(axes[name])), 1, 6,
                                           (where, name))
                tol.Plane = plane
                tol.AutoPlace = False
                self.recompute()
                self.assertTrue(tol.Plane.isSame(plane, 1e-9), (where, name))
                self.assertFalse(inside(tol), (where, name, plane))
            # and back to where the program puts it
            tol.AutoPlace = True
            self.recompute()
            self.assertAlmostEqual((normal(tol.Plane) - faces).Length, 0, 6, where)

        # A width only into those that hold its line, which stays whole
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        self.recompute()
        auto = width.Plane
        self.assertEqual(names(width), ["Top", "Front"])
        for name, plane in PMI.planes(width):
            width.Plane = plane
            width.AutoPlace = False
            self.recompute()
            xs = [v.Point.x for v in width.Presentation.childShapes()[0].Vertexes]
            self.assertAlmostEqual(min(xs), 0, 6, name)
            self.assertAlmostEqual(max(xs), 40, 6, name)
            self.assertFalse(inside(width), name)
        self.assertTrue(dict(PMI.planes(width))["Top"].isSame(auto, 1e-9))

        # An angle and a diameter have the one plane they show in; what is
        # stacked under another has that one's
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[self.feature(HOLE)])
        angle = self.add("Dimension", "Angle", Type="Angle",
                         Features=[self.feature(LEFT), self.feature(TOP)])
        note = self.add("Note", "Under", Text=["UNDER"], Feature=self.feature(TOP),
                        AttachedTo=width)
        self.recompute()
        for obj in (dia, angle, note):
            self.assertEqual(names(obj), [], obj.Name)

    def test_a_linear_dimension_has_its_value_where_its_plane_is(self):
        # Along its line the value stands at its plane's origin: in the middle
        # when placed automatically, and where the plane is taken by hand --
        # a drag along the line shows
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        self.recompute()

        def value(dim):
            # The middle of its value's strokes, along x
            pts = [v.Point for v in dim.Presentation.childShapes()[1].Vertexes]
            return (min(p.x for p in pts) + max(p.x for p in pts)) / 2

        def line(dim):
            # From where to where its dimension line goes: its longest stroke along x
            best = None
            for e in dim.Presentation.childShapes()[0].Edges:
                if len(e.Vertexes) != 2:
                    continue
                a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
                if abs(a.y - b.y) > 1e-6 or abs(a.z - b.z) > 1e-6:
                    continue
                if best is None or abs(a.x - b.x) > best[1] - best[0]:
                    best = (round(min(a.x, b.x), 6), round(max(a.x, b.x), 6))
            return best

        def take(dim, by):
            dim.Plane = App.Placement(V(by, 0, 0), App.Rotation()).multiply(dim.Plane)
            self.recompute()

        middle = value(width)
        self.assertAlmostEqual(middle, 20, delta=0.5)
        self.assertEqual(line(width), (0.0, 40.0))
        self.assertTrue(width.AutoPlace)
        # Between its arrows: the value goes along, the lines stay
        take(width, 8)
        self.assertFalse(width.AutoPlace)
        self.assertAlmostEqual(value(width), middle + 8, delta=1e-6)
        self.assertEqual(line(width), (0.0, 40.0))
        # Past an arrow: the line is drawn on to under the value
        take(width, 30)
        self.assertAlmostEqual(value(width), middle + 38, delta=1e-6)
        x0, x1 = line(width)
        self.assertEqual(x0, 0.0)
        self.assertGreater(x1, middle + 38)
        # and past the other
        take(width, -70)
        self.assertAlmostEqual(value(width), middle - 32, delta=1e-6)
        x0, x1 = line(width)
        self.assertLess(x0, middle - 32)
        self.assertEqual(x1, 40.0)
        self.assertEqual(width.Condition, "Ok")
        self.assertEqual(width.EquivalentText, "40.00")
        # Placed automatically again: in the middle
        width.AutoPlace = True
        self.recompute()
        self.assertAlmostEqual(value(width), middle, delta=1e-6)
        self.assertEqual(line(width), (0.0, 40.0))

    def test_a_frame_stacked_under_a_size(self):
        # A hole's diameter and its position: one stack on one leader
        hole = self.feature(HOLE)
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[hole])
        pos = self.add("GeometricTolerance", "Pos", Characteristic="Position", Feature=hole,
                       ZoneShape="Diameter", Value=0.1)
        self.recompute()
        h = dia.TextHeight.Value

        def reach(c):
            return min(hole.Shape.distToShape(Part.Vertex(v.Point))[0]
                       for v in c.Presentation.Vertexes)

        self.assertLess(reach(pos), 0.1 * h + 1e-6)
        pos.AttachedTo = dia
        self.recompute()
        self.assertTrue(pos.Plane.Rotation.isSame(dia.Plane.Rotation, 1e-9))
        # Below the diameter's text, its left edge in line with it
        inv = dia.Plane.inverse()
        local = [inv.multVec(v.Point) for v in pos.Presentation.Vertexes]
        self.assertLess(max(p.y for p in local), 0)
        self.assertAlmostEqual(min(p.x for p in local), 0, delta=0.5 * dia.TextHeight.Value)
        # No leader of its own
        self.assertGreater(reach(pos), h)
        # Moved with it
        dia.Plane = dia.Plane.multiply(App.Placement(V(10, 5, 0), App.Rotation()))
        self.recompute()
        moved = [dia.Plane.inverse().multVec(v.Point) for v in pos.Presentation.Vertexes]
        for a, b in zip(local, moved):
            self.assertTrue(a.isEqual(b, 1e-6), (a, b))
        # A loop is no stack, nor is anything but a callout
        dia.AttachedTo = pos
        self.assertIsNone(dia.AttachedTo)
        dia.AttachedTo = hole
        self.assertIsNone(dia.AttachedTo)
        self.recompute()
        self.assertEqual(dia.Condition, "Ok")

    def test_a_datum_ends_in_a_triangle_on_its_face(self):
        bottom = self.feature(BOTTOM)
        datum = self.add("Datum", "A", Letter="A", Feature=bottom)
        self.recompute()
        self.assertEqual(datum.EquivalentText, "A")
        # The triangle: a three-sided face touching the bottom face's plane
        tri = [f for f in datum.Presentation.Faces if len(f.Edges) == 3]
        self.assertTrue(tri)
        self.assertLess(min(abs(v.Point.z) for f in tri for v in f.Vertexes), 0.1 * 3.5 + 1e-6)

    def test_a_moved_callout_stays_where_it_was_put(self):
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness",
                      Feature=self.feature(TOP), Value=0.05)
        self.recompute()
        self.assertTrue(gt.AutoPlace)
        put = App.Placement(V(0, -30, 5), App.Rotation(V(1, 0, 0), 90))
        gt.Plane = put
        self.assertFalse(gt.AutoPlace)
        self.box.Height = 14
        self.recompute()
        self.assertTrue(gt.Plane.isSame(put, 1e-9))
        # Its leader follows the face, which moved up: a target off the plane
        # is drawn where it projects onto it (CAx-IF sec 8.3) -- here the
        # plane y = -30, and the face's height, 14, above the frame's top
        tips = [v.Point for v in gt.Presentation.Vertexes if abs(v.Point.z - 14) < 1e-6]
        self.assertTrue(tips)
        self.assertTrue(all(abs(p.y + 30) < 1e-6 for p in tips))

    def test_a_note(self):
        note = self.add("Note", "Note", Text=["BREAK SHARP EDGES", "DEBURR"])
        self.recompute()
        self.assertEqual(note.EquivalentText, "BREAK SHARP EDGES\nDEBURR")
        self.assertTrue(note.Presentation.Faces)

    def test_reopened_it_is_drawn_before_a_recompute(self):
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness",
                      Feature=self.feature(TOP), Value=0.05)
        self.recompute()
        edges = len(gt.Presentation.Edges)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "pmi-look.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        gt = self.doc.getObject("GT")
        self.assertEqual(len(gt.Presentation.Edges), edges)

    def test_callouts_together_are_stacked(self):
        top = self.feature(TOP)
        a = self.add("GeometricTolerance", "GT1", Characteristic="Flatness", Feature=top,
                     Value=0.05)
        b = self.add("GeometricTolerance", "GT2", Characteristic="Straightness", Feature=top,
                     Value=0.02)
        self.recompute()
        h = a.TextHeight.Value
        # Each a slot of three text heights up, in the set's order
        self.assertAlmostEqual((b.Plane.Base - a.Plane.Base).Length, 3 * h, 6)
        ba, bb = a.Presentation.BoundBox, b.Presentation.BoundBox
        self.assertGreater(bb.YMax, ba.YMax)
        alone = App.Vector(a.Plane.Base)
        # The first moved elsewhere (where each lands is kept through a
        # recompute only, and while its own and its feature's stay as they
        # were): the second is alone, down its slot
        a.Feature = self.feature(LEFT)
        self.recompute()
        self.assertGreater((b.Plane.Base - a.Plane.Base).Length, 12 * h)
        self.assertAlmostEqual((b.Plane.Base - alone).Length, 0, 6)
        # Back, and turned off: stacked again, then alone again
        a.Feature = top
        self.recompute()
        self.assertAlmostEqual((b.Plane.Base - a.Plane.Base).Length, 3 * h, 6)
        a.AutoPlace = False
        self.recompute()
        self.assertAlmostEqual((b.Plane.Base - alone).Length, 0, 6)
        # On again, then deleted: the slot it took is freed
        a.AutoPlace = True
        self.recompute()
        self.assertAlmostEqual((b.Plane.Base - a.Plane.Base).Length, 3 * h, 6)
        self.doc.removeObject(a.Name)
        self.recompute()
        self.assertAlmostEqual((b.Plane.Base - alone).Length, 0, 6)

    def test_an_axis_leader_ends_where_the_axis_leaves_the_part(self):
        gt = self.add("GeometricTolerance", "GT", Characteristic="Position",
                      Feature=self.feature(HOLE, kind="Axis"), ZoneShape="Diameter", Value=0.1)
        self.recompute()
        h = gt.TextHeight.Value
        # Looked at along the axis, from above; the leader's tip at the top end
        self.assertAlmostEqual(gt.Plane.Rotation.multVec(V(0, 0, 1)).z, 1, 9)
        tip = V(20, 10, 10 + 0.05 * h)
        self.assertLess(min((v.Point - tip).Length for v in gt.Presentation.Vertexes), 1e-6)

    def test_a_holes_size_is_read_where_it_is_a_circle(self):
        # Looking down the hole, its leader to the rim -- not edge on from
        # the top, as a plane facing out of the cylinder would be
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[self.feature(HOLE)])
        self.recompute()
        self.assertTrue(dia.Plane.Rotation.multVec(V(0, 0, 1)).isEqual(V(0, 0, 1), 1e-9),
                        dia.Plane)
        self.assertAlmostEqual(dia.Plane.Base.z, 10, 0)


def edge_at(shape, *points):
    """The edge through all the points"""
    for i, edge in enumerate(shape.Edges):
        if all(edge.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
            return "Edge%d" % (i + 1)
    raise AssertionError("no edge through %s" % (points,))


def vertex_at(shape, point):
    for i, v in enumerate(shape.Vertexes):
        if v.Point.distanceToPoint(point) < 1e-6:
            return "Vertex%d" % (i + 1)
    raise AssertionError("no vertex at %s" % point)


# The top's front and back edges, the hole's top rim, a corner
TOP_FRONT = (V(5, 0, 10), V(35, 0, 10))
TOP_BACK = (V(5, 20, 10), V(35, 20, 10))
RIM = (V(23, 10, 10), V(17, 10, 10))
CORNER = V(0, 0, 0)


class TestEdges(Base):
    """Edges and points referred to (docs/GDandT.md sec 10.14): a file's
    dimension between two edges, a line profile, a hole's rim"""

    def element(self, sub, kind="Integral", solid=None):
        solid = solid or self.solid
        return self.add("TolerancedFeature", "Feature", References=[(solid, [sub])], Kind=kind)

    def edge(self, points, **kw):
        return self.element(edge_at(self.solid.Shape, *points), **kw)

    def test_an_edge_and_a_point_are_features(self):
        edge = self.edge(TOP_FRONT)
        rim = self.edge(RIM)
        corner = self.element(vertex_at(self.solid.Shape, CORNER))
        self.recompute()
        for f in (edge, rim, corner):
            self.assertEqual(f.Condition, "Ok", f.ConditionMessage)
        self.assertEqual(edge.Shape.ShapeType, "Edge")
        self.assertAlmostEqual(edge.Shape.Length, 40, 6)
        self.assertEqual(corner.Shape.ShapeType, "Vertex")
        self.assertFalse(rim.IsSize)
        # A rim's axis and centre
        axis = self.edge(RIM, kind="Axis")
        centre = self.edge(RIM, kind="CentrePoint")
        self.recompute()
        self.assertAlmostEqual(axis.Shape.Edges[0].Curve.Direction.cross(V(0, 0, 1)).Length, 0, 9)
        self.assertTrue(centre.Shape.Vertexes[0].Point.isEqual(V(20, 10, 10), 1e-6))

    def test_dimensions_on_edges_and_points(self):
        across = self.add("Dimension", "Across", Type="Distance",
                          Features=[self.edge(TOP_FRONT), self.edge(TOP_BACK)])
        corner = self.element(vertex_at(self.solid.Shape, CORNER))
        to_end = self.add("Dimension", "ToEnd", Type="Distance",
                          Features=[corner, self.feature(RIGHT)])
        down = self.add("Dimension", "Down", Type="Distance",
                        Features=[self.edge(TOP_FRONT), self.feature(BOTTOM)])
        rim = self.add("Dimension", "Rim", Type="Diameter", Features=[self.edge(RIM)])
        located = self.add("Dimension", "Located", Type="Distance",
                           Features=[self.edge(RIM), self.feature(LEFT)])
        self.recompute()
        for dim, value in ((across, 20), (to_end, 40), (down, 10), (rim, 6), (located, 20)):
            self.assertEqual(dim.Condition, "Ok", (dim.Name, dim.ConditionMessage))
            self.assertAlmostEqual(dim.Nominal.Value, value, 6, dim.Name)
        # An edge has no diameter
        bad = self.add("Dimension", "Bad", Type="Diameter", Features=[self.edge(TOP_FRONT)])
        self.doc.recompute()
        self.assertEqual(bad.Condition, "Invalid")
        self.assertIn("circular edge", bad.ConditionMessage)

    def test_a_rim_and_an_edge_written_as_splines(self):
        """A circle and a line a file wrote as B-splines (FTC-10's hole rims,
        cubic, 1.7e-4 off the circle, the edge's tolerance saying so): what
        they are, within it -- a distance to them measured, a rim's diameter"""
        box = Part.makeBox(40, 20, 10)

        def spline(points):
            curve = Part.BSplineCurve()
            curve.approximate(Points=points, DegMax=3, Tolerance=1e-4)
            edge = curve.toShape()
            edge.fixTolerance(2e-4)
            return edge

        rim = spline([V(20 + 3 * math.cos(a), 10 + 3 * math.sin(a), 30)
                      for a in (math.pi * k / 20 for k in range(21))])
        line = spline([V(4 * k, 0, 25) for k in range(11)])
        self.assertEqual(rim.Curve.TypeId, "Part::GeomBSplineCurve")
        part = self.doc.addObject("Part::Feature", "Splined")
        part.Shape = Part.Compound([box, rim, line])
        self.doc.recompute()
        shape = part.Shape
        rim_at = edge_at(shape, V(23, 10, 30))
        line_at = edge_at(shape, V(20, 0, 25))
        bottom = self.add("TolerancedFeature", "Bottom",
                          References=[(part, [face_at(shape, BOTTOM)])])
        to_rim = self.add("Dimension", "ToRim", Type="Distance",
                          Features=[self.element(rim_at, solid=part), bottom])
        to_line = self.add("Dimension", "ToLine", Type="Distance",
                           Features=[self.element(line_at, solid=part), bottom])
        across = self.add("Dimension", "Across", Type="Diameter",
                          Features=[self.element(rim_at, solid=part)])
        self.recompute()
        for dim, value in ((to_rim, 30), (to_line, 25), (across, 6)):
            self.assertEqual(dim.Condition, "Ok", (dim.Name, dim.ConditionMessage))
            self.assertAlmostEqual(dim.Nominal.Value, value, 3, dim.Name)

    def test_a_rim_a_hair_out_of_round_is_a_circle(self):
        """A rim written as a spline that an ELLIPSE fits better than a
        circle does, both within the edge's tolerance (semi-axes 3.00015 and
        2.99985 under a tolerance of 2e-4): it is a circle all the same. Found
        on x86_64 macOS, where the kernel's best-fit conversion answered the
        FTC-10 rim with an ellipse by 1.9e-5 and the rim was nothing at all;
        the recognition asks for a line, then a circle, and never takes
        whichever fits best."""
        box = Part.makeBox(40, 20, 10)
        off = 1.5e-4

        def spline(points, tolerance):
            curve = Part.BSplineCurve()
            curve.approximate(Points=points, DegMax=3, Tolerance=1e-7)
            edge = curve.toShape()
            edge.fixTolerance(tolerance)
            return edge

        angles = [math.pi * k / 40 for k in range(41)]
        rim = spline([V(20 + (3 + off) * math.cos(a), 10 + (3 - off) * math.sin(a), 30)
                      for a in angles], 2e-4)
        # a real ellipse, far outside any circle's tolerance, stays refused
        oval = spline([V(20 + 3 * math.cos(a), 10 + 2 * math.sin(a), 40) for a in angles], 2e-4)
        part = self.doc.addObject("Part::Feature", "OutOfRound")
        part.Shape = Part.Compound([box, rim, oval])
        self.doc.recompute()
        shape = part.Shape
        rim_at = edge_at(shape, V(23 + off, 10, 30))
        oval_at = edge_at(shape, V(23, 10, 40))
        across = self.add("Dimension", "AcrossRim", Type="Diameter",
                          Features=[self.element(rim_at, solid=part)])
        self.recompute()
        self.assertEqual(across.Condition, "Ok", across.ConditionMessage)
        self.assertAlmostEqual(across.Nominal.Value, 6, 3)
        bad = self.add("Dimension", "AcrossOval", Type="Diameter",
                       Features=[self.element(oval_at, solid=part)])
        self.doc.recompute()
        self.assertEqual(bad.Condition, "Invalid")
        self.assertIn("circular edge", bad.ConditionMessage)

    def test_tolerances_on_edges(self):
        edge = self.edge(TOP_FRONT)
        rim = self.edge(RIM)
        self.recompute()
        self.assertEqual(PMI.advise(edge)["characteristics"][0], "Straightness")
        self.assertIn("Circularity", PMI.advise(rim)["characteristics"])
        self.assertIn("Diameter", PMI.advise(rim, "Position")["zoneShapes"])
        straight = self.add("GeometricTolerance", "Straight", Characteristic="Straightness",
                            Feature=edge, Value=0.02)
        for letter, point in (("A", BOTTOM), ("B", LEFT), ("C", FRONT)):
            self.add("Datum", "Datum" + letter, Letter=letter, Feature=self.feature(point))
        drf = self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B", "C"])
        pos = self.add("GeometricTolerance", "Pos", Characteristic="Position", Feature=rim,
                       Value=0.1, ZoneShape="Diameter", DatumSystem=drf)
        self.recompute()
        for t in (straight, pos):
            self.assertEqual(self.issues(t, "Error"), [], t.Name)
            self.assertEqual(t.Condition, "Ok", t.ConditionMessage)
            self.assertFalse(t.Presentation.isNull(), t.Name)
        # A line element read side on, from the top, its leader to its
        # middle -- not along itself, to its end, as an axis is. The plane
        # sits a twentieth of the text height off the part
        normal = straight.Plane.Rotation.multVec(V(0, 0, 1))
        self.assertAlmostEqual(abs(normal.z), 1, 6)
        lift = 0.05 * straight.TextHeight + 1e-6
        middle = Part.Vertex(V(20, 0, 10))
        self.assertLess(straight.Presentation.distToShape(middle)[0], lift)

    def test_a_pick_on_an_edge_or_a_vertex(self):
        tip = self.body.Tip
        sub = "%s.%s" % (tip.Name, edge_at(tip.Shape, *TOP_FRONT))
        solid, name = PMI.solidReference(self.body, sub)
        self.assertEqual(solid, self.solid)
        self.assertTrue(name.startswith("Edge"), name)
        self.assertEqual(name, edge_at(self.solid.Shape, *TOP_FRONT))
        sub = "%s.%s" % (tip.Name, vertex_at(tip.Shape, CORNER))
        solid, name = PMI.solidReference(self.body, sub)
        self.assertEqual(name, vertex_at(self.solid.Shape, CORNER))

    def test_an_edge_elsewhere_left_alone_and_found_again(self):
        edge = self.edge(TOP_FRONT)
        self.recompute()
        second = self.doc.addObject("PartDesign::SubtractiveCylinder", "Second")
        self.body.addObject(second)
        second.Radius, second.Height = 2, 10
        second.Placement = App.Placement(V(32, 10, 0), App.Rotation())
        self.recompute()
        self.assertIn(edge.Condition, ("Ok", "Remapped"), edge.ConditionMessage)
        self.assertNotIn("geometry", edge.ConditionMessage)
        self.assertEqual(edge.Shape.ShapeType, "Edge")
        self.assertAlmostEqual(edge.Shape.Length, 40, 6)

    def test_an_edge_of_a_rebuilt_feature_remaps_by_geometry(self):
        lid = self.doc.addObject("PartDesign::AdditiveBox", "Lid")
        self.body.addObject(lid)
        lid.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.recompute()
        edge = self.edge((V(2, 0, 20), V(8, 0, 20)))
        self.recompute()
        self.body.removeObject(lid)
        self.doc.removeObject(lid.Name)
        again = self.doc.addObject("PartDesign::AdditiveBox", "Lid2")
        self.body.addObject(again)
        again.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        self.doc.recompute()
        self.assertEqual(edge.Condition, "Remapped", edge.ConditionMessage)
        self.assertIn("geometry", edge.ConditionMessage)
        self.assertEqual(edge.Shape.ShapeType, "Edge")
        self.assertAlmostEqual(edge.Shape.CenterOfMass.z, 20, 6)
        self.assertAlmostEqual(edge.Shape.CenterOfMass.y, 0, 6)

    def test_saved_and_reopened(self):
        rim = self.edge(RIM)
        dim = self.add("Dimension", "Dia", Type="Diameter", Features=[rim])
        corner = self.element(vertex_at(self.solid.Shape, CORNER))
        self.recompute()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "pmi-edges.FCStd")
        names = rim.Name, corner.Name
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.set = self.doc.getObject("PMI")
        rim, corner = (self.doc.getObject(n) for n in names)
        dim = self.doc.getObject("Dia")
        # The dimension holds the edge itself; the Feature objects, the one it
        # was given by and the one nothing used, are not in the file (975)
        self.assertIsNone(rim)
        self.assertIsNone(corner)
        # Back before a recompute, from what was saved
        self.assertEqual(dim.ReferenceShape.ShapeType, "Edge")
        self.assertAlmostEqual(dim.Nominal.Value, 6, 6)
        self.recompute()
        self.assertEqual(dim.ReferenceCondition, "Ok", dim.ReferenceMessage)


class TestViewObjects(Base):
    """A view's Objects (docs/GDandT.md sec 6.3): what shows while it is
    active"""

    def test_a_view_lists_the_body_it_is_in(self):
        # In the set inside the Body it names, with no loop
        view = self.add("View", "Bodies", Standard="Isometric")
        view.Objects = [self.body]
        self.recompute()
        self.assertEqual(view.Condition, "Ok")
        self.assertFalse("Touched" in self.body.State or "Touched" in view.State)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "pmi-view-objects.FCStd")
        body = self.body.Name
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.assertEqual([o.Name for o in self.doc.getObject("Bodies").Objects], [body])


class TestTextHeight(Base):
    """The text height of a part's annotations, by its size (1393). The user: "try auto decide a
    sensable text height to be stored in the PMI group and the new pmi feature will later use",
    and "text height 1mm for a dimension 15mm long"."""

    def part(self, *size):
        box = self.doc.addObject("Part::Box", "Part")
        box.Length, box.Width, box.Height = size
        self.doc.recompute()
        return box

    def test_by_the_size_of_the_part(self):
        for size, want in (((30, 20, 15), 1.0), ((5, 4, 3), 0.18), ((100, 60, 20), 2.5),
                           ((400, 300, 50), 14.0), ((5000, 3000, 800), 140.0),
                           # no higher than a quarter of what a long one is thick
                           ((1000, 10, 10), 2.5), ((1000, 30, 2), 7.0),
                           ((0.5, 0.4, 0.3), 0.018)):
            self.assertAlmostEqual(PMI.textHeightFor(self.part(*size)), want, 9, size)

    def test_the_divisor_and_the_place(self):
        box = self.part(100, 60, 20)
        self.assertAlmostEqual(PMI.textHeightFor(box, 80), 1.4)
        self.assertAlmostEqual(PMI.textHeightFor(box, 20), 5.0)
        # turned in the document it is no larger
        box.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(1, 2, 3), 40))
        self.doc.recompute()
        self.assertAlmostEqual(PMI.textHeightFor(box), 2.5)

    def test_a_part_with_no_size(self):
        empty = self.doc.addObject("Part::Feature", "Empty")
        self.assertAlmostEqual(PMI.textHeightFor(empty), 3.5)
        empty.Shape = Part.Vertex(1, 2, 3)
        self.assertAlmostEqual(PMI.textHeightFor(empty), 3.5)
        endless = self.doc.addObject("Part::Feature", "Endless")
        endless.Shape = Part.Plane().toShape()
        self.assertAlmostEqual(PMI.textHeightFor(endless), 3.5)

    def test_the_set_keeps_it(self):
        self.assertEqual(self.set.TextHeight.Value, 0)
        self.assertAlmostEqual(PMI.textHeight(self.set), 1.0)
        self.assertAlmostEqual(self.set.TextHeight.Value, 1.0)
        # decided it stays, whatever becomes of the part or the divisor
        self.box.Length = 400
        self.doc.recompute()
        self.assertAlmostEqual(PMI.textHeight(self.set, 20), 1.0)
        self.set.TextHeight = 2
        self.assertAlmostEqual(PMI.textHeight(self.set), 2.0)

    def test_annotations_from_before_the_set_had_one(self):
        for n, h in enumerate((3.5, 5, 5, 3.5, 5)):
            self.add("Note", "N%d" % n, Text=["n"], TextHeight=h)
        self.assertEqual(self.set.TextHeight.Value, 0)
        self.assertAlmostEqual(PMI.textHeight(self.set), 5.0)
        # as many of each: the later's
        self.set.TextHeight = 0
        self.add("Note", "Last", Text=["n"], TextHeight=3.5)
        self.assertAlmostEqual(PMI.textHeight(self.set), 3.5)


class TestDatumTarget(Base):
    """Datum targets (docs/GDandT.md sec 4.3): a datum established from
    points, lines and areas of the part rather than from a whole face"""

    def target(self, kind, at, number, **props):
        return self.add("DatumTarget", "T", TargetType=kind, Number=number,
                        Target=App.Placement(at, App.Rotation()), **props)

    def test_a_datum_from_three_points(self):
        # Three points on the bottom face: datum A is theirs, no feature
        points = [V(5, 5, 0), V(35, 5, 0), V(20, 15, 0)]
        targets = [self.target("Point", p, i + 1, Feature=self.feature(p))
                   for i, p in enumerate(points)]
        for t in targets:
            t.Target = App.Placement(t.Target.Base, App.Rotation(V(1, 0, 0), 180))
        datum = self.add("Datum", "A", Letter="A", Targets=targets)
        self.recompute()
        self.assertEqual(datum.Condition, "Ok", datum.ConditionMessage)
        # The plane they simulate: the bottom's, facing out of the part (down,
        # as the targets do), as far as they reach
        self.assert_plane(datum, 0, V(0, 0, -1), points)
        self.assertTrue(datum.Presentation.isNull())
        for t in targets:
            self.assertEqual(t.Condition, "Ok", t.ConditionMessage)
            self.assertEqual(t.EquivalentText, "A%d" % t.Number)
            # An X on the part at the point, and the symbol with its leader
            near = min(e.distToShape(Part.Vertex(t.Target.Base))[0]
                       for e in t.Presentation.Edges)
            self.assertLess(near, 1e-6)
        # A frame citing A finds it on the solid
        drf = self.add("DatumReferenceFrame", "DRF", Compartments=["A"])
        gt = self.add("GeometricTolerance", "GT", Characteristic="Parallelism",
                      Feature=self.feature(TOP), Value=0.1, DatumSystem=drf)
        self.recompute()
        self.assertEqual(self.issues(gt), [])

    def test_a_datum_from_targets_has_no_symbol_after_an_open_either(self):
        # 999: established by its targets alone a datum has no symbol of its
        # own -- its targets are drawn. Opened, it was drawn one all the
        # same, with no feature to stand on: at the origin, until the next
        # recompute took it away
        points = [V(5, 5, 0), V(35, 5, 0), V(20, 15, 0)]
        targets = [self.target("Point", p, i + 1, Feature=self.feature(p))
                   for i, p in enumerate(points)]
        datum = self.add("Datum", "A", Letter="A", Targets=targets)
        self.recompute()
        self.assertTrue(datum.Presentation.isNull())
        name = datum.Name
        symbols = [t.Name for t in targets]
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "pmi.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.set = self.doc.getObject("PMI")
        datum = self.doc.getObject(name)
        drawn = datum.Presentation
        self.assertTrue(drawn.isNull(), "drawn after the open: %d edges in %s"
                        % (0 if drawn.isNull() else len(drawn.Edges),
                           None if drawn.isNull() else drawn.BoundBox))
        # what it simulates is there for whatever reads it before a recompute
        self.assertEqual(datum.Shape.ShapeType, "Face")
        # and its targets are drawn, as before
        for symbol in symbols:
            self.assertFalse(self.doc.getObject(symbol).Presentation.isNull(), symbol)
        self.doc.recompute()
        self.assertTrue(datum.Presentation.isNull())
        self.assertEqual(datum.Condition, "Ok", datum.ConditionMessage)

    def two_datums(self):
        """A on three spots, B on two, each in a PMI view of its own"""
        at = [V(5, 5, 0), V(35, 5, 0), V(20, 17, 0), V(5, 15, 0), V(35, 15, 0)]
        t = [self.target("Point", p, n, Feature=self.feature(p))
             for p, n in zip(at, (1, 2, 3, 1, 2))]
        a = self.add("Datum", "A", Letter="A", Targets=t[:3])
        b = self.add("Datum", "B", Letter="B", Targets=t[3:])
        one = self.add("View", "One", Standard="Top")
        two = self.add("View", "Two", Standard="Front")
        PMI.show(one, [a])
        PMI.show(two, [b])
        self.recompute()
        return a, b, t, one, two

    def texts(self, datum):
        return [t.EquivalentText for t in datum.Targets]

    def test_targets_go_with_their_datum_into_a_view(self):
        # 1387, the user: "targets go with their datum"
        a, b, t, one, two = self.two_datums()
        self.assertEqual([x.Views for x in [a] + t[:3]], [[one]] * 4)
        self.assertEqual([x.Views for x in [b] + t[3:]], [[two]] * 3)
        # a target brings its datum and the others
        self.assertEqual(PMI.show(two, [t[0]]), 4)
        self.assertEqual([x.Views for x in [a] + t[:3]], [[one, two]] * 4)
        # a datum takes them along, a target alone goes alone
        PMI.hide(one, [a])
        self.assertEqual([x.Views for x in [a] + t[:3]], [[two]] * 4)
        PMI.hide(two, [t[1]])
        self.assertEqual([x.Views for x in [a] + t[:3]], [[two], [two], [], [two]])
        PMI.show(two, [t[1]])
        self.assertEqual(t[1].Views, [two])

    def test_a_target_moved_to_another_datum(self):
        a, b, t, one, two = self.two_datums()
        # 3 is free in B, 1 is not: it gets the next one
        self.assertEqual(PMI.moveTargets([t[2], t[0]], b), b)
        self.recompute()
        self.assertEqual(self.texts(a), ["A2"])
        self.assertEqual(self.texts(b), ["B1", "B2", "B3", "B4"])
        self.assertEqual(b.Targets, [t[3], t[4], t[0], t[2]])
        # in the views B is in, no more in A's
        self.assertEqual([x.Views for x in (t[0], t[2])], [[two], [two]])
        self.assertEqual(t[1].Views, [one])
        self.assertEqual(self.issues(b, "Error"), [])
        # to where it is already: nothing
        self.assertEqual(PMI.moveTargets([t[0]], b), b)
        self.assertEqual(self.texts(b), ["B1", "B2", "B3", "B4"])

    def test_targets_out_of_their_datum_make_a_new_one(self):
        a, b, t, one, two = self.two_datums()
        c = PMI.moveTargets([t[2], t[1]])
        self.recompute()
        self.assertEqual((c.TypeId, c.Letter, c.getParentGroup()), ("PMI::Datum", "C", self.set))
        # in the order of their numbers, from 1: no drawing names them yet
        self.assertEqual(self.texts(c), ["C1", "C2"])
        self.assertEqual(c.Targets, [t[1], t[2]])
        self.assertEqual(self.texts(a), ["A1"])
        self.assertEqual([x.Views for x in [c] + c.Targets], [[one]] * 3)
        # the last one gone the datum stays, and the check says so
        PMI.moveTargets([t[0]], c)
        self.doc.recompute()
        self.assertEqual(a.Targets, [])
        self.assertTrue(self.issues(a))

    def test_a_target_stays_with_its_part(self):
        a, b, t, one, two = self.two_datums()
        other = self.doc.addObject("PMI::AnnotationSet", "OtherPMI")
        x = self.doc.addObject("PMI::Datum", "X")
        other.addObject(x)
        with self.assertRaises(ValueError):
            PMI.moveTargets([t[0]], x)
        with self.assertRaises(ValueError):
            PMI.moveTargets([])
        with self.assertRaises(TypeError):
            PMI.moveTargets([a], b)
        self.assertEqual(self.texts(a), ["A1", "A2", "A3"])

    def assert_plane(self, datum, z, normal, points):
        shape = datum.Shape
        self.assertEqual(shape.ShapeType, "Face")
        self.assertEqual(shape.Surface.TypeId, "Part::GeomPlane")
        n = shape.normalAt(0, 0)
        self.assertTrue(n.isEqual(normal, 1e-9), n)
        box = shape.BoundBox
        self.assertAlmostEqual(box.ZMin, z, places=9)
        self.assertAlmostEqual(box.ZMax, z, places=9)
        for p in points:
            self.assertLess(shape.distToShape(Part.Vertex(p))[0], 1e-6, p)
        # No larger than they reach
        self.assertAlmostEqual(box.XMin, min(p.x for p in points), places=6)
        self.assertAlmostEqual(box.XMax, max(p.x for p in points), places=6)

    def test_a_datum_from_two_points_is_a_line(self):
        a, b = V(5, 0, 5), V(35, 0, 5)
        targets = [self.target("Point", p, i + 1) for i, p in enumerate((a, b))]
        datum = self.add("Datum", "B", Letter="B", Targets=targets)
        self.recompute()
        self.assertEqual(datum.Shape.ShapeType, "Edge")
        ends = sorted((v.Point for v in datum.Shape.Vertexes), key=lambda p: p.x)
        self.assertTrue(ends[0].isEqual(a, 1e-9) and ends[1].isEqual(b, 1e-9), ends)

    def test_a_datum_from_a_line_target_is_its_line(self):
        t = self.target("Line", V(20, 0, 5), 1, Length=30)
        datum = self.add("Datum", "B", Letter="B", Targets=[t])
        self.recompute()
        self.assertEqual(datum.Shape.ShapeType, "Edge")
        self.assertAlmostEqual(datum.Shape.Length, 30, places=9)

    def test_a_datum_from_one_point_is_the_point(self):
        t = self.target("Point", V(5, 5, 10), 1)
        datum = self.add("Datum", "C", Letter="C", Targets=[t])
        self.recompute()
        self.assertEqual(datum.Shape.ShapeType, "Vertex")
        self.assertTrue(datum.Shape.Point.isEqual(V(5, 5, 10), 1e-9))

    def test_a_datum_from_rectangles_is_their_plane(self):
        # Two rectangles on the top, NIST CTC-05's C and D are of this kind
        targets = [self.target("Rectangle", V(x, 10, 10), i + 1, Length=6, Width=4)
                   for i, x in enumerate((8, 32))]
        datum = self.add("Datum", "C", Letter="C", Targets=targets)
        self.recompute()
        self.assert_plane(datum, 10, V(0, 0, 1), [V(5, 8, 10), V(35, 12, 10)])

    def test_targets_in_no_one_plane_are_the_datum(self):
        """Stepped targets, each at its own height, simulate no plane of
        their own: the datum is the targets"""
        points = [V(5, 5, 0), V(35, 5, 0), V(20, 15, 10), V(20, 5, 10)]
        targets = [self.target("Point", p, i + 1) for i, p in enumerate(points)]
        datum = self.add("Datum", "A", Letter="A", Targets=targets)
        self.recompute()
        self.assertEqual(datum.Shape.ShapeType, "Compound")
        self.assertEqual(len(datum.Shape.Vertexes), 4)

    def test_the_letter_is_the_datums(self):
        t = self.target("Point", V(5, 5, 0), 2)
        datum = self.add("Datum", "B", Letter="B", Targets=[t])
        self.recompute()
        self.assertEqual(t.EquivalentText, "B2")
        datum.Letter = "C"
        self.recompute()
        self.assertEqual(t.EquivalentText, "C2")

    def test_a_circular_curve_is_a_circle_with_no_area(self):
        """AP242's 'circular curve' target (NIST FTC-06): a circle of its
        diameter that is a curve, no face; drawn as the circle alone, no
        hatching within"""
        curve = self.target("CircularCurve", V(10, 10, 10), 1, Length=6)
        circ = self.target("Circle", V(30, 10, 10), 2, Length=6)
        self.add("Datum", "A", Letter="A", Targets=[curve, circ])
        self.recompute()
        self.assertEqual(curve.Condition, "Ok", curve.ConditionMessage)
        self.assertEqual(curve.EquivalentText, "\u2300" + "6 A1")
        self.assertEqual(curve.Shape.ShapeType, "Edge")
        self.assertAlmostEqual(curve.Shape.Length, math.pi * 6, 6)
        self.assertEqual(len(curve.Shape.Faces), 0)

        def on_part(t):
            return [e for e in t.Presentation.Edges
                    if abs(e.BoundBox.ZMin - 10) < 1e-6 and abs(e.BoundBox.ZMax - 10) < 1e-6]

        # The circle's dashes only: a circle's area has its hatching besides
        self.assertTrue(on_part(curve))
        self.assertLess(len(on_part(curve)), len(on_part(circ)))
        for e in on_part(curve):
            for v in e.Vertexes:
                self.assertAlmostEqual((v.Point - V(10, 10, 10)).Length, 3, 6)
        # No diameter, no target: as a circle's
        curve.Length = 0
        self.doc.recompute()
        self.assertEqual(curve.Condition, "Invalid")
        self.assertIn("a circle target needs its diameter", curve.ConditionMessage)

    def test_areas_carry_their_size(self):
        rect = self.target("Rectangle", V(20, 10, 10), 1, Length=8, Width=4)
        circ = self.target("Circle", V(10, 10, 10), 2, Length=6)
        line = self.target("Line", V(30, 10, 10), 3, Length=5)
        self.add("Datum", "A", Letter="A", Targets=[rect, circ, line])
        self.recompute()
        self.assertEqual(rect.EquivalentText, "8X4 A1")
        self.assertEqual(circ.EquivalentText, "\u2300" + "6 A2")
        self.assertEqual(line.EquivalentText, "A3")
        self.assertEqual(rect.Shape.ShapeType, "Face")
        self.assertAlmostEqual(rect.Shape.Area, 32, 6)
        self.assertAlmostEqual(circ.Shape.Area, math.pi * 9, 6)
        self.assertAlmostEqual(line.Shape.Length, 5, 6)
        # Drawn on the part, in the face: the outline and the hatching within
        # the area, the phantom line along the line
        inside = {
            rect.Name: lambda p: abs(p.x - 20) <= 4 + 1e-6 and abs(p.y - 10) <= 2 + 1e-6,
            circ.Name: lambda p: (p - V(10, 10, 10)).Length <= 3 + 1e-6,
            line.Name: lambda p: abs(p.x - 30) <= 2.5 + 1e-6 and abs(p.y - 10) < 1e-6,
        }
        for t in (rect, circ, line):
            marks = [e for e in t.Presentation.Edges
                     if abs(e.BoundBox.ZMin - 10) < 1e-6 and abs(e.BoundBox.ZMax - 10) < 1e-6]
            self.assertGreaterEqual(len(marks), 2, t.Name)
            for e in marks:
                for v in e.Vertexes:
                    self.assertTrue(inside[t.Name](v.Point), (t.Name, v.Point))

    def test_rules(self):
        lone = self.target("Point", V(5, 5, 0), 1)
        line = self.target("Line", V(5, 5, 0), 2)
        rect = self.target("Rectangle", V(5, 5, 0), 3, Length=4)
        area = self.target("Area", V(5, 5, 0), 4)
        self.add("Datum", "A", Letter="A", Targets=[line, rect, area])
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(lone) if "Targets" in m])
        self.assertTrue([m for m in self.issues(line) if "length" in m])
        self.assertTrue([m for m in self.issues(rect) if "width" in m])
        self.assertTrue([m for m in self.issues(area) if "its faces" in m])
        for t in (lone, line, rect, area):
            self.assertEqual(t.Condition, "Invalid", t.Name)
        empty = self.add("Datum", "B", Letter="B")
        self.doc.recompute()
        self.assertTrue([m for m in self.issues(empty) if "feature or datum targets" in m])

    def test_saved_and_restored(self):
        t = self.target("Circle", V(10, 10, 10), 1, Length=6, Feature=self.feature(TOP))
        self.add("Datum", "A", Letter="A", Targets=[t])
        self.recompute()
        name = t.Name
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "targets.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.doc.recompute()
        t = self.doc.getObject(name)
        datum = [o for o in self.doc.Objects if o.TypeId == "PMI::Datum"][0]
        self.assertEqual(datum.Targets, [t])
        self.assertEqual(t.TargetType, "Circle")
        self.assertEqual(t.EquivalentText, "\u2300" + "6 A1")
        self.assertEqual(t.Condition, "Ok", t.ConditionMessage)

class TestView(Base):
    """PMI views: a camera, its annotations, their plane (docs/GDandT.md sec 6.3)"""

    def z(self, placement):
        return placement.Rotation.multVec(V(0, 0, 1))

    def test_standard_views(self):
        for name, z, up in (("Top", V(0, 0, 1), V(0, 1, 0)),
                            ("Front", V(0, -1, 0), V(0, 0, 1)),
                            ("Right", V(1, 0, 0), V(0, 0, 1))):
            view = self.add("View", name, Standard=name)
            self.assertTrue(self.z(view.Camera).isEqual(z, 1e-9), (name, self.z(view.Camera)))
            self.assertTrue(view.Camera.Rotation.multVec(V(0, 1, 0)).isEqual(up, 1e-9), name)
        iso = self.add("View", "Iso", Standard="Isometric")
        d = 1 / math.sqrt(3)
        self.assertTrue(self.z(iso.Camera).isEqual(V(d, -d, d), 1e-9), self.z(iso.Camera))
        # Turned by hand, it is no longer the standard one
        iso.Camera = App.Placement(V(), App.Rotation(V(0, 0, 1), 10))
        self.assertEqual(iso.Standard, "Custom")
        self.recompute()
        self.assertEqual(iso.Condition, "Ok")

    def test_what_faces_a_view_and_what_is_shown_in_it(self):
        # What a new PMI view is filled with (1124): what lies square to its
        # camera and is read from its side
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness",
                        Feature=self.feature(TOP), Value=0.05)
        under = self.add("Datum", "A", Letter="A", Feature=self.feature(BOTTOM))
        front = self.add("Note", "Front", Text=["FRONT"], Feature=self.feature(FRONT))
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)])
        views = {name: self.add("View", "View" + name, Standard=name)
                 for name in ("Top", "Front", "Right", "Isometric")}
        self.recompute()
        self.assertEqual(PMI.facing(views["Top"]), [flat, width])
        self.assertEqual(PMI.facing(views["Front"]), [front])
        self.assertEqual(PMI.facing(views["Right"]), [])
        # From a slant all that are seen from their front
        self.assertEqual(PMI.facing(views["Isometric"]), [flat, front, width])
        # Turned by hand to it, a camera is as precise as a float is
        views["Right"].Camera = App.Placement(V(), App.Rotation(1e-7, 2e-7, 0, 1))
        self.assertEqual(PMI.facing(views["Right"]), [flat, width])

        # Shown in it: beside the views they are in, each once
        self.assertEqual(PMI.show(views["Front"], [width]), 1)
        self.assertEqual(PMI.show(views["Top"]), 2)
        self.assertEqual(PMI.show(views["Top"]), 0)
        self.assertEqual(width.Views, [views["Front"], views["Top"]])
        self.assertEqual(flat.Views, [views["Top"]])
        self.assertEqual((under.Views, front.Views), ([], []))
        # and none turns by it: from the slant the view's own plane is off
        stood = [o.Plane for o in (flat, front, width)]
        self.assertTrue(views["Isometric"].AnnotationPlane)
        self.assertEqual(PMI.show(views["Isometric"]), 3)
        self.assertFalse(views["Isometric"].AnnotationPlane)
        self.assertTrue(views["Top"].AnnotationPlane)
        self.recompute()
        for o, was in zip((flat, front, width), stood):
            self.assertTrue(o.Plane.isSame(was, 1e-9), (o.Name, o.Plane, was))
            self.assertTrue(o.AutoPlace, o.Name)
        # Nor where one in the view stands by its plane: the one that comes
        # stays as it is
        side = self.add("View", "Side", Standard="Right")
        made = self.add("Note", "Made", Text=["MADE"], Feature=self.feature(TOP), Views=[side])
        self.recompute()
        self.assertTrue(self.z(made.Plane).isEqual(V(1, 0, 0), 1e-9), made.Plane)
        lone = self.add("Note", "Lone", Text=["LONE"], Feature=self.feature(BACK))
        self.recompute()
        was = lone.Plane
        self.assertEqual(PMI.show(side, [lone]), 1)
        self.recompute()
        self.assertTrue(lone.Plane.isSame(was, 1e-9), (lone.Plane, was))
        self.assertTrue(self.z(made.Plane).isEqual(V(1, 0, 0), 1e-9), made.Plane)
        # One of another part is in no view of this one
        other = self.doc.addObject("PMI::AnnotationSet", "Other")
        note = self.doc.addObject("PMI::Note", "Far")
        other.addObject(note)
        self.assertEqual(PMI.show(views["Top"], [note]), 0)
        self.assertEqual(note.Views, [])

    def test_made_in_a_view_it_stands_outside_the_part(self):
        # Up and to the right of its point where its face looks that way in
        # the view, else away from the part on the other side (1126); two on
        # neighbouring points there a slot apart, further out
        solid = self.solid.Shape.Solids[0]
        top = self.add("View", "Top", Standard="Top")
        front = self.add("View", "Front", Standard="Front")
        made = []
        for view, points in ((top, (FRONT, BACK, LEFT, RIGHT)), (front, (BOTTOM, TOP, LEFT, RIGHT))):
            for i, point in enumerate(points):
                note = self.add("Note", "%s%d" % (view.Name, i), Text=["AN EDGE"],
                                Feature=self.feature(point), Views=[view])
                made.append((view, note))
        self.recompute()
        for view, note in made:
            self.assertTrue(note.AutoPlace)
            self.assertTrue(self.z(note.Plane).isEqual(self.z(view.Camera), 1e-9), note.Name)
            inside = [v.Point for v in note.Presentation.childShapes()[1].Vertexes
                      if solid.isInside(v.Point, 1e-6, False)]
            self.assertEqual(inside, [], (note.Name, note.Plane))
        # Two on the front face: the later one further down, off the part
        first = self.doc.getObject("Top0")
        again = self.add("Note", "Again", Text=["AN EDGE"],
                         Feature=self.feature(FRONT), Views=[top])
        self.recompute()
        self.assertLess(again.Plane.Base.y, first.Plane.Base.y)

    def test_a_callout_in_a_view_takes_its_plane(self):
        top = self.add("View", "Top", Standard="Top")
        front = self.feature(FRONT)
        gt = self.add("GeometricTolerance", "GT", Characteristic="Flatness", Feature=front,
                      Value=0.05)
        self.recompute()
        # Alone: the face's own plane
        self.assertTrue(self.z(gt.Plane).isEqual(V(0, -1, 0), 1e-9), self.z(gt.Plane))
        gt.Views = [top]
        self.recompute()
        self.assertTrue(self.z(gt.Plane).isEqual(V(0, 0, 1), 1e-9), self.z(gt.Plane))
        self.assertIn(gt, top.InList)
        # The view turned: laid out again
        top.Standard = "Right"
        self.recompute()
        self.assertTrue(self.z(gt.Plane).isEqual(V(1, 0, 0), 1e-9), self.z(gt.Plane))
        # A view without its plane only shows it
        top.AnnotationPlane = False
        self.recompute()
        self.assertTrue(self.z(gt.Plane).isEqual(V(0, -1, 0), 1e-9), self.z(gt.Plane))

    def test_a_view_saved_straight_from_a_slant_gives_its_plane(self):
        # Made from a slant a view gives its plane to nothing; saved looking
        # straight at the part it does, else a width that is as square to the
        # top as to the front lies on edge in it (1272)
        def camera(which):
            return App.Placement(V(), App.Rotation(V(1, 0, 0), which))

        front, slant = camera(90), camera(40)
        self.doc.UndoMode = 1
        view = self.add("View", "View", AnnotationPlane=False, Camera=slant)
        aslant = self.add("View", "Aslant", AnnotationPlane=False, Camera=slant)
        top = self.add("View", "Top", Standard="Top")

        def width(name, views):
            return self.add("Dimension", name, Type="Width",
                            Features=[self.feature(LEFT, RIGHT)], Views=views)

        alone, beside = width("Alone", [view]), width("Beside", [aslant, view])
        ontop = width("OnTop", [view, top])
        byhand = width("ByHand", [view])
        self.recompute()
        byhand.AutoPlace = False
        self.recompute()
        every = (alone, beside, ontop, byhand)
        for o in every:
            self.assertTrue(self.z(o.Plane).isEqual(V(0, 0, 1), 1e-9), (o.Name, o.Plane))
        self.doc.clearUndos()
        self.doc.openTransaction("Camera")
        self.assertEqual(PMI.lookFrom(view, front), 2)
        self.recompute()
        self.doc.commitTransaction()
        self.assertTrue(view.AnnotationPlane)
        for o in (alone, beside):
            self.assertTrue(self.z(o.Plane).isEqual(V(0, -1, 0), 1e-6), (o.Name, o.Plane))
            self.assertTrue(o.AutoPlace, o.Name)
        for o in (ontop, byhand):
            self.assertTrue(self.z(o.Plane).isEqual(V(0, 0, 1), 1e-9), (o.Name, o.Plane))
        self.assertTrue(ontop.AutoPlace)
        self.assertEqual(set(ontop.Views), {view, top})
        # One step takes it all back
        self.assertEqual(self.doc.UndoCount, 1)
        self.doc.undo()
        self.assertFalse(view.AnnotationPlane)
        self.assertEqual(ontop.Views, [view, top])
        for o in every:
            self.assertTrue(self.z(o.Plane).isEqual(V(0, 0, 1), 1e-9), (o.Name, o.Plane))
        # Straight and off before: somebody's choice, and kept
        view.Camera = camera(0)
        self.recompute()
        self.assertEqual(PMI.lookFrom(view, front), 0)
        self.recompute()
        self.assertFalse(view.AnnotationPlane)
        self.assertTrue(self.z(alone.Plane).isEqual(V(0, 0, 1), 1e-9), alone.Plane)
        # The switch itself does it as well
        view.AnnotationPlane = True
        self.recompute()
        self.assertTrue(self.z(alone.Plane).isEqual(V(0, -1, 0), 1e-6), alone.Plane)

    def test_a_view_of_a_plain_shape_that_stands_turned(self):
        # A Body's annotations are in it, a plain shape's beside it: the view's
        # plane was theirs less the shape's own turn, and they lay so far off it
        turn = App.Placement(V(50, 7, -3), App.Rotation(V(1, 2, 3), 50))
        other = App.Placement(V(9, 9, 9), App.Rotation(V(3, 1, 0), 35))
        cases = (("at rest", None, App.Placement()), ("turned", None, turn),
                 ("at rest in a moved part", other, App.Placement()),
                 ("turned in a moved part", other, turn))
        for name, outer, placement in cases:
            with self.subTest(name=name):
                box = self.doc.addObject("Part::Box", "Plain")
                box.Placement = placement
                if outer:
                    group = self.doc.addObject("App::Part", "Outer")
                    group.Placement = outer
                    group.addObject(box)
                space = outer or App.Placement()
                self.doc.recompute()
                self.set = PMI.getSet(box)
                top = self.feature(box.Shape.Faces[5].CenterOfMass, solid=box)
                front = self.feature(box.Shape.Faces[2].CenterOfMass, solid=box)
                ontop, beside = [
                    self.add("GeometricTolerance", n, Characteristic="Flatness", Feature=f,
                             Value=0.05) for n, f in (("OnTop", top), ("Beside", front))]
                self.recompute()

                def seen(callout):
                    return self.z(space.multiply(callout.Plane))

                # Straight onto the box's own top
                camera = space.multiply(placement)
                view = self.add("View", "View", Camera=camera, AnnotationPlane=False)
                self.recompute()
                self.assertTrue(seen(ontop).isEqual(self.z(camera), 1e-9), seen(ontop))
                self.assertEqual(PMI.facing(view), [ontop])
                PMI.show(view, [ontop, beside])
                view.AnnotationPlane = True
                self.recompute()
                for o in (ontop, beside):
                    self.assertTrue(seen(o).isEqual(self.z(camera), 1e-6), (o.Name, seen(o)))
                # And onto its front: straight by the box's own axes, so it
                # gives its plane still
                camera = camera.multiply(App.Placement(V(), App.Rotation(V(1, 0, 0), 90)))
                PMI.lookFrom(view, camera)
                self.recompute()
                self.assertTrue(view.AnnotationPlane)
                for o in (ontop, beside):
                    self.assertTrue(seen(o).isEqual(self.z(camera), 1e-6), (o.Name, seen(o)))

    def test_a_pick_through_what_the_part_is_in(self):
        # Picked in the view the part is reached through its container, which
        # stands where it was moved to: every annotation was refused there,
        # "the face is on no solid of the part"
        plain = self.doc.addObject("Part::Box", "Plain")
        inner = self.doc.addObject("App::Part", "Inner")
        outer = self.doc.addObject("App::Part", "Outer")
        for obj in (self.body, plain):
            inner.addObject(obj)
        outer.addObject(inner)
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = self.body
        self.doc.recompute()
        turn = App.Placement(V(50, 7, -3), App.Rotation(V(1, 2, 3), 50))
        for name, moved in (("at rest", ()), ("the outer moved", (outer,)),
                            ("both moved", (outer, inner)),
                            ("and the part itself", (outer, inner, self.body, plain, link))):
            for obj in (outer, inner, self.body, plain, link):
                obj.Placement = turn if obj in moved else App.Placement()
            self.doc.recompute()
            with self.subTest(name=name):
                for kind, shape in (("Face", self.hole.Shape.Faces), ("Edge", self.hole.Shape.Edges),
                                    ("Vertex", self.hole.Shape.Vertexes)):
                    for i in range(len(shape)):
                        sub = "%s.%s%d" % (self.hole.Name, kind, i + 1)
                        wanted = PMI.solidReference(self.body, sub)
                        self.assertEqual(wanted[0], self.solid)
                        for top, way in ((outer, "Inner.Body." + sub), (inner, "Body." + sub),
                                         (link, sub)):
                            self.assertEqual(PMI.solidReference(top, way), wanted, (top.Name, way))
                self.assertEqual(PMI.solidReference(outer, "Inner.Plain.Face3"), (plain, "Face3"))

    def edge_at(self, middle):
        for i, e in enumerate(self.solid.Shape.Edges):
            if (e.CenterOfMass - middle).Length < 1e-6:
                return "Edge%d" % (i + 1)
        raise AssertionError("no edge at %s" % middle)

    def length(self, name, middle, reader):
        return self.add("Dimension", name, Type="CurveLength", Reader=reader,
                        References=[(self.solid, [self.edge_at(middle)])])

    def test_of_planes_as_good_it_takes_one_its_reader_sees(self):
        # An edge is square to two planes and is read from either side of each
        # (1273). The first, from where the user's dimension was made: the
        # front faces him by 0.616, the top by 0.547, and it lay in the top's
        aside, back = V(0.567, -0.616, 0.547), V(-0.567, 0.616, 0.547)
        front_top, back_top, left_front = V(20, 0, 10), V(20, 20, 10), V(0, 0, 5)
        for name, middle, reader, z in (
                ("Made", front_top, aside, V(0, -1, 0)),
                # Nobody looked: a script, an older file
                ("Script", front_top, V(), V(0, 0, 1)),
                # Three faces alike: always the first
                ("Isometric", front_top, V(1, -1, 1).normalize(), V(0, 0, 1)),
                ("Nearly", front_top, V(1, -1.02, 1).normalize(), V(0, 0, 1)),
                # Never from behind
                ("BackHeight", V(40, 20, 5), back, V(0, 1, 0)),
                ("FromBelow", V(20, 0, 0), V(0.3, -0.2, -0.93).normalize(), V(0, 0, -1)),
                # Read from below it would lie at the bottom's height, over the
                # front: above the front it lies beside the part
                ("BelowOver", front_top, V(0.3, -0.5, -0.8).normalize(), V(0, -1, 0)),
                # Beside the part before on it, though the right faces more
                ("Beside", left_front, V(0.66, -0.5, 0.56).normalize(), V(0, -1, 0)),
                # But not where it is too flat to read
                ("Flat", left_front, V(0.98, -0.1, 0.17).normalize(), V(1, 0, 0))):
            with self.subTest(name=name):
                dim = self.length(name, middle, reader)
                self.recompute()
                self.assertTrue(self.z(dim.Plane).isEqual(z, 1e-9), (name, self.z(dim.Plane)))
                self.assertTrue(dim.AutoPlace)
                # upright: its text reads to the right or up as seen from there
                y = dim.Plane.Rotation.multVec(V(0, 1, 0))
                x = dim.Plane.Rotation.multVec(V(1, 0, 0))
                self.assertGreater(max(y.z, y.y, x.z, x.y), 0.9)
                self.doc.removeObject(dim.Name)

    def test_the_plane_once_chosen_stays(self):
        aside = V(0.66, -0.5, 0.56).normalize()
        dim = self.length("Kept", V(20, 0, 10), V(0.567, -0.616, 0.547))
        high = self.length("High", V(0, 0, 5), aside)
        self.recompute()
        was = [self.z(o.Plane) for o in (dim, high)]
        self.assertEqual(tuple(dim.PlacedBy), tuple(dim.Reader))
        # A larger text, another part: nothing turns
        for change in (lambda: setattr(high, "TextHeight", 12),
                       lambda: setattr(self.box, "Length", 200),
                       lambda: setattr(self.box, "Height", 60),
                       lambda: dim.touch()):
            change()
            self.recompute()
            for o, z in zip((dim, high), was):
                self.assertTrue(self.z(o.Plane).isEqual(z, 1e-9), (o.Name, self.z(o.Plane)))
        self.box.Length, self.box.Height = 40, 10
        self.recompute()
        # Saved and opened, and in a copy, as it is
        copy = self.doc.copyObject(dim)
        self.set.addObject(copy)
        self.recompute()
        self.assertTrue(copy.Reader.isEqual(dim.Reader, 1e-12))
        self.assertTrue(self.z(copy.Plane).isEqual(was[0], 1e-9))
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "Kept.FCStd")
            self.doc.saveCopy(path)
            again = App.openDocument(path)
            try:
                for name, z in (("Kept", was[0]), ("High", was[1])):
                    o = again.getObject(name)
                    self.assertTrue(self.z(o.Plane).isEqual(z, 1e-9), name)
                    o.touch()
                again.recompute()
                self.assertTrue(self.z(again.Kept.Plane).isEqual(was[0], 1e-9))
                self.assertTrue(self.z(again.High.Plane).isEqual(was[1], 1e-9))
            finally:
                App.closeDocument(again.Name)
        finally:
            shutil.rmtree(folder)
        App.setActiveDocument(self.doc.Name)
        # Put on another edge from elsewhere it is chosen anew, and one Undo
        # has both back
        self.doc.UndoMode = 1
        reader = V(dim.Reader)
        self.doc.openTransaction("pick")
        dim.Reader = V(-0.567, 0.616, 0.547)
        dim.References = [(self.solid, [self.edge_at(V(20, 20, 0))])]
        self.recompute()
        self.doc.commitTransaction()
        self.assertTrue(self.z(dim.Plane).isEqual(V(0, 1, 0), 1e-9), self.z(dim.Plane))
        self.doc.undo()
        self.assertTrue(dim.Reader.isEqual(reader, 1e-12), dim.Reader)
        self.assertTrue(self.z(dim.Plane).isEqual(was[0], 1e-9), self.z(dim.Plane))
        self.recompute()
        self.assertTrue(self.z(dim.Plane).isEqual(was[0], 1e-9), self.z(dim.Plane))

    def test_the_side_of_an_angle_a_hole_and_a_face(self):
        # What has the one plane is read from its reader's side of it (1273)
        aside, back = V(0.567, -0.616, 0.547), V(-0.567, 0.616, 0.547)
        below = V(0.5, -0.5, -0.7).normalize()

        def side(name, reader, z, **props):
            obj = self.add("Note" if "Text" in props else "Dimension", name,
                           Reader=reader, **props)
            self.recompute()
            self.assertTrue(self.z(obj.Plane).isEqual(z, 1e-9), (name, self.z(obj.Plane)))
            self.doc.removeObject(obj.Name)

        def corner():
            return dict(Type="Angle", Features=[self.feature(LEFT), self.feature(TOP)])

        side("AngleScript", V(), V(0, -1, 0), **corner())
        side("AngleFront", aside, V(0, -1, 0), **corner())
        side("AngleBack", back, V(0, 1, 0), **corner())
        for kind, props in (("Dia", dict(Type="Diameter")), ("Note", dict(Text=["REAM"]))):
            def on(point=HOLE):
                key = "Feature" if "Text" in props else "Features"
                feature = self.feature(point)
                return dict(props, **{key: feature if key == "Feature" else [feature]})
            side(kind + "Above", aside, V(0, 0, 1), **on())
            side(kind + "Below", below, V(0, 0, -1), **on())
        # A blind hole's from its open end, wherever the reader is
        self.hole.Height = 6
        self.recompute()
        side("BlindBelow", aside, V(0, 0, -1), Type="Diameter",
             Features=[self.feature(V(23, 10, 3))])
        self.hole.Height = 10
        pocket = self.doc.addObject("PartDesign::SubtractiveCylinder", "Pocket")
        pocket.Radius, pocket.Height = 2, 6
        pocket.AttachmentSupport = [(self.box, "Face6")]
        pocket.MapMode = "FlatFace"
        pocket.AttachmentOffset = App.Placement(V(8, 10, -6), App.Rotation())
        self.body.addObject(pocket)
        self.recompute()
        side("BlindAbove", below, V(0, 0, 1), Type="Diameter",
             Features=[self.feature(V(10, 10, 7))])
        # What lies in its face stays there
        side("Face", below, V(0, 0, 1), Text=["TOP"], Feature=self.feature(TOP))
        # A text on an edge
        side("EdgeBack", back, V(0, 1, 0), Text=["DEBURR"],
             References=[(self.solid, [self.edge_at(V(0, 20, 5))])])

    def plain(self, name, shape):
        part = self.doc.addObject("Part::Feature", name)
        part.Shape = shape
        return part

    def on_part(self, kind, part, sub, point, reader, **props):
        """an annotation on the sub-element of a plain part at a point"""
        found = getattr(part.Shape, sub + "s")
        here = min(range(len(found)),
                   key=lambda i: found[i].distToShape(Part.Vertex(point))[0])
        obj = self.add(kind, kind, Reader=reader, TextHeight=3.5,
                       References=[(part, ["%s%d" % (sub, here + 1)])], **props)
        self.recompute()
        return obj

    def beside(self, obj, part, reader):
        """How far the text of an annotation on a leader stands off its part's
        box, as its reader sees both; negative where it lies over it"""
        plane = App.Placement(obj.Plane)
        obj.ShowLeader = False
        self.recompute()
        self.assertTrue(obj.Plane.isSame(plane, 1e-9))
        drawn = [plane.inverse().multVec(v.Point) for v in obj.Presentation.Vertexes]
        obj.ShowLeader = True
        self.recompute()
        x = [p.x for p in drawn]
        y = [p.y for p in drawn]
        text = [plane.multVec(V(u, v, 0)) for u in (min(x), max(x)) for v in (min(y), max(y))]
        box = part.Shape.BoundBox
        corners = [box.getPoint(i) for i in range(8)]
        sides = [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1),
                 plane.Rotation.multVec(V(1, 0, 0)), plane.Rotation.multVec(V(0, 1, 0))]
        off = []
        for side in sides:
            across = reader.cross(side)
            if across.Length > 1e-9:
                across.normalize()
                t = [p.dot(across) for p in text]
                b = [p.dot(across) for p in corners]
                off.append(max(min(t) - max(b), min(b) - max(t)))
        return max(off)

    def test_a_text_on_a_leader_stands_clear_of_its_part(self):
        # "how move the hole annotation a bit out like A" (1295): it stood 3 and
        # 2 text heights from the hole's rim, across the edge of the block
        aside = V(0.567, -0.616, 0.547).normalize()
        back = V(-0.567, 0.616, 0.547).normalize()
        block = self.plain("Block", Part.makeBox(60, 40, 25).cut(
            Part.makeCylinder(7, 25, V(30, 20, 0))))
        plate = Part.makeBox(200, 140, 10)
        middle = self.plain("Middle", plate.cut(Part.makeCylinder(7, 10, V(100, 70, 0))))
        near = self.plain("Near", plate.cut(Part.makeCylinder(7, 10, V(182, 70, 0))))
        size, note = dict(Type="Diameter"), dict(Text=["DEBURR"])
        rows = (("size, aside", "Dimension", block, "Face", V(37, 20, 12), aside, size),
                ("edge, aside", "Note", block, "Edge", V(60, 0, 12), aside, note),
                ("size, back", "Dimension", block, "Face", V(37, 20, 12), back, size),
                ("edge, back", "Note", block, "Edge", V(0, 40, 12), back, note),
                ("near the edge", "Dimension", near, "Face", V(189, 70, 5), aside, size),
                # Across the edge it goes out, though that is far
                ("long", "Note", middle, "Face", V(107, 70, 5), aside, dict(Text=["M" * 60])))
        for name, kind, part, sub, point, reader, props in rows:
            with self.subTest(name=name):
                obj = self.on_part(kind, part, sub, point, reader, **props)
                try:
                    # One text height off, in the plane it had, its leader longer.
                    # Off its letters' width, that is, a little wider than their ink
                    off = self.beside(obj, part, reader)
                    self.assertGreater(off, 3.5 - 1e-5)
                    self.assertLess(off, 3.5 * 1.1)
                    self.assertEqual(len(obj.PlacedBy), 5)
                    right, up = obj.PlacedBy[3:]
                    self.assertGreater(right, 0)
                    self.assertGreaterEqual(up, 0)
                    self.assertTrue(obj.AutoPlace)
                    was = App.Placement(obj.Plane)
                    # Automatic chosen again: the same
                    obj.AutoPlace = False
                    obj.AutoPlace = True
                    self.recompute()
                    self.assertTrue(obj.Plane.isSame(was, 1e-9), (obj.Plane, was))
                finally:
                    # Whatever fails: the next would stack on top of it
                    self.doc.removeObject(obj.Name)

        # Looked at edge-on, its plane the only one: as who turns to it sees it
        top = V(0, 0, 1)
        small = self.plain("Small", Part.makeBox(40, 20, 10))
        where = []
        for reader in (top, V(0, -1, 0)):
            obj = self.on_part("GeometricTolerance", small, "Face", V(20, 10, 10), reader,
                               Characteristic="Flatness")
            self.assertGreater(self.beside(obj, small, top), 3.5 - 1e-5, obj.Plane)
            where.append(App.Placement(obj.Plane))
            self.doc.removeObject(obj.Name)
        self.assertTrue(where[0].isSame(where[1], 1e-6), where)

        # Nobody looked, a script: where it always stood
        script = self.on_part("Dimension", block, "Face", V(37, 20, 12), V(), **size)
        self.assertLess(self.beside(script, block, aside), 0)
        self.assertEqual(tuple(script.PlacedBy), (0.0,))
        # Wholly on the part and the edge far off: it is read there
        for part, point in ((middle, V(107, 70, 5)),):
            looked = self.on_part("Dimension", part, "Face", point, aside, **size)
            nobody = self.on_part("Dimension", part, "Face", point, V(), **size)
            self.set.removeObject(nobody)
            self.recompute()
            self.assertLess(self.beside(looked, part, aside), 0)
            self.assertEqual(len(looked.PlacedBy), 3)
            self.assertTrue((looked.Plane.Base - nobody.Plane.Base).Length < 3 * 3.5 + 1e-6)

    def test_a_text_clear_of_its_part_stays_where_it_was_put(self):
        aside = V(0.567, -0.616, 0.547).normalize()
        block = self.plain("Block", Part.makeBox(60, 40, 25).cut(
            Part.makeCylinder(7, 25, V(30, 20, 0))))
        obj = self.on_part("Dimension", block, "Face", V(37, 20, 12), aside, Type="Diameter")
        by, was = tuple(obj.PlacedBy), App.Placement(obj.Plane)
        self.assertEqual(len(by), 5)
        # The part grows under it: chosen once, as its plane is
        block.Shape = Part.makeBox(90, 40, 25).cut(Part.makeCylinder(7, 25, V(30, 20, 0)))
        self.recompute()
        self.assertEqual(tuple(obj.PlacedBy), by)
        self.assertTrue(obj.Plane.isSame(was, 1e-6), (obj.Plane, was))
        # Saved and opened
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "Clear.FCStd")
            self.doc.saveCopy(path)
            again = App.openDocument(path)
            try:
                there = again.getObject(obj.Name)
                there.touch()
                again.recompute()
                self.assertTrue(there.Plane.isSame(was, 1e-6), (there.Plane, was))
            finally:
                App.closeDocument(again.Name)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        # As a build before it leaves the file, which reads the reader alone and
        # has put the text back: it stays there, in no error
        base = App.Placement(was)
        base.Base -= was.Rotation.multVec(V(by[3], by[4], 0))
        obj.setPropertyStatus("PlacedBy", "-ReadOnly")
        obj.PlacedBy = by[:3]
        for what in ("written", "opened"):
            if what == "opened":
                folder = tempfile.mkdtemp()
                try:
                    path = os.path.join(folder, "Before.FCStd")
                    self.doc.saveCopy(path)
                    again = App.openDocument(path)
                    there = again.getObject(obj.Name)
                    there.touch()
                    again.recompute()
                    found = (App.Placement(there.Plane), len(there.PlacedBy), there.isValid())
                    App.closeDocument(again.Name)
                finally:
                    shutil.rmtree(folder, ignore_errors=True)
            else:
                obj.touch()
                self.recompute()
                found = (App.Placement(obj.Plane), len(obj.PlacedBy), obj.isValid())
            self.assertTrue(found[0].isSame(base, 1e-6), (what, found, base))
            self.assertEqual(found[1:], (3, True), what)
        # Moved by hand it is the user's
        moved = App.Placement(obj.Plane)
        moved.Base += V(3, 4, 0)
        obj.Plane = moved
        self.recompute()
        self.assertFalse(obj.AutoPlace)
        self.assertTrue(obj.Plane.isSame(moved, 1e-9))

    def turned(self, name, angle=30.0, holder=False):
        """The part turned about z and moved, alone or in an App::Part that is
        too; a PMI view looking square at its front. Where it stands, the view"""
        self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), angle))
        if holder:
            part = self.doc.addObject("App::Part", "Holder")
            part.addObject(self.body)
            part.Placement = App.Placement(V(-20, 7, 3), App.Rotation(V(0, 0, 1), 15))
        stands = self.body.getGlobalPlacement()
        view = self.add("View", name)
        view.Camera = App.Placement(
            stands.multVec(V(20, 0, 5)),
            stands.Rotation.multiply(App.Rotation(V(1, 0, 0), 90)))
        return stands, view

    def test_the_camera_is_the_documents(self):
        # It is as the 3D view shows it and a STEP file has it; the
        # annotations are the part's. A part that stands turned looked at
        # square to its front: what is made in the view lies on its front
        # (1131)
        for holder in (False, True):
            with self.subTest(holder=holder):
                stands, view = self.turned("View%d" % holder, holder=holder)
                note = self.add("Note", "Front", Text=["FRONT"], Feature=self.feature(FRONT),
                                Views=[view])
                width = self.add("Dimension", "Width", Type="Width",
                                 Features=[self.feature(LEFT, RIGHT)], Views=[view])
                other = self.add("Note", "Top", Text=["TOP"], Feature=self.feature(TOP))
                self.doc.recompute()
                # (a lone target is no datum: said to be invalid, and placed)
                target = self.add("DatumTarget", "Target", TargetType="Point", Number=1,
                                  Feature=self.feature(TOP), Views=[view],
                                  Target=App.Placement(V(5, 5, 10), App.Rotation()))
                self.doc.recompute()
                for o in (note, width, target):
                    self.assertTrue(self.z(o.Plane).isEqual(V(0, -1, 0), 1e-6), (o.Name, o.Plane))
                    self.assertTrue(o.Plane.Rotation.multVec(V(1, 0, 0)).isEqual(
                        V(1, 0, 0), 1e-6), (o.Name, o.Plane))
                facing = PMI.facing(view)
                self.assertIn(note, facing)
                self.assertNotIn(other, facing)
                # Square to the document's front the view looks at the part
                # from a slant, and from there at what is on its top not at all
                aside = self.add("View", "Aside%d" % holder, Standard="Front")
                self.doc.recompute()
                self.assertIn(note, PMI.facing(aside))
                self.assertNotIn(other, PMI.facing(aside))

    def test_a_recompute_turns_no_annotation(self):
        # Placed by a view, it keeps its turn on the part when the part is
        # turned afterwards; it takes the view's when something is done
        stands, view = self.turned("Front")
        note = self.add("Note", "Note", Text=["FRONT"], Feature=self.feature(FRONT),
                        Views=[view])
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)], Views=[view])
        self.recompute()
        stood = {o: o.Plane for o in (note, width)}
        for angle in (60, 120):  # by 30 and by 90 more
            self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), angle))
            for o in self.doc.Objects:
                o.touch()
            self.recompute()
            for o, was in stood.items():
                self.assertTrue(o.Plane.isSame(was, 1e-6), (angle, o.Name, o.Plane, was))
                self.assertTrue(o.AutoPlace, o.Name)
        # It still goes where its face goes
        self.box.Width = 25
        self.recompute()
        self.assertTrue(self.z(note.Plane).isEqual(V(0, -1, 0), 1e-6), note.Plane)
        # The part stands at 120 now, the view looks as it did at 30: a
        # camera set anew, though to the same side of the document
        self.doc.UndoMode = 1
        was = note.Plane
        self.doc.openTransaction("Camera")
        camera = view.Camera
        view.Camera = App.Placement(camera.Base, camera.Rotation.multiply(
            App.Rotation(V(0, 0, 1), 180)))
        self.recompute()
        self.doc.commitTransaction()
        now = note.Plane
        self.assertTrue(self.z(now).isEqual(V(-1, 0, 0), 1e-6), now)
        self.assertTrue(now.Rotation.multVec(V(0, 1, 0)).isEqual(V(0, 0, -1), 1e-6), now)
        # undone, camera, plane and all are as they were, and stay so
        self.doc.undo()
        self.assertTrue(note.Plane.isSame(was, 1e-9), (note.Plane, was))
        note.touch()
        self.recompute()
        self.assertTrue(note.Plane.isSame(was, 1e-6), (note.Plane, was))
        # Turned by hand, then Automatic chosen: the view's turn
        note.Plane = App.Placement(V(5, 5, 20), App.Rotation())
        self.assertFalse(note.AutoPlace)
        note.AutoPlace = True
        self.recompute()
        self.assertTrue(self.z(note.Plane).isEqual(V(-1, 0, 0), 1e-6), note.Plane)
        # Put on another face: the view's turn as well
        self.assertTrue(self.z(width.Plane).isEqual(V(0, -1, 0), 1e-6), width.Plane)
        lone = self.add("Note", "Lone", Text=["LONE"], Feature=self.feature(FRONT))
        self.recompute()
        self.assertTrue(self.z(lone.Plane).isEqual(V(0, -1, 0), 1e-6), lone.Plane)
        lone.Views = [view]
        self.recompute()
        self.assertTrue(self.z(lone.Plane).isEqual(V(-1, 0, 0), 1e-6), lone.Plane)

    def test_put_on_another_element_it_takes_the_views_turn(self):
        # As Reattach does it: the user's own act, not a recompute's (1131)
        stands, view = self.turned("Front")
        note = self.add("Note", "Note", Text=["FRONT"], References=[
            (self.solid, [face_at(self.solid.Shape, FRONT)])], Views=[view])
        self.recompute()
        self.assertTrue(self.z(note.Plane).isEqual(V(0, -1, 0), 1e-6), note.Plane)
        # The part turned by 90 more: the view looks at its left side now
        self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), 120))
        note.touch()
        self.recompute()
        self.assertTrue(self.z(note.Plane).isEqual(V(0, -1, 0), 1e-6), note.Plane)
        note.References = [(self.solid, [face_at(self.solid.Shape, LEFT)])]
        self.recompute()
        self.assertTrue(self.z(note.Plane).isEqual(V(-1, 0, 0), 1e-6), note.Plane)
        self.assertTrue(note.AutoPlace)

    def test_an_older_file_opens_as_it_stood(self):
        # A file from before it was kept which camera placed an annotation:
        # opened, recomputed and saved again nothing turns, and the opening
        # alone changes nothing
        stands, view = self.turned("Front")
        note = self.add("Note", "Note", Text=["FRONT"], Feature=self.feature(FRONT),
                        Views=[view])
        self.recompute()
        # as such a file has one on a turned part: the camera taken for the
        # part's own
        self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), 75))
        self.recompute()
        stood, name = note.Plane, note.Name
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path, old = os.path.join(folder, "new.FCStd"), os.path.join(folder, "old.FCStd")
        self.doc.saveAs(path)
        # By the program's own reader: its members may be zstandard's
        with zipfile.ZipFile(old, "w") as out:
            for info, data in ArchiveMembers.members(path):
                if info.filename == "Document.xml":
                    text = data.decode("utf-8")
                    text, n = re.subn(r'name="PlacedBy"', 'name="NoSuchProperty"', text)
                    self.assertGreater(n, 0)
                    data = text.encode("utf-8")
                out.writestr(info.filename, data)
        for file in (path, old):
            App.closeDocument(self.doc.Name)
            self.doc = App.openDocument(file)
            note = self.doc.getObject(name)
            self.assertEqual([o.Name for o in self.doc.Objects if "Touched" in o.State], [], file)
            self.assertTrue(note.Plane.isSame(stood, 1e-9), (file, note.Plane, stood))
            for o in self.doc.Objects:
                o.touch()
            self.doc.recompute()
            self.assertTrue(note.Plane.isSame(stood, 1e-6), (file, note.Plane, stood))
            self.doc.save()

    def test_made_by_a_worker_it_takes_the_views_turn(self):
        pool = App.workerPool(self.doc)
        if not pool.info()["Available"]:
            self.skipTest("no workers: " + pool.info()["Reason"])
        self.doc.UndoMode = 1
        stands, view = self.turned("Front")
        self.recompute()
        # What was made before there were steps, the workers' copy has from here
        self.doc.openTransaction("Longer")
        self.box.Length = 41
        self.doc.commitTransaction()
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120))
        self.doc.openTransaction("Note")
        note = self.add("Note", "Note", Text=["FRONT"], Feature=self.feature(FRONT),
                        Views=[view])
        self.doc.commitTransaction()
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120))
        self.assertEqual(pool.recomputeInfo()["Applied"], 2, pool.recomputeInfo())
        self.assertTrue(self.z(note.Plane).isEqual(V(0, -1, 0), 1e-6), note.Plane)
        self.doc.openTransaction("Turn")
        self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), 75))
        self.doc.commitTransaction()
        note.touch()
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120))
        self.assertTrue(self.z(note.Plane).isEqual(V(0, -1, 0), 1e-6), note.Plane)

    def test_a_width_in_a_view(self):
        front = self.add("View", "Front", Standard="Front")
        right = self.add("View", "Right", Standard="Right")
        width = self.add("Dimension", "Width", Type="Width",
                         Features=[self.feature(LEFT, RIGHT)], Views=[front])
        self.recompute()
        # Measured along x, which the front view holds
        self.assertTrue(self.z(width.Plane).isEqual(V(0, -1, 0), 1e-9), self.z(width.Plane))
        # The right view looks along it: the width keeps its own choice
        width.Views = [right]
        self.recompute()
        self.assertTrue(self.z(width.Plane).isEqual(V(0, 0, 1), 1e-9), self.z(width.Plane))


class _DiesInANote:
    """Once its Armed is set, any process but the one it was made in (Home)
    crashes as a recompute there draws the document's Note: in that note's
    execute(). In Home it counts instead how often that execute() ran"""

    drawn = 0
    watching = None

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Home")
        obj.addProperty("App::PropertyBool", "Armed")
        obj.Proxy = self
        obj.Home = os.getpid()

    def onChanged(self, obj, prop):
        if prop == "Armed":
            self.arm(obj)

    def onDocumentRestored(self, obj):
        self.arm(obj)  # the worker the job is tried again in

    def arm(self, obj):
        if obj.Armed and not _DiesInANote.watching:
            home = obj.Home

            class Watch:
                def slotChangedObject(self, changed, prop):
                    if changed.Name != "Note" or prop != "Presentation" \
                            or not changed.Document.Recomputing:
                        return
                    if os.getpid() == home:
                        _DiesInANote.drawn += 1
                    else:
                        from TestWorkerPool import _crash

                        _crash()

            _DiesInANote.watching = Watch()
            App.addDocumentObserver(_DiesInANote.watching)

    def execute(self, obj):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


class TestByAWorker(Base):
    """An annotation whose part a worker recomputed says, stands and is drawn as
    when all is made here (1135, docs/WorkerProcess.md sec 123)"""

    def setUp(self):
        # As a user's document is made: every change a step, for the workers' copy
        real = App.newDocument

        def new(*args, **kw):
            doc = real(*args, **kw)
            doc.UndoMode = 1
            doc.openTransaction("Made")
            return doc

        App.newDocument = new
        try:
            super().setUp()
        finally:
            App.newDocument = real
        self.doc.commitTransaction()
        self.pool = App.workerPool(self.doc)
        if not self.pool.info()["Available"]:
            self.skipTest("no workers: " + self.pool.info()["Reason"])
        self.by_a_worker(lambda: setattr(self.box, "Length", 41))
        self.doc.openTransaction("Annotations")
        solid = self.solid

        def on(*points):
            return [(solid, [face_at(solid.Shape, p) for p in points])]

        self.width = self.add("Dimension", "Width", Type="Width",
                              References=on(LEFT, V(41, 5, 5)))
        self.note = self.add("Note", "Note", Text=["OLD"], References=on(TOP))
        self.flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness",
                             References=on(TOP), Value=0.05)
        self.view = self.add("View", "Front", Standard="Front")
        self.doc.commitTransaction()
        self.recompute()

    def by_a_worker(self, change):
        self.doc.openTransaction("Change")
        change()
        self.doc.commitTransaction()
        before = self.pool.recomputeInfo()["Applied"]
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120))
        info = self.pool.recomputeInfo()
        self.assertGreater(info["Applied"], before, info["Reason"])
        self.assertEqual([o.Name for o in self.doc.Objects if "Touched" in o.State], [])

    def shown(self):
        """What each says, where it stands and what is drawn of it"""
        out = {}
        for o in (self.width, self.note, self.flat):
            box = o.Presentation.BoundBox
            out[o.Name] = (
                o.EquivalentText, o.AutoPlace,
                [round(x, 6) for x in tuple(o.Plane.Base) + o.Plane.Rotation.Q],
                [round(x, 6) for x in (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin,
                                       box.ZMax, o.Presentation.Length)])
        out["Nominal"] = round(self.width.Nominal.Value, 6)
        return out

    def test_it_is_what_it_is_here(self):
        changes = [
            ("longer", lambda: setattr(self.box, "Length", 60)),
            ("longer again", lambda: setattr(self.box, "Length", 75)),
            ("higher", lambda: setattr(self.box, "Height", 15)),
            ("text", lambda: setattr(self.note, "Text", ["NEW", "LINES"])),
            ("tolerance", lambda: setattr(self.flat, "Value", 0.2)),
            ("deviation", lambda: setattr(self.width, "Upper", 0.3)),
            ("into a view", lambda: [setattr(o, "Views", [self.view])
                                     for o in (self.note, self.flat, self.width)]),
            ("text height", lambda: setattr(self.note, "TextHeight", 7)),
            ("shorter", lambda: setattr(self.box, "Length", 50)),
        ]
        for what, change in changes:
            self.by_a_worker(change)
            there = self.shown()
            for o in self.doc.Objects:
                o.touch()
            self.recompute()
            self.assertEqual(there, self.shown(), what)
            # Put in, it is not moved by the user's hand
            self.assertTrue(self.width.AutoPlace and self.note.AutoPlace, what)
        self.assertEqual(self.width.Nominal.Value, 50)
        self.assertIn("50.00", self.width.EquivalentText)
        self.assertAlmostEqual(self.width.Presentation.BoundBox.XMax, 50, places=6)

    def test_one_that_crashes_a_worker_is_not_made_here(self):
        """The worker makes an annotation too, first: one whose execute()
        crashes it is what is left in an error, not what was made before it,
        and is not executed in this process"""
        self.doc.openTransaction("Killer")
        killer = self.doc.addObject("App::FeaturePython", "Killer")
        _DiesInANote(killer)
        self.doc.commitTransaction()
        self.addCleanup(self._stop_watching)
        # Into the worker's copy, before it is armed there
        self.by_a_worker(lambda: setattr(self.box, "Length", 45))
        self.doc.openTransaction("Change")
        killer.Armed = True
        self.note.Text = ["NEW", "LINES"]
        self.box.Length = 60
        self.doc.commitTransaction()
        _DiesInANote.drawn = 0
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120))
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Crashed"], ["Note"], info)
        self.assertIn("crashed a worker process", self.note.getStatusString())
        self.doc.recompute()
        self.assertEqual(_DiesInANote.drawn, 0)
        self.assertIn("Invalid", self.note.State)
        # The rest is made
        self.assertEqual(self.width.Nominal.Value, 60)
        self.assertAlmostEqual(self.width.Presentation.BoundBox.XMax, 60, places=6)

    @staticmethod
    def _stop_watching():
        if _DiesInANote.watching:
            App.removeDocumentObserver(_DiesInANote.watching)
            _DiesInANote.watching = None

    def test_undone_it_is_as_it_was(self):
        was = self.shown()
        self.by_a_worker(lambda: setattr(self.box, "Length", 60))
        now = self.shown()
        self.doc.undo()
        self.assertEqual(self.shown(), was)
        self.doc.redo()
        self.assertEqual(self.shown(), now)


class TestQuery(Base):
    """What applies to a face (docs/GDandT.md sec 6.5; upstream's query)"""

    def setUp(self):
        super().setUp()
        self.a = self.add("Datum", "DatumA", Letter="A", Feature=self.feature(BOTTOM))
        self.b = self.add("Datum", "DatumB", Letter="B", Feature=self.feature(LEFT))
        self.flat = self.add("GeometricTolerance", "Flatness", Characteristic="Flatness",
                             Feature=self.feature(TOP), Value=0.05)
        drf = self.add("DatumReferenceFrame", "DRF", Compartments=["A", "B"])
        self.pos = self.add("GeometricTolerance", "Position", Characteristic="Position",
                            Feature=self.feature(HOLE, kind="Axis"), Value=0.1,
                            ZoneShape="Diameter", DatumSystem=drf)
        self.width = self.add("Dimension", "Width", Type="Width",
                              Features=[self.feature(LEFT, RIGHT)])
        self.recompute()

    def query(self, point):
        return [(c.Name, how) for c, how in PMI.query(self.solid, face_at(self.solid.Shape, point))]

    def test_what_is_on_a_face(self):
        self.assertEqual(self.query(TOP), [("Flatness", "on")])
        self.assertEqual(self.query(HOLE), [("Position", "on")])
        self.assertEqual(self.query(BACK), [])

    def test_a_datum_face_lists_what_cites_it(self):
        self.assertEqual(self.query(BOTTOM), [("DatumA", "on"), ("Position", "datum A")])
        self.assertEqual(self.query(LEFT),
                         [("DatumB", "on"), ("Width", "on"), ("Position", "datum B")])
        # Each once: a dimension on two faces, asked of the other
        self.assertEqual(self.query(RIGHT), [("Width", "on")])

    def test_a_pick_on_the_body(self):
        # As a click gives it: the Body's tip feature and its face
        sub = "%s.%s" % (self.hole.Name, face_at(self.hole.Shape, TOP))
        self.assertEqual([(c.Name, how) for c, how in PMI.query(self.body, sub)],
                         [("Flatness", "on")])
        self.assertEqual(PMI.query(self.body, "%s.Edge1" % self.hole.Name), [])
        with self.assertRaises(ValueError):
            PMI.query(self.body, "%s.Edge9999" % self.hole.Name)

    def all_over(self):
        """A profile all over the part, as NIST's general profile"""
        whole = PMI.feature(self.set, self.solid, [], "WholePart")
        drf = self.add("DatumReferenceFrame", "DRFA", Compartments=["A"])
        gt = self.add("GeometricTolerance", "Profile", Characteristic="ProfileOfSurface",
                      Value=0.5, Feature=whole, DatumSystem=drf)
        self.recompute()
        return gt

    def test_a_tolerance_all_over_applies_to_every_face(self):
        self.all_over()
        self.assertEqual(self.query(BACK), [("Profile", "all over")])
        self.assertEqual(self.query(TOP), [("Flatness", "on"), ("Profile", "all over")])
        # Listed once, as all over, though it also cites the datum on it
        self.assertEqual(self.query(BOTTOM), [("DatumA", "on"), ("Profile", "all over"),
                                              ("Position", "datum A")])

    def coverage(self):
        out = {}
        for solid, face, how in PMI.coverage(self.set):
            self.assertEqual(solid, self.solid)
            out[face] = how
        self.assertEqual(len(out), len(self.solid.Shape.Faces))
        return out

    def at(self, point):
        return face_at(self.solid.Shape, point)

    def test_coverage(self):
        """Faces no annotation is on (docs/GDandT.md sec 8): the front and the
        back -- a datum cited is not its face toleranced"""
        cov = self.coverage()
        none = sorted(f for f, how in cov.items() if how == "None")
        self.assertEqual(none, sorted([self.at(FRONT), self.at(BACK)]))
        for p in (TOP, BOTTOM, LEFT, RIGHT, HOLE):
            self.assertEqual(cov[self.at(p)], "Annotated", p)

    def test_coverage_of_the_general_tolerance(self):
        self.set.GeneralTolerance = "ISO 2768-mK"
        self.recompute()
        cov = self.coverage()
        self.assertEqual(sorted(f for f, how in cov.items() if how == "General"),
                         sorted([self.at(FRONT), self.at(BACK)]))
        self.assertNotIn("None", cov.values())
        self.set.GeneralTolerance = "  "
        self.recompute()
        self.assertEqual(list(self.coverage().values()).count("None"), 2)

    def test_coverage_all_over(self):
        self.all_over()
        self.assertEqual(set(self.coverage().values()), {"Annotated"})

    def test_coverage_follows_the_faces(self):
        """A face the part gains is not covered; a feature's faces renamed by
        an edit are followed"""
        before = len(self.solid.Shape.Faces)
        # A notch in the back right corner, clear of the points faces are
        # found by
        notch = self.body.newObjectAt("PartDesign::SubtractiveBox", "Notch")
        notch.Length, notch.Width, notch.Height = 5, 5, 10
        notch.Placement = App.Placement(V(35, 15, 0), App.Rotation())
        self.recompute()
        self.assertGreater(len(self.solid.Shape.Faces), before)
        cov = self.coverage()
        for p in (TOP, BOTTOM, LEFT, RIGHT, HOLE):
            self.assertEqual(cov[self.at(p)], "Annotated", p)
        self.assertEqual(list(cov.values()).count("Annotated"), 5)


class TestApi(Base):
    """What the commands call (docs/GDandT.md sec 3, 4)"""

    def test_a_pick_on_the_tip_becomes_a_solid_reference(self):
        # A pick lands on the Body's tip feature, through the Body
        name = face_at(self.hole.Shape, TOP)
        solid, face = PMI.solidReference(self.body, "%s.%s" % (self.hole.Name, name))
        self.assertEqual(solid, self.solid)
        self.assertEqual(face, face_at(self.solid.Shape, TOP))
        # Picked on the solid body itself
        solid, face = PMI.solidReference(self.solid, face_at(self.solid.Shape, LEFT))
        self.assertEqual(face, face_at(self.solid.Shape, LEFT))
        # An edge or a vertex too (sec 10.14); not what is not there
        for kind in ("Edge", "Vertex"):
            solid, sub = PMI.solidReference(self.body, "%s.%s1" % (self.hole.Name, kind))
            self.assertEqual(solid, self.solid)
            self.assertTrue(sub.startswith(kind), sub)
        with self.assertRaises(ValueError):
            PMI.solidReference(self.body, "%s.Edge9999" % self.hole.Name)

    def test_a_pick_on_a_moved_body(self):
        self.body.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 30))
        self.recompute()
        name = face_at(self.hole.Shape, TOP)
        solid, face = PMI.solidReference(self.body, "%s.%s" % (self.hole.Name, name))
        self.assertEqual((solid, face), (self.solid, face_at(self.solid.Shape, TOP)))

    def test_a_callout_is_stacked_under_the_last_on_its_feature(self):
        hole = self.feature(HOLE)
        pos = self.add("GeometricTolerance", "Pos", Characteristic="Position", Feature=hole,
                       ZoneShape="Diameter", Value=0.1)
        self.assertIsNone(PMI.stackUnder(pos))
        dia = self.add("Dimension", "Dia", Type="Diameter", Features=[hole])
        self.assertEqual(PMI.stackUnder(dia), pos)
        dia.AttachedTo = pos
        note = self.add("Note", "Note", Text=["THRU"], Feature=hole)
        self.assertEqual(PMI.stackUnder(note), dia)
        # Not a width or a distance: they have their own lines
        left = self.feature(LEFT)
        flat = self.add("GeometricTolerance", "Flat", Characteristic="Flatness", Feature=left,
                        Value=0.05)
        dist = self.add("Dimension", "Dist", Type="Distance", Features=[left, hole])
        self.assertIsNone(PMI.stackUnder(dist))
        self.assertIsNone(PMI.stackUnder(flat))
        with self.assertRaises(TypeError):
            PMI.stackUnder(hole)

    def test_the_set_is_found_or_made(self):
        self.assertEqual(PMI.getSet(self.body), self.set)
        self.assertEqual(PMI.getSet(self.solid), self.set)
        body = self.doc.addObject("PartDesign::Body", "Body2")
        body.newObjectAt("PartDesign::AdditiveBox", "Box2")
        self.doc.recompute()
        self.assertIsNone(PMI.getSet(body, False))
        made = PMI.getSet(body)
        self.assertIn(made, body.Group)
        self.assertEqual(made.Part, body)
        self.doc.recompute()
        self.assertEqual(len(body.SolidBodies), 1)
        plain = self.doc.addObject("Part::Box", "Plain")
        beside = PMI.getSet(plain)
        self.assertEqual(beside.Part, plain)

    def test_features_are_shared(self):
        name = face_at(self.solid.Shape, TOP)
        a = PMI.feature(self.set, self.solid, [name])
        b = PMI.feature(self.set, self.solid, [name])
        self.assertEqual(a, b)
        axis = PMI.feature(self.set, self.solid, [face_at(self.solid.Shape, HOLE)], "Axis")
        self.assertEqual(axis.Kind, "Axis")

    def test_datum_letters_go_on(self):
        self.assertEqual(PMI.nextDatumLetter(self.set, self.solid), "A")
        for letter in "ABCDEFGH":
            self.add("Datum", "D" + letter, Letter=letter, Feature=self.feature(BOTTOM))
        self.set.Standard = "ASME Y14.5-2018"
        self.assertEqual(PMI.nextDatumLetter(self.set, self.solid), "J")
        self.set.Standard = "ISO GPS"
        self.assertEqual(PMI.nextDatumLetter(self.set, self.solid), "I")


class TestAdvisor(Base):
    """What the panel offers for a feature (the tolerancing advisor)"""

    def test_a_plane(self):
        top = self.feature(TOP)
        self.recompute()
        advice = PMI.advise(top)
        self.assertEqual(advice["characteristics"][0], "Flatness")
        self.assertNotIn("Cylindricity", advice["characteristics"])
        flat = PMI.advise(top, "Flatness")
        self.assertEqual(flat["zoneShapes"], ["None"])
        self.assertFalse(flat["materialCondition"])
        self.assertEqual(flat["datums"], -1)

    def test_a_hole(self):
        hole = self.feature(HOLE, kind="Axis")
        self.recompute()
        advice = PMI.advise(hole, "Position")
        self.assertEqual(advice["characteristics"][0], "Position")
        self.assertIn("Cylindricity", advice["characteristics"])
        self.assertEqual(advice["zoneShapes"][0], "Diameter")
        self.assertTrue(advice["materialCondition"])
        self.assertEqual(advice["datums"], 0)
        self.assertEqual(PMI.advise(hole, "Perpendicularity")["datums"], 1)

    def test_a_width(self):
        width = self.feature(LEFT, RIGHT)
        self.recompute()
        advice = PMI.advise(width)
        self.assertIn("Symmetry", advice["characteristics"])
        self.assertTrue(PMI.advise(width, "Position")["materialCondition"])

    def test_every_advised_choice_passes_the_check(self):
        # What the advisor offers, the check takes -- with the frame it asks for
        for letter, point in (("A", BOTTOM), ("B", LEFT), ("C", FRONT)):
            self.add("Datum", "D" + letter, Letter=letter, Feature=self.feature(point))
        drf = PMI.frame(self.set, ["A", "B", "C"])
        self.assertEqual(PMI.frame(self.set, ["A", "B", "C"]), drf)
        for feat in (self.feature(TOP), self.feature(HOLE, kind="Axis"), self.feature(LEFT, RIGHT)):
            self.recompute()
            for c in PMI.advise(feat)["characteristics"]:
                advice = PMI.advise(feat, c)
                gt = self.add("GeometricTolerance", "GT", Characteristic=c, Feature=feat,
                              Value=0.1, ZoneShape=advice["zoneShapes"][0])
                if advice["datums"] >= 0:
                    gt.DatumSystem = drf
                self.doc.recompute()
                errors = self.issues(gt, "Error")
                self.assertEqual(errors, [], "%s on %s: %s" % (c, feat.References, errors))
                self.doc.removeObject(gt.Name)


class TestDatumLetter(Base):
    """A datum's letter changed: what cites the datum goes on citing it, by the
    new letter"""

    def setUp(self):
        super().setUp()
        self.doc.UndoMode = 1
        self.a = self.datum("A", BOTTOM)
        self.b = self.datum("B", LEFT)
        self.flat = self.cite(TOP, "A(M)", "B")
        self.square = self.cite(RIGHT, "A-B")
        self.recompute()

    def datum(self, letter, point, solid=None):
        return self.add("Datum", "Datum" + letter, Letter=letter,
                        Feature=self.feature(point, solid=solid))

    def cite(self, point, *compartments, solid=None):
        frame = PMI.frame(self.set, list(compartments))
        return self.add("GeometricTolerance", "GT", Characteristic="Position", Value=0.05,
                        Feature=self.feature(point, solid=solid), DatumSystem=frame)

    def letter(self, datum, letter):
        """The letter changed as one undo step"""
        self.doc.openTransaction("Letter")
        datum.Letter = letter
        self.doc.recompute()
        self.doc.commitTransaction()

    def cited(self, *tolerances):
        return [list(gt.DatumSystem.Compartments) for gt in tolerances]

    def undefined(self):
        return sorted({o.Name for o, _, m in PMI.check(self.set) if "is not defined" in m})

    def second(self):
        """Another solid in the Body, with a datum A of its own"""
        other = self.doc.addObject("PartDesign::AdditiveBox", "Other")
        self.body.addObject(other)
        other.Placement = App.Placement(V(100, 0, 0), App.Rotation())
        other.NewSolid = True
        self.recompute()
        return [s for s in self.body.SolidBodies if s != self.solid][0]

    def test_the_tolerances_follow(self):
        drawn = self.flat.Presentation.hashCode()
        self.letter(self.a, "C")
        self.assertEqual(self.cited(self.flat, self.square), [["C(M)", "B"], ["C-B"]])
        self.assertEqual(self.undefined(), [])
        self.assertNotEqual(self.flat.Presentation.hashCode(), drawn, "not drawn again")
        self.assertEqual(self.doc.UndoCount, 1)
        self.doc.undo()
        self.assertEqual(self.a.Letter, "A")
        self.assertEqual(self.cited(self.flat, self.square), [["A(M)", "B"], ["A-B"]])
        self.doc.redo()
        self.assertEqual(self.a.Letter, "C")
        self.assertEqual(self.cited(self.flat, self.square), [["C(M)", "B"], ["C-B"]])
        # After an undo the next change starts from the letter it has again
        self.doc.undo()
        self.letter(self.a, "D")
        self.assertEqual(self.cited(self.flat, self.square), [["D(M)", "B"], ["D-B"]])

    def test_those_of_another_solid_do_not(self):
        second = self.second()
        theirs = self.datum("A", V(105, 5, 0), solid=second)
        # The same compartments: one frame object for both solids
        alone = self.cite(BACK, "A")
        other = self.cite(V(105, 5, 10), "A", solid=second)
        self.recompute()
        self.assertEqual(alone.DatumSystem, other.DatumSystem)
        self.letter(self.a, "C")
        self.assertEqual(self.cited(alone, other), [["C"], ["A"]])
        self.assertEqual(self.undefined(), [])
        self.letter(theirs, "D")
        self.assertEqual(self.cited(alone, other), [["C"], ["D"]])
        self.doc.undo()
        self.doc.undo()
        self.assertEqual(self.cited(alone, other), [["A"], ["A"]])
        self.assertEqual(alone.DatumSystem, other.DatumSystem)

    def test_a_letter_that_can_not_stand_is_waited_out(self):
        """In use, or no datum letter: the tolerances keep what they cite, and
        follow to the letter that can stand"""
        for between in ("B", "c", ""):
            with self.subTest(between):
                self.letter(self.a, between)
                self.assertEqual(self.cited(self.flat, self.square), [["A(M)", "B"], ["A-B"]])
                self.letter(self.a, "C")
                self.assertEqual(self.cited(self.flat, self.square), [["C(M)", "B"], ["C-B"]])
                self.letter(self.a, "A")
                self.assertEqual(self.cited(self.flat, self.square), [["A(M)", "B"], ["A-B"]])

    def test_two_letters_changed_over(self):
        self.a.Letter = "B"
        self.b.Letter = "A"
        self.recompute()
        self.assertEqual(self.cited(self.flat, self.square), [["B(M)", "A"], ["B-A"]])

    def test_one_of_two_of_a_letter(self):
        """Two datums A, a mistake; one of them made C: nobody can tell which a
        tolerance meant, and it goes on citing the A there is"""
        twice = self.datum("A", FRONT)
        self.letter(twice, "C")
        self.assertEqual(self.cited(self.flat, self.square), [["A(M)", "B"], ["A-B"]])

    def test_a_new_datum_takes_nothing_along(self):
        """A datum just added has the letter A until it is given its own"""
        self.doc.removeObject(self.a.Name)
        self.datum("C", FRONT)
        self.recompute()
        self.assertEqual(self.cited(self.flat, self.square), [["A(M)", "B"], ["A-B"]])

    def test_opened_again_nothing_moves(self):
        self.doc.removeObject(self.b.Name)
        self.recompute()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "letters.FCStd")
        names = [self.flat.Name, self.square.Name]
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.set = self.doc.getObject("PMI")
        flat, square = (self.doc.getObject(n) for n in names)
        self.assertEqual(self.cited(flat, square), [["A(M)", "B"], ["A-B"]])
        self.doc.getObject("DatumA").Letter = "C"
        self.assertEqual(self.cited(flat, square), [["C(M)", "B"], ["C-B"]])

    def test_a_file_s_own_drawing_gives_way(self):
        """A STEP file's tolerance is drawn as the file drew it, letters and
        all: not with another letter"""
        self.flat.ImportedGraphic = Part.makeLine(V(0, 0, 20), V(10, 0, 20))
        self.flat.UseImported = True
        self.recompute()
        self.assertTrue(self.flat.UseImported)
        self.letter(self.a, "C")
        self.assertFalse(self.flat.UseImported)
        self.doc.undo()
        self.assertTrue(self.flat.UseImported)

    def test_the_check_names_the_tolerance(self):
        """Not the reference frame, which nobody sees; the frame only where no
        tolerance has it"""
        self.doc.removeObject(self.b.Name)
        self.doc.recompute()
        self.assertEqual(self.undefined(), sorted([self.flat.Name, self.square.Name]))
        self.assertEqual([m for m in self.issues(self.flat, "Error")],
                         ["datum B is not defined"])
        frame = self.flat.DatumSystem
        self.flat.DatumSystem = None
        self.assertEqual(self.undefined(), sorted([frame.Name, self.square.Name]))


class TestDimensionOn(Base):
    """What a dimension on some elements can be, and one put on others, more or
    fewer of them, as the panel does it"""

    def setUp(self):
        super().setUp()
        for x in (8, 32):
            more = self.doc.addObject("PartDesign::SubtractiveCylinder", "Hole")
            self.body.addObject(more)
            more.Radius, more.Height = 3, 10
            more.Placement = App.Placement(V(x, 10, 0), App.Rotation())
        self.recompute()
        self.solid = self.body.SolidBodies[0]
        self.holes = [self.face(V(x + 3, 10, 5)) for x in (20, 8, 32)]

    def face(self, point):
        return face_at(self.solid.Shape, point)

    def edge(self, points):
        return edge_at(self.solid.Shape, *points)

    def kinds(self, *subs):
        names, why = PMI.dimensionsOn(self.solid, list(subs))
        self.assertEqual(bool(names), not why, (names, why))
        return names

    def dimension(self, *subs, **props):
        dim = self.add("Dimension", "Dim", **props)
        self.assertEqual(PMI.putOn(dim, self.solid, list(subs)), (True, ""))
        self.recompute()
        return dim

    def test_what_fits_the_first_is_what_the_command_makes(self):
        front, top, left, right = (self.face(p) for p in (FRONT, V(5, 2, 10), LEFT, RIGHT))
        for subs, wanted in (
            (self.holes[:1], ["Diameter", "Radius"]),
            (self.holes, ["Diameter", "Radius"]),
            (self.holes[:2], ["Distance", "Diameter", "Radius"]),
            ([left, right], ["Width", "Distance"]),
            ([front, top], ["Angle"]),
            ([left, self.holes[0]], ["Distance"]),
            ([self.edge(TOP_FRONT)], ["CurveLength"]),
            ([self.edge(RIM)], ["Diameter", "Radius", "CurveLength"]),
        ):
            with self.subTest(subs):
                self.assertEqual(self.kinds(*subs), wanted)
        for subs in ([top], [front, top, left], [vertex_at(self.solid.Shape, CORNER)]):
            with self.subTest(subs):
                self.assertEqual(self.kinds(*subs), [])

    def test_each_that_fits_can_be_had(self):
        for subs in (self.holes[:1], self.holes, self.holes[:2],
                     [self.face(LEFT), self.face(RIGHT)], [self.edge(RIM)]):
            for name in self.kinds(*subs):
                with self.subTest((subs, name)):
                    dim = self.add("Dimension", "Dim")
                    self.assertEqual(PMI.putOn(dim, self.solid, subs, name), (True, ""))
                    self.recompute()
                    self.assertEqual((dim.Type, dim.Condition), (name, "Ok"),
                                     dim.ConditionMessage)
                    self.assertGreater(dim.Nominal.Value, 0)

    def test_more_and_fewer(self):
        dim = self.dimension(self.holes[0], Upper=0.1, Lower=-0.05, TextHeight=3)
        self.assertEqual((dim.Type, dim.Nominal.Value), ("Diameter", 6))
        self.assertEqual(PMI.putOn(dim, self.solid, self.holes), (True, ""))
        self.recompute()
        self.assertEqual(dim.Type, "Diameter")
        self.assertTrue(dim.EquivalentText.startswith("3X"), dim.EquivalentText)
        self.assertEqual((dim.Upper.Value, dim.Lower.Value, dim.TextHeight.Value),
                         (0.1, -0.05, 3))
        # Of two holes what it is stays, though a new one would be a distance
        self.assertEqual(PMI.putOn(dim, self.solid, self.holes[:2]), (True, ""))
        self.recompute()
        self.assertEqual(dim.Type, "Diameter")
        self.assertTrue(dim.EquivalentText.startswith("2X"), dim.EquivalentText)
        self.assertEqual(PMI.putOn(dim, self.solid, self.holes[:2], "Distance"), (True, ""))
        self.recompute()
        self.assertEqual(dim.Type, "Distance")
        self.assertAlmostEqual(dim.Nominal.Value, 12, 6)
        self.assertEqual(dim.Upper.Value, 0.1)
        # From two sides to one: nothing of the second is left
        self.assertEqual(PMI.putOn(dim, self.solid, self.holes[:1]), (True, ""))
        self.recompute()
        self.assertEqual(dim.Type, "Diameter")
        self.assertFalse(dim.SecondReferences)

    def test_to_an_angle_the_deviations_go(self):
        dim = self.dimension(self.face(LEFT), self.face(RIGHT), Upper=0.1, Lower=-0.1)
        self.assertEqual(dim.Type, "Width")
        front, top = self.face(FRONT), self.face(V(5, 2, 10))
        self.assertEqual(PMI.putOn(dim, self.solid, [front, top]), (True, ""))
        self.recompute()
        self.assertEqual((dim.Type, dim.Nominal.Value), ("Angle", 90))
        self.assertEqual((dim.Upper.Value, dim.Lower.Value), (0, 0))

    def test_what_does_not_fit_changes_nothing(self):
        dim = self.dimension(self.holes[0], Upper=0.1)
        before = (dim.Type, dim.References, dim.Upper.Value, dim.Plane)
        for subs, name in (([self.face(V(5, 2, 10))], ""), ([], ""),
                           (self.holes[:1], "Width")):
            with self.subTest((subs, name)):
                done, why = PMI.putOn(dim, self.solid, subs, name)
                self.assertFalse(done)
                self.assertTrue(why)
                self.assertEqual((dim.Type, dim.References, dim.Upper.Value, dim.Plane), before)


class TestUndone(unittest.TestCase):
    """A change of the part undone, and redone: what refers to it has the
    geometry the part has, for whatever is edited next"""

    def test_a_dimension_edited_after(self):
        """A width of 40, the part widened to 55 and that undone; then a tolerance:
        it said 55 on a part of 40. The same undone and redone"""
        for back, value in ((("undo",), 40.0), (("undo", "redo"), 55.0)):
            with self.subTest(back):
                doc = App.newDocument("PMIUndone")
                self.addCleanup(App.closeDocument, doc.Name)
                doc.UndoMode = 1
                box = doc.addObject("Part::Feature", "Box")
                box.Shape = Part.makeBox(40, 20, 10)
                pset = doc.addObject("PMI::AnnotationSet", "PMI")
                pset.Part = box
                sides = doc.addObject("PMI::TolerancedFeature", "Sides")
                pset.addObject(sides)
                sides.References = [(box, [face_at(box.Shape, V(0, 10, 5)),
                                           face_at(box.Shape, V(40, 10, 5))])]
                dim = doc.addObject("PMI::Dimension", "Long")
                pset.addObject(dim)
                dim.Type, dim.Features = "Width", [sides]
                doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, 40.0)
                doc.openTransaction("Wider")
                box.Shape = Part.makeBox(55, 20, 10)
                doc.recompute()
                doc.commitTransaction()
                self.assertAlmostEqual(dim.Nominal.Value, 55.0)
                for step in back:
                    getattr(doc, step)()
                self.assertNotIn("Touched", sides.State)
                self.assertAlmostEqual(box.Shape.BoundBox.XLength, value)
                dim.Upper = 0.1
                doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, value)


class TestPlacesPutBack(unittest.TestCase):
    """A step that touches the automatic callouts of a set, undone, redone or
    cancelled: they stand where they stood, and a recompute moves none. Where
    the step did not place them again none waits for one either (register 1489);
    where it did, they are left as its recompute found them: touched"""

    def setUp(self):
        self.doc = App.newDocument("PMIPutBack")
        self.addCleanup(App.closeDocument, self.doc.Name)
        self.doc.UndoMode = 1
        self.box = self.doc.addObject("Part::Box", "Box")
        self.box.Length, self.box.Width, self.box.Height = 60, 40, 20
        self.set = self.doc.addObject("PMI::AnnotationSet", "PMI")
        self.set.Part = self.box
        for i in range(3):
            self.note("Note%d" % i)
        self.doc.recompute()
        self.doc.clearUndos()

    def note(self, name):
        note = self.doc.addObject("PMI::Note", name)
        self.set.addObject(note)
        note.Text = [name]
        note.References = [(self.box, ("Face6",))]
        return note

    def places(self):
        return {o.Name: App.Placement(o.Plane) for o in self.set.Group}

    def touched(self):
        return [o.Name for o in self.set.Group if "Touched" in o.State]

    def assertSettled(self, places):
        """They stand there, and a recompute moves none"""
        for _ in range(2):
            now = self.places()
            self.assertEqual(sorted(now), sorted(places))
            for name, place in places.items():
                self.assertTrue(now[name].isSame(place, 1e-7), name)
                self.doc.getObject(name).touch()
            self.doc.recompute()

    def step(self, change, inside):
        """The change as one step, recomputed in it or after it; the places before and after"""
        before = self.places()
        self.doc.openTransaction("Change")
        change()
        if inside:
            self.doc.recompute()
        self.doc.commitTransaction()
        self.doc.recompute()
        return before, self.places()

    def test_undone_and_redone(self):
        def move():
            self.doc.Note0.Plane = App.Placement(V(200, 200, 50), App.Rotation())

        for what, change, moves in (
            ("one made", lambda: self.note("More"), False),
            ("one deleted", lambda: self.doc.removeObject("Note0"), True),
            ("one moved away", move, True),
        ):
            for inside in (True, False):
                with self.subTest(what, recomputed="in the step" if inside else "after it"):
                    before, after = self.step(change, inside)
                    same = after["Note2"].isSame(before["Note2"], 1e-7)
                    self.assertEqual(same, not moves)  # the instrument
                    self.doc.undo()
                    if not moves:
                        self.assertEqual(self.touched(), [])
                    self.assertSettled(before)
                    self.doc.clearUndos()

    def test_cancelled(self):
        before = self.places()
        self.doc.openTransaction("Never")
        self.note("More")
        self.doc.recompute()
        self.doc.abortTransaction()
        self.assertEqual(self.touched(), [])
        self.assertSettled(before)
        self.doc.openTransaction("Never")
        self.doc.removeObject("Note0")
        self.doc.recompute()
        self.assertFalse(self.places()["Note2"].isSame(before["Note2"], 1e-7))
        self.doc.abortTransaction()
        self.assertSettled(before)

    def test_redone(self):
        for change in (lambda: self.note("More"), lambda: self.doc.removeObject("Note0")):
            _before, after = self.step(change, True)
            self.doc.undo()
            self.doc.redo()
            self.assertEqual(self.touched(), [])
            self.assertSettled(after)

    def test_deleted_by_hand_frees_its_slot(self):
        self.doc.removeObject("Note0")
        self.assertEqual(self.touched(), ["Note1", "Note2"])


class TestAngleSide(unittest.TestCase):
    """Register 887: two faces are at an angle and at its supplement. A dimension
    keeps to the one it measures when the model changes, across 90 too: a file's
    120, the corner changed to 118, said 62"""

    def setUp(self):
        self.doc = App.newDocument("PMIAngleSide")
        self.addCleanup(self.close)

    def close(self):
        for name in list(App.listDocuments()):
            App.closeDocument(name)

    def corner(self, degrees):
        """A plate with a corner of \a degrees between its lower side and its left"""
        a = math.radians(degrees)
        pts = [V(0, 0, 0), V(80, 0, 0), V(80, 35, 0), V(35 / math.tan(a), 35, 0)]
        return Part.Face(Part.makePolygon(pts + pts[:1])).extrude(V(0, 0, 10))

    def angle(self, degrees, given=None, kind="Angle"):
        self.part = self.doc.addObject("Part::Feature", "Part")
        self.part.Shape = self.corner(degrees)
        pset = self.doc.addObject("PMI::AnnotationSet", "PMI")
        pset.Part = self.part
        faces = [face_at(self.part.Shape, V(40, 0, 5)),
                 face_at(self.part.Shape, V(17.5 / math.tan(math.radians(degrees)), 17.5, 5))]
        subs = [[f] for f in faces] if kind == "Angle" else [faces]
        features = []
        for names in subs:
            o = self.doc.addObject("PMI::TolerancedFeature", "Feature")
            pset.addObject(o)
            o.References = [(self.part, names)]
            features.append(o)
        dim = self.dim = self.doc.addObject("PMI::Dimension", "Corner")
        pset.addObject(dim)
        dim.Type = kind
        dim.Features = features
        if given:
            dim.Nominal = given
        self.doc.recompute()
        return dim

    def bent(self, degrees):
        """What it measures with the corner made \a degrees"""
        self.part.Shape = self.corner(degrees)
        self.doc.recompute()
        return round(self.dim.Nominal.Value, 6)

    def test_it_keeps_its_side_across_90(self):
        """From either side, both ways, the angle the faces form or the one beside
        it; a new one takes the one they form (885), one a file gives a value that
        one"""
        corners = (118, 100, 90, 80, 60, 89, 91, 120)
        for start, given, side in ((60, None, "Formed"), (120, None, "Formed"),
                                   (120, 60, "Supplement"), (120, 120, "Formed"),
                                   (60, 120, "Supplement"), (90, None, "Formed")):
            for kind in ("Angle", "AngularSize"):
                with self.subTest((start, given, kind)):
                    dim = self.angle(start, given, kind)
                    self.assertAlmostEqual(dim.Nominal.Value, given or start, places=6)
                    self.assertEqual(dim.AngleSide, side)
                    want = [c if side == "Formed" else 180 - c for c in corners]
                    self.assertEqual([self.bent(c) for c in corners], want)
                    self.assertEqual(dim.AngleSide, side)

    def older(self):
        """The document saved, as a version without AngleSide has it, and opened"""
        import re
        import zipfile

        import ArchiveMembers

        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        new, old = os.path.join(folder, "new.FCStd"), os.path.join(folder, "old.FCStd")
        self.doc.saveAs(new)
        with zipfile.ZipFile(new) as a, zipfile.ZipFile(old, "w") as b:
            for name in a.namelist():
                data = ArchiveMembers.read(a, name)
                if name == "Document.xml":
                    text = data.decode("utf-8")
                    text, n = re.subn(r'<Property name="AngleSide".*?</Property>', "", text,
                                      flags=re.S)
                    self.assertEqual(n, 1)
                    # One property less in the one block that had it
                    at = text.index('<Property name="Nominal"')
                    head = text.rindex("<Properties Count=", 0, at)
                    count = int(re.match(r'<Properties Count="(\d+)"', text[head:]).group(1))
                    text = text[:head] + text[head:].replace(
                        'Count="%d"' % count, 'Count="%d"' % (count - 1), 1)
                    data = text.encode("utf-8")
                b.writestr(name, data)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(old)
        self.part, self.dim = self.doc.getObject("Part"), self.doc.getObject("Corner")

    def test_an_older_file_keeps_its_value(self):
        """Opened, its dimension takes the side of the value it has, before the
        model changes: nothing in it changes, nor is it touched, and it follows
        from there"""
        for start, given in ((120, 120), (120, 60), (60, None), (60, 120), (100, 100)):
            self.close()
            self.doc = App.newDocument("PMIAngleSide")
            with self.subTest((start, given)):
                has = round(self.angle(start, given).Nominal.Value, 6)
                self.older()
                self.assertEqual(round(self.dim.Nominal.Value, 6), has)
                self.assertNotIn("Touched", self.dim.State)
                formed = has == start
                self.assertEqual(self.dim.AngleSide, "Formed" if formed else "Supplement")
                self.dim.touch()
                self.doc.recompute()
                self.assertEqual(round(self.dim.Nominal.Value, 6), has)
                self.assertEqual(self.bent(80), 80 if formed else 100)

    def test_other_sides_are_taken_anew(self):
        """Undone, the side is what it was; its features changed, a new one's"""
        dim = self.angle(120, 120)
        self.doc.UndoMode = 1
        self.doc.openTransaction("Corner")
        self.assertEqual(self.bent(80), 80)
        self.doc.commitTransaction()
        self.doc.undo()
        self.assertEqual((dim.AngleSide, round(dim.Nominal.Value, 6)), ("Formed", 120))
        self.doc.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 120, places=6)
        dim.AngleSide = "Supplement"
        self.doc.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 60, places=6)
        dim.Features = dim.Features[::-1]
        self.doc.recompute()
        self.assertEqual((dim.AngleSide, round(dim.Nominal.Value, 6)), ("Formed", 120))
        dim.Type = "Distance"
        self.assertEqual(dim.AngleSide, "Not set")

    def test_an_axis_and_a_face(self):
        """An angle to an axis: the smaller, or the file's bigger one, kept"""
        def tilted(degrees):
            a = math.radians(degrees)
            return Part.makeCylinder(5, 40, V(20, 20, 0), V(math.cos(a), 0, math.sin(a)))

        for given, want in ((None, (60, 50)), (120, (120, 130))):
            with self.subTest(given):
                box = self.doc.addObject("Part::Feature", "Box")
                box.Shape = Part.makeBox(40, 40, 10)
                pin = self.doc.addObject("Part::Feature", "Pin")
                pin.Shape = tilted(60)
                features = []
                round_face = next("Face%d" % (i + 1) for i, f in enumerate(pin.Shape.Faces)
                                  if isinstance(f.Surface, Part.Cylinder))
                for part, sub in ((box, face_at(box.Shape, V(5, 5, 10))), (pin, round_face)):
                    o = self.doc.addObject("PMI::TolerancedFeature", "Feature")
                    o.References = [(part, [sub])]
                    features.append(o)
                dim = self.doc.addObject("PMI::Dimension", "Tilt")
                dim.Type, dim.Features = "Angle", features
                if given:
                    dim.Nominal = given
                self.doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, want[0], places=6)
                pin.Shape = tilted(50)
                self.doc.recompute()
                self.assertAlmostEqual(dim.Nominal.Value, want[1], places=6)


class TestFormedAngle(unittest.TestCase):
    """Register 885: a new angle is the one its two faces form, 120 at a blunt
    corner, 60 in a V groove, told from which way they look out of the part; and
    3D draws its arc on that side"""

    def setUp(self):
        self.doc = App.newDocument("PMIFormed")
        self.addCleanup(App.closeDocument, self.doc.Name)

    def profile(self, points, depth=10):
        """A part of the outline \a points, seen from the top"""
        pts = [V(x, y, 0) for x, y in points]
        return Part.Face(Part.makePolygon(pts + pts[:1])).extrude(V(0, 0, depth))

    def angle(self, shape, at1, at2, kind="Part::Feature"):
        """The angle of the faces at two places of the outline, half way up"""
        part = self.doc.addObject(kind, "Part")
        part.Shape = shape
        pset = self.doc.addObject("PMI::AnnotationSet", "PMI")
        pset.Part = part
        features = []
        for at in (at1, at2):
            o = self.doc.addObject("PMI::TolerancedFeature", "Feature")
            pset.addObject(o)
            o.References = [(part, [face_at(shape, V(at[0], at[1], 5))])]
            features.append(o)
        dim = self.doc.addObject("PMI::Dimension", "Angle")
        pset.addObject(dim)
        dim.Type, dim.Features, dim.TextHeight = "Angle", features, 2.0
        self.doc.recompute()
        self.assertEqual(dim.Condition, "Ok", dim.ConditionMessage)
        return dim

    def corner(self, degrees):
        a = math.radians(degrees)
        return self.angle(self.profile([(0, 0), (80, 0), (80, 35), (35 / math.tan(a), 35)]),
                          (40, 0), (17.5 / math.tan(a), 17.5))

    def groove(self, degrees, floor=0.0):
        """A groove of \a degrees in the upper side of a plate, 15 deep"""
        w = 15 * math.tan(math.radians(degrees / 2))
        f = floor / 2
        pts = [(0, 0), (100, 0), (100, 40), (50 + f + w, 40), (50 + f, 25)]
        pts += [(50 - f, 25)] if floor else []
        pts += [(50 - f - w, 40), (0, 40)]
        return self.angle(self.profile(pts), (50 + f + w / 2, 32.5), (50 - f - w / 2, 32.5))

    def arc(self, dim, apex):
        """The dimension's arc, drawn as short lines through as many points: (radius,
        its sweep in degrees, the directions of its ends and of its middle from the
        apex)"""
        at = dim.Plane.Base
        c = V(apex[0], apex[1], at.z)
        r = (at - c).Length
        found = {}
        for e in dim.Presentation.Edges:
            a, b = (v.Point - c for v in (e.Vertexes[0], e.Vertexes[-1]))
            if abs(a.Length - r) < 1e-5 and abs(b.Length - r) < 1e-5 \
                    and abs(a.z) < 1e-6 and e.Length > 0.05:
                for p in (a, b):
                    found[round(math.degrees(math.atan2(p.y, p.x)), 5)] = p
        self.assertGreater(len(found), 4, dim.Label)
        ways = sorted(found)
        # The one gap in the ring is where the arc is not
        self.assertLess(max(b - a for a, b in zip(ways, ways[1:])), 25)
        return r, ways[-1] - ways[0], [ways[0], ways[-1]], (ways[0] + ways[-1]) / 2

    def test_corners_and_grooves(self):
        """Sharp and blunt, a groove with a point and with a flat floor, a taper's
        two sides, a blunt corner rounded"""
        for degrees in (30, 60, 90, 120, 150):
            with self.subTest(("corner", degrees)):
                self.assertAlmostEqual(self.corner(degrees).Nominal.Value, degrees, places=6)
        for degrees in (40, 60, 120):
            for floor in (0.0, 10.0):
                with self.subTest(("groove", degrees, floor)):
                    self.assertAlmostEqual(self.groove(degrees, floor).Nominal.Value, degrees,
                                           places=6)
        with self.subTest("taper"):
            t = 80 * math.tan(math.radians(10))
            dim = self.angle(self.profile([(0, 0), (80, 0), (80, 20 + t), (0, 20)]), (40, 0),
                             (40, 20 + t / 2))
            self.assertAlmostEqual(dim.Nominal.Value, 10, places=6)
        with self.subTest("rounded"):
            a = math.radians(120)
            sharp = self.profile([(0, 0), (80, 0), (80, 35), (35 / math.tan(a), 35)])
            edge = next(e for e in sharp.Edges if e.BoundBox.ZLength > 9
                        and e.BoundBox.Center.sub(V(0, 0, 5)).Length < 1e-6)
            dim = self.angle(sharp.makeFillet(5, [edge]), (40, 0),
                             (17.5 / math.tan(a), 17.5))
            self.assertAlmostEqual(dim.Nominal.Value, 120, places=6)

    def test_the_side_is_the_users_to_set(self):
        """Two slopes looking nearly the same way, 30 apart: 150 by the rule; set to
        the side beside, 30, and the model changed it stays there"""
        def slopes(turn):
            return self.profile([(0, 0), (90, 0), (90, 30),
                                 (50, 30 - 40 * math.tan(math.radians(turn))), (50, 5),
                                 (0, 5)])

        dim = self.angle(slopes(30), (25, 5), (70, 30 - 20 * math.tan(math.radians(30))))
        self.assertAlmostEqual(dim.Nominal.Value, 150, places=6)
        self.assertNotIn("ReadOnly", dim.getEditorMode("AngleSide"))
        dim.AngleSide = "Supplement"
        self.doc.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 30, places=6)
        self.doc.getObject("Part").Shape = slopes(20)
        self.doc.recompute()
        self.assertAlmostEqual(dim.Nominal.Value, 20, places=6)

    def test_of_no_solid_the_smaller(self):
        """A loose surface has no outside: the smaller angle, as before"""
        a = math.radians(120)
        shell = self.profile([(0, 0), (80, 0), (80, 35), (35 / math.tan(a), 35)]).Shells[0]
        for shape in (shell, Part.makeShell(shell.reversed().Faces)):
            with self.subTest(shape.ShapeType):
                dim = self.angle(shape, (40, 0), (17.5 / math.tan(a), 17.5))
                self.assertAlmostEqual(dim.Nominal.Value, 60, places=6)

    def test_its_side_taken_is_no_edit(self):
        """One read from a file is drawn as the file draws it, also after it is
        measured and its side taken; the side set by the user, from what it says"""
        dim = self.corner(120)
        dim.AngleSide = "Not set"
        dim.UseImported = True
        self.doc.recompute()
        self.assertEqual((dim.AngleSide, dim.UseImported), ("Formed", True))
        dim.AngleSide = "Supplement"
        self.assertFalse(dim.UseImported)

    def test_the_arc_on_its_side(self):
        """Its arc is about the corner, as wide as its value, between the two faces
        -- or, set beside, between the first and the other one's line beyond the
        corner -- and its value stands between them, in front of the part"""
        for degrees in (60, 120):
            for side in ("Formed", "Supplement"):
                with self.subTest((degrees, side)):
                    dim = self.corner(degrees)
                    dim.AngleSide = side
                    self.doc.recompute()
                    want = degrees if side == "Formed" else 180 - degrees
                    _r, sweep, ends, middle = self.arc(dim, (0, 0))
                    self.assertAlmostEqual(sweep, want, places=4)
                    lines = [0, degrees if side == "Formed" else degrees - 180]
                    for got, line in zip(ends, sorted(lines)):
                        self.assertAlmostEqual(got, line, places=4)
                    self.assertAlmostEqual(middle, sum(lines) / 2, places=4)
                    at = dim.Plane.Base
                    self.assertAlmostEqual(math.degrees(math.atan2(at.y, at.x)), sum(lines) / 2,
                                           places=4)
                    self.assertGreater(at.z, 10)
                    self.assertGreater(dim.Plane.Rotation.multVec(V(0, 0, 1)).z, 1 - 1e-9)

    def test_the_arc_in_a_groove(self):
        """In the groove, in the air, not in the part under it"""
        dim = self.groove(60)
        _r, sweep, ends, middle = self.arc(dim, (50, 25))
        self.assertAlmostEqual(sweep, 60, places=4)
        self.assertAlmostEqual(middle, 90, places=4)
        self.assertEqual([round(e, 4) for e in ends], [60, 120])

    def test_the_arc_goes_where_its_value_is_put(self):
        """The value moved by the user, the arc passes there; turned to a plane the
        angle does not lie in, the value on a leader as before"""
        dim = self.corner(120)
        dim.AutoPlace = False
        dim.Plane = App.Placement(V(20, 40, 12), App.Rotation())
        self.doc.recompute()
        self.assertAlmostEqual(self.arc(dim, (0, 0))[0], math.hypot(20, 40), places=5)
        dim.Plane = App.Placement(V(20, 40, 12), App.Rotation(V(1, 0, 0), 90))
        self.doc.recompute()
        # The number and its leader: nothing about the corner any more
        self.assertFalse([e for e in dim.Presentation.Edges for v in e.Vertexes
                          if abs(V(v.X, v.Y, 0).Length - math.hypot(20, 40)) < 1e-5
                          and abs(v.Z - 12) < 1e-6 and (v.Point - V(20, 40, 12)).Length > 10])

    def test_through_step(self):
        """Written and read again: 120 is 120, on its side"""
        self.through_step(0.5)

    def test_through_step_with_no_tolerance(self):
        """The same without a tolerance. A kernel without the fix of register 894
        writes no file with such an angle at all: its unit is not in it"""
        self.through_step(0.0)

    def test_step_says_which_angle(self):
        """The file says whether the value is the larger or the smaller of the two
        angles (register 893, in the kernel: an older one writes them as equal)"""
        try:
            import Import
        except ImportError:
            self.skipTest("Import is not built")
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for degrees, word in ((90, "EQUAL"), (120, "LARGE"), (60, "SMALL")):
            with self.subTest(degrees):
                dim = self.corner(degrees)
                dim.Upper, dim.Lower = 0.5, -0.5
                self.doc.recompute()
                path = os.path.join(folder, "%d.step" % degrees)
                Import.export([dim.Features[0].References[0][0]], path)
                with open(path) as f:
                    text = "".join(f.read().split())
                got = re.findall(r"=ANGULAR_LOCATION\([^;]*\.([A-Z]+)\.\);", text)
                self.assertEqual(len(got), 1)
                if word != "EQUAL" and got == ["EQUAL"]:
                    self.skipTest("register 893: this OCCT writes no angle's side")
                self.assertEqual(got, [word])

    def through_step(self, tolerance):
        try:
            import Import
        except ImportError:
            self.skipTest("Import is not built")
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for side, value in (("Formed", 120), ("Supplement", 60)):
            with self.subTest(side):
                dim = self.corner(120)
                dim.AngleSide = side
                dim.Upper, dim.Lower = tolerance, -tolerance
                self.doc.recompute()
                path = os.path.join(folder, side + ".step")
                part = self.doc.getObject("PMI").Part if side == "Formed" else \
                    dim.Features[0].References[0][0]
                try:
                    Import.export([part], path)
                except OSError as e:
                    if tolerance or "UnknownReference" not in str(e):
                        raise
                    self.skipTest("register 894: this OCCT cannot write an angle without a "
                                  "tolerance")
                back = App.newDocument("PMIFormedBack")
                self.addCleanup(App.closeDocument, back.Name)
                Import.insert(path, back.Name)
                back.recompute()
                got = [o for o in back.Objects if o.TypeId == "PMI::Dimension"]
                self.assertEqual([(round(d.Nominal.Value, 6), d.AngleSide) for d in got],
                                 [(value, side)])
