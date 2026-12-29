# SPDX-License-Identifier: LGPL-2.1-or-later
"""A count in a file makes no room for more than the file has.

Register 1369. A list of numbers, colours, points or facets is kept as a count and the
items after it. Room was made for as many as the count said before the first of them was
read: a few damaged bytes asked for gigabytes, and got them.

In the file of a document each such entry in turn says that it has forty million items.
The entry is whole otherwise, with the checksum it should have: what is wrong is told by
the items that are not there.
"""

import os
import re
import struct
import zipfile

import FreeCAD

import ArchiveMembers
from MemoryBound import MemoryBound

from .DamagedEntryTest import DamagedEntryTest as _Base
from .LostFileSaveTest import _Heard

FORMATS = (".TStd", ".FCStd")
MANY = 40_000_000
# The entry of each value, and where its count stands
COUNTED = {
    "Held.Floats.bin": 0,
    "Held.Vectors.bin": 0,
    "Held.Places.bin": 0,
    "Held.Matrices.bin": 0,
    "Held.Colors.bin": 0,
    "Held.Fillets.bin": 0,
    "Cloud.Points.bin": 0,
    "Net.Mesh.bms": 8 + 256,
}
MEGABYTE = 1 << 20


class CountOfItemsTest(_Base):
    def setUp(self):
        super().setUp()
        self.bound = MemoryBound()
        self.addCleanup(self.bound.release)

    def fill(self, held):
        held.addProperty("Part::PropertyFilletEdges", "Fillets")
        held.Fillets = [(i, 1.0, 2.0) for i in range(1, 30)]

    def saying(self, path, entry, at, count):
        """A copy of the file in which the entry says that it has `count` items"""
        out = self.path("counted" + os.path.splitext(path)[1])
        with zipfile.ZipFile(out, "w") as archive:
            for info, data in ArchiveMembers.members(path):
                if info.filename == entry:
                    data = data[:at] + count.to_bytes(4, "little") + data[at + 4 :]
                archive.writestr(info, data)
        return out

    def testMoreThanThereAre(self):
        for ext in FORMATS:
            path = self.made(ext)
            doc = FreeCAD.openDocument(path)
            had = self.values(doc)
            FreeCAD.closeDocument(doc.Name)
            there = self.entries(path)
            for entry, at in COUNTED.items():
                self.assertIn(entry, there)
                with self.subTest(ext=ext, entry=entry):
                    file = self.saying(path, entry, at, MANY)
                    before = self.bound.grown()
                    with _Heard() as heard:
                        doc = FreeCAD.openDocument(file)
                        now = self.values(doc)
                    self.assertLess((self.bound.grown() - before) / MEGABYTE, 200)
                    self.assertTrue(any(entry in line for line in heard.lines), heard.lines)
                    own = self.ownOf(entry, had)
                    for value in had:
                        if value not in own:
                            self.assertEqual(now[value], had[value], value)
                    FreeCAD.closeDocument(doc.Name)

    def testAsManyAsThereAre(self):
        """Long lists are read whole, past the steps in which room is made"""
        doc = FreeCAD.newDocument("Long")
        held = doc.addObject("App::FeaturePython", "Held")
        held.addProperty("App::PropertyFloatList", "Floats")
        held.addProperty("App::PropertyVectorList", "Vectors")
        for count in (0, 1, 65535, 65536, 65537, 200000):
            for ext in FORMATS:
                with self.subTest(ext=ext, count=count):
                    held.Floats = [i / 8 for i in range(count)]
                    held.Vectors = [FreeCAD.Vector(i, 1, 2) for i in range(count)]
                    path = self.path("long" + ext)
                    doc.saveCopy(path)
                    read = FreeCAD.openDocument(path)
                    self.assertEqual(read.Held.Floats, held.Floats)
                    self.assertEqual(read.Held.Vectors, held.Vectors)
                    FreeCAD.closeDocument(read.Name)

    def testNumbersInSinglePrecision(self):
        """As documents have them that are older than the version of their file: read
        for numbers twice as long, they gave places that were never there"""
        path = self.made(".FCStd")
        old = self.path("old.FCStd")
        single = {"Held.Floats.bin": 1, "Held.Vectors.bin": 3, "Held.Places.bin": 7}
        with zipfile.ZipFile(old, "w") as archive:
            for info, data in ArchiveMembers.members(path):
                if info.filename == "Document.xml":
                    data, found = re.subn(rb' FileVersion="\d+"', b"", data, count=1)
                    self.assertEqual(found, 1)
                elif info.filename in single:
                    count = int.from_bytes(data[:4], "little") * single.pop(info.filename)
                    numbers = struct.unpack("<%dd" % count, data[4:])
                    data = data[:4] + struct.pack("<%df" % count, *numbers)
                archive.writestr(info.filename, data)
        self.assertEqual(single, {})
        with _Heard() as heard:
            doc = FreeCAD.openDocument(old)
        self.assertFalse([line for line in heard.lines if "items" in line or "failed" in line])
        held = doc.Held
        self.assertEqual(len(held.Floats), 40)
        for i, number in enumerate(held.Floats):
            self.assertAlmostEqual(number, i / 7, 5)
        self.assertEqual(held.Vectors, [FreeCAD.Vector(i, 1, 2) for i in range(40)])
        self.assertEqual(len(held.Places), 20)
        self.assertTrue(all(place.isIdentity() for place in held.Places))
        # and written as any
        again = self.path("again.FCStd")
        doc.saveCopy(again)
        read = FreeCAD.openDocument(again)
        self.assertEqual(read.Held.Floats, held.Floats)
        self.assertEqual(read.Held.Vectors, held.Vectors)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in CountOfItemsTest.__dict__:
        setattr(CountOfItemsTest, _name, None)
del _Base
