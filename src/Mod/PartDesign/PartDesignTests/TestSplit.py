# SPDX-License-Identifier: LGPL-2.1-or-later
"""PartDesign::Split and what reads its solids.

A Split writes its solids' shapes in its own execute() (Split::execute,
child->Shape.setValue). What reads a solid -- a binder, a sketch on one of
its faces, a body based on it -- has to be made again from the solid as the
Split made it, after the Split. The solids depend on the Split through their
Parent, and the Split is hidden from depending on them (its Solids link), so
the dependency graph orders them so (8ce366738c had turned this the other
way, for the tree, which now finds a solid through who claims it).
"""
import unittest

import FreeCAD as App


class TestSplit(unittest.TestCase):
    def setUp(self):
        import Part  # noqa: F401

        self.doc = App.newDocument("PartDesignTestSplit")
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        box = self.body.newObject("PartDesign::AdditiveBox", "Block")
        box.Length = box.Width = box.Height = 10
        self.cutter = self.doc.addObject("Part::Plane", "Cutter")
        self.cutter.Length = self.cutter.Width = 20
        self.place(4)
        self.doc.recompute()
        # a tool of the body's own: Tools takes nothing from outside it
        tool = self.body.newObject("PartDesign::SubShapeBinder", "CutterBinder")
        tool.Support = [(self.cutter, "")]
        self.doc.recompute()
        self.split = self.body.newObject("PartDesign::Split", "Split")
        self.split.Mode = "Split"
        self.split.Tools = [tool]
        self.doc.recompute()
        self.assertEqual(len(self.split.Solids), 2, self.split.Solids)
        # the solid on the far side of the plane: x from 4 to 10, then 6 to 10
        self.piece = [s for s in self.split.Solids if s.Shape.BoundBox.XMax > 9][0]
        self.assertAlmostEqual(self.piece.Shape.Volume, 600, places=6)

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def place(self, x):
        """the cutting plane at `x`, the YZ plane; touched, since a placement
        alone moves a Part::Plane without a recompute"""
        self.cutter.Placement = App.Placement(App.Vector(x, -5, 15),
                                              App.Rotation(App.Vector(0, 1, 0), 90))
        self.cutter.touch()

    def testABinderOnASolidFollowsTheSplit(self):
        """A binder on a solid, in another body, is made from the solid as
        the Split made it: 400 after the plane moves, not the 600 it was"""
        other = self.doc.addObject("PartDesign::Body", "Other")
        binder = other.newObject("PartDesign::SubShapeBinder", "Ref")
        binder.Support = [(self.piece, "")]
        self.doc.recompute()
        self.assertAlmostEqual(binder.Shape.Volume, 600, places=6)
        self.place(6)
        self.doc.recompute()
        self.assertAlmostEqual(self.piece.Shape.Volume, 400, places=6)
        self.assertAlmostEqual(binder.Shape.Volume, 400, places=6)

    def testASketchOnASolidsFaceFollowsTheSplit(self):
        """A sketch attached to the solid's cut face moves with the cut"""
        face = [i + 1 for i, f in enumerate(self.piece.Shape.Faces)
                if abs(f.CenterOfMass.x - 4) < 1e-6][0]
        sketch = self.doc.addObject("Sketcher::SketchObject", "OnCut")
        sketch.AttachmentSupport = [(self.piece, "Face%d" % face)]
        sketch.MapMode = "FlatFace"
        self.doc.recompute()
        self.assertAlmostEqual(sketch.Placement.Base.x, 4, places=6)
        self.place(6)
        self.doc.recompute()
        self.assertAlmostEqual(sketch.Placement.Base.x, 6, places=6)

    def testABodyBasedOnASolidFollowsTheSplit(self):
        """A body whose base is the solid, with a feature of its own on it,
        is made again on the solid as the Split made it"""
        other = self.doc.addObject("PartDesign::Body", "Other")
        other.BaseFeature = self.piece
        extra = other.newObject("PartDesign::AdditiveBox", "Extra")
        extra.Length = extra.Width = extra.Height = 2
        extra.Placement = App.Placement(App.Vector(20, 0, 0), App.Rotation())
        self.doc.recompute()
        self.assertAlmostEqual(other.Shape.Volume, 608, places=6)
        self.place(6)
        self.doc.recompute()
        self.assertAlmostEqual(other.Shape.Volume, 408, places=6)

    def testASolidDeletedAloneComesBack(self):
        """A solid deleted by itself is made again by the next recompute,
        and nothing is left in error"""
        name = self.piece.Name
        self.doc.removeObject(name)
        self.doc.recompute()
        self.assertEqual(len(self.split.Solids), 2, self.split.Solids)
        self.assertEqual([o.Name for o in self.doc.Objects if "Invalid" in o.State], [])
        self.assertAlmostEqual(sum(s.Shape.Volume for s in self.split.Solids), 1000, places=6)

    def testASplitDeletedWithItsSolids(self):
        """The Split deleted with its solids, as the tree deletes it: the body
        recomputes to the block, nothing left in error"""
        solids = [s.Name for s in self.split.Solids]
        self.split.Solids = []
        for name in solids:
            self.doc.removeObject(name)
        self.doc.removeObject("Split")
        self.doc.recompute()
        self.assertEqual([o.Name for o in self.doc.Objects if "Invalid" in o.State], [])
        self.assertAlmostEqual(self.body.Shape.Volume, 1000, places=6)

    def testAToolMadeOfItsOwnSolidIsRefused(self):
        """A binder of one of the Split's own solids, given as its tool, would
        be made from the Split it makes, now that the solids depend on it: it
        is refused, with a warning naming both, and nothing is left touched
        or in error by a recompute that could not order them"""
        tool = self.split.Tools[0]
        own = self.body.newObject("PartDesign::SubShapeBinder", "PieceBinder")
        own.Support = [(self.piece, "")]
        self.doc.recompute()
        self.split.Tools = [tool, own]
        self.assertEqual([t.Name for t in self.split.Tools], [tool.Name])
        self.doc.recompute()
        self.assertEqual([o.Name for o in self.doc.Objects
                          if "Touched" in o.State or "Invalid" in o.State], [])

