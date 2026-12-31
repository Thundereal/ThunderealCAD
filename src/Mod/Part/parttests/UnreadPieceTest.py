# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value that stands in the XML and could not be read is not written over by an empty one.

Register 1587. A property whose reading threw showed its type's own value, the object was valid,
and the next save of it wrote that: what the file had was gone for good, and nothing but a line in
the report had said so.

Claims, for a number, a number that has its default again, a list and, in a folder, a mesh, each
damaged in the file so that its reader throws:
  - the object is in error, with the value's name in the reason, and what follows is read;
  - saved, also where the object itself was changed, in a file and in a folder, from the one form
    into the other, what the file had stands there byte for byte; repaired there, it is read;
  - given a value, it is lost no more, and that one is saved; that undone, it is as it was found.
And an object that is made of such a value is not made anew of the default it shows: a box with
its length damaged keeps its shape through every recompute and save, until it is given a length.
A value the object makes itself is mended by a recompute. Of a type it had in an older file, it
goes back under that one. The same with the recompute in a worker process, and in an import.
What a piece names beside it is in tests/src/App/UnreadPiece.cpp.
"""

import os
import re
import zipfile

import ArchiveMembers
import FreeCAD
import Mesh
import Part

from .LostFileSaveTest import LostFileSaveTest as _Base
from .LostFileSaveTest import _Heard

# By property of the object Held: the value, and in its text the damage
VALUES = {
    "Count": (5, '<Integer value="5"/>', '<Integer valeu="5"/>'),
    "Same": (0, '<Integer value="0"/>', '<Integer valeu="0"/>'),
    "Numbers": ([1.5, 2.5], '<FloatList count="2"', '<FloatList cuont="2"'),
    "Net": (None, '<Points Count="8">', '<Points Cuont="8">'),
}


class UnreadPieceTest(_Base):
    def filled(self):
        doc = FreeCAD.newDocument("Pieces")
        doc.UndoMode = 1
        held = doc.addObject("App::FeaturePython", "Held")
        held.addProperty("App::PropertyInteger", "Count")
        held.addProperty("App::PropertyInteger", "Same")
        held.addProperty("App::PropertyFloatList", "Numbers")
        held.addProperty("Mesh::PropertyMeshKernel", "Net")
        held.addProperty("App::PropertyString", "Zlast")
        held.Count, held.Same, held.Numbers = 5, 0, [1.5, 2.5]
        held.Net = Mesh.createBox(1, 2, 3)
        held.Zlast = "last"
        doc.addObject("App::FeatureTest", "After").String = "after"
        doc.recompute()
        return doc

    def saved(self, form):
        """The document as a file or a folder, and where the text of Held is"""
        doc = self.filled()
        # Each its own: one test saves many
        self.saves = getattr(self, "saves", 0) + 1
        path = self.path("made%d" % self.saves + (".TStd" if form == "file" else ""))
        if form == "folder":
            os.makedirs(path)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def text(self, path, name="Held"):
        if os.path.isdir(path):
            with open(os.path.join(path, name + ".xml"), encoding="utf-8", newline="") as file:
                return file.read()
        with zipfile.ZipFile(path) as archive:
            return ArchiveMembers.read(archive, "Document.xml").decode("utf-8")

    def write(self, path, text, name="Held"):
        if os.path.isdir(path):
            with open(os.path.join(path, name + ".xml"), "w", encoding="utf-8",
                      newline="") as file:
                file.write(text)
            return
        entries = list(ArchiveMembers.members(path))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for info, data in entries:
                archive.writestr(info.filename,
                                 text.encode("utf-8") if info.filename == "Document.xml" else data)

    def piece(self, path, name):
        found = re.search(r'<Property name="%s"[^>]*>(.*?)</Property>' % name, self.text(path),
                          re.S)
        return found.group(1).strip()

    def names(self, form):
        """The mesh stands in the XML of a folder only"""
        return [name for name in VALUES if name != "Net" or form == "folder"]

    def damaged(self, form, name):
        path = self.saved(form)
        _value, right, wrong = VALUES[name]
        text = self.text(path)
        self.assertEqual(self.piece(path, name).count(right), 1, name)
        at = text.index(right, text.index('<Property name="%s"' % name))
        self.write(path, text[:at] + wrong + text[at + len(right):])
        return path

    def value(self, doc, name):
        return doc.Held.Net.CountFacets if name == "Net" else getattr(doc.Held, name)

    def whole(self, name):
        return 12 if name == "Net" else VALUES[name][0]

    def cases(self):
        for form in ("file", "folder"):
            for name in self.names(form):
                yield form, name

    def assertRepaired(self, path, name):
        """What the save left is what was there: with the damage mended it is read"""
        _value, right, wrong = VALUES[name]
        text = self.text(path)
        self.assertEqual(text.count(wrong), 1)
        self.write(path, text.replace(wrong, right))
        doc = FreeCAD.openDocument(path)
        self.assertEqual(self.value(doc, name), self.whole(name))
        self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
        FreeCAD.closeDocument(doc.Name)

    def assertTold(self, heard, what, *names):
        """A save says `what` once, of these; without any it does not"""
        told = [line for line in heard.lines if what in line]
        self.assertEqual(len(told), 1 if names else 0, heard.lines)
        for name in names:
            self.assertIn(name, told[0])

    def testItIsSaidAndWhatFollowsIsRead(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                doc = FreeCAD.openDocument(self.damaged(form, name))
                self.assertFalse(doc.Held.isValid())
                self.assertIn("cannot be read", doc.Held.getStatusString())
                self.assertEqual((doc.Held.Zlast, doc.After.String), ("last", "after"))
                self.assertTrue(doc.After.isValid())
                FreeCAD.closeDocument(doc.Name)

    def testASaveWritesWhatWasThere(self):
        for form, name in self.cases():
            for edit in ("nothing", "another object", "its object"):
                with self.subTest(form=form, name=name, edit=edit):
                    path = self.damaged(form, name)
                    had = self.piece(path, name)
                    doc = FreeCAD.openDocument(path)
                    if edit == "another object":
                        doc.After.String = "edited"
                    elif edit == "its object":
                        doc.Held.Zlast = "edited"
                        doc.recompute()
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)
                    self.assertEqual(self.piece(path, name), had)
                    self.assertRepaired(path, name)

    def withDamage(self, path, name, right, wrong):
        text = self.text(path, name)
        self.assertEqual(text.count(right), 1, right)
        self.write(path, text.replace(right, wrong), name)

    def testNorByAWorker(self):
        """The same with the recompute in worker processes: one reads a copy that has the
        same piece in it"""
        doc = FreeCAD.newDocument("Boxes")
        box = doc.addObject("Part::Box", "Held")
        box.Length, box.Width, box.Height = 77, 5, 3
        doc.addObject("Part::Compound", "Reader").Links = [box]
        doc.addObject("Part::Box", "Other")
        doc.recompute()
        path = self.path("worker.TStd")
        doc.saveAs(path)
        volume = box.Shape.Volume
        FreeCAD.closeDocument(doc.Name)
        self.withDamage(path, "Held", '<Float value="77"/>', '<Float valeu="77"/>')
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        doc = FreeCAD.openDocument(path)
        doc.Other.Length = 4
        doc.Held.touch()
        doc.Reader.touch()
        pool = FreeCAD.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual((info["Applied"], info["Failed"]), (1, 0), info)
        self.assertAlmostEqual(doc.Other.Shape.Volume, 400)
        self.assertAlmostEqual(doc.Held.Shape.Volume, volume)
        self.assertAlmostEqual(doc.Reader.Shape.Volume, volume)
        self.assertIn("cannot be read", doc.Held.getStatusString())
        doc.save()
        self.assertIn('<Float valeu="77"/>', self.text(path))

    def testAnImportHasNoPieceAndIsNotMade(self):
        """Its text is another document's: lost, and nothing is made of the default"""
        path = self.damagedBox("source.TStd")
        source = FreeCAD.openDocument(path)
        volume = source.Held.Shape.Volume
        doc = FreeCAD.newDocument("Target")
        (held,) = doc.copyObject([source.Held])
        held.touch()
        doc.recompute()
        self.assertAlmostEqual(held.Shape.Volume, volume)
        self.assertIn("cannot be read", held.getStatusString())
        # The file says it, as there is no piece in it to say so
        for form in ("file", "folder"):
            with self.subTest(form=form):
                path = self.path("target" + (".TStd" if form == "file" else ""))
                if form == "folder":
                    os.makedirs(path)
                with _Heard() as heard:
                    doc.saveCopy(path)
                self.assertTold(heard, "was saved without", held.Label + ".Length")
                self.assertEqual(self.text(path).count(' unread="1"'), 1)
                again = FreeCAD.openDocument(path)
                again.Held.touch()
                again.recompute()
                self.assertAlmostEqual(again.Held.Shape.Volume, volume)
                self.assertIn("cannot be read", again.Held.getStatusString())
                again.Held.Width = 6
                again.recompute()
                self.assertAlmostEqual(again.Held.Shape.Volume, volume)
                with _Heard() as heard:
                    again.save()
                self.assertTold(heard, "was saved without", again.Held.Label + ".Length")
                self.assertEqual(self.text(path).count(' unread="1"'), 1)
                again.Held.Length = 2
                again.recompute()
                self.assertTrue(again.Held.isValid(), again.Held.getStatusString())
                self.assertAlmostEqual(again.Held.Shape.Volume, 36)
                with _Heard() as heard:
                    again.save()
                self.assertTold(heard, "was saved without")
                self.assertNotIn(' unread="1"', self.text(path))
                FreeCAD.closeDocument(again.Name)
        held.Length = 2
        doc.recompute()
        self.assertTrue(held.isValid(), held.getStatusString())
        self.assertAlmostEqual(held.Shape.Volume, 30)

    def damagedBox(self, name):
        doc = FreeCAD.newDocument("Boxes")
        box = doc.addObject("Part::Box", "Held")
        box.Length, box.Width, box.Height = 77, 5, 3
        doc.recompute()
        path = self.path(name)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.withDamage(path, "Held", '<Float value="77"/>', '<Float valeu="77"/>')
        return path

    def testAnElementOfAnotherName(self):
        """Not found, a value was read without it: empty, and good (register 1602)"""
        for name, (value, right, _wrong) in VALUES.items():
            if name == "Net":
                continue
            element = re.match(r"<(\w+)", right).group(1)
            with self.subTest(name=name):
                path = self.saved("file")
                had = self.piece(path, name)
                other = had.replace("<" + element, "<New" + element)
                other = other.replace("</" + element, "</New" + element)
                self.assertNotEqual(other, had)
                self.write(path, self.text(path).replace(
                    *("<Property name=\"%s\"%s" % (name, tail) for tail in self.tails(
                        path, name, had, other))))
                self.assertEqual(self.piece(path, name), other)
                doc = FreeCAD.openDocument(path)
                self.assertFalse(doc.Held.isValid())
                self.assertIn("cannot be read", doc.Held.getStatusString())
                self.assertEqual((doc.Held.Zlast, doc.After.String), ("last", "after"))
                doc.Held.Zlast = "edited"
                doc.recompute()
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                self.assertEqual(self.piece(path, name), other)

    def testAShapeUnderAnotherName(self):
        """Its reader asks for the end of the element too, which is not there: that is no end of
        all that follows"""
        for form in ("file", "folder"):
            with self.subTest(form=form):
                doc = FreeCAD.newDocument("Shapes")
                held = doc.addObject("App::FeaturePython", "Held")
                held.addProperty("Part::PropertyPartShape", "Solid")
                held.addProperty("App::PropertyString", "Zlast")
                held.Solid, held.Zlast = Part.makeCylinder(3, 7), "last"
                doc.addObject("App::FeatureTest", "After").String = "after"
                doc.recompute()
                path = self.path("shape" + (".TStd" if form == "file" else ""))
                if form == "folder":
                    os.makedirs(path)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                right = self.piece(path, "Solid")
                self.assertEqual(right.count("<Part "), 1, right)
                wrong = right.replace("<Part ", "<NewPart ").replace("</Part>", "</NewPart>")
                self.write(path, self.text(path).replace(right, wrong))
                doc = FreeCAD.openDocument(path)
                self.assertIn("stored Solid cannot be read", doc.Held.getStatusString())
                self.assertEqual((doc.Held.Zlast, doc.After.String), ("last", "after"))
                doc.Held.Zlast = "edited"
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                self.assertEqual(self.piece(path, "Solid"), wrong)
                self.write(path, self.text(path).replace(wrong, right))
                doc = FreeCAD.openDocument(path)
                self.assertAlmostEqual(doc.Held.Solid.Volume, 9 * 7 * 3.141592653589793, 5)
                self.assertEqual(doc.Held.Zlast, "edited")
                self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                FreeCAD.closeDocument(doc.Name)

    def testAListWithSomeOfItsItems(self):
        """It says how many it has and has fewer: words, which have an element each, and
        numbers, which are read out of one stream. It could not be read, and all that is
        there of it stays"""
        for form in ("file", "folder"):
            for name, value, item in (
                    ("Names", ["a", "b", "c", "d", "e"], '<String value="d"/>'),
                    ("Lengths", [1.5, 2.5, 3.5, 47.8125, 5.5], "47.8125")):
                with self.subTest(form=form, name=name):
                    doc = FreeCAD.newDocument("Short")
                    held = doc.addObject("App::FeaturePython", "Held")
                    held.addProperty("App::PropertyStringList", "Names")
                    held.addProperty("App::PropertyFloatList", "Lengths")
                    held.addProperty("App::PropertyString", "Zlast")
                    held.Zlast = "last"
                    setattr(held, name, value)
                    doc.recompute()
                    path = self.path("short%s" % name + (".TStd" if form == "file" else ""))
                    if form == "folder":
                        os.makedirs(path)
                    doc.saveAs(path)
                    FreeCAD.closeDocument(doc.Name)
                    self.withDamage(path, "Held", item, "")
                    had = self.piece(path, name)
                    doc = FreeCAD.openDocument(path)
                    self.assertIn("cannot be read", doc.Held.getStatusString())
                    self.assertEqual(doc.Held.Zlast, "last")
                    doc.Held.Zlast = "edited"
                    doc.recompute()
                    doc.save()
                    self.assertEqual(self.piece(path, name), had)
                    setattr(doc.Held, name, value[:1])
                    doc.recompute()
                    self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                    doc.save()
                    self.assertNotEqual(self.piece(path, name), had)
                    FreeCAD.closeDocument(doc.Name)

    def testAPropertyWithNothingInIt(self):
        """Who wrote it had nothing to write: it is empty, and nothing is said or kept"""
        path = self.saved("file")
        had = self.piece(path, "Numbers")
        self.write(path, self.text(path).replace(had, ""))
        said = []

        def told(_who, text, level):
            if level in ("Warning", "Error"):
                said.append(text)

        FreeCAD.Console.AttachObserver(told)
        try:
            doc = FreeCAD.openDocument(path)
        finally:
            FreeCAD.Console.DetachObserver(told)
        self.assertEqual([text for text in said if "Numbers" in text or "not found" in text], [])
        self.assertEqual(list(doc.Held.Numbers), [])
        self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
        self.assertEqual(doc.Held.Zlast, "last")
        doc.Held.Zlast = "edited"
        doc.save()
        self.assertNotEqual(self.piece(path, "Numbers"), "")

    def testAGoodListOfOddNumbers(self):
        """Without an end or none at all: it is read whole, and nothing is said"""
        doc = FreeCAD.newDocument("Odd")
        held = doc.addObject("App::FeaturePython", "Held")
        held.addProperty("App::PropertyFloatList", "Lengths")
        held.Lengths = [1.5, float("inf"), float("-inf"), float("nan"), 5e-324, 2.5]
        doc.recompute()
        path = self.path("odd.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(path)
        self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
        got = doc.Held.Lengths
        self.assertEqual(got[:3] + got[4:], [1.5, float("inf"), float("-inf"), 5e-324, 2.5])
        self.assertNotEqual(got[3], got[3])

    def testAGeometryOfANewerProgram(self):
        """A list takes nothing but its own kind: the sketch is in error, and all that is
        there of its geometry stays"""
        doc = FreeCAD.newDocument("Newer")
        held = doc.addObject("Sketcher::SketchObject", "Held")
        held.addGeometry(Part.LineSegment(FreeCAD.Vector(3, 4), FreeCAD.Vector(5, 6)))
        held.addGeometry(Part.Point(FreeCAD.Vector(7, 8)))
        doc.recompute()
        path = self.path("newer.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.withDamage(path, "Held", 'type="Part::GeomPoint"', 'type="Part::GeomNewer"')
        had = self.piece(path, "Geometry")
        doc = FreeCAD.openDocument(path)
        self.assertIn("cannot be read", doc.Held.getStatusString())
        doc.Held.Label = "Renamed"
        doc.recompute()
        doc.save()
        self.assertEqual(self.piece(path, "Geometry"), had)

    def testASketchKeepsItsNumbersTogether(self):
        """A line of it is read in part; its constraints go by the numbers of what was read"""
        import Sketcher

        doc = FreeCAD.newDocument("Lines")
        held = doc.addObject("Sketcher::SketchObject", "Held")
        held.addGeometry(Part.LineSegment(FreeCAD.Vector(3, 4), FreeCAD.Vector(5, 6)))
        held.addGeometry(Part.LineSegment(FreeCAD.Vector(11, 12), FreeCAD.Vector(17, 12)))
        held.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 2))
        doc.recompute()
        path = self.path("sketch.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        # Both ends in one place, which a line cannot have
        self.withDamage(path, "Held", 'EndX="17"', 'EndX="11"')
        had = self.piece(path, "Geometry")
        doc = FreeCAD.openDocument(path)
        self.assertEqual(doc.Held.GeometryCount, 2)
        doc.Held.Label = "Renamed"
        with _Heard() as heard:
            doc.save()
        self.assertTold(heard, "was saved with only the part")
        self.assertEqual(self.piece(path, "Geometry"), had)
        doc.UndoMode = 1
        doc.openTransaction("Constrain")
        doc.Held.renameConstraint(0, "Width")
        doc.commitTransaction()
        with _Heard() as heard:
            doc.save()
        self.assertTold(heard, "was saved with only the part", "Renamed.Geometry")
        self.assertNotEqual(self.piece(path, "Geometry"), had)
        doc.undo()
        with _Heard() as heard:
            doc.save()
        self.assertTold(heard, "was saved with only the part")
        self.assertEqual(self.piece(path, "Geometry"), had, "undone")

    def tails(self, path, name, had, other):
        """What follows the name in its tag up to the end of its piece, and that with `other`"""
        text = self.text(path)
        begin = text.index('<Property name="%s"' % name) + len('<Property name="%s"' % name)
        end = text.index(had, begin) + len(had)
        return text[begin:end], text[begin:end].replace(had, other)

    def testTheLabelStopsNoRecompute(self):
        """No recompute reads it"""
        doc = FreeCAD.newDocument("Named")
        box = doc.addObject("Part::Box", "Held")
        box.Label = "The one"
        doc.recompute()
        path = self.path("named.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.withDamage(path, "Held", '<String value="The one"/>', '<String valeu="The one"/>')
        doc = FreeCAD.openDocument(path)
        doc.Held.Length = 2
        doc.recompute()
        self.assertAlmostEqual(doc.Held.Shape.Volume, 200)
        doc.save()
        self.assertIn('<String valeu="The one"/>', self.text(path))

    def testABoxIsNotMadeOfTheDefault(self):
        for form in ("file", "folder"):
            with self.subTest(form=form):
                doc = FreeCAD.newDocument("Boxes")
                box = doc.addObject("Part::Box", "Held")
                box.Length, box.Width, box.Height = 77, 5, 3
                cut = doc.addObject("Part::Compound", "Reader")
                cut.Links = [box]
                doc.recompute()
                path = self.path("box" + (".TStd" if form == "file" else ""))
                if form == "folder":
                    os.makedirs(path)
                doc.saveAs(path)
                volume = box.Shape.Volume
                FreeCAD.closeDocument(doc.Name)
                self.withDamage(path, "Held", '<Float value="77"/>', '<Float valeu="77"/>')
                doc = FreeCAD.openDocument(path)
                for step in range(2):
                    for obj in doc.Objects:
                        obj.touch()
                    doc.recompute()
                    self.assertAlmostEqual(doc.Held.Shape.Volume, volume)
                    self.assertAlmostEqual(doc.Reader.Shape.Volume, volume)
                    self.assertIn("cannot be read", doc.Held.getStatusString())
                    doc.save()
                    self.assertIn('<Float valeu="77"/>', self.text(path))
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(path)
                self.assertAlmostEqual(doc.Held.Shape.Volume, volume, msg="opened again")
                doc.Held.Length = 2
                doc.recompute()
                self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                self.assertAlmostEqual(doc.Held.Shape.Volume, 30)
                self.assertAlmostEqual(doc.Reader.Shape.Volume, 30)
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(path)
                self.assertAlmostEqual(doc.Held.Shape.Volume, 30)
                FreeCAD.closeDocument(doc.Name)

    def testOfAnOlderTypeItGoesBackUnderThatOne(self):
        """A length was a plain number once, and is read by a way of its own"""
        doc = FreeCAD.newDocument("Older")
        doc.addObject("Part::Box", "Held").Length = 77
        doc.recompute()
        volume = doc.Held.Shape.Volume
        path = self.path("older.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        old = r'(<Property name="Length" type="[^"]*)PropertyLength"'
        text, count = re.subn(old, r'\1PropertyFloat"', self.text(path))
        self.assertEqual(count, 1)
        self.write(path, text)
        doc = FreeCAD.openDocument(path)
        self.assertEqual(doc.Held.Length.Value, 77, "of the older type, whole")
        FreeCAD.closeDocument(doc.Name)
        self.write(path, text)
        self.withDamage(path, "Held", '<Float value="77"/>', '<Float valeu="77"/>')
        doc = FreeCAD.openDocument(path)
        doc.Held.touch()
        doc.recompute()
        self.assertAlmostEqual(doc.Held.Shape.Volume, volume)
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        self.assertRegex(self.text(path), old.replace("PropertyLength", "PropertyFloat"))
        self.withDamage(path, "Held", '<Float valeu="77"/>', '<Float value="77"/>')
        self.assertEqual(FreeCAD.openDocument(path).Held.Length.Value, 77)

    def testWhatItMakesItselfIsMended(self):
        """An output, and one that a formula gives its value"""
        doc = FreeCAD.newDocument("Made")
        held = doc.addObject("App::FeatureTestColumn", "Held")
        held.Column = "XY"
        box = doc.addObject("Part::Box", "Bound")
        box.setExpression("Length", "3 * 9")
        doc.recompute()
        made, volume = held.Value, box.Shape.Volume
        self.assertNotEqual(made, 0)
        path = self.path("own.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.withDamage(path, "Held", '<Integer value="%d"/>' % made, '<Integer valeu="1"/>')
        self.withDamage(path, "Bound", '<Float value="27"/>', '<Float valeu="27"/>')
        doc = FreeCAD.openDocument(path)
        doc.recompute()
        for obj in (doc.Held, doc.Bound):
            self.assertTrue(obj.isValid(), obj.getStatusString())
        self.assertEqual((doc.Held.Value, doc.Bound.Length.Value), (made, 27))
        self.assertAlmostEqual(doc.Bound.Shape.Volume, volume)

    def testFromTheOneFormIntoTheOther(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                path = self.damaged(form, name)
                had = self.piece(path, name)
                doc = FreeCAD.openDocument(path)
                to = self.path("other" + (".TStd" if form == "folder" else ""))
                if form == "file":
                    os.makedirs(to)
                doc.saveCopy(to)
                FreeCAD.closeDocument(doc.Name)
                self.assertEqual(self.piece(to, name), had)
                self.assertRepaired(to, name)
                if form == "file":
                    self.removeTree(to)

    def removeTree(self, path):
        import shutil

        shutil.rmtree(path)

    def testGivenAValueItIsLostNoMore(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                path = self.damaged(form, name)
                had = self.piece(path, name)
                doc = FreeCAD.openDocument(path)
                doc.UndoMode = 1
                doc.openTransaction("Set")
                setattr(doc.Held, name, {"Count": 9, "Same": 9, "Numbers": [9.5],
                                         "Net": Mesh.createBox(2, 2, 2)}[name])
                doc.recompute()
                doc.commitTransaction()
                self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                doc.save()
                self.assertNotIn(VALUES[name][2], self.text(path))
                doc.undo()
                doc.save()
                self.assertEqual(self.piece(path, name), had, "undone")
                FreeCAD.closeDocument(doc.Name)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in UnreadPieceTest.__dict__:
        setattr(UnreadPieceTest, _name, None)
del _Base
