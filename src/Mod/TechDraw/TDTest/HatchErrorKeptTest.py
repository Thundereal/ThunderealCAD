"""A hatch of a face its view does not have is in error, and stays so, where
the view is made synchronously -- a console process (register 530).

The view checks its hatches' faces once it has found its own
(DrawViewPart::postFaceExtractionTasks). In the GUI they are found in threads
that end after the hatch's own recompute. In a console process they are found
inside the view's execute, before the hatch's: the hatch was put in error and
its own execute, next in the same recompute, put it back to Up-to-date.

Console only (TestTechDrawApp): the GUI's threaded path is
DrawViewPartTest.testAHatchOfAFaceNotInTheViewSaysWhy, in TestTechDrawGui.
The error keeps the hatch operable: it comes back Up-to-date when it is
re-pointed at a face of the view, and it can be deleted. (Back by an undo is
register 636: an undo out of an error leaves any object Invalid, untouched.)
"""

import os
import unittest

import FreeCAD

DOC = "TDHatchError"


class HatchErrorKeptTest(unittest.TestCase):
    def setUp(self):
        path = os.path.dirname(os.path.abspath(__file__))
        doc = FreeCAD.newDocument(DOC)
        FreeCAD.setActiveDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        self.page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = path + "/TestTemplate.svg"
        self.page.Template = template
        self.page.Scale = 5.0
        self.view = doc.addObject("TechDraw::DrawViewPart", "View")
        self.view.Source = [box]
        self.page.addView(self.view)
        doc.recompute()
        self.doc = doc

    def tearDown(self):
        FreeCAD.closeDocument(DOC)

    def hatch(self, faces, kind="TechDraw::DrawHatch", name="Hatch"):
        h = self.doc.addObject(kind, name)
        h.Source = (self.view, faces)
        return h

    def assertInError(self, h, face):
        self.assertIn("Invalid", h.State, h.State)
        self.assertIn(face, h.getStatusString())

    def assertFine(self, h):
        self.assertNotIn("Invalid", h.State, (h.State, h.getStatusString()))
        self.assertIn("Up-to-date", h.State, h.State)

    def testTheViewHasFaces(self):
        """the ground the rest stand on: the box seen from the front is one face"""
        self.assertIn("Up-to-date", self.view.State, self.view.State)
        self.assertGreaterEqual(len(self.view.getVisibleEdges()), 4)
        h = self.hatch(["Face0"])
        self.doc.recompute()
        self.assertFine(h)

    def testAHatchOfAFaceNotInTheViewWithItsViewSaysWhy(self):
        """the view made again in the same recompute"""
        h = self.hatch(["Face99"])
        self.view.touch()
        self.doc.recompute()
        self.assertInError(h, "Face99")

    def testAHatchOfAFaceNotInTheViewAloneSaysWhy(self):
        """the hatch alone pointed at a face the view does not have"""
        h = self.hatch(["Face0"])
        self.doc.recompute()
        self.assertFine(h)
        h.Source = (self.view, ["Face99"])
        self.doc.recompute()
        self.assertInError(h, "Face99")

    def testAGeometricHatchOfAFaceNotInTheViewSaysWhy(self):
        h = self.hatch(["Face99"], "TechDraw::DrawGeomHatch", "GeomHatch")
        self.view.touch()
        self.doc.recompute()
        self.assertInError(h, "Face99")

    def testAHatchWithSomeOfItsFacesLeftIsNotInError(self):
        """some faces left is the view's warning, not the hatch's error"""
        h = self.hatch(["Face0", "Face99"])
        self.view.touch()
        self.doc.recompute()
        self.assertFine(h)

    def testAHatchInErrorIsBackWhenRepointed(self):
        h = self.hatch(["Face99"])
        self.doc.recompute()
        self.assertInError(h, "Face99")
        h.Source = (self.view, ["Face0"])
        self.doc.recompute()
        self.assertFine(h)

    def testAHatchInErrorCanBeDeleted(self):
        h = self.hatch(["Face99"])
        self.doc.recompute()
        self.assertInError(h, "Face99")
        self.doc.removeObject("Hatch")
        self.assertIsNone(self.doc.getObject("Hatch"))
        self.doc.recompute()
        self.assertIn("Up-to-date", self.view.State, self.view.State)


if __name__ == "__main__":
    unittest.main()
