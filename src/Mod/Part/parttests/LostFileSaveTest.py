# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value whose file is not in the document is not saved as an empty one.

Register 1304. A shape, a mesh or a cloud of points is a file of its own in the
document's archive. With that file gone the value reads as empty, and a save wrote
the empty value in its place, under a new hash or under the old name: from then on
nothing told it from a value that is empty on purpose, and the loss was for good.

Such a value keeps the name of its file through every save, and no file is written
for it, so the next open finds the name and no file, as this one did. Set to a real
value, an empty one too, it is saved as any other.
"""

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


class _Heard:
    """The warnings and errors of the report view while it lives"""

    def __enter__(self):
        self.lines = []
        FreeCAD.Console.AttachObserver(self._hear)
        return self

    def __exit__(self, *_):
        FreeCAD.Console.DetachObserver(self._hear)

    def _hear(self, _notifier, message, level, *_rest):
        if str(level) in ("Warning", "Error"):
            self.lines.append(message.strip())


class _Saved:
    """What a document file says of its values"""

    def __init__(self, path):
        with zipfile.ZipFile(path) as archive:
            self.names = archive.namelist()
            self.xml = ArchiveMembers.read(archive, "Document.xml").decode("utf-8")
            self.content = {}
            if "blobs/Content.xml" in self.names:
                text = ArchiveMembers.read(archive, "blobs/Content.xml").decode("utf-8")
                for one in re.findall(r"<F [^>]*>", text):
                    name = re.search(r' n="([^"]*)"', one)
                    digest = re.search(r' h="([^"]*)"', one)
                    if name and digest:
                        self.content[digest.group(1)] = "blobs/" + name.group(1)

    def element(self, obj, prop):
        data = self.xml[self.xml.index("<ObjectData") :]
        data = data[data.index('<Object name="%s"' % obj) :]
        data = data[: data.index("</Object>")]
        data = data[data.index('<Property name="%s"' % prop) :]
        return data[: data.index("</Property>")]

    def name(self, obj, prop):
        """The hash or the entry the value's file is named by"""
        found = re.search(r'\b(?:hash|file)="([^"]*)"', self.element(obj, prop))
        return found.group(1) if found else ""

    def entry(self, obj, prop):
        """The value's file in the archive; "" for none"""
        name = self.name(obj, prop)
        if name in self.names:
            return name
        entry = self.content.get(name, "")
        return entry if entry in self.names else ""


class LostFileSaveTest(unittest.TestCase):
    VALUES = (("Plain", "Shape"), ("Box", "Shape"), ("Net", "Mesh"), ("Cloud", "Points"))

    def setUp(self):
        self.history = ArchiveMembers.HistoryLeftOut()
        self.dir = tempfile.mkdtemp(prefix="fc-lost-file-")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.history.release()
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def fill(self, doc):
        """More of the document, for a class made from this one"""

    def made(self, ext):
        """The file of a document with a value of each kind, whole"""
        import Mesh
        import Points

        doc = FreeCAD.newDocument("Whole")
        doc.addObject("Part::Box", "Box")
        plain = doc.addObject("Part::Feature", "Plain")
        plain.Shape = Part.makeCylinder(6, 11)
        plain.Placement = FreeCAD.Placement(FreeCAD.Vector(1, 2, 3), FreeCAD.Rotation(0, 0, 30))
        doc.addObject("Part::Feature", "Blank")  # empty on purpose
        doc.addObject("Mesh::Feature", "Net").Mesh = Mesh.createBox(7, 8, 9)
        cloud = Points.Points()
        cloud.addPoints([(1, 2, 3), (4, 5, 6)])
        doc.addObject("Points::Feature", "Cloud").Points = cloud
        doc.recompute()
        self.fill(doc)
        path = self.path("whole" + ext)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def broken(self, ext):
        """The same with the files of VALUES left out"""
        whole = self.made(ext)
        saved = _Saved(whole)
        gone = {saved.entry(*value) for value in self.VALUES}
        self.assertNotIn("", gone, "each has a file")
        self.assertEqual(len(gone), len(self.VALUES))
        path = self.path("broken" + ext)
        with zipfile.ZipFile(path, "w") as out:
            for info, data in ArchiveMembers.members(whole):
                if info.filename not in gone:
                    out.writestr(info, data)
        after = _Saved(path)
        for value in self.VALUES:
            self.assertEqual(after.name(*value), saved.name(*value))
            self.assertEqual(after.entry(*value), "")
        return path

    def assertLost(self, path, value, name=None):
        saved = _Saved(path)
        self.assertNotEqual(saved.name(*value), "", (path, value))
        self.assertEqual(saved.entry(*value), "", (path, value, saved.name(*value)))
        if name is not None:
            self.assertEqual(saved.name(*value), name, (path, value))

    def size(self, doc, obj, prop):
        value = getattr(doc.getObject(obj), prop)
        return {
            "Shape": lambda: 0 if value.isNull() else len(value.Faces),
            "Mesh": lambda: getattr(value, "CountFacets", 0),
            "Points": lambda: getattr(value, "CountPoints", 0),
        }[prop]()

    def testSavedInPlaceItKeepsItsName(self):
        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                before = _Saved(path)
                for _ in range(2):  # and what was saved so, again
                    doc = FreeCAD.openDocument(path)
                    for value in self.VALUES:
                        self.assertEqual(self.size(doc, *value), 0)
                    doc.Label = doc.Label + "a"
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)
                    for value in self.VALUES:
                        self.assertLost(path, value, before.name(*value))

    def testSavedElsewhereItKeepsItsName(self):
        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                before = _Saved(path)
                doc = FreeCAD.openDocument(path)
                doc.saveCopy(self.path("copy" + ext))
                doc.saveAs(self.path("as" + ext))
                FreeCAD.closeDocument(doc.Name)
                for name in ("copy", "as"):
                    for value in self.VALUES:
                        self.assertLost(self.path(name + ext), value, before.name(*value))

    def testFromOneFormatToTheOtherAndBack(self):
        for ext, other in (FORMATS, FORMATS[::-1]):
            with self.subTest(ext):
                path = self.broken(ext)
                before = _Saved(path)
                doc = FreeCAD.openDocument(path)
                doc.saveAs(self.path("other" + other))
                FreeCAD.closeDocument(doc.Name)
                for value in self.VALUES:
                    self.assertLost(self.path("other" + other), value)
                doc = FreeCAD.openDocument(self.path("other" + other))
                doc.saveAs(self.path("back" + ext))
                FreeCAD.closeDocument(doc.Name)
                for value in self.VALUES:
                    self.assertLost(self.path("back" + ext), value, before.name(*value))

    def testTheNextOpenSaysIt(self):
        for ext in FORMATS:
            with self.subTest(ext):
                doc = FreeCAD.openDocument(self.broken(ext))
                path = self.path("next" + ext)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                saved = _Saved(path)
                with _Heard() as heard:
                    doc = FreeCAD.openDocument(path)
                for value in self.VALUES:
                    name = saved.name(*value)
                    self.assertTrue(
                        any(name in line and "missing" in line for line in heard.lines),
                        (value, name, heard.lines),
                    )
                FreeCAD.closeDocument(doc.Name)

    def testReadTouchedOrMovedItIsStillLost(self):
        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                before = _Saved(path)
                doc = FreeCAD.openDocument(path)
                for obj, prop in self.VALUES:
                    getattr(doc.getObject(obj), prop)
                doc.Plain.touch()
                doc.Net.touch()
                doc.Cloud.touch()
                doc.recompute()
                for obj in (doc.Plain, doc.Net, doc.Cloud):
                    obj.Placement = FreeCAD.Placement(FreeCAD.Vector(5, 0, 0), FreeCAD.Rotation())
                doc.recompute()
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                for value in self.VALUES:
                    if value[0] != "Box":
                        self.assertLost(path, value, before.name(*value))

    def testARealValueIsSaved(self):
        import Mesh
        import Points

        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                doc = FreeCAD.openDocument(path)
                doc.Plain.Shape = Part.makeBox(1, 1, 1)
                doc.Net.Mesh = Mesh.createBox(1, 1, 1)
                cloud = Points.Points()
                cloud.addPoints([(1, 1, 1)])
                doc.Cloud.Points = cloud
                doc.Box.touch()
                doc.recompute()  # which makes the box again
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                saved = _Saved(path)
                for value in self.VALUES:
                    self.assertNotEqual(saved.entry(*value), "", value)
                doc = FreeCAD.openDocument(path)
                self.assertEqual([self.size(doc, *value) for value in self.VALUES], [6, 6, 12, 1])
                FreeCAD.closeDocument(doc.Name)

    def testEmptyOnPurposeIsAValue(self):
        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                self.assertNotEqual(_Saved(path).entry("Blank", "Shape"), "", "saved as ever")
                doc = FreeCAD.openDocument(path)
                doc.Plain.Shape = Part.Shape()
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                saved = _Saved(path)
                self.assertNotEqual(saved.entry("Plain", "Shape"), "", "set empty by a script")
                self.assertNotEqual(saved.entry("Blank", "Shape"), "")
                with _Heard() as heard:
                    doc = FreeCAD.openDocument(path)
                for obj in ("Plain", "Blank"):
                    name = saved.name(obj, "Shape")
                    self.assertFalse([line for line in heard.lines if name in line], obj)
                FreeCAD.closeDocument(doc.Name)

    def testUndoBringsTheLossBack(self):
        import Mesh
        import Points

        for ext in FORMATS:
            with self.subTest(ext):
                path = self.broken(ext)
                before = _Saved(path)
                doc = FreeCAD.openDocument(path)
                doc.UndoMode = 1
                doc.openTransaction("new values")
                doc.Plain.Shape = Part.makeBox(1, 1, 1)
                doc.Net.Mesh = Mesh.createBox(1, 1, 1)
                cloud = Points.Points()
                cloud.addPoints([(1, 1, 1)])
                doc.Cloud.Points = cloud
                doc.commitTransaction()
                three = [value for value in self.VALUES if value[0] != "Box"]
                doc.save()
                for value in three:
                    self.assertNotEqual(_Saved(path).entry(*value), "", value)
                doc.undo()
                doc.saveCopy(self.path("undone" + ext))
                for value in three:
                    self.assertLost(self.path("undone" + ext), value, before.name(*value))
                doc.redo()
                doc.saveCopy(self.path("redone" + ext))
                for value in three:
                    self.assertNotEqual(_Saved(self.path("redone" + ext)).entry(*value), "", value)
                doc.undo()
                doc.saveCopy(self.path("again" + ext))
                for value in three:
                    self.assertLost(self.path("again" + ext), value, before.name(*value))
                FreeCAD.closeDocument(doc.Name)

    def testACopyInAnotherDocumentIsLostToo(self):
        for ext in FORMATS:
            with self.subTest(ext):
                doc = FreeCAD.openDocument(self.broken(ext))
                other = FreeCAD.newDocument("Other")
                for value in self.VALUES:
                    other.copyObject(doc.getObject(value[0]))
                path = self.path("other-document" + ext)
                other.saveAs(path)
                FreeCAD.closeDocument(other.Name)
                FreeCAD.closeDocument(doc.Name)
                for value in self.VALUES:
                    self.assertLost(path, value)

    def testPutBackTheFileIsFound(self):
        """What the name is kept for: the file put back, after a save without it"""
        path = self.broken(".FCStd")
        doc = FreeCAD.openDocument(self.path("whole.FCStd"))
        middle = doc.Plain.Shape.CenterOfMass
        FreeCAD.closeDocument(doc.Name)
        members = ArchiveMembers.members(self.path("whole.FCStd"))
        whole = {info.filename: data for info, data in members}
        doc = FreeCAD.openDocument(path)
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        saved = _Saved(path)
        with zipfile.ZipFile(path, "a") as out:
            for value in self.VALUES:
                name = saved.name(*value)
                out.writestr(name, whole[name])
        doc = FreeCAD.openDocument(path)
        self.assertEqual([self.size(doc, *value) for value in self.VALUES], [3, 6, 12, 2])
        self.assertLess((doc.Plain.Shape.CenterOfMass - middle).Length, 1e-6, "where it was")
        FreeCAD.closeDocument(doc.Name)

    def testTheNameMeetsNoOtherFile(self):
        """A file of another value may take the name: no value gets the other's"""
        path = self.broken(".FCStd")
        taken = self.path("taken.FCStd")
        with zipfile.ZipFile(taken, "w") as out:
            for info, data in ArchiveMembers.members(path):
                if info.filename == "Document.xml":
                    # Named as the files of two objects that come later
                    self.assertEqual(data.count(b'file="Plain.Shape.brp"'), 1)
                    data = data.replace(b'file="Plain.Shape.brp"', b'file="Later.Shape.brp"')
                    self.assertEqual(data.count(b'file="Net.Mesh.bms"'), 1)
                    data = data.replace(b'file="Net.Mesh.bms"', b'file="notes.txt"')
                out.writestr(info, data)
        notes = self.path("notes.txt")
        with open(notes, "w", encoding="ascii") as out:
            out.write("not a mesh")
        doc = FreeCAD.openDocument(taken)
        doc.addObject("Part::Feature", "Later").Shape = Part.makeBox(1, 1, 1)
        doc.Later.addProperty("App::PropertyFileIncluded", "Notes")
        doc.Later.Notes = notes
        for _ in range(2):
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertLost(taken, ("Plain", "Shape"))
            self.assertLost(taken, ("Net", "Mesh"))
            doc = FreeCAD.openDocument(taken)
            self.assertEqual(self.size(doc, "Later", "Shape"), 6)
            self.assertEqual(self.size(doc, "Plain", "Shape"), 0)
            self.assertEqual(self.size(doc, "Net", "Mesh"), 0)
            with open(doc.Later.Notes, encoding="ascii") as kept:
                self.assertEqual(kept.read(), "not a mesh")
        FreeCAD.closeDocument(doc.Name)


if __name__ == "__main__":
    unittest.main()
