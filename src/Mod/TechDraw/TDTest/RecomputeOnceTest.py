"""A drawing's objects are made once in one document recompute.

TechDraw's views finish their geometry in callbacks (DrawViewPart::
postHlrTasks, postFaceExtractionTasks, DrawProjGroup::reportReady), and those
callbacks used to recompute the view's balloons, dimensions and group by hand
with recomputeFeature() -- inside the very recompute that was about to make
them anyway. On a console, where a view's geometry is made inside its own
execute(), that is a balloon executed twice in one recompute: once from the
view's callback, once by the engine.

Counted with a plain document observer (signalRecomputedObject), per
document recompute, so the claims hold whatever the build:

- every object touched and one recompute: each drawing object is made at most
  once in it, and nothing of the drawing is made again after it ends;
- a plain open, with no recompute asked: what the open makes, it makes at
  most once, and the drawing is right when it returns -- the dimension
  measures the box, the balloon and every view are valid.
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
from FreeCAD import Units

from .TechDrawTestUtilities import createPageWithSVGTemplate

DRAWING = (
    "TechDraw::DrawPage",
    "TechDraw::DrawViewPart",
    "TechDraw::DrawProjGroup",
    "TechDraw::DrawProjGroupItem",
    "TechDraw::DrawViewDimension",
    "TechDraw::DrawViewBalloon",
)


class Made:
    """Each object's recomputes, per document recompute ("out" between)"""

    def __init__(self, doc):
        self.doc = doc.Name
        self.serial = 0
        self.inside = False
        self.counts = {}

    def slotBeforeRecomputeDocument(self, doc):
        if doc.Name == self.doc:
            self.serial += 1
            self.inside = True

    def slotRecomputedDocument(self, doc):
        if doc.Name == self.doc:
            self.inside = False

    def slotRecomputedObject(self, obj):
        if obj.Document.Name != self.doc:
            return
        key = self.serial if self.inside else "out"
        per = self.counts.setdefault(key, {})
        per[obj.Name] = per.get(obj.Name, 0) + 1

    def clear(self):
        self.counts = {}


def drawingNames(doc):
    return sorted(o.Name for o in doc.Objects if o.TypeId in DRAWING)


class RecomputeOnceTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="td-once-")
        self.doc = FreeCAD.newDocument("TDRecomputeOnce")
        doc = self.doc
        self.box = doc.addObject("Part::Box", "Box")
        self.box.Length = 30.0
        self.page = createPageWithSVGTemplate(doc)
        self.view = doc.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.box]
        self.view.Direction = FreeCAD.Vector(0, 0, 1)
        self.view.X = Units.Quantity(60.0, Units.Length)
        self.view.Y = Units.Quantity(150.0, Units.Length)
        self.group = doc.addObject("TechDraw::DrawProjGroup", "ProjGroup")
        self.page.addView(self.group)
        self.group.Source = [self.box]
        self.front = self.group.addProjection("Front")
        self.group.X = Units.Quantity(200.0, Units.Length)
        self.group.Y = Units.Quantity(150.0, Units.Length)
        doc.recompute()
        self.edge = self.longest(self.view)
        self.dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
        self.dim.Type = "Distance"
        self.dim.References2D = [(self.view, self.edge)]
        self.page.addView(self.dim)
        self.balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
        self.balloon.SourceView = self.view
        self.balloon.OriginX = self.view.X + Units.Quantity(10.0, Units.Length)
        self.balloon.OriginY = self.view.Y + Units.Quantity(10.0, Units.Length)
        self.page.addView(self.balloon)
        self.groupBalloon = doc.addObject("TechDraw::DrawViewBalloon", "GroupBalloon")
        self.groupBalloon.SourceView = self.front
        self.page.addView(self.groupBalloon)
        doc.recompute()
        self.made = Made(doc)
        FreeCAD.addDocumentObserver(self.made)

    def tearDown(self):
        FreeCAD.removeDocumentObserver(self.made)
        for name in list(FreeCAD.listDocuments()):
            if name.startswith("TDRecomputeOnce"):
                FreeCAD.closeDocument(name)
        shutil.rmtree(self.folder, ignore_errors=True)

    @staticmethod
    def longest(view):
        """The view's longest edge, the box's 30 mm"""
        best, name = -1.0, None
        for i, edge in enumerate(view.getVisibleEdges()):
            if edge.Length > best:
                best, name = edge.Length, "Edge%d" % i
        return name

    def assertDrawingRight(self, doc, when):
        for name in drawingNames(doc):
            obj = doc.getObject(name)
            self.assertTrue(obj.isValid(), "%s: %s is not valid: %s" % (when, name, obj.State))
        dim = doc.getObject("Dimension")
        self.assertAlmostEqual(
            dim.getRawValue(), 30.0, places=3, msg="%s: the dimension measures the box" % when
        )

    def assertMadeOnce(self, counts, names, when):
        twice = {n: c for n, c in counts.items() if n in names and c > 1}
        self.assertEqual(twice, {}, "%s: made more than once: %s" % (when, twice))

    def testOneRecomputeMakesEachDrawingObjectOnce(self):
        """every object touched, one recompute: each made at most once in it"""
        doc = self.doc
        names = drawingNames(doc)
        self.made.clear()
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        counts = self.made.counts
        inside = counts.get(self.made.serial, {})
        # what the recompute makes it makes: every drawing object, once
        missing = [n for n in names if n not in inside]
        self.assertEqual(missing, [], "not made by the recompute: %s" % missing)
        self.assertMadeOnce(inside, names, "in the recompute")
        after = {n: c for n, c in counts.get("out", {}).items() if n in names}
        self.assertEqual(after, {}, "made again after the recompute ended: %s" % after)
        self.assertDrawingRight(doc, "after the recompute")

    def testAPlainOpenMakesNothingTwiceAndLeavesTheDrawingRight(self):
        """the open, no recompute asked: at most once each, the drawing right"""
        path = os.path.join(self.folder, "TDRecomputeOnce.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        FreeCAD.removeDocumentObserver(self.made)
        opened = {}

        class Open:
            def slotRecomputedObject(self, obj):
                opened[obj.Name] = opened.get(obj.Name, 0) + 1

        obs = Open()
        FreeCAD.addDocumentObserver(obs)
        try:
            doc = FreeCAD.openDocument(path)
        finally:
            FreeCAD.removeDocumentObserver(obs)
        FreeCAD.addDocumentObserver(self.made)
        self.doc = doc
        self.assertMadeOnce(opened, drawingNames(doc), "by the open")
        self.assertDrawingRight(doc, "after the open")
        self.assertEqual(
            [o.Name for o in doc.Objects if "Touched" in o.State],
            [],
            "the open leaves nothing touched",
        )


if __name__ == "__main__":
    unittest.main()
