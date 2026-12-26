# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document's archive may begin with a text, README.txt, and Document.xml comes after it
(register 1220).

A FreeCAD that does not know our compact format opens such a file as an empty document under
the same name, says so in one line of the report view, and its Save writes the empty document
over the file. An archive whose first entry is no XML it refuses, and leaves alone. So the text
is there for the programs that can not read the rest; this one passes over it.

The archives are made by hand here: a saved one with the text put in front, every other entry
as it was, byte for byte. Claims, for a compact document and a standard one, with the archive
read through its index and walked forward:
  - it opens whole: objects, values, shapes and an included file;
  - the text is not taken for a part of the document: no version of it lists it, and a version
    is read out of the closed file;
  - its objects are merged into another document;
  - an archive that holds the text alone is damaged: the open says so and leaves no document;
  - only the first entry is meant: an included file of that very name stays.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib

import FreeCAD

PARAMS = "User parameter:BaseApp/Preferences/Document"
NAME = "README.txt"
TEXT = b"This is a document of another program.\r\n"


def withNote(source, target, alone=False):
    """`source` with the text in front: the other entries are copied as they are stored, for
    zipfile can not write each method an archive of ours has"""
    with open(source, "rb") as f:
        data = f.read()
    with zipfile.ZipFile(source) as archive:
        infos = [] if alone else archive.infolist()
    if infos and infos[0].filename == NAME:
        # A compact file has one of its own
        infos = infos[1:]
    entries = [(NAME.encode(), zipfile.ZIP_STORED, zlib.crc32(TEXT), len(TEXT), TEXT)]
    for info in infos:
        at = info.header_offset
        nameLen, extraLen = struct.unpack("<HH", data[at + 26:at + 30])
        at += 30 + nameLen + extraLen
        entries.append((info.filename.encode(), info.compress_type, info.CRC, info.file_size,
                        data[at:at + info.compress_size]))
    out, directory = bytearray(), bytearray()
    for name, method, crc, size, stored in entries:
        offset = len(out)
        common = struct.pack("<HHHHIIIH", 0, method, 0, 0x5B9B, crc, len(stored), size, len(name))
        out += b"PK\x03\x04" + struct.pack("<H", 20) + common + struct.pack("<H", 0)
        out += name + stored
        directory += b"PK\x01\x02" + struct.pack("<HH", 20, 20) + common
        directory += struct.pack("<HHHHII", 0, 0, 0, 0, 0, offset) + name
    end = struct.pack("<HHHHIIH", 0, 0, len(entries), len(entries), len(directory), len(out), 0)
    with open(target, "wb") as f:
        f.write(out + directory + b"PK\x05\x06" + end)


class ArchiveNoteCases(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="archive-note-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.before = set(FreeCAD.listDocuments())
        self.addCleanup(self.closeNew)
        self.params = FreeCAD.ParamGet(PARAMS)
        self.addCleanup(self.params.RemBool, "ArchiveRandomAccess")
        self.files = {}
        for kind, schema in (("compact", 5), ("standard", 4)):
            doc = FreeCAD.newDocument("Note" + kind)
            doc.SaveSchemaVersion = schema
            box = doc.addObject("Part::Box", "Box")
            box.Length = 23
            box.addProperty("App::PropertyFileIncluded", "Kept")
            box.addProperty("App::PropertyFileIncluded", "Named")
            for prop, name, text in (("Kept", "kept.txt", "kept"), ("Named", NAME, "its own")):
                path = os.path.join(self.root, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                setattr(box, prop, path)
            doc.recompute()
            path = os.path.join(self.root, "plain-%s.FCStd" % kind)
            doc.saveAs(path)
            FreeCAD.closeDocument(doc.Name)
            self.files[kind] = os.path.join(self.root, kind + ".FCStd")
            withNote(path, self.files[kind])
            with zipfile.ZipFile(self.files[kind]) as archive:
                self.assertEqual(archive.namelist()[:2], [NAME, "Document.xml"])
                self.assertIsNone(archive.testzip() if kind == "standard" else None)

    def closeNew(self):
        for name in set(FreeCAD.listDocuments()) - self.before:
            FreeCAD.closeDocument(name)

    def each(self, claim):
        """claim(kind, path) for every kind of file, read both ways"""
        for index in (True, False):
            self.params.SetBool("ArchiveRandomAccess", index)
            for kind, path in self.files.items():
                with self.subTest(kind=kind, index=index):
                    claim(kind, path)
                self.closeNew()

    def assertWhole(self, box):
        self.assertEqual(box.Length.Value, 23)
        self.assertAlmostEqual(box.Shape.Volume, 23 * 10 * 10, 6)
        for prop, text in (("Kept", "kept"), ("Named", "its own")):
            with open(getattr(box, prop), encoding="utf-8") as f:
                self.assertEqual(f.read(), text)

    def testItOpensWhole(self):
        def claim(kind, path):
            doc = FreeCAD.openDocument(path)
            self.assertEqual([o.Name for o in doc.Objects], ["Box"])
            self.assertTrue(doc.Box.isValid())
            self.assertWhole(doc.Box)

        self.each(claim)

    def testItIsNoPartOfAVersion(self):
        def claim(kind, path):
            doc = FreeCAD.openDocument(path)
            doc.Box.Length = 24
            doc.recompute()
            versions = doc.getTransactionVersions()
            self.assertTrue(versions, "the file as found is no version")
            for version in versions:
                # A standard file's included files are entries of the archive too, this one's
                # by the same name: its content is another
                names = [name for name, _ in version["manifest"]]
                self.assertIn("Document.xml", names)
                self.assertLessEqual(names.count(NAME), 1 if kind == "standard" else 0, names)

        self.each(claim)

    def testAVersionOfAClosedFileOpens(self):
        """Its history is read out of the archive, with no document of it open"""
        path = self.files["compact"]
        doc = FreeCAD.openFileVersion(path, 1, False)
        self.assertEqual([o.Name for o in doc.Objects], ["Box"])
        self.assertEqual(doc.Box.Length.Value, 23)
        for version in doc.getTransactionVersions():
            self.assertNotIn(NAME, [name for name, _ in version["manifest"]])

    def testItsObjectsAreMerged(self):
        def claim(kind, path):
            doc = FreeCAD.newDocument("NoteInto")
            doc.mergeProject(path)
            self.assertEqual([o.Name for o in doc.Objects], ["Box"])
            self.assertWhole(doc.Box)

        self.each(claim)

    def testTheTextAloneIsADamagedFile(self):
        alone = os.path.join(self.root, "alone.FCStd")
        withNote(self.files["compact"], alone, alone=True)
        for index in (True, False):
            self.params.SetBool("ArchiveRandomAccess", index)
            with self.subTest(index=index):
                with self.assertRaises(Exception) as said:
                    FreeCAD.openDocument(alone)
                self.assertIn("incomplete or damaged", str(said.exception))
                self.assertEqual(set(FreeCAD.listDocuments()), self.before)

    def testItIsSavedAndOpenedAgain(self):
        def claim(kind, path):
            again = os.path.join(self.root, "again-%s.FCStd" % kind)
            shutil.copy(path, again)
            doc = FreeCAD.openDocument(again)
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertWhole(FreeCAD.openDocument(again).Box)

        self.each(claim)


class CompactFileCases(unittest.TestCase):
    """Every compact file begins with the text, whatever its ending and whoever writes it, the
    same bytes each time; a standard one, and one saved as a folder, has none"""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="compact-files-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.doc = FreeCAD.newDocument("CompactFile")
        self.addCleanup(self.closeAll, set(FreeCAD.listDocuments()) - {self.doc.Name})
        self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

    def closeAll(self, others):
        for name in set(FreeCAD.listDocuments()) - others:
            FreeCAD.closeDocument(name)

    def path(self, name):
        return os.path.join(self.root, name)

    def text(self, path):
        """The first entry, stored as it is: a look at the file's first bytes shows it too"""
        with zipfile.ZipFile(path) as archive:
            info = archive.infolist()[0]
            self.assertEqual((info.filename, info.compress_type, info.header_offset),
                             (NAME, zipfile.ZIP_STORED, 0))
            self.assertEqual(archive.namelist()[1], "Document.xml")
            self.assertEqual(archive.namelist().count(NAME), 1)
            return archive.read(NAME)

    def testEveryCompactFileBeginsWithIt(self):
        texts = []
        for name in ("own.TStd", "common.FCStd"):
            self.doc.saveAs(self.path(name))
            texts.append(self.text(self.path(name)))
        self.doc.Box.Length = 12
        self.doc.recompute()
        self.doc.save()
        texts.append(self.text(self.path("common.FCStd")))
        self.doc.saveCopy(self.path("copy.TStd"))
        texts.append(self.text(self.path("copy.TStd")))
        self.doc.saveCopy(self.path("bare.TStd"), False)
        texts.append(self.text(self.path("bare.TStd")))
        # Into the file's history only: the archive is written again from the one there
        self.doc.saveToLog("kept")
        texts.append(self.text(self.path("common.FCStd")))
        self.doc.exportLinkedSet(self.path("set"))
        texts.append(self.text(os.path.join(self.root, "set", "common.FCStd")))
        self.assertEqual(len(set(texts)), 1, texts)
        said = texts[0].decode("ascii")
        self.assertIn(FreeCAD.ConfigGet("ExeName"), said)
        for word in ("compact format", "Save As", "Standard"):
            self.assertIn(word, said)

    def testItOpensAgainWhole(self):
        path = self.path("again.TStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        again = FreeCAD.openDocument(path)
        self.assertEqual([o.Name for o in again.Objects], ["Box"])
        self.assertAlmostEqual(again.Box.Shape.Volume, 1000, 6)
        for version in again.getTransactionVersions():
            self.assertNotIn(NAME, [name for name, _ in version["manifest"]])

    def testUnpackedByHandItIsAFolderThatOpens(self):
        """... with the text as a file in it, which is no part of the document"""
        self.doc.BlobCompression = "Deflate"
        self.doc.saveAs(self.path("packed.TStd"))
        FreeCAD.closeDocument(self.doc.Name)
        folder = self.path("unpacked")
        with zipfile.ZipFile(self.path("packed.TStd")) as archive:
            archive.extractall(folder)
        self.assertIn(NAME, os.listdir(folder))
        version = FreeCAD.openFileVersion(folder, 1, False)
        self.assertEqual([o.Name for o in version.Objects], ["Box"])
        for one in version.getTransactionVersions():
            self.assertNotIn(NAME, [name for name, _ in one["manifest"]])
        FreeCAD.closeDocument(version.Name)
        again = FreeCAD.openDocument(folder)
        self.assertAlmostEqual(again.Box.Shape.Volume, 1000, 6)

    def testAStandardFileHasNone(self):
        self.doc.SaveSchemaVersion = 4
        self.doc.saveAs(self.path("standard.FCStd"))
        with zipfile.ZipFile(self.path("standard.FCStd")) as archive:
            self.assertEqual(archive.namelist()[0], "Document.xml")
            self.assertNotIn(NAME, archive.namelist())

    def testAFolderHasNone(self):
        folder = self.path("folder")
        os.makedirs(folder)
        self.doc.saveAs(folder)
        self.assertIn("Document.xml", os.listdir(folder))
        self.assertNotIn(NAME, os.listdir(folder))


SAVES = r"""
import FreeCAD, os
root = os.environ["COMPACT_NAMES"]
def step(name, call):
    print("STEP " + name, flush=True)
    call()
    print("DONE " + name, flush=True)
doc = FreeCAD.newDocument("Script")
doc.addObject("App::FeaturePython", "Object")
path = lambda name: os.path.join(root, name)
step("own ending", lambda: doc.saveAs(path("own.TStd")))
step("first", lambda: doc.saveAs(path("first.FCStd")))
step("second", lambda: doc.saveAs(path("second.FCStd")))
step("save", doc.save)
other = FreeCAD.newDocument("Copied")
step("copy", lambda: other.saveCopy(path("copy.FCStd")))
step("copy again", lambda: other.saveCopy(path("copy2.FCStd")))
third = FreeCAD.newDocument("Standard")
third.SaveSchemaVersion = 4
step("standard", lambda: third.saveAs(path("standard.FCStd")))
doc.SaveSchemaVersion = 4
step("as told", doc.save)
"""


class CompactNameCases(unittest.TestCase):
    """A script saves a new document as x.FCStd, as any written for FreeCAD does: the file is in
    the compact format all the same, and no other FreeCAD opens it. That is said once for a
    document, with what to do for a file they open; the Save dialog has a box of its own, and
    gives such a file another ending"""

    def setUp(self):
        base = os.path.splitext(os.path.basename(sys.executable))[0]
        ext = ".exe" if sys.platform == "win32" else ""
        tried = [os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
                 for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd")]
        self.exe = next((exe for exe in tried if os.path.isfile(exe)), None)
        if not self.exe:
            self.skipTest("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="compact-names-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def testAScriptIsToldOnceForADocument(self):
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        script = os.path.join(self.root, "saves.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SAVES)
        env = dict(os.environ, FREECAD_USER_HOME=home, COMPACT_NAMES=self.root)
        done = subprocess.run([self.exe, "-u", os.path.join(home, "user.cfg"),
                               "-s", os.path.join(home, "system.cfg"), script],
                              env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=120)
        text = done.stdout.decode("utf-8", "replace")
        said = {}
        for name in ("own ending", "first", "second", "save", "copy", "copy again", "standard",
                     "as told"):
            self.assertIn("DONE " + name, text, text[-1500:])
            part = text.split("STEP " + name, 1)[1].split("DONE " + name, 1)[0]
            said[name] = "compact format" in part
            if said[name]:
                self.assertIn(name + ".FCStd", part)
                self.assertIn("SaveSchemaVersion", part)
        self.assertEqual([name for name, was in said.items() if was], ["first", "copy"])
        with zipfile.ZipFile(os.path.join(self.root, "second.FCStd")) as archive:
            self.assertIn(b"<Document ", archive.read("Document.xml")[:600])
