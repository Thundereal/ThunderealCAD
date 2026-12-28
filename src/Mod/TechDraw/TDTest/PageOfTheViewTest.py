import unittest

import FreeCAD

from .TechDrawTestUtilities import createPageWithSVGTemplate


class PageOfTheViewTest(unittest.TestCase):
    """getPage() of a page's view is the page of the document, each time it is
    asked: it made a new Python object at each call, equal to none of the
    document's (register 1324)"""

    def setUp(self):
        self.doc = FreeCAD.newDocument("TDPageOfTheView")
        FreeCAD.setActiveDocument(self.doc.Name)
        self.page = createPageWithSVGTemplate(self.doc)
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testItIsThePageOfTheDocument(self):
        import FreeCADGui

        self.page.ViewObject.show()
        view = FreeCADGui.getDocument(self.doc.Name).ActiveView
        self.assertTrue(hasattr(view, "getPage"), "the page is not in front: %s" % view)
        self.assertIs(view.getPage(), self.page)
        self.assertIs(view.getPage(), view.getPage())
        self.assertIn(view.getPage(), self.doc.findObjects("TechDraw::DrawPage"))
