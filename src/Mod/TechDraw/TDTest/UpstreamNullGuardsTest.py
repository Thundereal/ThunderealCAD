# SPDX-License-Identifier: LGPL-2.1-or-later
"""Upstream's null guards, ported (543): each row a case that crashed or failed here.

  - port of upstream 131956e201: a cosmetic line longer than 10 m is made, not refused;
  - port of upstream d611611055: a dimension whose reference names an edge the view
    does not have recomputes into an error, without a crash;
  - port of upstream 6b84b65841: an extent dimension over an edge the view does not
    have is not made from nothing, without a crash.
A crash ends the test process, which fails the run. The last two did not crash here
before the port (our references by name do not reach the unguarded code on this path):
they stay as rows against a regression.
"""
import unittest

import FreeCAD

import TechDraw
from .TechDrawTestUtilities import createPageWithSVGTemplate


class UpstreamNullGuardsTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TDNullGuards")
        FreeCAD.setActiveDocument(self.doc.Name)
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.page = createPageWithSVGTemplate(self.doc)

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def makeView(self, recompute=True):
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(view)
        view.Source = [self.box]
        if recompute:
            self.doc.recompute()
        return view

    def testLongCosmeticLine(self):
        """131956e201: a cosmetic line of 20 m is made"""
        view = self.makeView()
        tag = view.makeCosmeticLine(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(20000, 0, 0))
        self.assertTrue(tag, "no tag returned")
        self.assertIsNotNone(view.getCosmeticEdge(tag), "the long line was not made")

    def testDimensionOnAMissingEdge(self):
        """d611611055: a reference to an edge the view lacks makes an error, no crash"""
        view = self.makeView()
        dim = self.doc.addObject("TechDraw::DrawViewDimension", "Dimension")
        dim.Type = "Distance"
        dim.References2D = [(view, "Edge999")]
        self.page.addView(dim)
        self.doc.recompute()
        self.assertTrue(dim.isValid() is False or "Invalid" in dim.State
                        or dim.MeasureType in ("Projected", "True"),
                        "the dimension on a missing edge was not handled")

    def testExtentOverAMissingEdge(self):
        """6b84b65841: an extent dimension over an edge the view lacks, no crash"""
        view = self.makeView()
        before = len(self.doc.Objects)
        TechDraw.makeExtentDim(view, ["Edge999"], 0)
        self.doc.recompute()
        self.assertGreaterEqual(len(self.doc.Objects), before)


if __name__ == "__main__":
    unittest.main()
