"""A drawing keeps its template when the template's file is gone (1689).

The document carries a copy of the template it was made with, so a drawing
opens, recomputes, takes a new title and is saved again with nothing of it
lost, on a computer that has no such file: one of another person, or one
whose program no longer brings that template.
"""
import os
import shutil
import tempfile
import unittest

import FreeCAD


class TemplateFileGoneTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tdtemplate")
        self.before = set(FreeCAD.listDocuments())

    def tearDown(self):
        for name in set(FreeCAD.listDocuments()) - self.before:
            FreeCAD.closeDocument(name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def embedded(self, template):
        with open(template.PageResult, encoding="utf-8") as f:
            return f.read()

    def reopened(self, doc, name):
        path = os.path.join(self.dir, name)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return FreeCAD.openDocument(path)

    def testOpenRecomputeEditSave(self):
        source = os.path.join(os.path.dirname(__file__), "TestTemplate.svg")
        svg = os.path.join(self.dir, "Gone.svg")
        shutil.copyfile(source, svg)

        doc = FreeCAD.newDocument("TDTemplateGone")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = svg
        page.Template = template
        doc.recompute()
        texts = template.EditableTexts
        size = (template.Width.Value, template.Height.Value)
        content = self.embedded(template)
        self.assertTrue(texts, "the template has no text to edit")
        self.assertIn("<svg", content)

        os.remove(svg)
        doc = self.reopened(doc, "first.FCStd")
        template = doc.getObject("Template")
        self.assertEqual(doc.getObject("Page").Template, template)
        for step in ("opened", "recomputed"):
            if step == "recomputed":
                template.touch()
                doc.getObject("Page").touch()
                doc.recompute()
            self.assertEqual(self.embedded(template), content, step)
            self.assertEqual(template.EditableTexts, texts, step)
            self.assertEqual((template.Width.Value, template.Height.Value), size, step)
            self.assertNotIn("Invalid", template.State, step)

        key = sorted(texts)[0]
        template.setEditFieldContent(key, "Another title")
        self.assertEqual(template.EditableTexts[key], "Another title")

        doc = self.reopened(doc, "second.FCStd")
        template = doc.getObject("Template")
        self.assertEqual(template.EditableTexts[key], "Another title")
        self.assertEqual(self.embedded(template), content)


if __name__ == "__main__":
    unittest.main()
