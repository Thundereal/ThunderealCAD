# SPDX-License-Identifier: LGPL-2.1-or-later
"""An entry of a document's archive is as long as its header says.

Register 1568. Read in turn, as where the archive's list of entries cannot be read, an
entry whose header says no length was read for as long as anything came. No length is a
length: nothing is in it. But a save writes the header first and its length at the end,
so where one was cut off the last entry says nothing and has something: that is damaged,
and is said to be, and not empty.
"""

import itertools
import os
import struct
import unittest
import zipfile

import FreeCAD

import ArchiveMembers

from .DamagedEntryTest import DamagedEntryTest
from .LostFileSaveTest import _Heard

FORMATS = (".TStd", ".FCStd")
MEGABYTE = 1 << 20
LONG = 20 * MEGABYTE
NOTE, PLAIN = "ote.txt", "Plain.Shape.brp"  # of a .TStd it is Held.Note.txt
# Of a height this process never read: it may have those shapes still
HEIGHTS = itertools.count(70)


class _Made(DamagedEntryTest):
    def fill(self, held):
        """A note of its own: one read before may be had from there"""
        note = self.path("note.txt")
        with open(note, "w", encoding="ascii") as out:
            out.write("line %d of the note\n" % next(HEIGHTS) * 30)
        held.Note = note


class EntryLengthTest(unittest.TestCase):
    def setUp(self):
        self.maker = _Made()
        self.maker.setUp()
        self.addCleanup(self.maker.tearDown)
        self.group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.addCleanup(self.group.RemBool, "ArchiveRandomAccess")

    def rewritten(self, ext, last, data=None, method=zipfile.ZIP_DEFLATED, behind=False):
        """The file of a document with one entry last, or with one behind it, and
        with other data in it. Its path, the entry's name, and where it and the
        list of entries begin"""
        whole = self.maker.made(ext, next(HEIGHTS))
        path = self.maker.path("rewritten" + ext)
        with zipfile.ZipFile(path, "w") as out:
            held = None
            for info, had in ArchiveMembers.members(whole):
                if info.filename.endswith(last):
                    held = (info, had if data is None else data)
                else:
                    out.writestr(info, had)
            info, had = held
            info.compress_type = method
            out.writestr(info, had)
            if behind:
                out.writestr("behind.txt", "nobody asks for it")
            at, end = out.getinfo(info.filename).header_offset, out.start_dir
        return path, info.filename, at, end

    def saysNothing(self, path, at):
        """The entry's header as it is before the length is written"""
        with open(path, "r+b") as file:
            file.seek(at + 14)
            file.write(struct.pack("<III", 0, 0, 0))

    def cut(self, path, end):
        with open(path, "r+b") as file:
            file.truncate(end)

    def eachWay(self, path, end):
        """Read by the list of entries, in turn, and with no list to read"""
        for way in ("list", "turn", "none"):
            self.group.SetBool("ArchiveRandomAccess", way != "turn")
            if way == "none":
                self.cut(path, end)
            yield way

    def opened(self, path):
        self.closed()  # what a case that failed left open is not the next one's
        doc = FreeCAD.openDocument(path)
        self.addCleanup(self.closed)
        return doc

    def closed(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def assertRest(self, doc, *lost):
        """All that is in other entries is there"""
        values = self.maker.values(doc)
        self.assertEqual(
            sorted(name for name, value in values.items() if value in ("none", "0", "[]")),
            sorted(lost),
        )

    def testNoLengthAndMuchInIt(self):
        for ext in FORMATS:
            path, _name, at, end = self.rewritten(ext, NOTE, b"\0" * LONG)
            self.saysNothing(path, at)
            for way in self.eachWay(path, end):
                if way == "list":
                    continue  # that one has its length, and it is what is there
                with self.subTest(ext=ext, way=way):
                    doc = self.opened(path)
                    note = doc.Held.Note
                    size = os.path.getsize(note) if note and os.path.exists(note) else 0
                    self.assertLess(size, MEGABYTE)
                    self.assertFalse(doc.Held.isValid())
                    self.assertRest(doc, "Held.Note")
                    self.closed()

    def testAnEmptyOneIsEmpty(self):
        """In a .FCStd: a .TStd has the file by the checksum of what is in it.

        The last one of a file that ends there might as well be one cut off, so it
        is told of. One with another entry behind it is not."""
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for behind in (True, False):
                path, _name, _at, end = self.rewritten(".FCStd", NOTE, b"", method, behind)
                for way in self.eachWay(path, end):
                    with self.subTest(method=method, behind=behind, way=way):
                        doc = self.opened(path)
                        # Packed, nothing is two bytes and is there
                        there = behind or way != "none" or method == zipfile.ZIP_DEFLATED
                        self.assertEqual(doc.Held.isValid(), there, doc.Held.getStatusString())
                        if there:
                            self.assertTrue(os.path.exists(doc.Held.Note))
                            self.assertEqual(os.path.getsize(doc.Held.Note), 0)
                        self.closed()

    def testASaveCutOffIsDamaged(self):
        """Wherever in its last entry it ended, and whatever way that is packed"""
        for ext in FORMATS:
            for last, value in ((PLAIN, "Plain.Shape"), (NOTE, "Held.Note")):
                path, _name, at, end = self.rewritten(ext, last)
                self.saysNothing(path, at)
                with open(path, "rb") as file:
                    data = file.read(end)
                start = at + 30 + sum(struct.unpack("<HH", data[at + 26 : at + 30]))
                # The whole of it, and parts from which nothing can be unpacked yet
                sizes = (end - start, (end - start) // 2, 40, 5, 1, 0)
                packed = (zipfile.ZIP_DEFLATED, ArchiveMembers.ZSTD_METHOD, zipfile.ZIP_STORED)
                for size, method in itertools.product(sizes, packed):
                    with self.subTest(ext=ext, last=last, size=size, method=method):
                        with open(path, "wb") as file:
                            file.write(data[: at + 8] + struct.pack("<H", method))
                            file.write(data[at + 10 : start + size])
                        with _Heard() as heard:
                            doc = self.opened(path)
                        obj = doc.getObject(value.split(".")[0])
                        self.assertFalse(obj.isValid())
                        if last == PLAIN:
                            self.assertIn("its stored shape", obj.getStatusString())
                            self.assertTrue(obj.Shape.isNull())
                        # By the object, or of a .TStd by the file's checksum
                        said = (obj.Name + ": its ", "Included file ")
                        self.assertTrue(any(each in line for each in said for line in heard.lines))
                        self.closed()

    def testItsLengthAfterIt(self):
        """Marked so: read by the list of entries, and in turn not taken for a value"""
        for ext in FORMATS:
            path, _name, at, end = self.rewritten(ext, NOTE)
            with open(path, "r+b") as file:
                file.seek(at + 6)
                flags = struct.unpack("<H", file.read(2))[0]
                file.seek(at + 6)
                file.write(struct.pack("<H", flags | 8))
            self.saysNothing(path, at)
            for way in self.eachWay(path, end):
                with self.subTest(ext=ext, way=way):
                    doc = self.opened(path)
                    self.assertEqual(doc.Held.isValid(), way == "list")
                    self.assertRest(doc, *(() if way == "list" else ("Held.Note",)))
                    self.closed()
