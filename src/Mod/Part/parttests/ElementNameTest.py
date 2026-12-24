# -*- coding: utf-8 -*-
# Tests for the element-name mapping exposed on a shape: setElementName and
# eraseElementName.
#
# eraseElementName takes one string and has to decide for itself whether it was
# given an element name or a mapped name, so most of what is checked here is
# that the split lands the right way round.

import math
import unittest

import Part


class ElementNameTest(unittest.TestCase):
    def setUp(self):
        self.box = Part.makeBox(1, 1, 1)
        self.box.Tag = 1

    def testEraseMappedNameLeavesTheOthers(self):
        first = self.box.setElementName("Edge1", "FIRST", overwrite=True)
        second = self.box.setElementName("Edge1", "SECOND")
        self.assertEqual(len(self.box.ElementMap), 2)

        # An element can carry several mapped names; erasing one keeps the rest.
        self.assertTrue(self.box.eraseElementName(second))
        self.assertEqual(len(self.box.ElementMap), 1)
        self.assertEqual(self.box.getElementMappedName("Edge1"), first)

    def testEraseMappedNameIsIdempotent(self):
        name = self.box.setElementName("Edge1", "ONLY", overwrite=True)
        self.assertTrue(self.box.eraseElementName(name))
        # Gone already, so nothing to report the second time.
        self.assertFalse(self.box.eraseElementName(name))

    def testEraseIndexedNameTakesTheWholeElement(self):
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        self.box.setElementName("Edge1", "SECOND")
        self.assertEqual(len(self.box.ElementMap), 2)

        # An element name erases every mapped name of that element.
        self.assertTrue(self.box.eraseElementName("Edge1"))
        self.assertEqual(len(self.box.ElementMap), 0)

    def testEraseUnknownNameReportsFalse(self):
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        self.assertFalse(self.box.eraseElementName("NOSUCHNAME"))
        self.assertFalse(self.box.eraseElementName("Edge9"))
        self.assertEqual(len(self.box.ElementMap), 1)

    def testMappedNameIsNotMistakenForAnElementName(self):
        # A bare word like "SECOND" parses as an indexed name unless the type is
        # checked against the shape's own element types. If that check is missed,
        # the erase looks in the wrong direction and quietly finds nothing.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        second = self.box.setElementName("Edge1", "SECOND")
        self.assertTrue(self.box.eraseElementName(second))
        self.assertEqual(len(self.box.ElementMap), 1)

    def testEraseByNone(self):
        # The documented spelling: None removes the mapping.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        self.assertEqual(len(self.box.ElementMap), 1)
        self.assertEqual(self.box.setElementName("Edge1", None), "")
        self.assertEqual(len(self.box.ElementMap), 0)

    def testEraseByEmptyString(self):
        # The empty string has always meant the same thing and still does.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        self.assertEqual(self.box.setElementName("Edge1", ""), "")
        self.assertEqual(len(self.box.ElementMap), 0)

    def testEraseByNoneIgnoresPostfixAndTag(self):
        # A removal is a removal. Running the empty name through the encoder
        # instead would append the postfix and tag to it and quietly create a
        # mapping rather than remove one.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        self.assertEqual(self.box.setElementName("Edge1", None, postfix="ABC", tag=7), "")
        self.assertEqual(len(self.box.ElementMap), 0)

    def testEraseOnADeferredMapStillErases(self):
        # A shape derived from another carries its element map in the cache and
        # only materialises it when something flushes. Erasing before that used
        # to be a silent no-op, because the erase looked at an element map that
        # was still null.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)

        # A separate child, read normally, tells us what the map holds. Reading
        # it flushes that copy, so it cannot be the one under test.
        expected = len(self.box.Edges[0].ElementMap) - 1

        # This child is untouched, so its map is still deferred.
        child = self.box.Edges[0]
        child.setElementName("Edge1", "")  # an empty name means erase
        self.assertEqual(len(child.ElementMap), expected)

    def testEraseElementNameOnADeferredMapStillErases(self):
        # Same again through the explicit API.
        self.box.setElementName("Edge1", "FIRST", overwrite=True)
        expected = len(self.box.Edges[0].ElementMap) - 1

        child = self.box.Edges[0]
        self.assertTrue(child.eraseElementName("Edge1"))
        self.assertEqual(len(child.ElementMap), expected)

    def testMappedNameAcceptsTheSubnamePrefix(self):
        # Mapped names appear semicolon-prefixed inside a subname; take either.
        name = self.box.setElementName("Edge1", "PREFIXED", overwrite=True)
        self.assertTrue(self.box.eraseElementName(";" + name))
        self.assertEqual(len(self.box.ElementMap), 0)


class LoftCapNameTest(unittest.TestCase):
    """A face named from its lower elements alone names nothing else.

    The forward pass of the element mapper names a face whose outer wire gives
    one distinct name from that name alone. It used to append to a stream still
    holding the last encode of the passes before, so a loft's caps carried a
    vertex's name, and each cap the one before it (docs/TransactionLogJournal.md sec
    27.77).
    """

    def setUp(self):
        import FreeCAD

        self.doc = FreeCAD.newDocument("LoftCapNameTest")

    def tearDown(self):
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)

    def testCapsNameOnlyTheirEdge(self):
        import re

        bottom = self.doc.addObject("Part::Circle", "Bottom")
        bottom.Radius = 5
        top = self.doc.addObject("Part::Circle", "Top")
        top.Radius = 3
        top.Placement.Base = (0, 0, 10)
        loft = self.doc.addObject("Part::Loft", "Loft")
        loft.Sections = [bottom, top]
        loft.Solid = True
        self.doc.recompute()

        byIndex = {v: k for k, v in loft.Shape.ElementMap.items()}
        caps = [byIndex[f] for f in ("Face2", "Face3")]
        # One lower name, the loft's op code, the loft's tag: nothing between.
        pattern = re.compile(r"^#[0-9a-f]+;:L;LFT;:H[0-9a-f]+(:[0-9a-f]+)?,F$")
        for name in caps:
            self.assertRegex(name, pattern)


class HashedIndexHistoryTest(unittest.TestCase):
    """An element's history reads the number of a hashed name as it is written.

    A table that indexes names keeps the sides of a prism as one string and a
    number: "#1a:c;:G;XTR;:H5:7,F" is the twelfth. The step after names the
    side anew by that name hashed again, "#2b:c;:H6,F", the string "#1a:" and
    the number 12 beside it. Read back, the number was written in decimal,
    "#1a:12" -- the name of the eighteenth side. So from the tenth on a side's
    history led to another side or to none, and what looks an element up by
    its history answered with another element or with nothing (register 1024).
    """

    SIDES = 20

    def setUp(self):
        import FreeCAD

        self.maxDiff = None
        self.doc = FreeCAD.newDocument("HashedIndexHistoryTest")
        self.doc.Hasher.IndexedNames = True
        polygon = self.doc.addObject("Part::RegularPolygon", "Polygon")
        polygon.Polygon = self.SIDES
        polygon.Circumradius = 20
        self.prism = self.doc.addObject("Part::Extrusion", "Prism")
        self.prism.Base = polygon
        self.prism.DirMode = "Custom"
        self.prism.Dir = FreeCAD.Vector(0, 0, 1)
        self.prism.LengthFwd = 10
        self.prism.Solid = True
        # Cuts into the top: no side is touched
        self.cuts = []
        base = self.prism
        for i in range(3):
            tool = self.doc.addObject("Part::Cylinder", "Tool%d" % i)
            tool.Radius = 1
            tool.Height = 2
            tool.Placement.Base = FreeCAD.Vector(-6 + 6 * i, 0, 9)
            cut = self.doc.addObject("Part::Cut", "Cut%d" % i)
            cut.Base = base
            cut.Tool = tool
            self.cuts.append(cut)
            base = cut
        self.doc.recompute()

    def tearDown(self):
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)

    @staticmethod
    def sides(obj):
        """The faces that stand on the prism's outline, by their place"""
        found = {}
        for i, face in enumerate(obj.Shape.Faces):
            centre = face.CenterOfMass
            if abs(centre.z - 5) < 1e-6 and face.Surface.TypeId == "Part::GeomPlane":
                found[(round(centre.x, 5), round(centre.y, 5))] = "Face%d" % (i + 1)
        return found

    def testThePrismHasItsSides(self):
        for obj in [self.prism] + self.cuts:
            self.assertTrue(obj.isValid(), obj.Name)
            self.assertEqual(len(self.sides(obj)), self.SIDES, obj.Name)
        # the names are of the kind the test is about: an id and a number
        shape = self.cuts[0].Shape
        names = [shape.getElementMappedName(f) for f in self.sides(self.cuts[0]).values()]
        plain = [n for n in names if not n.startswith("#") or ":" not in n.split(";")[0]]
        self.assertEqual(plain, [])

    def testASidesHistoryNamesTheSideItWas(self):
        """What a side's name says it was before is the name of that side."""
        wrong = []
        before = self.prism
        for cut in self.cuts:
            was = self.sides(before)
            for place, face in sorted(self.sides(cut).items()):
                name = cut.Shape.getElementMappedName(face)
                original = cut.Shape.getElementHistory(name)[1]
                expected = before.Shape.getElementMappedName(was[place])
                if original != expected:
                    wrong.append("%s.%s: %s, not %s" % (cut.Name, face, original, expected))
            before = cut
        self.assertEqual(wrong, [])

    def testASideIsFoundByTheNameItHad(self):
        """Each side asked of the last cut by its name in an earlier step:
        that side answers, and it alone."""
        last = self.cuts[-1]
        now = self.sides(last)
        wrong = []
        for earlier in [self.prism] + self.cuts[:-1]:
            for place, face in sorted(self.sides(earlier).items()):
                name = earlier.Shape.getElementMappedName(face)
                got = sorted(index for _, index in Part.getRelatedElements(last, name))
                if got != [now[place]]:
                    wrong.append("%s.%s: %s, not %s" % (earlier.Name, face, got, [now[place]]))
        self.assertEqual(wrong, [])


def _face_at(obj, x, y, z):
    """The face of obj whose centre is there, as "FaceN"; None where there is none"""
    for i, face in enumerate(obj.Shape.Faces):
        centre = face.CenterOfMass
        if abs(centre.x - x) < 1e-6 and abs(centre.y - y) < 1e-6 and abs(centre.z - z) < 1e-6:
            return "Face%d" % (i + 1)
    return None


def _related(obj, name):
    return sorted(str(index) for _, index in Part.getRelatedElements(obj, name))


class RefineNamesTest(unittest.TestCase):
    """A Part::Refine names its faces and edges by what they were before.

    It handed on a bare shape: no element of its result had a name, and every
    feature after it named its own result by the refine's numbers, "Face29".
    So nothing that was referred to before the refine could be followed
    through it, and an element asked for by the name it had before was lost,
    or answered by an element of another object (register 1044).
    """

    def setUp(self):
        import FreeCAD

        self.doc = FreeCAD.newDocument("RefineNamesTest")
        # two boxes side by side: four of the fuse's faces lie in pairs in one plane
        left = self.doc.addObject("Part::Box", "Left")
        right = self.doc.addObject("Part::Box", "Right")
        right.Placement.Base = FreeCAD.Vector(10, 0, 0)
        self.fuse = self.doc.addObject("Part::Fuse", "Fuse")
        self.fuse.Base, self.fuse.Tool, self.fuse.Refine = left, right, False
        self.refine = self.doc.addObject("Part::Refine", "Refine")
        self.refine.Source = self.fuse
        tool = self.doc.addObject("Part::Cylinder", "Tool")
        tool.Radius, tool.Height = 2, 30
        tool.Placement.Base = FreeCAD.Vector(5, 5, -10)
        self.cut = self.doc.addObject("Part::Cut", "Cut")
        self.cut.Base, self.cut.Tool = self.refine, tool
        self.doc.recompute()

    def tearDown(self):
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)

    def testTheRefineJoinsTheFaces(self):
        for obj in (self.fuse, self.refine, self.cut):
            self.assertTrue(obj.isValid(), obj.Name)
        self.assertEqual(len(self.fuse.Shape.Faces), 10)
        self.assertEqual(len(self.refine.Shape.Faces), 6)
        self.assertAlmostEqual(self.refine.Shape.Volume, 2000.0, places=6)

    def testEveryElementOfTheRefineHasAName(self):
        shape = self.refine.Shape
        unnamed = []
        for kind, count in (("Face", len(shape.Faces)), ("Edge", len(shape.Edges))):
            for i in range(1, count + 1):
                element = "%s%d" % (kind, i)
                name = shape.getElementMappedName(element)
                if not name or name == element:
                    unnamed.append(element)
        self.assertEqual(unnamed, [])

    def testAnEndFaceIsFoundByTheNameItHadBeforeTheRefine(self):
        """The two end faces are joined with nothing: each is found in the
        refine, and in the cut after it, by the name it had in the fuse."""
        wrong = []
        for x in (0, 20):
            before = _face_at(self.fuse, x, 5, 5)
            self.assertIsNotNone(before)
            name = self.fuse.Shape.getElementMappedName(before)
            for later in (self.refine, self.cut):
                expected = [_face_at(later, x, 5, 5)]
                got = _related(later, name)
                if got != expected:
                    wrong.append("x=%d in %s: %s, not %s" % (x, later.Name, got, expected))
        self.assertEqual(wrong, [])


class RelatedElementsNoGuessTest(unittest.TestCase):
    """An element is not answered by another object's element of the same role.

    Where a step hands on a shape without names, the history of everything
    after it ends at that step. An element asked for by a name from before
    the step was then answered by whatever in the shape had a name that
    began the same way, whichever object it came from: the plate's "Left"
    face by the "Left" face of the box that cut a slot into the plate. That
    is a guess; nothing answers (register 1044).
    """

    def setUp(self):
        import FreeCAD

        V = FreeCAD.Vector
        self.doc = FreeCAD.newDocument("RelatedElementsNoGuessTest")
        plate = self.doc.addObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 120, 60, 10
        hole = self.doc.addObject("Part::Cylinder", "HoleTool")
        hole.Radius, hole.Height = 4, 30
        hole.Placement.Base = V(60, 15, -5)
        self.holed = self.doc.addObject("Part::Cut", "Holed")
        self.holed.Base, self.holed.Tool = plate, hole
        self.doc.recompute()
        # the same solid with no name in it, as a shape read from a file is
        bare = Part.Shape()
        bare.importBrepFromString(self.holed.Shape.exportBrepToString())
        self.bare = self.doc.addObject("Part::Feature", "Bare")
        self.bare.Shape = bare
        slot = self.doc.addObject("Part::Box", "SlotTool")
        slot.Length, slot.Width, slot.Height = 80, 6, 4
        slot.Placement.Base = V(20, 40, 7)
        self.slotted = self.doc.addObject("Part::Cut", "Slotted")
        self.slotted.Base, self.slotted.Tool = self.bare, slot
        # and the same cut made of the named solid
        slot2 = self.doc.addObject("Part::Box", "SlotTool2")
        slot2.Length, slot2.Width, slot2.Height = 80, 6, 4
        slot2.Placement.Base = V(20, 40, 7)
        self.named = self.doc.addObject("Part::Cut", "SlottedNamed")
        self.named.Base, self.named.Tool = self.holed, slot2
        self.doc.recompute()

    def tearDown(self):
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)

    def testTheShapesAreThere(self):
        for obj in (self.holed, self.bare, self.slotted, self.named):
            self.assertTrue(obj.isValid(), obj.Name)
        self.assertEqual(self.bare.Shape.ElementMapSize, 0)
        # the plate's left face, and the slot's wall that the tool's left face made
        for obj in (self.slotted, self.named):
            self.assertIsNotNone(_face_at(obj, 0, 30, 5), obj.Name)
            self.assertIsNotNone(_face_at(obj, 20, 43, 8.5), obj.Name)

    def testThePlatesFaceIsFoundWhereTheHistoryHolds(self):
        name = self.holed.Shape.getElementMappedName(_face_at(self.holed, 0, 30, 5))
        self.assertEqual(_related(self.named, name), [_face_at(self.named, 0, 30, 5)])

    def testARoleOfOneObjectAnswers(self):
        """A primitive's role is a name that tells no object (asked as a
        reference holds it, a mapped name marked as one). The cut has one
        face that came of a "Top", the plate's (the tool's top is above the
        plate and left nothing): it answers."""
        tops = [
            "Face%d" % (i + 1)
            for i, face in enumerate(self.named.Shape.Faces)
            if all(abs(v.Z - 10) < 1e-6 for v in face.Vertexes)
        ]
        self.assertEqual(len(tops), 1)
        self.assertEqual(_related(self.named, ";Top"), tops)

    def testARoleOfTwoObjectsAnswersNone(self):
        """The plate has a "Left" face and the slot's tool has one, and each
        left a face in the cut. Asked for by the role alone, which of the two
        is meant is not told, and nothing answers; before, both did, and a
        caller took the first. The same for "Bottom": the plate's, and the
        slot's floor."""
        self.assertIsNotNone(_face_at(self.named, 0, 30, 5))
        self.assertIsNotNone(_face_at(self.named, 20, 43, 8.5))
        self.assertEqual(_related(self.named, ";Left"), [])
        self.assertEqual(_related(self.named, ";Bottom"), [])

    def testAnotherObjectsFaceDoesNotAnswerForThePlates(self):
        """After the step without names every face of the plate is asked for
        by the name it had: none of the slot tool's faces answers."""
        tool_faces = set()
        for i, face in enumerate(self.slotted.Shape.Faces):
            centre = face.CenterOfMass
            if 20 - 1e-6 <= centre.x <= 100 + 1e-6 and 40 - 1e-6 <= centre.y <= 46 + 1e-6:
                if centre.z < 10 - 1e-6:
                    tool_faces.add("Face%d" % (i + 1))
        self.assertEqual(len(tool_faces), 5)
        wrong = []
        shape = self.holed.Shape
        for i in range(1, len(shape.Faces) + 1):
            name = shape.getElementMappedName("Face%d" % i)
            got = _related(self.slotted, name)
            if set(got) & tool_faces:
                wrong.append("Face%d %s: %s" % (i, name, got))
        self.assertEqual(wrong, [])

    def testAShapeWithoutNamesAnswersWithNoElement(self):
        """Asked of the shape that has no names, nothing answers: before,
        the answer was "Left", which is no element of any shape."""
        shape = self.holed.Shape
        wrong = []
        for i in range(1, len(shape.Faces) + 1):
            name = shape.getElementMappedName("Face%d" % i)
            got = _related(self.bare, name)
            if got:
                wrong.append("Face%d %s: %s" % (i, name, got))
        self.assertEqual(wrong, [])


class RefineFromOlderFileTest(unittest.TestCase):
    """A Part::Refine read from a file of a build before it named its result.

    Its shape has no names. Made again it has them, and with that every name
    after it changes; what refers to an element after it is then found again
    by where the element is, which holds only while nothing else changed. So
    the document says at the opening that it wants a recompute -- one
    question for the whole document, as for a primitive of a file from before
    primitives had names. Only for a refine whose source has names to hand
    on and that something is made of: one that nothing uses asks nothing.

    Who answers No sees everything as before: no name in the refine, the
    features after it as they were saved; the first recompute of the refine
    by the user's own change makes the names. Who answers Yes has the names
    made while every element is still where it was, and each reference
    stands on the element it was on (register 1044).
    """

    def setUp(self):
        import tempfile
        import FreeCAD

        V = FreeCAD.Vector
        self.folder = tempfile.mkdtemp(prefix="RefineFromOlderFileTest")
        doc = FreeCAD.newDocument("RefineFromOlderFileTest")
        left = doc.addObject("Part::Box", "Left")
        right = doc.addObject("Part::Box", "Right")
        right.Placement.Base = V(10, 0, 0)
        fuse = doc.addObject("Part::Fuse", "Fuse")
        fuse.Base, fuse.Tool, fuse.Refine = left, right, False
        refine = doc.addObject("Part::Refine", "Refine")
        refine.Source = fuse
        unused = doc.addObject("Part::Refine", "Unused")
        unused.Source = fuse
        tool = doc.addObject("Part::Cylinder", "Tool")
        tool.Radius, tool.Height = 2, 30
        tool.Placement.Base = V(5, 5, -10)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = refine, tool
        doc.recompute()
        # the two refines as the older build left them: the same solid, no name
        for obj in (refine, unused):
            bare = Part.Shape()
            bare.importBrepFromString(obj.Shape.exportBrepToString())
            obj.Shape = bare
            obj.purgeTouched()
        cut.touch()
        doc.recompute()
        fillet = doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = cut
        fillet.Edges = [(self.edgeAt(cut, 10, 0, 10), 1.0, 1.0)]
        doc.recompute()
        self.assertEqual(refine.Shape.ElementMapSize, 0)
        self.assertTrue(fillet.isValid())
        self.saved = self.state(doc)
        path = self.folder + "/older.FCStd"
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.doc = FreeCAD.openDocument(path)

    def tearDown(self):
        import shutil
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)
        shutil.rmtree(self.folder, ignore_errors=True)

    @staticmethod
    def edgeAt(obj, x, y, z):
        for i, edge in enumerate(obj.Shape.Edges):
            centre = edge.CenterOfMass
            if abs(centre.x - x) < 1e-6 and abs(centre.y - y) < 1e-6 and abs(centre.z - z) < 1e-6:
                return i + 1
        return None

    @staticmethod
    def state(doc):
        """What the fillet is on, and every name of the cut"""
        cut = doc.getObject("Cut").Shape
        names = [cut.getElementMappedName("Face%d" % (i + 1)) for i in range(len(cut.Faces))]
        names += [cut.getElementMappedName("Edge%d" % (i + 1)) for i in range(len(cut.Edges))]
        return {"on": doc.getObject("Fillet").EdgeLinks[1], "names": names}

    def testTheDocumentAsksAtTheOpening(self):
        self.assertIn("MigrationPending", self.doc.getObject("Refine").State)
        self.assertNotIn("MigrationPending", self.doc.getObject("Unused").State)

    def testAnsweredNoAllIsAsItWasSaved(self):
        self.assertEqual(self.doc.getObject("Refine").Shape.ElementMapSize, 0)
        self.assertEqual(self.state(self.doc), self.saved)
        for name in ("Refine", "Cut", "Fillet"):
            self.assertTrue(self.doc.getObject(name).isValid(), name)

    def testAnsweredYesTheNamesAreMadeAndTheReferenceStands(self):
        self.doc.recompute()
        refine, cut, fillet = (self.doc.getObject(n) for n in ("Refine", "Cut", "Fillet"))
        self.assertGreater(refine.Shape.ElementMapSize, 0)
        self.assertNotIn("MigrationPending", refine.State)
        for obj in (refine, cut, fillet):
            self.assertTrue(obj.isValid(), obj.Name)
        self.assertNotEqual(self.state(self.doc)["names"], self.saved["names"])
        on = fillet.EdgeLinks[1]
        self.assertEqual(len(on), 1)
        self.assertEqual(on[0], "Edge%d" % self.edgeAt(cut, 10, 0, 10))
        # a fillet of radius 1 along the edge of length 20
        taken = (1 - math.pi / 4) * 20
        self.assertAlmostEqual(fillet.Shape.Volume, cut.Shape.Volume - taken, places=6)


class RelatedElementsCertainTest(unittest.TestCase):
    """What came of an element answers for it; what is only related to it does not.

    A hole on the plate's rear edge splits the rear face in two: both halves
    came of the one face. Then the right half is cut away. Asked for the
    right half, the lookup answered with the left one: the two have the face
    they came of in common, and that was enough. The left half is not the
    right half -- a reference that follows the answer by itself, in a
    recompute, is on another face and nobody was asked. Nothing answers now.
    A caller that shows a guess to the user as a guess asks for the related
    elements too, and is told that this is what it got (register 1048).
    """

    def setUp(self):
        import FreeCAD

        V = FreeCAD.Vector
        self.doc = FreeCAD.newDocument("RelatedElementsCertainTest")
        plate = self.doc.addObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 120, 60, 10
        hole = self.doc.addObject("Part::Cylinder", "HoleTool")
        hole.Radius, hole.Height = 4, 30
        hole.Placement.Base = V(43, 60, -5)
        self.holed = self.doc.addObject("Part::Cut", "Holed")
        self.holed.Base, self.holed.Tool = plate, hole
        trim = self.doc.addObject("Part::Box", "TrimTool")
        trim.Length, trim.Width, trim.Height = 90, 20, 20
        trim.Placement.Base = V(43, 50, -5)
        self.trimmed = self.doc.addObject("Part::Cut", "Trimmed")
        self.trimmed.Base, self.trimmed.Tool = self.holed, trim
        self.doc.recompute()
        # the two halves of the rear face, as the cut with the hole names them
        self.left = self.holed.Shape.getElementMappedName(_face_at(self.holed, 19.5, 60, 5))
        self.right = self.holed.Shape.getElementMappedName(_face_at(self.holed, 83.5, 60, 5))

    def tearDown(self):
        import FreeCAD

        FreeCAD.closeDocument(self.doc.Name)

    @staticmethod
    def asked(obj, name):
        """The answer with the related elements asked for: the elements, and
        whether they are only related"""
        elements, related = Part.getRelatedElements(obj, name, related=True)
        return sorted(str(index) for _, index in elements), related

    def testTheShapesAreThere(self):
        self.assertTrue(self.holed.isValid())
        self.assertTrue(self.trimmed.isValid())
        # the left half is as it was, the right one is gone
        self.assertIsNotNone(_face_at(self.trimmed, 19.5, 60, 5))
        self.assertFalse(
            [f for f in self.trimmed.Shape.Faces if f.CenterOfMass.x > 47 and f.CenterOfMass.y > 59]
        )

    def testAHalfThatStaysAnswersForItself(self):
        there = _face_at(self.trimmed, 19.5, 60, 5)
        self.assertEqual(_related(self.trimmed, self.left), [there])
        self.assertEqual(self.asked(self.trimmed, self.left), ([there], False))

    def testTheOtherHalfDoesNotAnswerForAHalfThatIsGone(self):
        self.assertEqual(_related(self.trimmed, self.right), [])

    def testAskedForTheOtherHalfIsToldAsRelated(self):
        there = _face_at(self.trimmed, 19.5, 60, 5)
        self.assertEqual(self.asked(self.trimmed, self.right), ([there], True))
        # and what the shape remembers of an answer does not change the next
        self.assertEqual(_related(self.trimmed, self.right), [])
        self.assertEqual(self.asked(self.trimmed, self.right), ([there], True))

    def testBothHalvesComeOfTheWholeFace(self):
        halves = sorted([_face_at(self.holed, 19.5, 60, 5), _face_at(self.holed, 83.5, 60, 5)])
        self.assertEqual(_related(self.holed, ";Rear"), halves)
        self.assertEqual(self.asked(self.holed, ";Rear"), (halves, False))

    def top(self, obj):
        """The one face of obj that lies in the plate's upper side"""
        tops = [
            "Face%d" % (i + 1)
            for i, face in enumerate(obj.Shape.Faces)
            if all(abs(v.Point.z - 10) < 1e-6 for v in face.Vertexes)
        ]
        self.assertEqual(len(tops), 1, tops)
        return tops[0]

    def testAFaceNamedAnewIsItsRoleInThatObject(self):
        # A compound names the plate's top anew and does nothing else to it.
        # Then it takes the plate with the hole in it: that top is made of
        # the plate's "Top", and the compound's old name of it stands nowhere
        # in its history. It is the plate's "Top" all the same, and what came
        # of that is certain.
        both = self.doc.addObject("Part::Compound", "Both")
        both.Links = [self.doc.getObject("Plate")]
        self.doc.recompute()
        asked = both.Shape.getElementMappedName(self.top(both))
        self.assertTrue(asked.startswith("Top;:H"), asked)
        both.Links = [self.holed]
        self.doc.recompute()
        there = self.top(both)
        self.assertIn(";:M", both.Shape.getElementMappedName(there))
        self.assertEqual(self.asked(both, asked), ([there], False))
        self.assertEqual(_related(both, asked), [there])

    def testTheFaceItCameOfAnswersOnceTheCutIsGone(self):
        import FreeCAD

        # Asked by the name the top had while the hole cut it. The hole is
        # moved off the plate: the top is the plate's own again, the face
        # the asked one came of.
        asked = self.holed.Shape.getElementMappedName(self.top(self.holed))
        self.assertIn(";:M", asked)
        self.doc.getObject("HoleTool").Placement.Base = FreeCAD.Vector(43, 200, -5)
        self.doc.recompute()
        there = self.top(self.holed)
        self.assertNotIn(";:M", self.holed.Shape.getElementMappedName(there))
        self.assertEqual(self.asked(self.holed, asked), ([there], False))
        self.assertEqual(_related(self.holed, asked), [there])

    def testBothHalvesAreAnsweredByTheWholeOnceTheCutIsGone(self):
        import FreeCAD

        # The hole moved off the plate: the rear face is whole again, and it
        # is what each half came of. Both are answered by it, as certain: two
        # references, one element -- a list of references takes it once
        # (the row GuiPanelWholeTakenOnce).
        self.doc.getObject("HoleTool").Placement.Base = FreeCAD.Vector(43, 200, -5)
        self.doc.recompute()
        whole = _face_at(self.holed, 60, 60, 5)
        self.assertIsNotNone(whole)
        for half in (self.left, self.right):
            self.assertEqual(self.asked(self.holed, half), ([whole], False))
            self.assertEqual(_related(self.holed, half), [whole])
