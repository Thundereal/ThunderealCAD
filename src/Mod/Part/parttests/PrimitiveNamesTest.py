# SPDX-License-Identifier: LGPL-2.1-or-later

"""The names of a primitive's elements, by what each is to the primitive.

Part::PrimitiveNames: a box, a cylinder and the rest give every face, edge
and vertex a mapped name that says what it is -- `Top`, `Lateral`, `Start` --
so that a reference follows the element when the primitive counts its
elements another way.
"""

import unittest

import FreeCAD as App

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-parttest-")
tearDownModule = _temp.remove


def names(obj, kind):
    shape = obj.Shape
    count = {"Face": len(shape.Faces), "Edge": len(shape.Edges), "Vertex": len(shape.Vertexes)}
    return [shape.getElementMappedName("%s%d" % (kind, i)) for i in range(1, count[kind] + 1)]


def every(obj):
    return names(obj, "Face") + names(obj, "Edge") + names(obj, "Vertex")


def indexed(obj, name):
    """The element the name is of, as the shape counts it: `Face2`."""
    return obj.Shape.ElementMap[name]


def face(obj, name):
    """The face the name is of, as a shape."""
    return obj.Shape.getElement(indexed(obj, name))


class PrimitiveNamesTest(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("PrimitiveNames")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def make(self, kind, **values):
        obj = self.doc.addObject(kind, kind.split("::")[1])
        for name, value in values.items():
            setattr(obj, name, value)
        self.doc.recompute()
        return obj

    def change(self, obj, **values):
        for name, value in values.items():
            setattr(obj, name, value)
        self.doc.recompute()

    def assertAllNamedApart(self, obj):
        got = every(obj)
        self.assertNotIn("", got)
        self.assertEqual(len(set(got)), len(got), got)
        self.assertFalse([n for n in got if n.startswith("Other")], got)

    def testABoxIsNamedAsTheViewsAre(self):
        box = self.make("Part::Box", Length=10, Width=20, Height=30)
        self.assertEqual(
            sorted(names(box, "Face")), ["Bottom", "Front", "Left", "Rear", "Right", "Top"]
        )
        for name, at in (
            ("Left", ("XMax", 0)),
            ("Right", ("XMin", 10)),
            ("Front", ("YMax", 0)),
            ("Rear", ("YMin", 20)),
            ("Bottom", ("ZMax", 0)),
            ("Top", ("ZMin", 30)),
        ):
            self.assertAlmostEqual(getattr(face(box, name).BoundBox, at[0]), at[1], msg=name)
        # An edge by the two faces it is between, a vertex by the three that
        # meet: the first in full, the rest by a letter. Front and rear come
        # first, so that R is right and B bottom.
        self.assertEqual(
            sorted(names(box, "Edge")),
            sorted(
                ["FrontL", "FrontR", "FrontB", "FrontT", "RearL", "RearR", "RearB", "RearT"]
                + ["LeftB", "LeftT", "RightB", "RightT"]
            ),
        )
        self.assertEqual(
            sorted(names(box, "Vertex")),
            sorted(a + b + c for a in ("Front", "Rear") for b in "LR" for c in "BT"),
        )
        corner = box.Shape.getElement(indexed(box, "FrontLT")).Point
        self.assertEqual((corner.x, corner.y, corner.z), (0, 0, 30))
        edge = box.Shape.getElement(indexed(box, "RightB")).BoundBox
        self.assertEqual((edge.XMin, edge.ZMax, edge.YLength), (10, 0, 20))
        self.assertAllNamedApart(box)

    def testACylinderCutOpenKeepsWhatItHad(self):
        cyl = self.make("Part::Cylinder", Radius=2, Height=10)
        self.assertEqual(sorted(names(cyl, "Face")), ["Bottom", "Lateral", "Top"])
        self.assertEqual(sorted(names(cyl, "Edge")), ["BottomL", "SeamL", "TopL"])
        # The ends of the seam lie in no more faces than the circles they
        # are on, and are told from those by the seam
        self.assertEqual(sorted(names(cyl, "Vertex")), ["SeamBL", "SeamTL"])
        top = face(cyl, "Top").BoundBox.ZMin
        self.change(cyl, Angle=90)
        self.assertEqual(sorted(names(cyl, "Face")), ["Bottom", "End", "Lateral", "Start", "Top"])
        self.assertAlmostEqual(face(cyl, "Top").BoundBox.ZMin, top)
        self.assertEqual(face(cyl, "Lateral").Surface.TypeId, "Part::GeomCylinder")
        # The side at the angle nought is in the XZ plane, on +X
        start = face(cyl, "Start").BoundBox
        self.assertAlmostEqual(start.YMax, 0)
        self.assertAlmostEqual(start.XMax, 2)
        self.assertNotIn("SeamL", names(cyl, "Edge"))
        self.assertIn("BottomLS", names(cyl, "Vertex"))
        self.assertIn("StartE", names(cyl, "Edge"))
        self.assertAllNamedApart(cyl)
        # Pushed askew, the sides are told by the edge on the floor
        self.change(cyl, Angle=180, FirstAngle=30, SecondAngle=10)
        self.assertEqual(sorted(names(cyl, "Face")), ["Bottom", "End", "Lateral", "Start", "Top"])
        self.assertAllNamedApart(cyl)

    def testAConeThatLosesAFaceRenamesNone(self):
        cone = self.make("Part::Cone", Radius1=2, Radius2=4, Height=10)
        self.assertEqual(sorted(names(cone, "Face")), ["Bottom", "Lateral", "Top"])
        self.change(cone, Radius1=0)
        # Two faces where there were three: by number the top was another
        self.assertEqual(sorted(names(cone, "Face")), ["Lateral", "Top"])
        self.assertAlmostEqual(face(cone, "Top").BoundBox.ZMin, 10)
        self.assertIn("BottomPole", names(cone, "Vertex"))
        self.assertIn("BottomPoleL", names(cone, "Edge"))
        self.assertAllNamedApart(cone)

    def testABallsPolesAreOfTheirEnds(self):
        ball = self.make("Part::Sphere", Radius=5)
        self.assertEqual(names(ball, "Face"), ["Lateral"])
        self.assertEqual(sorted(names(ball, "Vertex")), ["BottomPole", "TopPole"])
        self.assertEqual(sorted(names(ball, "Edge")), ["BottomPoleL", "SeamL", "TopPoleL"])
        # A cap at the bottom leaves the pole at the top the one it was
        self.change(ball, Angle1=-30)
        self.assertEqual(sorted(names(ball, "Face")), ["Bottom", "Lateral"])
        self.assertIn("TopPole", names(ball, "Vertex"))
        self.assertNotIn("BottomPole", names(ball, "Vertex"))
        self.change(ball, Angle2=45, Angle3=90)
        self.assertEqual(sorted(names(ball, "Face")), ["Bottom", "End", "Lateral", "Start", "Top"])
        self.assertAllNamedApart(ball)

    def testATorusAndWhatClosesItsTube(self):
        torus = self.make("Part::Torus", Radius1=10, Radius2=2)
        self.assertEqual(names(torus, "Face"), ["Lateral"])
        # One face, two seams, and the one vertex where they cross
        self.assertEqual(sorted(names(torus, "Edge")), ["SeamL", "SeamL2"])
        self.assertEqual(names(torus, "Vertex"), ["SeamsL"])
        self.assertAllNamedApart(torus)
        self.change(torus, Angle3=90)
        self.assertEqual(sorted(names(torus, "Face")), ["End", "Lateral", "Start"])
        for first, last in ((0, 180), (-90, 120), (-180, 90)):
            self.change(torus, Angle1=first, Angle2=last, Angle3=360)
            self.assertEqual(
                sorted(names(torus, "Face")), ["Lateral", "TubeEnd", "TubeStart"], (first, last)
            )
            self.assertAllNamedApart(torus)
        self.change(torus, Angle1=-90, Angle2=120, Angle3=90)
        self.assertEqual(
            sorted(names(torus, "Face")), ["End", "Lateral", "Start", "TubeEnd", "TubeStart"]
        )
        self.assertAllNamedApart(torus)

    def testAPrismsSidesFromTheCornerOnX(self):
        prism = self.make("Part::Prism", Polygon=6, Circumradius=2, Height=10)
        self.assertEqual(
            sorted(names(prism, "Face")), ["Bottom"] + ["Side%d" % i for i in range(1, 7)] + ["Top"]
        )
        # The first side is the one counter-clockwise from the corner on +X
        first = face(prism, "Side1").CenterOfMass
        self.assertGreater(first.x, 0)
        self.assertGreater(first.y, 0)
        for name in ("BottomS1", "TopS6", "Side1S2", "Side1S6"):
            self.assertIn(name, names(prism, "Edge"))
        self.assertIn("BottomS1S2", names(prism, "Vertex"))
        self.assertAllNamedApart(prism)

    def testAWedgeAndWhereItClosesToARidge(self):
        wedge = self.make("Part::Wedge")
        self.assertEqual(
            sorted(names(wedge, "Face")), ["Bottom", "Front", "Left", "Rear", "Right", "Top"]
        )
        self.change(wedge, X2min=5, X2max=5)
        self.assertEqual(sorted(names(wedge, "Face")), ["Bottom", "Front", "Left", "Right", "Top"])
        self.assertIn("LeftR", names(wedge, "Edge"))
        self.assertAllNamedApart(wedge)

    def testAnEllipsoidAndItsHalves(self):
        ellipsoid = self.make("Part::Ellipsoid")
        self.assertEqual(sorted(names(ellipsoid, "Vertex")), ["BottomPole", "TopPole"])
        self.assertAllNamedApart(ellipsoid)
        self.change(ellipsoid, Angle1=-30, Angle2=45, Angle3=90)
        self.assertEqual(
            sorted(names(ellipsoid, "Face")), ["Bottom", "End", "Lateral", "Start", "Top"]
        )
        self.assertAllNamedApart(ellipsoid)

    def testWhatHasNoFaces(self):
        plane = self.make("Part::Plane")
        self.assertEqual(names(plane, "Face"), ["Plane"])
        self.assertEqual(sorted(names(plane, "Edge")), ["Front", "Left", "Rear", "Right"])
        self.assertEqual(sorted(names(plane, "Vertex")), ["FrontL", "FrontR", "RearL", "RearR"])
        line = self.make("Part::Line")
        self.assertEqual((names(line, "Edge"), names(line, "Vertex")), (["Line"], ["Start", "End"]))
        self.assertEqual(names(self.make("Part::Vertex"), "Vertex"), ["Point"])
        circle = self.make("Part::Circle")
        self.assertEqual((names(circle, "Edge"), names(circle, "Vertex")), (["Circle"], ["Start"]))
        self.change(circle, Angle1=0, Angle2=90)
        self.assertEqual(names(circle, "Vertex"), ["Start", "End"])
        self.assertEqual(names(self.make("Part::Ellipse"), "Edge"), ["Ellipse"])
        polygon = self.make("Part::RegularPolygon", Polygon=5)
        self.assertEqual(sorted(names(polygon, "Edge")), ["Side%d" % i for i in range(1, 6)])
        self.assertEqual(sorted(names(polygon, "Vertex")), ["Corner%d" % i for i in range(1, 6)])
        helix = self.make("Part::Helix", SegmentLength=1)
        self.assertEqual(names(helix, "Edge")[0], "Segment1")
        self.assertEqual(sorted(set(names(helix, "Vertex")) & {"Start", "End"}), ["End", "Start"])
        for obj in (plane, line, circle, polygon, helix, self.make("Part::Spiral")):
            self.assertAllNamedApart(obj)

    def testTheNamesAreInTheFile(self):
        import os
        import tempfile

        made = {}
        for kind, values in (
            ("Part::Box", {}),
            ("Part::Cylinder", {"Angle": 90}),
            ("Part::Sphere", {}),
            ("Part::Prism", {}),
            ("Part::Torus", {"Angle1": -90, "Angle2": 120}),
            ("Part::Ellipsoid", {}),
            ("Part::Plane", {}),
            ("Part::RegularPolygon", {}),
            ("Part::Helix", {"SegmentLength": 1}),
        ):
            obj = self.make(kind, **values)
            made[obj.Name] = every(obj)
        path = os.path.join(_temp.mkdtemp(prefix="fc-prim-"), "names.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        for name, names in made.items():
            obj = self.doc.getObject(name)
            self.assertEqual(every(obj), names, name)
            # Read with its names, a primitive asks for nothing
            self.assertNotIn("Touched", obj.State, name)

    def testWhatIsMadeFromAPrimitiveIsNamedByItsRoles(self):
        box = self.make("Part::Box")
        cyl = self.make("Part::Cylinder", Radius=2, Height=30)
        cyl.Placement.Base = App.Vector(5, 5, -10)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, cyl
        self.doc.recompute()
        made = names(cut, "Face")
        tag = ";:H%x" % box.ID
        self.assertIn("Left" + tag + ",F", made)
        self.assertTrue([n for n in made if n.startswith("Top;:M;CUT")], made)
        self.assertTrue([n for n in made if n.startswith("Lateral;:M;CUT;:H%x" % cyl.ID)], made)
        self.assertFalse([n for n in made if n.startswith("Face")], made)

    def testAReferenceFollowsTheFaceAndNotItsNumber(self):
        cyl = self.make("Part::Cylinder", Radius=2, Height=10)
        top = indexed(cyl, "Top")
        plane = self.make("Part::Plane")
        support = "AttachmentSupport" if hasattr(plane, "AttachmentSupport") else "Support"
        setattr(plane, support, [(cyl, top)])
        plane.MapMode = "FlatFace"
        self.doc.recompute()
        self.assertAlmostEqual(plane.Placement.Base.z, 10)
        # Cut open, the cylinder has two faces more and its top is another
        # by number: what had that number is a side now
        self.change(cyl, Angle=90)
        self.assertNotEqual(indexed(cyl, "Top"), top)
        self.assertEqual(getattr(plane, support)[0][1][0], indexed(cyl, "Top"))
        self.assertAlmostEqual(plane.Placement.Base.z, 10)
        self.assertAlmostEqual(abs(plane.Placement.Rotation.multVec(App.Vector(0, 0, 1)).z), 1)
        self.assertNotIn("Invalid", plane.State)


class PrimitiveNamesBodyTest(unittest.TestCase):
    """PartDesign's primitives, named as Part's are: first in a body their
    names are the shape's, after another feature they are what the result's
    names are made from."""

    def setUp(self):
        self.doc = App.newDocument("PrimitiveNamesBody")
        self.body = self.doc.addObject("PartDesign::Body", "Body")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def testEveryPrimitiveFirstInABody(self):
        expect = {
            "Box": ["Bottom", "Front", "Left", "Rear", "Right", "Top"],
            "Cylinder": ["Bottom", "Lateral", "Top"],
            "Sphere": ["Lateral"],
            "Cone": ["Bottom", "Lateral", "Top"],
            "Torus": ["Lateral"],
            "Prism": ["Bottom"] + ["Side%d" % i for i in range(1, 7)] + ["Top"],
            "Wedge": ["Bottom", "Front", "Left", "Rear", "Right", "Top"],
        }
        for kind, faces in expect.items():
            body = self.doc.addObject("PartDesign::Body", "Body" + kind)
            feat = body.newObject("PartDesign::Additive" + kind, kind)
            self.doc.recompute()
            self.assertEqual(sorted(names(feat, "Face")), faces, kind)
            got = every(feat)
            self.assertEqual(len(set(got)), len(got), kind)

    def testAfterAnotherFeatureTheResultIsNamedFromTheRoles(self):
        box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 30, 30, 2
        cyl = self.body.newObject("PartDesign::AdditiveCylinder", "Cyl")
        cyl.Radius, cyl.Height = 3, 20
        cyl.Placement.Base = App.Vector(15, 15, 0)
        self.doc.recompute()
        made = names(cyl, "Face")
        # The box before it by its id, the cylinder's own by its id negated
        self.assertIn("Left;:H%x,F" % box.ID, made)
        self.assertIn("Top;:H-%x,F" % cyl.ID, made)
        self.assertTrue([n for n in made if n.startswith("Lateral;:M;FUS;:H-%x" % cyl.ID)], made)
        self.assertFalse([n for n in made if n.startswith("Face")], made)

    # A reference to a primitive's element holds the role alone, a name with
    # no step of a history and no type in it. When a feature put in after
    # the primitive changes that element the reference is lost, and a panel
    # asks which elements of the new shape answer for the name
    # (Part.getRelatedElements(), docs/SheetMetal.md sec 12): it found none,
    # the type of the element not being told by such a name.

    def box(self):
        box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        self.doc.recompute()
        return box

    def pocket(self, name, x0, y0, x1, y1):
        """A pocket 3 deep into the box's top"""
        import Part

        sketch = self.body.newObject("Sketcher::SketchObject", name + "Sketch")
        sketch.MapMode = "Deactivated"
        sketch.Placement = App.Placement(App.Vector(0, 0, 10), App.Rotation())
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            sketch.addGeometry(
                Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0))
            )
        pocket = self.body.newObject("PartDesign::Pocket", name)
        pocket.Profile = sketch
        pocket.Length = 3
        self.doc.recompute()
        self.assertNotIn("Invalid", pocket.State)
        return pocket

    def edgesOn(self, obj, y, z):
        return sorted(
            "Edge%d" % (i + 1)
            for i, e in enumerate(obj.Shape.Edges)
            if len(e.Vertexes) == 2
            and all(abs(v.Point.y - y) < 1e-7 and abs(v.Point.z - z) < 1e-7 for v in e.Vertexes)
        )

    def related(self, obj, role):
        """The elements of obj that answer for a role, asked as a reference
        holds it: a mapped name, marked as one"""
        import Part

        return sorted(index for _, index in Part.getRelatedElements(obj, ";" + role))

    def testAnEdgeCutInTwoIsFoundByItsRole(self):
        box = self.box()
        self.assertEqual(box.Shape.getElementMappedName(self.edgesOn(box, 20, 10)[0]), "RearT")
        notch = self.pocket("Notch", 15, 15, 25, 25)
        halves = self.edgesOn(notch, 20, 10)
        self.assertEqual(len(halves), 2)
        self.assertEqual(self.related(notch, "RearT"), halves)

    def testAnEdgeTrimmedIsFoundByItsRole(self):
        box = self.box()
        self.assertEqual(box.Shape.getElementMappedName(self.edgesOn(box, 0, 10)[0]), "FrontT")
        corner = self.pocket("Corner", -5, -5, 5, 5)
        trimmed = self.edgesOn(corner, 0, 10)
        self.assertEqual(len(trimmed), 1)
        self.assertEqual(self.related(corner, "FrontT"), trimmed)

    def testAFaceAndAVertexAreFoundByTheirRoles(self):
        box = self.box()
        notch = self.pocket("Notch", 15, 15, 25, 25)
        tops = sorted(
            "Face%d" % (i + 1)
            for i, f in enumerate(notch.Shape.Faces)
            if abs(f.BoundBox.ZMin - 10) < 1e-7 and abs(f.BoundBox.ZMax - 10) < 1e-7
        )
        self.assertEqual(len(tops), 1)
        self.assertEqual(self.related(notch, "Top"), tops)
        at = App.Vector(40, 20, 10)
        was = [
            "Vertex%d" % (i + 1)
            for i, v in enumerate(box.Shape.Vertexes)
            if v.Point.isEqual(at, 1e-7)
        ]
        now = [
            "Vertex%d" % (i + 1)
            for i, v in enumerate(notch.Shape.Vertexes)
            if v.Point.isEqual(at, 1e-7)
        ]
        role = box.Shape.getElementMappedName(was[0])
        self.assertTrue(role and ";" not in role, role)
        self.assertEqual(self.related(notch, role), now)

    def testOnlyWhatIsOfTheRolesKindAnswers(self):
        """The pocket's walls come of the top's edges it cut, and the top's
        new edges of the top: an edge's role is answered by edges alone, a
        face's by faces, unless asked for any kind"""
        self.box()
        notch = self.pocket("Notch", 15, 15, 25, 25)
        edges = self.related(notch, "RearT")
        faces = self.related(notch, "Top")
        self.assertTrue(edges and all(n.startswith("Edge") for n in edges), edges)
        self.assertTrue(faces and all(n.startswith("Face") for n in faces), faces)
        # and a role no element has is answered by none
        self.assertEqual(self.related(notch, "NoSuchRole"), [])

    def testARoleIsNotAnsweredByAnotherPrimitivesSameRole(self):
        """A cylinder standing through the box's top: the box's `Top` is the
        face about it, not the cylinder's own top; and a role the box never
        had is answered by none"""
        self.box()
        cyl = self.body.newObject("PartDesign::AdditiveCylinder", "Cyl")
        cyl.Radius, cyl.Height = 3, 20
        cyl.Placement.Base = App.Vector(20, 10, 0)
        self.doc.recompute()
        tops = sorted(
            "Face%d" % (i + 1)
            for i, f in enumerate(cyl.Shape.Faces)
            if abs(f.BoundBox.ZMin - 10) < 1e-7 and abs(f.BoundBox.ZMax - 10) < 1e-7
        )
        self.assertEqual(len(tops), 1)
        self.assertEqual(self.related(cyl, "Top"), tops)
        self.assertEqual(self.related(cyl, "Lateral"), [])

    # A reference made on a primitive's element after the primitive holds the
    # name the element has in the primitive's result: its role with the
    # primitive's tag negated, 'Lateral;:H-2e8,F' a hole's wall. Every
    # feature after it names the wall anew, from that name. The history of
    # such a later name was followed to the role alone, which tells no kind
    # and ends the trace; the name between -- the very one referred to --
    # was skipped, so no later name of the wall led back to the reference.
    # A link then found the wall by geometry, or lost it (register 1000).

    def hole(self, name, x, radius=3):
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", name)
        hole.Radius, hole.Height = radius, 10
        hole.Placement.Base = App.Vector(x, 10, 0)
        self.doc.recompute()
        self.assertNotIn("Invalid", hole.State)
        return hole

    def wallsAt(self, obj, x):
        """The cylindrical faces of obj about the upright axis at x, 10"""
        return sorted(
            "Face%d" % (i + 1)
            for i, f in enumerate(obj.Shape.Faces)
            if f.Surface.TypeId == "Part::GeomCylinder"
            and abs(f.Surface.Center.x - x) < 1e-7
            and abs(f.Surface.Center.y - 10) < 1e-7
        )

    def wallName(self, obj, x):
        walls = self.wallsAt(obj, x)
        self.assertEqual(len(walls), 1)
        return obj.Shape.getElementMappedName(walls[0])

    def testAHolesWallIsFoundByItsNameAfterLaterFeatures(self):
        self.box()
        first = self.hole("First", 20)
        was = self.wallName(first, 20)
        self.assertEqual(was, "Lateral;:H-%x,F" % first.ID)
        second = self.hole("Second", 8, 2)
        self.assertEqual(self.related(second, was), self.wallsAt(second, 20))
        third = self.hole("Third", 32, 2)
        self.assertEqual(self.related(third, was), self.wallsAt(third, 20))
        self.assertEqual(len(self.wallsAt(third, 20)), 1)

    def testAHolesWallIsNotAnsweredByAnotherHoles(self):
        """Two holes, each wall the role `Lateral` of its own cylinder: the
        name of one is answered by that one alone, a name with a tag no
        object has by none, and one with a hash no table has by none"""
        self.box()
        first = self.hole("First", 20)
        wasFirst = self.wallName(first, 20)
        second = self.hole("Second", 8, 2)
        wasSecond = self.wallName(second, 8)
        self.assertNotEqual(wasFirst, wasSecond)
        third = self.hole("Third", 32, 2)
        walls = {x: self.wallsAt(third, x) for x in (20, 8, 32)}
        self.assertEqual(len(set(sum(walls.values(), []))), 3)
        self.assertEqual(self.related(third, wasFirst), walls[20])
        self.assertEqual(self.related(third, wasSecond), walls[8])
        self.assertEqual(self.related(third, "Lateral;:H-7ffffff,F"), [])
        self.assertEqual(self.related(third, "#7ffffff;:H%x,F" % first.ID), [])

    def testAHolesWallCutInTwoIsAnsweredByBoth(self):
        self.box()
        first = self.hole("First", 20)
        was = self.wallName(first, 20)
        slot = self.body.newObject("PartDesign::SubtractiveBox", "Slot")
        slot.Length, slot.Width, slot.Height = 40, 10, 2
        slot.Placement.Base = App.Vector(0, 5, 4)
        self.doc.recompute()
        self.assertNotIn("Invalid", slot.State)
        halves = self.wallsAt(slot, 20)
        self.assertEqual(len(halves), 2)
        self.assertEqual(self.related(slot, was), halves)

    def testAPadsProfileFaceIsNotAnsweredByItsTop(self):
        """A pad's top is generated from its profile's face, and its name is
        made from that face's: the face at the bottom is answered by itself,
        cut by a hole through the pad, and not by the top as well"""
        import Part

        sketch = self.body.newObject("Sketcher::SketchObject", "Profile")
        sketch.MapMode = "Deactivated"
        pts = [(0, 0), (40, 0), (40, 20), (0, 20)]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            sketch.addGeometry(
                Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0))
            )
        pad = self.body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        self.doc.recompute()
        self.assertNotIn("Invalid", pad.State)

        def flat(obj, z):
            return sorted(
                "Face%d" % (i + 1)
                for i, f in enumerate(obj.Shape.Faces)
                if f.Surface.TypeId == "Part::GeomPlane"
                and all(abs(v.Point.z - z) < 1e-7 for v in f.Vertexes)
            )

        self.assertEqual((len(flat(pad, 0)), len(flat(pad, 10))), (1, 1))
        bottom = pad.Shape.getElementMappedName(flat(pad, 0)[0])
        top = pad.Shape.getElementMappedName(flat(pad, 10)[0])
        through = self.hole("Through", 20)
        self.assertEqual((len(flat(through, 0)), len(flat(through, 10))), (1, 1))
        self.assertEqual(self.related(through, bottom), flat(through, 0))
        self.assertEqual(self.related(through, top), flat(through, 10))

    def testANameOfAnotherDocumentIsAnsweredByNone(self):
        """The same body made in another document has other tags and its own
        table of hashes: this document's names of a wall, the plain one and
        a hashed one, are no names there"""
        self.box()
        first = self.hole("First", 20)
        was = self.wallName(first, 20)
        second = self.hole("Second", 8, 2)
        hashed = self.wallName(second, 20)
        self.assertTrue(hashed.startswith("#"), hashed)
        # A document counts its objects from a number drawn by lot, and a name
        # holds that of its object: one that has a number of this document's
        # has its name too, and is no case of this
        ours = {obj.ID for obj in self.doc.Objects}
        for _ in range(20):
            other = App.newDocument("PrimitiveNamesOther")
            start = other.addObject("App::FeaturePython", "Start").ID
            # the body, its origin and what is made below: far fewer than 100
            if ours.isdisjoint(range(start, start + 100)):
                break
            App.closeDocument(other.Name)
        else:
            self.fail("no document with numbers of its own")
        try:
            body = other.addObject("PartDesign::Body", "Body")
            box = body.newObject("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 40, 20, 10
            for name, x, radius in (("First", 20, 3), ("Second", 8, 2)):
                hole = body.newObject("PartDesign::SubtractiveCylinder", name)
                hole.Radius, hole.Height = radius, 10
                hole.Placement.Base = App.Vector(x, 10, 0)
            other.recompute()
            self.assertTrue(ours.isdisjoint(obj.ID for obj in other.Objects))
            self.assertEqual(len(self.wallsAt(hole, 20)), 1)
            self.assertEqual(self.related(hole, was), [])
            self.assertEqual(self.related(hole, hashed), [])
        finally:
            App.closeDocument(other.Name)
