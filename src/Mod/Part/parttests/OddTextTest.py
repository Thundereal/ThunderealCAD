# SPDX-License-Identifier: LGPL-2.1-or-later
"""A text with a character that no document has room for does not cost the document.

Register 1608. An XML takes no control characters but the tab and the line's ends. A vertical
tab, which some programs have for a line's end within a paragraph, came with a text that was
pasted, was saved as it is, and nothing opened the file again; of a folder the object was lost.

Texts of every kind that is written into a document, in a file of both formats and in a folder:
saved with one warning that names the object, opened, all there, a line's end for the vertical
tab, or a blank, and U+FFFD for the others. And a file that has such a character opens, with all in it.
"""

import os
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD
import Part

ODD = "one\x0btwo\x07three\uffff"
KEPT = "one\ntwo\ufffdthree\ufffd"
# In a text that says how many lines it has
KEPT_IN_LINE = "one two\ufffdthree\ufffd"
FORMS = (".FCStd", ".TStd", "")


class OddTextTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-odd-text-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.said = []
        FreeCAD.Console.AttachObserver(self.told)
        self.addCleanup(FreeCAD.Console.DetachObserver, self.told)
        self.count = 0

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def told(self, _who, text, level):
        if level in ("Warning", "Error"):
            self.said.append(text)

    def place(self, form):
        self.count += 1
        path = os.path.join(self.dir, "text%d%s" % (self.count, form))
        if not form:
            os.makedirs(path)
        return path

    def through(self, doc, form):
        """Saved and opened again"""
        path = self.place(form)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return FreeCAD.openDocument(path)

    def testTextsOfAnObjectAndOfTheDocument(self):
        for form in FORMS:
            with self.subTest(form=form or "folder"):
                doc = FreeCAD.newDocument("Odd")
                doc.Comment = ODD
                held = doc.addObject("App::FeaturePython", "Held")
                held.addProperty("App::PropertyString", "Text", "Own", ODD)
                held.addProperty("App::PropertyStringList", "Lines")
                held.addProperty("App::PropertyMap", "Map")
                held.addProperty("App::PropertyString", "Zlast")
                held.Text, held.Lines, held.Map = ODD, [ODD, "x"], {ODD: ODD}
                held.Label, held.Label2, held.Zlast = ODD, ODD, "last"
                doc.addObject("App::FeatureTest", "After").String = "after"
                doc.recompute()
                del self.said[:]
                doc = self.through(doc, form)
                told = [text for text in self.said if "have no room" in text]
                self.assertEqual(len(told), 1, self.said)
                self.assertIn("Comment", told[0])
                held = doc.Held
                self.assertEqual((doc.Comment, held.Label, held.Label2), (KEPT,) * 3)
                self.assertEqual((held.Text, held.Lines), (KEPT, [KEPT, "x"]))
                self.assertEqual(dict(held.Map), {KEPT: KEPT})
                # Its own text, or one of the table of strings
                self.assertIn(held.getDocumentationOfProperty("Text"), (KEPT, KEPT_IN_LINE, ODD))
                self.assertEqual((held.Zlast, doc.After.String), ("last", "after"))
                # Now it has room, and nothing is said any more
                del self.said[:]
                doc.After.String = "edited"
                doc.save()
                self.assertEqual([text for text in self.said if "have no room" in text], [])
                FreeCAD.closeDocument(doc.Name)

    def testExpressionsAndCells(self):
        for form in FORMS:
            with self.subTest(form=form or "folder"):
                doc = FreeCAD.newDocument("Odd")
                held = doc.addObject("App::FeaturePython", "Held")
                held.addProperty("App::PropertyString", "Text")
                held.setExpression("Text", "<<%s>>" % ODD)
                sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
                sheet.set("A1", "'" + ODD)
                sheet.set("B1", "'a[b[c[0]]]>1\nsecond line")
                sheet.set("C1", "'plain")
                doc.recompute()
                doc = self.through(doc, form)
                # Without the mark that makes it a text
                self.assertEqual(doc.Sheet.getContents("A1").lstrip("'"), KEPT)
                self.assertEqual(doc.Sheet.getContents("B1").lstrip("'"),
                                 "a[b[c[0]]]>1\nsecond line")
                self.assertEqual(doc.Sheet.getContents("C1").lstrip("'"), "plain")
                self.assertEqual(doc.Held.Text, KEPT)
                (_path, expression), = doc.Held.ExpressionEngine
                self.assertIn("one", expression)
                self.assertIn("three", expression)
                FreeCAD.closeDocument(doc.Name)

    def testAnUndoAndTheHistory(self):
        """What the history has of a step is read by the same parser"""
        doc = FreeCAD.newDocument("Odd")
        doc.UndoMode = 1
        held = doc.addObject("App::FeatureTest", "Held")
        doc.recompute()
        for text in (ODD, "plain"):
            doc.openTransaction(text[:3])
            held.String = text
            doc.commitTransaction()
        path = self.place(".TStd")
        doc.saveAs(path)
        doc.undo()
        self.assertIn(doc.Held.String, (ODD, KEPT))
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(path)
        doc.UndoMode = 1
        self.assertEqual(doc.Held.String, "plain")
        if doc.UndoCount:
            doc.undo()
            self.assertIn(doc.Held.String, (ODD, KEPT))

    def testAFileThatHasSuchACharacterOpens(self):
        for form in (".FCStd", ".TStd"):
            with self.subTest(form=form):
                doc = FreeCAD.newDocument("Odd")
                doc.addObject("App::FeatureTest", "Held").String = "oneXtwoYYYthree"
                doc.addObject("Part::Box", "After").Label = "after"
                doc.recompute()
                doc.BlobCompression = "Deflate"  # which zipfile here reads
                path = self.place(form)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                with zipfile.ZipFile(path) as archive:
                    entries = [(info, archive.read(info)) for info in archive.infolist()]
                text = b"oneXtwoYYYthree"
                self.assertEqual(sum(data.count(text) for info, data in entries
                                     if info.filename == "Document.xml"), 1)
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                    for info, data in entries:
                        if info.filename == "Document.xml":
                            data = data.replace(text, b"one\x0btwo\xef\xbf\xbfthree")
                        archive.writestr(info.filename, data)
                del self.said[:]
                doc = FreeCAD.openDocument(path)
                self.assertEqual(doc.Held.String, "one two\ufffdthree")
                self.assertEqual(doc.After.Label, "after")
                self.assertAlmostEqual(doc.After.Shape.Volume, 1000)
                told = [text for text in self.said if "no document can have" in text]
                self.assertEqual(len(told), 1, self.said)
                FreeCAD.closeDocument(doc.Name)

    def testATextAtAGeometry(self):
        """It was written without any escaping: a quote in it did the same"""
        import Sketcher  # noqa: F401

        text = 'a "quoted" & <b> \'c\''
        for form in FORMS:
            with self.subTest(form=form or "folder"):
                doc = FreeCAD.newDocument("Odd")
                sketch = doc.addObject("Sketcher::SketchObject", "Lines")
                line = Part.LineSegment(FreeCAD.Vector(), FreeCAD.Vector(1, 2, 0))
                line.setExtension(Part.GeometryStringExtension(text, 'the "note"'))
                sketch.addGeometry(line)
                doc.recompute()
                doc = self.through(doc, form)
                self.assertEqual(
                    doc.Lines.Geometry[0].getExtensionOfName('the "note"').Value, text)
                FreeCAD.closeDocument(doc.Name)
