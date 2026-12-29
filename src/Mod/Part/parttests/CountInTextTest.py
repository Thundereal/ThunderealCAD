# SPDX-License-Identifier: LGPL-2.1-or-later
"""A count in a document's text makes no room for more than the text has.

Register 1369. Small lists stand in the text of the document: how many there are, and
then each. How long one may be for that is a setting (InlineListSize), which is set here
so that all of them do. Room was made for as many as the count said before the first was
read. Where the text ended before them the rest was taken for zeros, and nothing said so.

A number that is none, that has no end, or that is as small as a number can be was not
read either on some systems, and took all after it in its list along.
"""

import math
import os
import re
import zipfile

import FreeCAD

import ArchiveMembers
from MemoryBound import MemoryBound

from .DamagedEntryTest import DamagedEntryTest as _Base
from .LostFileSaveTest import _Heard

FORMATS = (".TStd", ".FCStd")
MANY = 40_000_000
MEGABYTE = 1 << 20
NUMBERS = [1.5, math.nan, -math.inf, 5e-324, -2.2e-310, math.inf, 1e-20, 1.7e308, -0.0, 3.5]
# Lists of the object Held, each with a count of its own in the text. Of these the items
# are lines of one element: one that is not read is told, and the rest of the document is.
# A .FCStd has them in entries of their own, whatever their size (Property.cpp)
IN_LINES = ("Floats", "Vectors", "Places", "Matrices", "Colors", "Fillets")
# Of these each item is an element. The next one is looked for past the end of the list:
# the document is not whole then, and the open says so
IN_ELEMENTS = ("Integers", "Chosen", "Texts", "Linked", "Faces", "Kind")


class CountInTextTest(_Base):
    def setUp(self):
        super().setUp()
        self.bound = MemoryBound()
        self.addCleanup(self.bound.release)
        self.inText(MEGABYTE)

    def inText(self, size):
        """Lists of up to so many bytes stand in the text, for this case"""
        settings = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        if "InlineListSize" in settings.GetInts():
            had = settings.GetInt("InlineListSize")
            self.addCleanup(settings.SetInt, "InlineListSize", had)
        else:
            self.addCleanup(settings.RemInt, "InlineListSize")
        settings.SetInt("InlineListSize", size)

    def fill(self, held):
        doc = held.Document
        for kind, name, value in (
            ("App::PropertyIntegerList", "Integers", list(range(-5, 30))),
            ("App::PropertyIntegerSet", "Chosen", list(range(1, 30))),
            ("App::PropertyStringList", "Texts", ["a", "b c", ""] * 5),
            ("Part::PropertyFilletEdges", "Fillets", [(i, 1.0, 2.0) for i in range(1, 30)]),
            ("App::PropertyLinkList", "Linked", [doc.Box, doc.Plain]),
            ("App::PropertyLinkSub", "Faces", (doc.Box, ["Face1", "Face2"])),
            ("App::PropertyEnumeration", "Kind", ["One", "Two", "Three"]),
        ):
            held.addProperty(kind, name)
            setattr(held, name, value)
        held.setExpression("Floats[0]", "Box.Length / 4")

    def values(self, doc):
        told = super().values(doc)
        held = doc.Held
        for name in ("Integers", "Texts", "Fillets"):
            told["Held." + name] = repr(getattr(held, name))
        told["Held.Chosen"] = repr(sorted(held.Chosen))
        told["Held.Linked"] = " ".join(each.Name for each in held.Linked)
        told["Held.Faces"] = repr(held.Faces and (held.Faces[0].Name, held.Faces[1]))
        told["Held.Kind"] = repr(held.getEnumerationsOfProperty("Kind"))
        return told

    def text(self, path):
        with zipfile.ZipFile(path) as archive:
            return ArchiveMembers.read(archive, "Document.xml").decode("utf-8")

    def withText(self, path, text):
        """A copy of the file with another Document.xml"""
        out = self.path("counted" + os.path.splitext(path)[1])
        with zipfile.ZipFile(out, "w") as archive:
            for info, data in ArchiveMembers.members(path):
                if info.filename == "Document.xml":
                    data = text.encode("utf-8")
                archive.writestr(info, data)
        return out

    def countOf(self, text, name):
        """Where the count of a list of Held stands in the text: from, to"""
        at = text.index('<Object name="Held"', text.index("<ObjectData"))
        at = text.index('<Property name="%s"' % name, at)
        end = text.index("</Property>", at)
        found = re.compile(r'\bcount="(\d+)"').search(text, at, end)
        self.assertIsNotNone(found, text[at : at + 300])
        return found.span(1)

    def moreThanThereAre(self, formats, names, check):
        """Checks files with a count that is too high: its list, the file, what was in it"""
        for ext in formats:
            path = self.made(ext)
            text = self.text(path)
            doc = FreeCAD.openDocument(path)
            had = self.values(doc)
            FreeCAD.closeDocument(doc.Name)
            for name in names:
                start, end = self.countOf(text, name)
                for count in (int(text[start:end]) + 1, MANY):
                    with self.subTest(ext=ext, name=name, count=count):
                        file = self.withText(path, text[:start] + str(count) + text[end:])
                        before = self.bound.grown()
                        check(name, file, had)
                        self.assertLess((self.bound.grown() - before) / MEGABYTE, 200)
                    for each in list(FreeCAD.listDocuments()):
                        FreeCAD.closeDocument(each)

    def testMoreLinesThanThereAre(self):
        def check(name, file, had):
            with _Heard() as heard:
                now = self.values(FreeCAD.openDocument(file))
            self.assertTrue(any(name in line for line in heard.lines), heard.lines)
            for value in had:
                if value != "Held." + name:
                    self.assertEqual(now[value], had[value], value)

        self.moreThanThereAre((".TStd",), IN_LINES, check)

    def testMoreElementsThanThereAre(self):
        def check(name, file, _had):
            with self.assertRaises(Exception) as told:
                FreeCAD.openDocument(file)
            self.assertNotIsInstance(told.exception, MemoryError)
            self.assertIn("Held|" + name, str(told.exception))

        self.moreThanThereAre(FORMATS, IN_ELEMENTS, check)

    def testEveryCountOfTheText(self):
        """Also those a document cannot be opened with: then it says so"""
        for ext in FORMATS:
            path = self.made(ext)
            text = self.text(path)
            counts = [found.span(1) for found in re.finditer(r'\b[Cc]ount="(\d+)"', text)]
            self.assertGreater(len(counts), len(IN_LINES + IN_ELEMENTS))
            for start, end in counts:
                line = text[text.rfind("\n", 0, start) + 1 : end + 1].strip()
                with self.subTest(ext=ext, at=start, line=line[-120:]):
                    file = self.withText(path, text[:start] + str(MANY) + text[end:])
                    before = self.bound.grown()
                    try:
                        FreeCAD.openDocument(file)
                    except Exception as error:  # any: that it is one is what is asked
                        self.assertNotIsInstance(error, MemoryError)
                    self.assertLess((self.bound.grown() - before) / MEGABYTE, 200)
                for name in list(FreeCAD.listDocuments()):
                    FreeCAD.closeDocument(name)

    def testNumbersThatAreWords(self):
        doc = FreeCAD.newDocument("Words")
        held = doc.addObject("App::FeaturePython", "Held")
        held.addProperty("App::PropertyFloatList", "Floats")
        held.addProperty("App::PropertyVectorList", "Vectors")
        held.Floats = NUMBERS
        held.Vectors = [FreeCAD.Vector(each, 1, each) for each in NUMBERS]
        for size in (0, MEGABYTE):
            self.inText(size)
            for ext in FORMATS:
                with self.subTest(ext=ext, size=size):
                    path = self.path("words" + ext)
                    doc.saveCopy(path)
                    text = self.text(path)
                    for tag in ("FloatList", "VectorList"):
                        inside = size > 0 and ext == ".TStd"
                        self.assertEqual("<%s count=" % tag in text, inside, tag)
                    read = FreeCAD.openDocument(path)
                    self.assertEqual(repr(read.Held.Floats), repr(NUMBERS))
                    self.assertEqual(
                        [repr((v.x, v.y, v.z)) for v in read.Held.Vectors],
                        [repr((each, 1.0, each)) for each in NUMBERS],
                    )
                    FreeCAD.closeDocument(read.Name)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in CountInTextTest.__dict__:
        setattr(CountInTextTest, _name, None)
del _Base
