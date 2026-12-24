# -*- coding: utf-8 -*-
# Tests for the element-name mapping exposed on a shape: setElementName and
# eraseElementName.
#
# eraseElementName takes one string and has to decide for itself whether it was
# given an element name or a mapped name, so most of what is checked here is
# that the split lands the right way round.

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
