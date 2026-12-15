# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view switched from a custom scale back to the page's takes the page's scale.

Register 510. Setting Scale Type back to Page after Custom drew a part view at the page's
scale, but its Scale field kept the custom value; and a projection group kept its
custom scale both in its field and in its views, which were still drawn at it. Its
handling compared the page's scale with getScale(), which for a view of type Page is
already the page's: they never differed, so nothing was updated.
"""
import unittest

import FreeCAD

from .TechDrawTestUtilities import createPageWithSVGTemplate


class ScaleTypePageTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TDScaleTypePage")
        FreeCAD.setActiveDocument(self.doc.Name)
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.page = createPageWithSVGTemplate(self.doc)
        self.page.Scale = 0.5
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testViewBackToPage(self):
        """a part view: Custom 2.0, then Page on a page at 0.5: its Scale reads 0.5"""
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(view)
        view.Source = [self.box]
        view.ScaleType = "Custom"
        view.Scale = 2.0
        self.doc.recompute()
        view.ScaleType = "Page"
        self.doc.recompute()
        self.assertAlmostEqual(view.Scale, 0.5, msg="Scale kept the custom value")

    def testGroupBackToPage(self):
        """a projection group: Custom 2.0, then Page: the group and its views at 0.5"""
        group = self.doc.addObject("TechDraw::DrawProjGroup", "ProjGroup")
        self.page.addView(group)
        group.Source = [self.box]
        group.addProjection("Front")
        group.addProjection("Right")
        group.ScaleType = "Custom"
        group.Scale = 2.0
        self.doc.recompute()
        self.assertTrue(all(abs(v.Scale - 2.0) < 1e-9 for v in group.Views),
                        [v.Scale for v in group.Views])
        group.ScaleType = "Page"
        self.doc.recompute()
        self.assertAlmostEqual(group.Scale, 0.5, msg="the group's Scale kept the custom value")
        self.assertEqual([round(v.Scale, 6) for v in group.Views], [0.5] * len(group.Views),
                         "the group's views are still at the custom scale")


if __name__ == "__main__":
    unittest.main()
