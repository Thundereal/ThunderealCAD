# SPDX-License-Identifier: LGPL-2.1-or-later
"""A number of a file is the same number whatever locale a script has set.

Register 1558. locale.setlocale(locale.LC_ALL, "") under a system with a decimal comma,
or a library that does the like, changes how the C library reads and writes numbers for
the whole program. "1.5" of a document, a formula, a cell or a preference was 1 then,
nothing said so, and a save kept it. Preferences were written with the comma too.

What a file has is made in the plain locale, read with the comma, saved so, and read in
the plain one again.
"""

import contextlib
import locale
import os
import shutil
import tempfile
import unittest

import FreeCAD

FORMATS = (".TStd", ".FCStd")
# en_DK is the one of a Linux system that has only the English ones
COMMA = (
    "de_DE.UTF-8",
    "de_DE.utf8",
    "fr_FR.UTF-8",
    "fr_FR.utf8",
    "en_DK.UTF-8",
    "en_DK.utf8",
    "de-DE",
    "de_DE",
)
GROUP = "User parameter:BaseApp/Tests/NumbersInAnyLocale"


@contextlib.contextmanager
def comma():
    """A locale with a decimal comma, for the time of a with block"""
    before = locale.setlocale(locale.LC_ALL)
    try:
        for name in COMMA:
            try:
                locale.setlocale(locale.LC_ALL, name)
            except locale.Error:
                continue
            if locale.localeconv()["decimal_point"] == ",":
                break
        else:
            raise unittest.SkipTest("This computer has no locale with a decimal comma")
        yield
    finally:
        locale.setlocale(locale.LC_ALL, before)


class NumbersInAnyLocale(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-any-locale-")
        self.assertEqual(locale.localeconv()["decimal_point"], ".")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        FreeCAD.ParamGet("User parameter:BaseApp/Tests").RemGroup("NumbersInAnyLocale")
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def made(self):
        import Mesh
        import Part
        import Sketcher

        vector = FreeCAD.Vector
        place = FreeCAD.Placement(vector(0.5, 1.25, 2.5), FreeCAD.Rotation(vector(1, 2, 3), 33.3))
        doc = FreeCAD.newDocument("Numbers")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 1.5, 2.25, 3.75
        doc.addObject("App::Part", "Group").Placement = place
        net = doc.addObject("Mesh::Feature", "Net")
        net.Mesh = Mesh.createBox(1, 2, 3)
        net.Placement = place
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.LineSegment(vector(0.5, 0.25, 0), vector(4.75, 0.25, 0)), False)
        sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 4.25))
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        for cell, text in (("A1", "1.5"), ("A2", "=1.5 mm * 2"), ("A3", "=A1 + 0.25")):
            sheet.set(cell, text)
        sheet.set("A4", "2.5 mm")
        held = doc.addObject("App::FeaturePython", "Held")
        for kind, name, value in (
            ("App::PropertyFloat", "Float", 1.5),
            ("App::PropertyFloat", "Small", 1.25e-7),
            ("App::PropertyFloatConstraint", "Bound", (2.5, 0.5, 9.5, 0.25)),
            ("App::PropertyAngle", "Angle", 12.5),
            ("App::PropertyVector", "Vector", vector(1.5, 2.5, 3.5)),
            ("App::PropertyMatrix", "Matrix", FreeCAD.Matrix(1.5, 0.5, 0, 0.25)),
            ("App::PropertyFloatList", "Floats", [0.5, 1.5]),
        ):
            held.addProperty(kind, name)
            setattr(held, name, value)
        held.addProperty("App::PropertyFloat", "Formula")
        held.setExpression("Formula", "Box.Length / 1.5 mm + 0.25")
        doc.recompute()
        return doc

    def values(self, doc):
        def shape(name):
            box = doc.getObject(name).Shape.BoundBox
            return ["%.9g" % each for each in (box.XLength, box.YLength, box.ZLength)]

        told = {
            "box": repr([doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value]),
            "box shape": shape("Box"),
            "group": repr(doc.Group.Placement.toMatrix()),
            "net": repr(doc.Net.Placement.toMatrix()),
            "sketch": [(each.Type, repr(each.Value)) for each in doc.Sketch.Constraints],
            "sketch shape": shape("Sketch"),
            "cells": [
                (cell, doc.Sheet.getContents(cell), str(doc.Sheet.get(cell)))
                for cell in ("A1", "A2", "A3", "A4")
            ],
            "formula": doc.Held.ExpressionEngine,
        }
        for name in ("Float", "Small", "Bound", "Angle", "Vector", "Matrix", "Floats", "Formula"):
            told[name] = repr(getattr(doc.Held, name))
        return told

    def testADocument(self):
        """Opened, made again, saved with the comma, and opened without"""
        doc = self.made()
        had = self.values(doc)
        self.assertEqual(had["box"], "[1.5, 2.25, 3.75]")
        for ext in FORMATS:
            doc.saveCopy(self.path("plain" + ext))
        FreeCAD.closeDocument(doc.Name)
        for ext in FORMATS:
            with self.subTest(ext=ext):
                with comma():
                    doc = FreeCAD.openDocument(self.path("plain" + ext))
                    opened = self.values(doc)
                    for each in doc.Objects:
                        each.touch()
                    doc.recompute(None, True)
                    again = self.values(doc)
                    doc.saveCopy(self.path("comma" + ext))
                    FreeCAD.closeDocument(doc.Name)
                self.assertEqual(opened, had)
                self.assertEqual(again, had)
                doc = FreeCAD.openDocument(self.path("comma" + ext))
                self.assertEqual(self.values(doc), had)
                FreeCAD.closeDocument(doc.Name)

    def testADocumentMadeWithTheComma(self):
        """What is typed, as text, is what it is without"""
        doc = self.made()
        had = self.values(doc)
        FreeCAD.closeDocument(doc.Name)
        with comma():
            doc = self.made()
            self.assertEqual(self.values(doc), had)
            for ext in FORMATS:
                doc.saveCopy(self.path("made" + ext))
            FreeCAD.closeDocument(doc.Name)
        for ext in FORMATS:
            with self.subTest(ext=ext):
                doc = FreeCAD.openDocument(self.path("made" + ext))
                self.assertEqual(self.values(doc), had)
                FreeCAD.closeDocument(doc.Name)

    def testTypedValuesAndFormulas(self):
        doc = self.made()
        held = doc.Held
        held.addProperty("App::PropertyLength", "Length")

        def typed(text):
            held.Length = text
            return held.Length.Value

        values = ("1.5 mm", "1,5 mm", "1.5e-1 mm", ".5 mm", "0.75 in", "2.5 * 1.5 mm", "12 mm")
        formulas = ("1.5 * 2", "1.5e1", ".5", "0.5 mm + 1.25 mm", "sin(22.5)", "2.5 > 2.25 ? 1 : 0")
        formulas += ("max(1.5; 1.25)", "str(1.5)", "1e-400 + 1", "1 + 1e400")

        def told():
            result = [(text, repr(typed(text))) for text in values]
            for text in formulas:
                try:
                    result.append((text, repr(held.evalExpression(text))))
                except Exception as error:  # any: that it is the same is what is asked
                    result.append((text, type(error).__name__))
            return result

        had = told()
        self.assertEqual(had[:3], [("1.5 mm", "1.5"), ("1,5 mm", "1.5"), ("1.5e-1 mm", "0.15")])
        with comma():
            self.assertEqual(told(), had)

    def text(self, group):
        """The text of the number as a file gets it"""
        file = self.path("out.cfg")
        group.Export(file)
        with open(file, encoding="utf-8") as saved:
            return saved.read().split('Name="Number" Value="')[1].split('"')[0]

    def setAndRead(self, group, numbers):
        result = []
        for number in numbers:
            group.SetFloat("Number", number)
            result.append((repr(group.GetFloat("Number")), self.text(group)))
        return result

    def testALargePreference(self):
        """A large number keeps its text"""
        numbers = (1e243, 1e300, -1.7976931348623157e308)
        told = self.setAndRead(FreeCAD.ParamGet(GROUP), numbers)
        self.assertEqual(told, [(repr(number), "%.12f" % number) for number in numbers])

    def testPreferences(self):
        numbers = (2.75, -0.5, 0.0, 1e-7, 123456.789, 1e22)
        group = FreeCAD.ParamGet(GROUP)

        def told():
            return self.setAndRead(group, numbers)

        had = told()
        self.assertEqual(had[0], ("2.75", "2.750000000000"))
        self.assertEqual([each[1] for each in had], ["%.12f" % number for number in numbers])
        group.SetFloat("Number", 1.5)
        with comma():
            self.assertEqual(group.GetFloat("Number"), 1.5)
            self.assertEqual(group.GetContents(), [("Float", "Number", 1.5)])
            self.assertEqual(told(), had)

    def testFilesOfOthers(self):
        """G-code, meshes and a table of cells"""
        import Mesh
        import Path
        import Points

        net = Mesh.createBox(1.5, 2.5, 3.5)
        endings = (".obj", ".nas", ".smf", ".ast", ".3mf", ".ply", ".off")
        for ext in endings:
            net.write(self.path("net" + ext))
        cloud = Points.Points()
        cloud.addPoints([(0.5 * i, 0.25 * i, 1.5) for i in range(9)])
        cloud.write(self.path("cloud.asc"))
        with open(self.path("cells.csv"), "w", encoding="ascii") as out:
            out.write("1.5\t2.25 mm\n")
        code = "G1 X1.5 Y-2.25 F0.125\nG1 X1e1 Y.5 ; note:1.5 word:1.5x\nG0 Z-0.5"

        def told():
            result = []
            for ext in endings:
                box = Mesh.Mesh(self.path("net" + ext)).BoundBox
                result.append((ext, repr((box.XLength, box.YLength, box.ZLength))))
            box = Points.Points(self.path("cloud.asc")).BoundBox
            result.append(("points", repr((box.XLength, box.YLength, box.ZMax))))
            for command in Path.Path(code).Commands:
                result.append((command.Name, sorted(command.Parameters.items())))
                result.append(sorted(command.Annotations.items()))
            doc = FreeCAD.newDocument("Cells")
            sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
            sheet.importFile(self.path("cells.csv"))
            doc.recompute()
            result.append([(c, sheet.getContents(c), str(sheet.get(c))) for c in ("A1", "B1")])
            FreeCAD.closeDocument(doc.Name)
            return result

        had = told()
        self.assertEqual(had[0], (".obj", "(1.5, 2.5, 3.5)"))
        self.assertIn(("G1", [("F", 0.125), ("X", 1.5), ("Y", -2.25)]), had)
        with comma():
            self.assertEqual(told(), had)
