# SPDX-License-Identifier: LGPL-2.1-or-later
"""A string of Python that UTF-8 cannot have comes in with a mark for what it cannot.

Register 1609. Python's strings may have half a pair of UTF-16 in them, as os.listdir() gives
for a file's name that is no UTF-8. U+FFFD stands for each, or Python says that it does not go.
"""

import unittest

import FreeCAD

HALF = "one\udc80two"
MARKED = "one\ufffdtwo"


class TextOutOfPythonTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Texts")
        self.held = self.doc.addObject("App::FeaturePython", "Held")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def value(self, kind, value):
        """What a property of this kind has once it is given `value`"""
        self.held.addProperty(kind, "Value")
        self.held.Value = value
        got = self.held.Value
        self.held.removeProperty("Value")
        return got

    def testTexts(self):
        self.assertEqual(self.value("App::PropertyString", HALF), MARKED)
        self.assertEqual(self.value("App::PropertyStringList", [HALF, "x"]), [MARKED, "x"])
        self.assertEqual(dict(self.value("App::PropertyMap", {HALF: HALF})), {MARKED: MARKED})
        self.held.Label = HALF
        self.assertEqual(self.held.Label, MARKED)
        # Whole ones as ever
        whole = "a\U0001F600\u00e4"
        self.assertEqual(self.value("App::PropertyString", whole), whole)

    def testWhatWantsMoreThanAnyTextSaysSo(self):
        self.held.addProperty("App::PropertyEnumeration", "Choice")
        self.held.Choice = ["a", "b"]
        with self.assertRaises(Exception):
            self.held.Choice = HALF
        self.assertEqual(self.held.Choice, "a")
        self.held.addProperty("App::PropertyLength", "Length")
        with self.assertRaises(Exception):
            self.held.Length = HALF
        with self.assertRaises(Exception):
            self.held.addProperty("App::PropertyFileIncluded", "File")
            self.held.File = "/no/such/" + HALF

    def testCells(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        with self.assertRaises(Exception):
            sheet.setAlias("A1", HALF)
        try:
            sheet.set("A1", "'" + HALF)
        except UnicodeError:
            return
        self.assertEqual(sheet.getContents("A1"), "'" + MARKED)
