import unittest

import FreeCAD
import Part

from .TechDrawTestUtilities import createPageWithSVGTemplate


class CosmeticWrapperTest(unittest.TestCase):
    """A Python object for a cosmetic element -- a cosmetic edge, a cosmetic
    vertex, a centre line, a geometry format -- kept by a script after that
    element is removed raises ReferenceError when used. It held a raw pointer
    to the element and nothing told it the element was deleted: read after
    the removal, it read freed memory: with glibc's malloc perturb on and its
    thread cache off, the Tag of a removed cosmetic edge, vertex or centre
    line read back as the fill pattern, a5a5a5a5-a5a5-.... Each element now
    invalidates its Python object as it goes."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("TDCosmeticWrapper")
        FreeCAD.setActiveDocument(self.doc.Name)
        self.page = createPageWithSVGTemplate(self.doc)
        src = self.doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(10, 20, 30)
        self.view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [src]
        self.view.Direction = (0.0, 0.0, 1.0)
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def assertGone(self, wrapper):
        with self.assertRaises(ReferenceError):
            wrapper.Tag

    def testACosmeticEdgeRemoved(self):
        tag = self.view.makeCosmeticLine(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(5, 5, 0))
        ce = self.view.getCosmeticEdge(tag)
        self.assertEqual(ce.Tag, tag)
        self.view.removeCosmeticEdge(tag)
        self.assertGone(ce)

    def testACosmeticVertexRemoved(self):
        tag = self.view.makeCosmeticVertex(FreeCAD.Vector(1, 2, 0))
        cv = self.view.getCosmeticVertex(tag)
        self.assertEqual(cv.Tag, tag)
        self.view.removeCosmeticVertex(tag)
        self.assertGone(cv)

    def testACentreLineRemoved(self):
        tag = self.view.makeCenterLine(["Face0"], 0)
        cl = self.view.getCenterLine(tag)
        self.assertEqual(cl.Tag, tag)
        self.view.removeCenterLine(tag)
        self.assertGone(cl)

    def testAGeometryFormatReplaced(self):
        """the format list owns its elements: a new list deletes the old ones"""
        self.view.formatGeometricEdge(0, 2, 0.5, (1.0, 0.0, 0.0), True)
        gf = self.view.GeomFormats[0]
        self.assertTrue(gf.Tag)
        self.view.GeomFormats = []
        self.assertGone(gf)

    def testClearingTheFormatsLeavesTheSessionAndRaises(self):
        """clearGeomFormats() empties the list once: the list deletes what it
        held, and the call deleted the same formats again after it -- a double
        free, SIGSEGV on main with one format present"""
        self.view.formatGeometricEdge(0, 2, 0.5, (1.0, 0.0, 0.0), True)
        self.view.formatGeometricEdge(1, 3, 0.7, (0.0, 1.0, 0.0), True)
        kept = list(self.view.GeomFormats)
        self.assertEqual(len(kept), 2)
        self.view.clearGeomFormats()
        self.assertEqual(len(self.view.GeomFormats), 0)
        for gf in kept:
            self.assertGone(gf)
        # and the view takes formats again
        self.view.formatGeometricEdge(0, 2, 0.5, (1.0, 0.0, 0.0), True)
        self.assertEqual(len(self.view.GeomFormats), 1)

    def testAnElementKeptIsStillMet(self):
        """the wrapper of an element that stays is not touched by another's removal"""
        keep = self.view.makeCosmeticLine(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(5, 0, 0))
        drop = self.view.makeCosmeticLine(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 5, 0))
        ce = self.view.getCosmeticEdge(keep)
        self.view.removeCosmeticEdge(drop)
        self.assertEqual(ce.Tag, keep)


if __name__ == "__main__":
    unittest.main()
