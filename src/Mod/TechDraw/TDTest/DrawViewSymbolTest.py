
import FreeCAD
import os
import tempfile
import unittest
from .TechDrawTestUtilities import createPageWithSVGTemplate


class DrawViewSymbolTest(unittest.TestCase):
    def setUp(self):
        """Creates a page"""
        FreeCAD.newDocument("TDAnno")
        FreeCAD.setActiveDocument("TDAnno")
        FreeCAD.ActiveDocument = FreeCAD.getDocument("TDAnno")
        self.page = createPageWithSVGTemplate()

    def tearDown(self):
        FreeCAD.closeDocument("TDAnno")

    def testMakeSymbol(self):
        """Tests if an symbol can be added to page"""
        sym = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewSymbol", "TestSymbol")
        path = os.path.dirname(os.path.abspath(__file__))
        symbolFileSpec = path + "/TestSymbol.svg"
        f = open(symbolFileSpec, "r")
        svg = f.read()
        f.close()
        sym.Symbol = svg
        self.page.addView(sym)
        sym.X = 220.0
        sym.Y = 150.0

        FreeCAD.ActiveDocument.recompute()

        self.assertTrue("Up-to-date" in sym.State)

    AwkwardStyles = ("Bob's", 'a 3" dash', "dash\\", "two\nlines")

    def draftView(self):
        """A Draft view of a line, on the page and drawn"""
        import Draft

        line = Draft.make_line(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 5, 0))
        view = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewDraft", "DraftView")
        view.Source = line
        self.page.addView(view)
        FreeCAD.ActiveDocument.recompute()
        self.assertIn("<path", view.Symbol)
        return view

    def stylesGiven(self):
        """What Draft is given for a line style from here on, in a list"""
        import Draft

        given = []
        real = Draft.get_svg

        def noted(*args, **kwargs):
            given.append(kwargs.get("linestyle"))
            return real(*args, **kwargs)

        Draft.get_svg = noted
        self.addCleanup(setattr, Draft, "get_svg", real)
        return given

    def testADraftViewsLineStyleIsAText(self):
        """A Draft view's line style is given to Draft as the text it is, whatever
        is in it, and as nothing else: with a quote, a backslash or a new line the
        view failed (1354)"""
        view = self.draftView()
        drawn = view.Symbol
        given = self.stylesGiven()
        for style in self.AwkwardStyles:
            with self.subTest(style=style):
                del given[:]
                view.Symbol = ""
                view.LineStyle = style
                FreeCAD.ActiveDocument.recompute()
                self.assertIn("Up-to-date", view.State)
                self.assertEqual(given, [style])
                # a style there is none of is drawn solid
                self.assertEqual(view.Symbol, drawn)

    def testADraftViewsLineStyleIsATextAtTheOpen(self):
        """The same as a document is opened: a page kept up to date draws its
        Draft views then (1354)"""
        view = self.draftView()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for number, style in enumerate(self.AwkwardStyles):
            with self.subTest(style=style):
                view.LineStyle = style
                view.purgeTouched()
                self.page.purgeTouched()
                path = os.path.join(folder.name, "Style%d.FCStd" % number)
                FreeCAD.getDocument("TDAnno").saveCopy(path)
                given = self.stylesGiven()
                doc = FreeCAD.openDocument(path)
                try:
                    self.assertEqual(given, [style])
                    self.assertIn("Up-to-date", doc.getObject("DraftView").State)
                finally:
                    FreeCAD.closeDocument(doc.Name)
                    FreeCAD.setActiveDocument("TDAnno")

    def testADraftViewsLineStyleIsATextToAWorker(self):
        """The same in a recompute a worker makes (1354)"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        view = self.draftView()
        doc = FreeCAD.getDocument("TDAnno")
        pool = FreeCAD.workerPool(doc)
        for number, style in enumerate(self.AwkwardStyles):
            with self.subTest(style=style):
                before = view.Symbol
                view.LineStyle = style
                view.Source.End = FreeCAD.Vector(20 + number, 5, 0)
                self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
                self.assertEqual(pool.recomputeInfo()["ExecutedHere"], 0)
                self.assertIn("Up-to-date", view.State)
                self.assertEqual(view.LineStyle, style)
                self.assertIn("<path", view.Symbol)
                self.assertNotEqual(view.Symbol, before)

    def testASymbolWithBrokenSvgSaysWhere(self):
        """A symbol whose SVG does not parse draws nothing: it is in error and
        says where it broke (docs/TechDrawErrors.md 3.2)"""
        sym = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewSymbol", "Broken")
        sym.Symbol = "<svg>\n<g>\n</svg>"
        self.page.addView(sym)
        FreeCAD.ActiveDocument.recompute()
        self.assertTrue("Invalid" in sym.State, sym.State)
        self.assertIn("line 3", sym.getStatusString())

    def testASpreadsheetViewWithABadRangeSaysWhich(self):
        """A spreadsheet view whose range is wrong is in error, naming the
        cell; it logged a line and drew nothing (docs/TechDrawErrors.md 3.2)"""
        sheet = FreeCAD.ActiveDocument.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "1")
        view = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewSpreadsheet", "SheetView")
        view.Source = sheet
        self.page.addView(view)
        view.CellStart = "A1"
        view.CellEnd = "1B"
        FreeCAD.ActiveDocument.recompute()
        self.assertTrue("Invalid" in view.State, view.State)
        self.assertIn("1B", view.getStatusString())
        view.CellStart = "C3"
        view.CellEnd = "A1"
        FreeCAD.ActiveDocument.recompute()
        self.assertTrue("Invalid" in view.State, view.State)
        self.assertIn("reversed", view.getStatusString())
        view.CellStart = "A1"
        view.CellEnd = "B2"
        FreeCAD.ActiveDocument.recompute()
        self.assertTrue("Up-to-date" in view.State, view.getStatusString())

    def testAnArchViewOfNoSectionPlaneSaysWhy(self):
        """An Arch view of something that is not a section plane is in error,
        naming it (docs/TechDrawErrors.md 3.2)"""
        box = FreeCAD.ActiveDocument.addObject("Part::Box", "NotAPlane")
        view = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewArch", "ArchView")
        view.Source = box
        self.page.addView(view)
        FreeCAD.ActiveDocument.recompute()
        self.assertTrue("Invalid" in view.State, view.State)
        self.assertIn("NotAPlane is not a section plane", view.getStatusString())

    def testAParametricTemplateSaysWhatToUse(self):
        """Template scripts are no longer supported: a parametric template is in
        error and says what to use, and its path is kept (1356)"""
        doc = FreeCAD.getDocument("TDAnno")
        tpl = doc.addObject("TechDraw::DrawParametricTemplate", "Param")
        doc.recompute()
        self.assertIn("Up-to-date", tpl.State)
        tpl.Template = "template.py"
        doc.recompute()
        self.assertIn("Invalid", tpl.State)
        self.assertIn("Choose an SVG template for this page", tpl.getStatusString())
        self.assertEqual(tpl.Template, "template.py")


if __name__ == "__main__":
    unittest.main()
