# SPDX-License-Identifier: LGPL-2.1-or-later
"""A damaged entry of a document costs what is in it, or is made of it, and nothing else.

Register 1342. A document's values are entries of its archive. One that could not
be unpacked was read over by the reader, and stopped the open where it was read a
second time, for the document's history: nothing of the document could be opened for
the damage of one value. Here every entry in turn is damaged, whatever is in it.

In a .TStd a compound's file has its parts by the names of their files
(docs/SharedShapeStorage.md sec 11.6), so it goes with one of them.
"""

import hashlib
import os
import re
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD
import Part

import ArchiveMembers

FORMATS = (".TStd", ".FCStd")
# Not values: a note for who looks into the archive, and what the open cannot do without
NOT_VALUES = ("README.txt", "Document.xml")
# What a value's file has only by the name of another's
MADE_OF = {"blobs/Box.Shape.brp": "Both.Shape", "blobs/Plain.Shape.brp": "Both.Shape"}


class DamagedEntryTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-damaged-entry-")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def fill(self, held):
        """More of the document, for a class made from this one"""

    def made(self, ext, height=11):
        """The file of a document with a value of each kind that is an entry, or its
        folder where there is no ext. Never read by this process"""
        import Mesh
        import Points

        doc = FreeCAD.newDocument("Whole")
        box = doc.addObject("Part::Box", "Box")
        box.Height = height - 1
        doc.addObject("Part::Feature", "Plain").Shape = Part.makeCylinder(6, height)
        doc.addObject("Part::Compound", "Both").Links = [box, doc.Plain]
        doc.addObject("Mesh::Feature", "Net").Mesh = Mesh.createBox(7, 8, 9)
        cloud = Points.Points()
        cloud.addPoints([(i, 2 * i, 3 * i) for i in range(40)])
        doc.addObject("Points::Feature", "Cloud").Points = cloud
        note = self.path("note.txt")
        with open(note, "w", encoding="ascii") as out:
            out.write("a line of the note\n" * 30)
        held = doc.addObject("App::FeaturePython", "Held")
        for kind, name, value in (
            ("App::PropertyFileIncluded", "Note", note),
            ("App::PropertyFloatList", "Floats", [i / 7 for i in range(40)]),
            ("App::PropertyVectorList", "Vectors", [FreeCAD.Vector(i, 1, 2) for i in range(40)]),
            ("App::PropertyPlacementList", "Places", [FreeCAD.Placement()] * 20),
            ("App::PropertyMatrixList", "Matrices", [FreeCAD.Matrix()] * 20),
            ("App::PropertyColorList", "Colors", [(1.0, 0.0, 0.5, 0.0)] * 20),
            ("Part::PropertyTopoShapeList", "Shapes", [Part.makeBox(1, 2, 3)] * 2),
        ):
            held.addProperty(kind, name)
            setattr(held, name, value)
        self.fill(held)
        doc.recompute()
        path = self.path("whole" + ext)
        if not ext:
            os.mkdir(path)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def values(self, doc):
        """Each value as a text, by the entry that has it"""

        def shape(value):
            return "none" if value.isNull() else "%d %.3f" % (len(value.Faces), value.Volume)

        told = {}
        for name in ("Box", "Plain", "Both"):
            told[name + ".Shape"] = shape(doc.getObject(name).Shape)
        told["Net.Mesh"] = str(getattr(doc.Net.Mesh, "CountFacets", 0))
        told["Cloud.Points"] = str(getattr(doc.Cloud.Points, "CountPoints", 0))
        held = doc.Held
        note = held.Note
        told["Held.Note"] = "none"
        if note and os.path.exists(note):
            with open(note, encoding="latin-1") as text:
                told["Held.Note"] = text.read()
        for name in ("Floats", "Vectors", "Places", "Matrices", "Colors"):
            told["Held." + name] = repr(getattr(held, name))
        told["Held.Shapes"] = " ".join(shape(each) for each in held.Shapes)
        return told

    def entries(self, path):
        with zipfile.ZipFile(path) as archive:
            return [info.filename for info in archive.infolist()]

    def damaged(self, path, entry, how):
        """A copy of the file with one entry damaged"""
        out = self.path("damaged" + os.path.splitext(path)[1])
        shutil.copyfile(path, out)
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo(entry)
        with open(out, "r+b") as file:
            if how == "header":
                file.seek(info.header_offset)
                file.write(b"\0\0\0\0")
            else:
                file.seek(info.header_offset + 26)
                lengths = file.read(4)
                start = info.header_offset + 30
                start += int.from_bytes(lengths[:2], "little")
                start += int.from_bytes(lengths[2:], "little")
                file.seek(start)
                file.write(b"\xff" * info.compress_size)
        return out

    def ownOf(self, entry, values):
        """What the entry has: the values that may be other than they were"""
        name = os.path.basename(entry)
        own = {value for value in values if re.match(re.escape(value) + r"\b", name)}
        if name == "note.txt":
            own.add("Held.Note")
        if entry in MADE_OF:
            own.add(MADE_OF[entry])
        return own

    def check(self, ext, ways, keep=lambda entry: True):
        path = self.made(ext)
        doc = FreeCAD.openDocument(path)
        had = self.values(doc)
        FreeCAD.closeDocument(doc.Name)
        self.assertNotIn("none", had.values())
        entries = [each for each in self.entries(path) if each not in NOT_VALUES and keep(each)]
        found = set()
        for entry in entries:
            found |= self.ownOf(entry, had)
            for how in ways:
                with self.subTest(ext=ext, entry=entry, how=how):
                    doc = None
                    try:
                        doc = FreeCAD.openDocument(self.damaged(path, entry, how))
                        now = self.values(doc)
                        own = self.ownOf(entry, had)
                        for value in had:
                            if value not in own:
                                self.assertEqual(now[value], had[value], value)
                    finally:
                        for name in list(FreeCAD.listDocuments()):
                            FreeCAD.closeDocument(name)
        return found, set(had)

    def testAnyEntryDamaged(self):
        for ext in FORMATS:
            found, every = self.check(ext, ("content", "header"))
            # Else the entries of some value were not damaged at all
            self.assertEqual(found, every, ext)

    def testAnyEntryDamagedReadInTurn(self):
        """As the archive is read where its list of entries cannot be"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ArchiveRandomAccess", False)
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for ext in FORMATS:
            self.check(ext, ("content",))

    def testTheGoodCopyAfterTheDamagedOne(self):
        """What a damaged document lacks another one with the same shapes has (1487)"""
        height = 20
        for ext in FORMATS:
            for name in ("Box", "Plain", "Both"):
                # Of a size this process never read: it may have those shapes still
                height += 1
                path = self.made(ext, height)
                entry = [each for each in self.entries(path) if each.endswith(name + ".Shape.brp")]
                self.assertEqual(len(entry), 1, ext)
                with self.subTest(ext=ext, entry=entry[0]):
                    try:
                        broken = FreeCAD.openDocument(self.damaged(path, entry[0], "content"))
                        self.assertEqual(self.values(broken)[name + ".Shape"], "none")
                        good = FreeCAD.openDocument(path)
                        self.assertNotIn("none", self.values(good).values())
                    finally:
                        for each in list(FreeCAD.listDocuments()):
                            FreeCAD.closeDocument(each)

    def testReadAgainFromAFilePutRight(self):
        """What was lacking is there now, and the document need not be closed for it"""
        for number, ext in enumerate(FORMATS):
            with self.subTest(ext=ext):
                path = self.made(ext, 40 + number)  # of a size not read before, as above
                entry = [each for each in self.entries(path) if each.endswith("Box.Shape.brp")][0]
                here = self.damaged(path, entry, "content")
                doc = FreeCAD.openDocument(here)
                self.assertEqual(self.values(doc)["Box.Shape"], "none")
                shutil.copyfile(path, here)
                doc.restore()
                self.assertNotIn("none", self.values(doc).values())
                FreeCAD.closeDocument(doc.Name)

    def testOneDamagedToNameItself(self):
        """So that it is made of itself: the open ends, and the rest is there"""
        files = self.made("", 50)
        both = os.path.join(files, "blobs", "Both.Shape.brp")
        with open(both, "rb") as file:
            data = file.read()
        names = sorted(set(re.findall(rb"\b[0-9a-f]{40}\b", data)))
        self.assertEqual(len(names), 2)
        own = hashlib.sha1(data).hexdigest().encode("ascii")
        for others in (names[:1], names):
            with self.subTest(others=len(others)):
                now = data
                for name in others:
                    now = now.replace(name, own)
                with open(both, "wb") as file:
                    file.write(now)
                doc = FreeCAD.openDocument(files)
                values = self.values(doc)
                self.assertEqual(values["Both.Shape"], "none")
                self.assertNotIn("none", [values["Box.Shape"], values["Plain.Shape"]])
                FreeCAD.closeDocument(doc.Name)

    def testWithoutAHistory(self):
        history = ArchiveMembers.HistoryLeftOut()
        self.addCleanup(history.release)
        for ext in FORMATS:
            self.check(ext, ("content",))

    def testTheDocumentItselfDamaged(self):
        """Its Document.xml: refused, with nothing left open and the file as it is"""
        for ext in FORMATS:
            path = self.made(ext)
            for how in ("content", "header"):
                with self.subTest(ext=ext, how=how):
                    file = self.damaged(path, "Document.xml", how)
                    with open(file, "rb") as data:
                        was = data.read()
                    with self.assertRaises(Exception) as caught:
                        FreeCAD.openDocument(file)
                    self.assertIn("damaged", str(caught.exception))
                    self.assertEqual(list(FreeCAD.listDocuments()), [])
                    with open(file, "rb") as data:
                        self.assertEqual(data.read(), was)
