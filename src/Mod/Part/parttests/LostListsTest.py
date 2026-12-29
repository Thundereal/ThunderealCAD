# SPDX-License-Identifier: LGPL-2.1-or-later
"""A list whose file is damaged is not taken for one, and what is there is kept.

Register 1341, after UnreadFileTest, which is of a shape, a mesh and points. A list of
numbers or of shapes with a damaged file had what could be made of it, or was empty,
without a word, and the next save wrote that in its place.

It is lost now as those are: empty, its object in error with the reason, its file written
back as it was found until it has a value again. Nothing is made of the empty list, by the
object it is in either. A list an object makes itself is made again.
"""

import os
import re
import zipfile

import FreeCAD
import Part

from .DamagedEntryTest import FORMATS, DamagedEntryTest as _Base
from .LostFileSaveTest import _Heard
from .UnreadFileTest import stored

LISTS = ("Floats", "Vectors", "Places", "Matrices", "Colors")
WAYS = ("content", "header")


class _Sums:
    """A feature of a script that adds up a list, its own or that of its Source"""

    def __init__(self, obj, source=None):
        obj.addProperty("App::PropertyLink", "Source")
        obj.addProperty("App::PropertyFloat", "Sum")
        obj.Proxy = self
        obj.Source = source

    def execute(self, obj):
        obj.Sum = sum((obj.Source or obj).Floats)

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class _Makes:
    """A feature of a script that makes its list, and looks at what it had first"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyFloatList", "Floats", "", "", 8)  # an output
        obj.Proxy = self

    def execute(self, obj):
        made = [i / 3 for i in range(60)]
        if obj.Floats != made:
            obj.Floats = made

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class _Counts:
    """A feature of a script that keeps what it needs beside its properties"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Count")
        obj.Proxy = self
        self.names = ["name %d" % i for i in range(40)]

    def execute(self, obj):
        obj.Count = len(getattr(self, "names", ()))

    def dumps(self):
        return self.names

    def loads(self, state):
        if state:
            self.names = state


class LostListsTest(_Base):
    def fill(self, held):
        """More of the document: who reads the lists"""
        doc = held.Document
        held.addProperty("Mesh::PropertyMaterial", "Look")
        held.Look = {
            "binding": 1,
            "ambientColor": [(0.5, 0.5, 0.5, 0.0)],
            "diffuseColor": [(1.0, 0.0, 0.5, 0.0)] * 12,
            "specularColor": [(0.0, 0.0, 0.0, 0.0)],
            "emissiveColor": [(0.0, 0.0, 0.0, 0.0)],
            "shininess": [0.5],
            "transparency": [0.0],
        }
        _Sums(doc.addObject("App::FeaturePython", "Reader"), held)
        own = doc.addObject("App::FeaturePython", "Own")
        own.addProperty("App::PropertyFloatList", "Floats")
        own.Floats = [i / 7 for i in range(50)]
        _Sums(own)
        _Makes(doc.addObject("App::FeaturePython", "Maker"))

    def entry(self, path, obj, prop, index=""):
        """The entry with the value, by what the document says of it"""
        with zipfile.ZipFile(path) as archive:
            text = b"".join(
                archive.read(name) for name in archive.namelist() if name.endswith(".xml")
            ).decode("utf-8")
            names = archive.namelist()
        found = [
            name
            for name in re.findall(r'file="([^"]+)"', text)
            # (a mesh's material is called by its own name alone)
            if re.match(r"(%s\.)?%s\b%s" % (obj, prop, index), os.path.basename(name))
        ]
        self.assertTrue(found, (obj, prop))
        self.assertIn(found[0], names)
        return found[0]

    def lost(self, ext, obj, prop, how, index=""):
        """The file of a document with that value damaged, and its entry"""
        # A case that failed left its documents open
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        whole = self.path("whole" + ext)
        if not os.path.exists(whole):
            self.made(ext)
        entry = self.entry(whole, obj, prop, index)
        return self.damaged(whole, entry, how), entry

    def assertLost(self, obj, prop):
        self.assertFalse(obj.isValid(), prop)
        self.assertIn(
            "%s: its stored %s cannot be read" % (obj.Label, prop), obj.getStatusString()
        )

    def empty(self, value):
        if isinstance(value, dict):
            return not value["diffuseColor"]
        return not value

    def close(self, *docs):
        for doc in docs:
            FreeCAD.closeDocument(doc.Name)

    def testTheOpenSaysItAndTheSaveKeepsIt(self):
        for ext in FORMATS:
            for prop in LISTS + ("Look",):
                for how in WAYS:
                    with self.subTest(ext=ext, prop=prop, how=how):
                        path, entry = self.lost(ext, "Held", prop, how)
                        with _Heard() as heard:
                            doc = FreeCAD.openDocument(path)
                        self.assertLost(doc.Held, prop)
                        self.assertTrue(any("its stored " + prop in line for line in heard.lines))
                        self.assertTrue(self.empty(getattr(doc.Held, prop)))
                        for other in LISTS:
                            self.assertEqual(self.empty(getattr(doc.Held, other)), other == prop)
                        again = self.path("again" + ext)
                        doc.saveAs(again)
                        self.close(doc)
                        self.assertEqual(self.entry(again, "Held", prop), entry)
                        if how == "content":
                            # Else the archive says nothing of what there is
                            self.assertEqual(stored(again, entry), stored(path, entry))
                        doc = FreeCAD.openDocument(again)
                        if how == "content":
                            self.assertLost(doc.Held, prop)
                        else:
                            # Its data were whole, and have a sound header now
                            self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                            self.assertFalse(self.empty(getattr(doc.Held, prop)))
                        self.close(doc)

    def testAWholeListIsNotLost(self):
        """None is told of, by list or in turn, and a list that is empty is"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for ext in FORMATS:
            path = self.made(ext)
            for by_list in (True, False):
                group.SetBool("ArchiveRandomAccess", by_list)
                with self.subTest(ext=ext, by_list=by_list):
                    doc = FreeCAD.openDocument(path)
                    self.assertTrue(all(obj.isValid() for obj in doc.Objects))
                    self.assertFalse(any(self.empty(getattr(doc.Held, each)) for each in LISTS))
                    for each in LISTS:
                        setattr(doc.Held, each, [])
                    doc.Held.Shapes = []
                    empty = self.path("empty" + ext)
                    doc.saveAs(empty)
                    self.close(doc)
                    doc = FreeCAD.openDocument(empty)
                    self.assertTrue(all(obj.isValid() for obj in doc.Objects))
                    self.assertTrue(all(self.empty(getattr(doc.Held, each)) for each in LISTS))
                    self.close(doc)

    def testAValueSetTakesItsPlace(self):
        """The empty list too; and undo brings the damaged file back"""
        for ext in FORMATS:
            for value in ([1.0, 2.0], []):
                with self.subTest(ext=ext, value=value):
                    path, entry = self.lost(ext, "Held", "Floats", "content")
                    doc = FreeCAD.openDocument(path)
                    doc.UndoMode = 1
                    doc.openTransaction("set")
                    doc.Held.Floats = value
                    doc.commitTransaction()
                    doc.recompute()
                    self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                    after = self.path("after" + ext)
                    doc.saveCopy(after)
                    copy = FreeCAD.openDocument(after)
                    self.assertTrue(copy.Held.isValid())
                    self.assertEqual(copy.Held.Floats, value)
                    self.close(copy)
                    doc.undo()
                    self.assertEqual(doc.Held.Floats, [])
                    back = self.path("back" + ext)
                    doc.saveCopy(back)
                    self.close(doc)
                    self.assertEqual(
                        stored(back, self.entry(back, "Held", "Floats")), stored(path, entry)
                    )

    def testNothingIsMadeOfTheEmptyList(self):
        """By who reads it, nor by the object it is in: each keeps what it had"""
        for ext in FORMATS:
            for name, reader in (("Held", "Reader"), ("Own", "Own")):
                with self.subTest(ext=ext, lost=name):
                    path, _entry = self.lost(ext, name, "Floats", "content")
                    doc = FreeCAD.openDocument(path)
                    had = doc.getObject(reader).Sum
                    self.assertGreater(had, 1)
                    doc.getObject(reader).touch()
                    doc.recompute(None, True)
                    self.assertEqual(doc.getObject(reader).Sum, had)
                    self.assertFalse(doc.getObject(reader).isValid())
                    self.assertIn(
                        name + ": its stored Floats", doc.getObject(reader).getStatusString()
                    )
                    doc.getObject(name).Floats = [2.0] * 4
                    doc.recompute(None, True)
                    self.assertEqual(doc.getObject(reader).Sum, 8)
                    self.assertTrue(doc.getObject(reader).isValid())
                    self.close(doc)

    def testWhatItMakesIsMadeAgain(self):
        for ext in FORMATS:
            with self.subTest(ext=ext):
                path, _entry = self.lost(ext, "Maker", "Floats", "content")
                doc = FreeCAD.openDocument(path)
                self.assertLost(doc.Maker, "Floats")
                doc.recompute()
                self.assertTrue(doc.Maker.isValid(), doc.Maker.getStatusString())
                self.assertEqual(len(doc.Maker.Floats), 60)
                self.close(doc)

    def testOneShapeOfAList(self):
        """The others are what they were, and its file is kept in its place"""
        for ext in FORMATS:
            for index in (0, 1):
                for how in WAYS:
                    with self.subTest(ext=ext, index=index, how=how):
                        path, entry = self.lost(ext, "Held", "Shapes", how, r"\.%d\b" % index)
                        doc = FreeCAD.openDocument(path)
                        self.assertLost(doc.Held, "Shapes")
                        nulls = [each.isNull() for each in doc.Held.Shapes]
                        self.assertEqual(nulls, [index == 0, index == 1])
                        self.assertAlmostEqual(doc.Held.Shapes[1 - index].Volume, 6)
                        again = self.path("again" + ext)
                        doc.saveAs(again)
                        self.close(doc)
                        if how == "content":
                            now = self.entry(again, "Held", "Shapes", r"\.%d\b" % index)
                            self.assertEqual(stored(again, now), stored(path, entry))
                        doc = FreeCAD.openDocument(again)
                        now = [each.isNull() for each in doc.Held.Shapes]
                        self.assertEqual(now, nulls if how == "content" else [False, False])
                        self.assertEqual(doc.Held.isValid(), how == "header")
                        doc.Held.Shapes = [Part.makeBox(1, 1, 1)]
                        doc.recompute()
                        self.assertTrue(doc.Held.isValid())
                        doc.save()
                        self.close(doc)
                        doc = FreeCAD.openDocument(again)
                        self.assertTrue(doc.Held.isValid())
                        self.assertEqual([round(s.Volume, 6) for s in doc.Held.Shapes], [1.0])
                        self.close(doc)

    def testASaveKeepsTheSoundShapesOfAList(self):
        """The damaged file is written for the shape it is of, and for no other"""
        sizes = (2, 3, 4)
        for ext in FORMATS:
            for index in range(len(sizes)):
                with self.subTest(ext=ext, index=index):
                    whole = self.path("three" + ext)
                    if not os.path.exists(whole):
                        doc = FreeCAD.newDocument("Three")
                        held = doc.addObject("App::FeaturePython", "Held")
                        held.addProperty("Part::PropertyTopoShapeList", "Shapes")
                        held.Shapes = [Part.makeBox(1, 1, size) for size in sizes]
                        doc.saveAs(whole)
                        self.close(doc)
                    number = r"\.%d\b"
                    lost = self.entry(whole, "Held", "Shapes", number % index)
                    path = self.damaged(whole, lost, "content")
                    left = [None if i == index else size for i, size in enumerate(sizes)]
                    # Twice: what the first save wrote is what the second reads
                    for turn in ("once", "twice"):
                        doc = FreeCAD.openDocument(path)
                        path = self.path("%s-%d%s" % (turn, index, ext))
                        doc.saveAs(path)
                        self.close(doc)
                        entries = [
                            stored(path, self.entry(path, "Held", "Shapes", number % i))
                            for i in range(len(sizes))
                        ]
                        self.assertEqual(len(set(entries)), len(sizes), turn)
                        doc = FreeCAD.openDocument(path)
                        had = [
                            None if each.isNull() else round(each.Volume, 6)
                            for each in doc.Held.Shapes
                        ]
                        self.close(doc)
                        self.assertEqual(had, left, turn)

    def testThePartsOwnLook(self):
        """It is none that was never given: the default does not take its place"""
        for ext in FORMATS:
            for how in WAYS:
                with self.subTest(ext=ext, how=how):
                    whole = self.path("look" + ext)
                    if not os.path.exists(whole):
                        doc = FreeCAD.newDocument("Look")
                        doc.addObject("Part::Feature", "Many").Shape = Part.makeBox(1, 1, 1)
                        doc.recompute()
                        doc.saveAs(whole)
                        self.close(doc)
                    entry = "Many.ElementAppearance.Face.bin"
                    path = self.damaged(whole, entry, how)
                    doc = FreeCAD.openDocument(path)
                    self.assertTrue(doc.Many.isValid())
                    again = self.path("look-again" + ext)
                    doc.saveAs(again)
                    self.close(doc)
                    self.assertIn(entry, self.entries(again))
                    kept = path if how == "content" else whole
                    self.assertEqual(stored(again, entry), stored(kept, entry))

    def testAFileOpenAlreadyAndOpenedAgain(self):
        """Its lists are what they were: that of shapes was empty, without a word"""
        for ext in FORMATS:
            with self.subTest(ext=ext):
                path = self.made(ext)
                doc = FreeCAD.openDocument(path)
                doc.Held.Shapes = [Part.makeBox(1, 1, 5)]
                self.assertEqual(FreeCAD.openDocument(path).Name, doc.Name)
                self.assertEqual([round(each.Volume, 6) for each in doc.Held.Shapes], [5.0])
                self.assertFalse(any(self.empty(getattr(doc.Held, each)) for each in LISTS))
                self.close(doc)

    def testAnIncludedFile(self):
        """A .TStd has it by its content, an .FCStd by its name"""
        for ext in FORMATS:
            whole = self.made(ext)
            entry = [
                each
                for each in self.entries(whole)
                if re.match(r"(Held\.Note|note)\b", os.path.basename(each))
            ][0]
            for how in WAYS:
                with self.subTest(ext=ext, how=how):
                    path = self.damaged(whole, entry, how)
                    doc = FreeCAD.openDocument(path)
                    self.assertLost(doc.Held, "Note")
                    self.assertEqual(doc.Held.Note, "")
                    again = self.path("again" + ext)
                    doc.saveAs(again)
                    self.close(doc)
                    if how == "content":
                        self.assertIn(entry, self.entries(again))
                        self.assertEqual(stored(again, entry), stored(path, entry))
                    doc = FreeCAD.openDocument(again)
                    if how == "content":
                        self.assertLost(doc.Held, "Note")
                    else:
                        self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                    note = self.path("other.txt")
                    with open(note, "w", encoding="ascii") as out:
                        out.write("another note")
                    doc.Held.Note = note
                    doc.recompute()
                    self.assertTrue(doc.Held.isValid())
                    doc.save()
                    self.close(doc)
                    doc = FreeCAD.openDocument(again)
                    with open(doc.Held.Note, encoding="ascii") as text:
                        self.assertEqual(text.read(), "another note")
                    self.close(doc)

    def testWhatAScriptKeeps(self):
        """Nothing is made by the script without it. An archive has it in its
        Document.xml, and so has a folder, but for one that is to have a file for
        each value"""

        def proxy(folder):
            found = [
                os.path.join(where, name)
                for where, _dirs, names in os.walk(folder)
                for name in names
                if name.startswith("Counter.Proxy.")
            ]
            self.assertEqual(len(found), 1, found)
            return found[0]

        for how in ("whole", "content", "gone"):
            with self.subTest(how=how):
                folder, again = self.path(how), self.path(how + "-again")
                os.makedirs(folder)
                os.makedirs(again)
                doc = FreeCAD.newDocument("Scripted")
                doc.ForceXML = 0
                _Counts(doc.addObject("App::FeaturePython", "Counter"))
                doc.recompute()
                doc.saveAs(folder)
                self.close(doc)
                if how == "gone":
                    os.remove(proxy(folder))
                elif how == "content":
                    with open(proxy(folder), "wb") as file:
                        file.write(b"\xff" * 100)
                doc = FreeCAD.openDocument(folder)
                self.assertIsInstance(doc.Counter.Proxy, _Counts)
                if how == "whole":
                    self.assertTrue(doc.Counter.isValid(), doc.Counter.getStatusString())
                    self.assertEqual(len(doc.Counter.Proxy.names), 40)
                    self.close(doc)
                    continue
                why = "Counter: its stored script data " + (
                    "is missing in the file" if how == "gone" else "cannot be read"
                )
                # The open of a file that is gone names that file
                first = "Counter.Proxy.json" if how == "gone" else why
                self.assertIn(first, doc.Counter.getStatusString())
                doc.Counter.touch()
                doc.recompute(None, True)
                self.assertEqual(doc.Counter.Count, 40)
                self.assertIn(why, doc.Counter.getStatusString())
                doc.saveAs(again)
                self.close(doc)
                doc = FreeCAD.openDocument(again)
                self.assertIn(first, doc.Counter.getStatusString())
                self.assertIsInstance(doc.Counter.Proxy, _Counts)
                doc.Counter.Proxy.names = ["one"]
                doc.Counter.Proxy = doc.Counter.Proxy
                doc.recompute(None, True)
                self.assertTrue(doc.Counter.isValid())
                self.assertEqual(doc.Counter.Count, 1)
                doc.save()
                self.close(doc)
                doc = FreeCAD.openDocument(again)
                self.assertTrue(doc.Counter.isValid(), doc.Counter.getStatusString())
                self.assertEqual(doc.Counter.Proxy.names, ["one"])
                self.close(doc)

    def testACopyIsLostToo(self):
        """Copied into another document, it is no empty list there"""
        for ext in FORMATS:
            with self.subTest(ext=ext):
                path, _entry = self.lost(ext, "Held", "Floats", "content")
                doc = FreeCAD.openDocument(path)
                other = FreeCAD.newDocument("Other")
                copy = other.copyObject(doc.Held)
                self.assertEqual(copy.Floats, [])
                self.assertIn("its stored Floats", copy.getStatusString())
                self.close(other, doc)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in LostListsTest.__dict__:
        setattr(LostListsTest, _name, None)
del _Base
