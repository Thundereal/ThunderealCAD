# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value whose file is damaged is not taken for one, and what is there is kept.

Register 1343, after LostFileSaveTest and LostFileReadersTest. The file of a shape, a
mesh or a cloud of points was read for what could be made of it: cut short, it gave an
empty shape, or a mesh and points with as many corners as before at made-up places, and
changed under its checksum it was taken as it was, all without a word. The next save
wrote that in its place.

Such a value is lost as one is whose file is not there, with its own reason, and the
file is written back as it was found, for a repair, until the object has a value again.
"""

import functools
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest
import zipfile

import FreeCAD
import Part

import ArchiveMembers
from MemoryBound import MemoryBound

from .LostFileSaveTest import FORMATS, LostFileSaveTest as _Base, _Heard, _Saved

WHY = {
    "Shape": "its stored shape cannot be read",
    "Mesh": "its stored mesh cannot be read",
    "Points": "its stored points cannot be read",
}

# What testWithoutTheMemoryItIsStillToBeRead has a process of its own do
WITHOUT_MEMORY = '''
import ctypes, json, os, sys, traceback
import FreeCAD, Part
import parttests

parttests.__path__[:0] = [os.environ["MEMORY_MODULES"].split(os.pathsep)[0]]
sys.path[:0] = os.environ["MEMORY_MODULES"].split(os.pathsep)[1:]
from MemoryBound import MemoryBound, NoBound
from parttests.LostFileSaveTest import _Heard

path, again = os.environ["MEMORY_FILE"], os.environ["MEMORY_AGAIN"]
small = os.path.join(os.path.dirname(path), "small-" + os.path.basename(path))
told = {}


def outcome(what):
    try:
        return what()
    except Exception as error:
        return type(error).__name__


def points(doc):
    return doc.Many.Shape.Edges[0].Curve.NbPoles


def takeLargePieces():
    """What the process has free already is no part of the bound: each piece of it that
    would do for the two million points, 48 MB, is taken"""
    malloc = ctypes.CDLL("ucrtbase" if sys.platform == "win32" else None).malloc
    malloc.restype, malloc.argtypes = ctypes.c_void_p, [ctypes.c_size_t]
    for taken in range(1000):
        try:
            if not malloc(40 << 20):
                return taken
        except OSError:  # the program has it throw on Windows
            return taken
    return "no end of it"


try:
    # Else a shape once read is at hand for the next document with it
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").SetBool(
        "ImmutableShapeValues", False
    )
    # What an open takes once is not to be had from the bound: a program without the
    # memory for its own small pieces may end there
    doc = FreeCAD.newDocument("Small")
    doc.addObject("Part::Feature", "Many").Shape = Part.makeLine((0, 0, 0), (1, 0, 0))
    doc.saveAs(small)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(small)
    outcome(lambda: points(doc))
    FreeCAD.closeDocument(doc.Name)
    # Without a window the shape of an .FCStd is asked for by the open itself
    late = path.endswith(".TStd")
    if late:
        doc = FreeCAD.openDocument(path)
    bound = MemoryBound(32 << 20)
    try:
        told["taken"] = takeLargePieces()
        with _Heard() as heard:
            if not late:
                doc = FreeCAD.openDocument(path)
            told["read"] = [outcome(lambda: points(doc)) for _ in range(3)]
        told["saved"] = outcome(doc.save)
    finally:
        bound.release()
    told["heard"] = heard.lines
    told["state"] = doc.Many.isValid() or doc.Many.getStatusString()
    told["with room"] = points(doc)
    doc.saveAs(again)
    FreeCAD.closeDocument(doc.Name)
    told["saved again"] = points(FreeCAD.openDocument(again))
except NoBound as why:
    told["no bound"] = str(why)
except Exception:
    told["error"] = traceback.format_exc()
with open(os.environ["MEMORY_OUT"], "w", encoding="utf-8") as out:
    json.dump(told, out)
os._exit(0)
'''


def consoleExe():
    """The console program beside this build, named after the running one"""
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


def stored(path, name):
    """The entry as the archive has it: method, checksum, size and bytes"""
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(name)
        with open(path, "rb") as file:
            file.seek(info.header_offset + 26)
            lengths = file.read(4)
            file.seek(
                info.header_offset
                + 30
                + int.from_bytes(lengths[:2], "little")
                + int.from_bytes(lengths[2:], "little")
            )
            data = file.read(info.compress_size)
        return info.compress_type, info.CRC, info.file_size, data


class UnreadFileTest(_Base):
    WAYS = ("short", "changed", "packed")

    def setUp(self):
        super().setUp()
        # Without the mend a damaged count takes all the memory there is
        bound = MemoryBound()
        self.addCleanup(bound.release)

    def damaged(self, ext, way, method=zipfile.ZIP_DEFLATED):
        """The file made(), with the files of VALUES damaged"""
        whole = self.made(ext)
        saved = _Saved(whole)
        files = [saved.entry(*value) for value in self.VALUES]
        self.assertNotIn("", files)
        path = self.path("damaged" + ext)
        with zipfile.ZipFile(path, "w") as out:
            for info, data in ArchiveMembers.members(whole):
                if info.filename in files:
                    info.compress_type = method
                    if way == "short":
                        data = data[: len(data) * 2 // 3]
                    elif way == "changed":
                        # Still what can be read, and the size it was
                        info.compress_type = zipfile.ZIP_STORED
                out.writestr(info, data)
        if way != "short":
            for name in files:
                self.change(path, name, way)
        return path

    def change(self, path, name, way):
        _method, _crc, _size, data = stored(path, name)
        with open(path, "rb") as file:
            at = file.read().index(data)
        data = bytearray(data)
        middle = len(data) // 2
        if way == "packed":
            data[middle:] = b"\xff" * (len(data) - middle)
        elif name.endswith(".brp"):
            digits = [i for i in range(middle, len(data)) if data[i : i + 1] in b"345678"]
            data[digits[0]] += 1
        else:
            data[-5] ^= 1
        with open(path, "r+b") as file:
            file.seek(at)
            file.write(data)

    def eachDamage(self):
        for ext in FORMATS:
            for way in self.WAYS:
                yield ext, way, self.damaged(ext, way)

    def assertUnread(self, doc):
        """None has a value, and each says why"""
        for obj, prop in self.VALUES:
            self.assertEqual(self.size(doc, obj, prop), 0, obj)
            self.assertFalse(doc.getObject(obj).isValid(), obj)
            self.assertIn(obj + ": " + WHY[prop], doc.getObject(obj).getStatusString())

    def assertKept(self, path, before, values=None):
        """The files are in the archive as they were"""
        was, now = _Saved(before), _Saved(path)
        for value in self.VALUES if values is None else values:
            self.assertEqual(now.name(*value), was.name(*value))
            self.assertEqual(now.entry(*value), was.entry(*value))
            self.assertEqual(
                stored(path, now.entry(*value)), stored(before, was.entry(*value)), value
            )

    def testTheOpenSaysIt(self):
        for ext, way, path in self.eachDamage():
            with self.subTest(ext=ext, way=way):
                with _Heard() as heard:
                    doc = FreeCAD.openDocument(path)
                    self.assertUnread(doc)
                    placed = doc.Plain.Placement
                    self.assertLess((placed.Base - FreeCAD.Vector(1, 2, 3)).Length, 1e-9)
                for obj, prop in self.VALUES:
                    self.assertTrue(any(obj + ": " + WHY[prop] in line for line in heard.lines))
                self.assertTrue(doc.Blank.isValid())
                FreeCAD.closeDocument(doc.Name)

    def testSavedItIsAsItWas(self):
        """In place, elsewhere, and what was saved so again; and the next open
        finds it as this one did"""
        for ext, way, path in self.eachDamage():
            with self.subTest(ext=ext, way=way):
                first = self.path("first" + ext)
                with open(path, "rb") as data, open(first, "wb") as copy:
                    copy.write(data.read())
                for turn in range(2):
                    doc = FreeCAD.openDocument(path)
                    if turn:
                        self.assertUnread(doc)  # and not only told when asked
                    doc.Label = doc.Label + "a"
                    doc.save()
                    doc.saveCopy(self.path("copy" + ext))
                    FreeCAD.closeDocument(doc.Name)
                    self.assertKept(path, first)
                    self.assertKept(self.path("copy" + ext), first)

    def testInTheOtherFormatAndBack(self):
        for ext, way, path in self.eachDamage():
            other = FORMATS[1 - FORMATS.index(ext)]
            with self.subTest(ext=ext, way=way):
                doc = FreeCAD.openDocument(path)
                doc.saveAs(self.path("other" + other))
                FreeCAD.closeDocument(doc.Name)
                was, now = _Saved(path), _Saved(self.path("other" + other))
                for value in self.VALUES:
                    self.assertEqual(
                        stored(self.path("other" + other), now.entry(*value)),
                        stored(path, was.entry(*value)),
                        value,
                    )
                doc = FreeCAD.openDocument(self.path("other" + other))
                self.assertUnread(doc)
                doc.saveAs(self.path("back" + ext))
                FreeCAD.closeDocument(doc.Name)
                back = _Saved(self.path("back" + ext))
                for value in self.VALUES:
                    self.assertEqual(
                        stored(self.path("back" + ext), back.entry(*value)),
                        stored(path, was.entry(*value)),
                        value,
                    )
                doc = FreeCAD.openDocument(self.path("back" + ext))
                self.assertUnread(doc)
                FreeCAD.closeDocument(doc.Name)

    def testInAFolderAndBack(self):
        for ext, way, path in self.eachDamage():
            with self.subTest(ext=ext, way=way):
                folder = self.path("folder-%s-%s" % (ext[1:], way))
                os.mkdir(folder)
                doc = FreeCAD.openDocument(path)
                doc.saveAs(folder)
                name = doc.FileName
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(name)
                self.assertUnread(doc)
                doc.saveAs(self.path("back" + ext))
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(self.path("back" + ext))
                self.assertUnread(doc)
                FreeCAD.closeDocument(doc.Name)

    def testCopiedToAnotherDocument(self):
        for ext, way, path in self.eachDamage():
            with self.subTest(ext=ext, way=way):
                doc = FreeCAD.openDocument(path)
                other = FreeCAD.newDocument("Other")
                other.copyObject([doc.getObject(value[0]) for value in self.VALUES])
                FreeCAD.closeDocument(doc.Name)
                file = self.path("taken-" + way + ext)
                other.saveAs(file)
                was, now = _Saved(path), _Saved(file)
                for value in self.VALUES:
                    self.assertEqual(
                        stored(file, now.entry(*value)), stored(path, was.entry(*value)), value
                    )
                FreeCAD.closeDocument(other.Name)

    def testAValueSetTakesItsPlace(self):
        """The damaged file goes, and undo brings it back"""
        for ext, way, path in self.eachDamage():
            with self.subTest(ext=ext, way=way):
                doc = FreeCAD.openDocument(path)
                doc.UndoMode = 1
                self.assertUnread(doc)
                doc.openTransaction("set")
                doc.Plain.Shape = Part.makeBox(1, 1, 1)
                doc.Box.touch()
                doc.recompute()
                doc.commitTransaction()
                self.assertTrue(doc.Plain.isValid())
                self.assertTrue(doc.Box.isValid())
                file = self.path("set" + ext)
                doc.saveCopy(file)
                was, now = _Saved(path), _Saved(file)
                for name in ("Plain", "Box"):
                    self.assertNotEqual(
                        stored(file, now.entry(name, "Shape")),
                        stored(path, was.entry(name, "Shape")),
                    )
                again = FreeCAD.openDocument(file)
                self.assertEqual(self.size(again, "Plain", "Shape"), 6)
                self.assertEqual(self.size(again, "Box", "Shape"), 6)
                FreeCAD.closeDocument(again.Name)
                doc.undo()
                doc.saveCopy(file)
                now = _Saved(file)
                self.assertEqual(
                    stored(file, now.entry("Plain", "Shape")),
                    stored(path, was.entry("Plain", "Shape")),
                )
                FreeCAD.closeDocument(doc.Name)

    def testAShapeCutAnywhere(self):
        """Read by itself: refused, and in no time. The kernel's reader went on for
        ever, or until its stack was full, at the end of most of these"""
        for shape in (Part.makeBox(10, 10, 10), Part.makeCylinder(6, 11)):
            text = shape.exportBrepToString()
            for part in range(5, 100, 5):
                with self.subTest(part=part):
                    cut = text[: len(text) * part // 100]
                    with self.assertRaises(Exception):
                        Part.Shape().importBrepFromString(cut)
            whole = Part.Shape()
            whole.importBrepFromString(text)
            self.assertAlmostEqual(whole.Volume, shape.Volume)
            path = self.path("cut.brep")
            with open(path, "w", encoding="ascii") as out:
                out.write(text[: len(text) // 2])
            with self.assertRaises(Exception):
                Part.Shape().importBrep(path)

    def testReadInTurn(self):
        """As the archive is read where its list of entries cannot be"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ArchiveRandomAccess", False)
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for way in self.WAYS:
            with self.subTest(way=way):
                path = self.damaged(".FCStd", way)
                doc = FreeCAD.openDocument(path)
                self.assertUnread(doc)
                file = self.path("turn.FCStd")
                doc.saveCopy(file)
                self.assertKept(file, path)
                FreeCAD.closeDocument(doc.Name)

    def testLengthsThatAreNotSaid(self):
        """Some programs write an entry's length after it. By its list of entries
        such an archive is read as any; in turn it is refused, with the reason,
        where all but its first entry counted as missing"""

        class Forward:
            """What cannot be gone back in"""

            def __init__(self, file):
                self.write, self.flush = file.write, file.flush

        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for ext in FORMATS:
            with self.subTest(ext=ext):
                path = self.path("forward" + ext)
                with open(path, "wb") as file, zipfile.ZipFile(Forward(file), "w") as out:
                    for info, data in ArchiveMembers.members(self.made(ext)):
                        out.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED)
                group.SetBool("ArchiveRandomAccess", True)
                doc = FreeCAD.openDocument(path)
                self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                FreeCAD.closeDocument(doc.Name)
                group.SetBool("ArchiveRandomAccess", False)
                with self.assertRaisesRegex(Exception, "do not say their length"):
                    FreeCAD.openDocument(path)
                self.assertFalse(FreeCAD.listDocuments())

    def testABoxOfAnotherVersion(self):
        """With a property that this version has not, or has with another type, or
        with the names it had once: read as any, each one costs itself alone"""
        others = (
            '<Property name="Gone" type="App::PropertyLinkSubList">'
            '<LinkSubList count="0"></LinkSubList></Property>',
            '<Property name="Placement" type="App::PropertyString"><String value="a"/></Property>',
            '<Property name="x" type="App::PropertyDistance"><Float value="4"/></Property>',
        )
        for ext in FORMATS:
            # (the names of 0.7 are in no file of the format that is younger)
            for other in others if ext == ".FCStd" else others[:2]:
                with self.subTest(ext=ext, other=other[:40]):
                    path = self.path("other" + ext)
                    with zipfile.ZipFile(path, "w") as out:
                        for info, data in ArchiveMembers.members(self.made(ext)):
                            if info.filename == "Document.xml":
                                data = self.withProperty(data.decode(), "Box", other).encode()
                            out.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED)
                    doc = FreeCAD.openDocument(path)
                    self.assertEqual(doc.Box.Length.Value, 10)
                    self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                    self.assertEqual(len(doc.Objects), 5)
                    FreeCAD.closeDocument(doc.Name)

    def withProperty(self, text, name, other):
        """Document.xml with `other` in front of the properties of an object"""
        at = text.index("<ObjectData")
        found = re.compile(
            r'<Object name="%s"[^>]*>.*?<Properties Count="(\d+)"[^>]*>' % name
            + r"(\s*<_Property [^>]*/>)*",
            re.DOTALL,
        ).search(text, at)
        self.assertIsNotNone(found)
        self.assertNotIn("</Object>", found.group())
        start, end = found.span(1)
        count = str(int(found.group(1)) + 1)
        return text[:start] + count + text[end : found.end()] + other + text[found.end() :]

    def testInAnotherOrder(self):
        """The entries stand as another program put them, not as they are asked for"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for ext in FORMATS:
            path = self.path("order" + ext)
            members = ArchiveMembers.members(self.made(ext))
            entries = [(info.filename, data) for info, data in members]
            first = [entry for entry in entries if entry[0] == "Document.xml"]
            rest = [entry for entry in entries if entry[0] not in ("Document.xml", "README.txt")]
            with zipfile.ZipFile(path, "w") as out:
                for name, data in first + sorted(rest, reverse=True):
                    out.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
            for by_list in (True, False):
                with self.subTest(ext=ext, by_list=by_list):
                    group.SetBool("ArchiveRandomAccess", by_list)
                    doc = FreeCAD.openDocument(path)
                    self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                    FreeCAD.closeDocument(doc.Name)

    def testPackedFast(self):
        """As `zip -1` marks its entries: taken for one that is not supported"""
        for ext in FORMATS:
            with self.subTest(ext=ext):
                path = self.path("fast" + ext)
                with zipfile.ZipFile(path, "w") as out:
                    for info, data in ArchiveMembers.members(self.made(ext)):
                        out.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED)
                    offsets = [info.header_offset for info in out.infolist()]
                with open(path, "rb") as file:
                    data = bytearray(file.read())
                for at in offsets:
                    self.assertEqual(data[at : at + 4], b"PK\3\4")
                    data[at + 6] |= 6
                at = data.index(b"PK\1\2")
                for _ in offsets:
                    self.assertEqual(data[at : at + 4], b"PK\1\2")
                    data[at + 8] |= 6
                    at += 46 + sum(
                        int.from_bytes(data[at + i : at + i + 2], "little") for i in (28, 30, 32)
                    )
                with open(path, "wb") as file:
                    file.write(data)
                doc = FreeCAD.openDocument(path)
                self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                FreeCAD.closeDocument(doc.Name)

    def testAWholeFileIsRead(self):
        """Stored and compressed, written by another zip program: Python's"""
        for ext in FORMATS:
            for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                with self.subTest(ext=ext, method=method):
                    path = self.path("repacked" + ext)
                    whole = self.made(ext)
                    with zipfile.ZipFile(path, "w") as out:
                        for info, data in ArchiveMembers.members(whole):
                            out.writestr(info.filename, data, compress_type=method)
                    doc = FreeCAD.openDocument(whole)
                    had = [self.size(doc, *value) for value in self.VALUES]
                    self.assertNotIn(0, had)
                    FreeCAD.closeDocument(doc.Name)
                    doc = FreeCAD.openDocument(path)
                    self.assertEqual([self.size(doc, *value) for value in self.VALUES], had)
                    self.assertTrue(all(obj.isValid() for obj in doc.Objects))
                    FreeCAD.closeDocument(doc.Name)

    def testAWholeFileIsReadInTurn(self):
        """Also one with its sizes in 64 bits, which some programs write always"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ArchiveRandomAccess", False)
        self.addCleanup(group.RemBool, "ArchiveRandomAccess")
        for ext in FORMATS:
            for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                with self.subTest(ext=ext, method=method):
                    path = self.path("large" + ext)
                    with zipfile.ZipFile(path, "w") as out:
                        for info, data in ArchiveMembers.members(self.made(ext)):
                            entry = zipfile.ZipInfo(info.filename)
                            entry.compress_type = method
                            with out.open(entry, "w", force_zip64=True) as file:
                                file.write(data)
                    doc = FreeCAD.openDocument(path)
                    self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                    self.assertTrue(all(obj.isValid() for obj in doc.Objects))
                    FreeCAD.closeDocument(doc.Name)

    def spaced(self, ext):
        """The file made() with room between its entries, as those of a large document
        have: a reader takes more than it is asked for"""
        path = self.path("spaced" + ext)
        with zipfile.ZipFile(path, "w") as out:
            for info, data in ArchiveMembers.members(self.made(ext)):
                info.compress_type = zipfile.ZIP_DEFLATED
                info.extra = struct.pack("<HH", 0x9999, 60000) + bytes(60000)
                out.writestr(info, data)
        return path

    def failing(self, path):
        """The disk gives every byte of the file but those of the VALUES' entries, until
        what this gives is called"""
        import msvcrt

        saved = _Saved(path)
        pieces = []
        for value in self.VALUES:
            data = stored(path, saved.entry(*value))[3]
            with open(path, "rb") as file:
                pieces.append((file.read().index(data), len(data)))
        file = open(path, "r+b")
        for at, size in pieces:
            file.seek(at)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, size)

        def whole():
            if not file.closed:
                for at, size in pieces:
                    file.seek(at)
                    msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, size)
                file.close()

        self.addCleanup(whole)
        return whole

    def notGiven(self, doc):
        """None has a value. Those put off until they are needed, which say so"""
        put_off = []
        for obj, prop in self.VALUES:
            try:
                self.assertEqual(self.size(doc, obj, prop), 0, obj)
            except OSError as error:
                self.assertIn("cannot be read now", str(error))
                put_off.append((obj, prop))
            else:
                self.assertIn(obj + ": " + WHY[prop], doc.getObject(obj).getStatusString())
        return put_off

    @unittest.skipUnless(sys.platform == "win32", "no piece of a file can be kept from us here")
    def testAFailingDiskIsNoDamage(self):
        """What it did not give is asked for again by a save, which is refused while it
        does not, or goes without by the user's word"""
        for ext in FORMATS:
            for own in (False, True):
                with self.subTest(ext=ext, own=own):
                    made = self.spaced(ext)
                    path = self.path("failing%d%s" % (own, ext))
                    shutil.copyfile(made, path)
                    with open(path, "rb") as file:
                        was = file.read()
                    whole = self.failing(path)
                    doc = FreeCAD.openDocument(path)
                    put_off = self.notGiven(doc)
                    to = path if own else self.path("saved" + ext)
                    save = doc.save if own else functools.partial(doc.saveCopy, to)
                    with self.assertRaisesRegex(Exception, "Not saved.*cannot be read now") as ctx:
                        save()
                    for obj, _prop in self.VALUES:
                        self.assertIn("(%s)" % obj, str(ctx.exception))
                    if own:
                        whole()
                        with open(path, "rb") as file:
                            self.assertEqual(file.read(), was)
                        # One put off until it is needed is read in the same session
                        for value in put_off:
                            self.assertNotEqual(self.size(doc, *value), 0, value)
                            self.assertTrue(doc.getObject(value[0]).isValid(), value)
                    else:
                        self.assertFalse(os.path.exists(to))
                        # Without them, which the next open says
                        save(leaveOutUnread=True)
                        left = FreeCAD.openDocument(to)
                        for obj, prop in self.VALUES:
                            self.assertEqual(self.size(left, obj, prop), 0)
                            self.assertFalse(left.getObject(obj).isValid(), obj)
                        FreeCAD.closeDocument(left.Name)
                        whole()
                    # The disk gives them again
                    save()
                    # One read since is written as any shape is, from what it is now
                    read = put_off if own else []
                    self.assertKept(to, made, [v for v in self.VALUES if v not in read])
                    FreeCAD.closeDocument(doc.Name)
                    doc = FreeCAD.openDocument(to)
                    self.assertNotIn(0, [self.size(doc, *value) for value in self.VALUES])
                    wrong = [o.Name + ": " + o.getStatusString() for o in doc.Objects]
                    wrong = [t for t in wrong if not t.endswith((": Valid", ": Touched"))]
                    self.assertEqual(wrong, [])
                    FreeCAD.closeDocument(doc.Name)

    @unittest.skipUnless(sys.platform == "win32", "no piece of a file can be kept from us here")
    def testAnotherFilesBytesAreNotTaken(self):
        """Asked for again it is the entry that was there, not the one of that name in what
        has been saved there since"""
        for ext in FORMATS:
            with self.subTest(ext=ext):
                made = self.spaced(ext)
                path, saved = self.path("place" + ext), self.path("without" + ext)
                shutil.copyfile(made, path)
                whole = self.failing(path)
                doc = FreeCAD.openDocument(path)
                doc.saveAs(saved, leaveOutUnread=True)
                whole()
                other = FreeCAD.openDocument(made)
                other.Plain.Shape = Part.makeCylinder(3, 4)
                other.saveAs(path)
                FreeCAD.closeDocument(other.Name)
                doc.Label = doc.Label + "a"
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(saved)
                self.assertEqual(self.size(doc, "Plain", "Shape"), 0)
                self.assertFalse(doc.Plain.isValid())
                FreeCAD.closeDocument(doc.Name)

    def testWithoutTheMemoryItIsStillToBeRead(self):
        """No damage of the file: told once, read again once there is room, and no save
        writes an empty shape for it"""
        exe = consoleExe()
        self.assertTrue(exe, "no console program beside this build")
        # One curve of many points: it is one piece of memory that is not to be had, and
        # not each of ten thousand small ones, which no program lives through
        many = 2000000
        curve = Part.BSplineCurve()
        curve.buildFromPolesMultsKnots(
            [FreeCAD.Vector(i / 7, i % 13 / 3, i % 5 / 9) for i in range(many)],
            [2] + [1] * (many - 2) + [2],
            list(range(many)),
            False,
            1,
        )
        script = self.path("memory.py")
        with open(script, "w", encoding="ascii") as out:
            out.write(WITHOUT_MEMORY)
        for ext in FORMATS:
            with self.subTest(ext=ext):
                doc = FreeCAD.newDocument("Large")
                doc.addObject("Part::Feature", "Many").Shape = curve.toShape()
                doc.recompute()
                path = self.path("large" + ext)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                with open(path, "rb") as file:
                    was = file.read()
                # Read by a process that never had the curve: one that had it has its memory
                # still, and gives it to the reading, which takes no more then
                home, told = self.path("home" + ext[1:]), self.path("told" + ext + ".json")
                os.makedirs(home)
                env = dict(
                    os.environ,
                    FREECAD_USER_HOME=home,
                    MEMORY_OUT=told,
                    MEMORY_FILE=path,
                    MEMORY_AGAIN=self.path("again" + ext),
                    MEMORY_MODULES=os.pathsep.join(
                        os.path.dirname(os.path.abspath(file))
                        for file in (__file__, sys.modules["MemoryBound"].__file__)
                    ),
                )
                env.pop("FREECAD_USER_DATA", None)
                done = subprocess.run([exe, script], capture_output=True, timeout=300, env=env)
                said = (done.stdout + done.stderr).decode("utf-8", "replace")[-2000:]
                self.assertTrue(os.path.exists(told), (done.returncode, said))
                with open(told, encoding="utf-8") as file:
                    got = json.load(file)
                if "no bound" in got:
                    self.skipTest(got["no bound"])
                self.assertNotIn("error", got)
                self.assertEqual(got["read"], ["MemoryError"] * 3, got)
                heard = [line for line in got["heard"] if "not enough memory" in line]
                self.assertEqual(len(heard), 1, heard)
                self.assertIn("Many: ", heard[0])
                # Nothing takes the place of the file
                self.assertEqual(got["saved"], "MemoryError")
                with open(path, "rb") as file:
                    self.assertEqual(file.read(), was)
                self.assertIs(got["state"], True)
                self.assertEqual((got["with room"], got["saved again"]), (many, many))


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in UnreadFileTest.__dict__:
        setattr(UnreadFileTest, _name, None)
del _Base
