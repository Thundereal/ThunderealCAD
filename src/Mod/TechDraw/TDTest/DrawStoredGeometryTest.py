import os
import tempfile
import unittest

import FreeCAD
from PySide import QtCore

from .TechDrawTestUtilities import createPageWithSVGTemplate


class DrawStoredGeometryTest(unittest.TestCase):
    """A view stores what it projected, and a reopened document uses it.

    See docs/TechDrawStoredGeometry.md.
    """

    def setUp(self):
        self.docName = "TDStoredGeometry"
        self.file = os.path.join(tempfile.gettempdir(), "TDStoredGeometry.FCStd")
        FreeCAD.newDocument(self.docName)
        FreeCAD.setActiveDocument(self.docName)
        FreeCAD.ActiveDocument = FreeCAD.getDocument(self.docName)

        self.box = FreeCAD.ActiveDocument.addObject("Part::Box", "Box")
        self.page = createPageWithSVGTemplate()
        self.page.Scale = 5.0

        self.view = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.box]
        self.view.Direction = (0.0, 0.0, 1.0)
        self.view.X = 30.0
        self.view.Y = 150.0
        FreeCAD.ActiveDocument.recompute()
        self.wait()

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(self.docName):
                FreeCAD.closeDocument(name)
        if os.path.exists(self.file):
            os.remove(self.file)

    def wait(self, ms=2000):
        """the projection runs in worker threads; give them the event loop"""
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(ms)
        loop.exec_()

    def snapshot(self, view):
        return (
            tuple(view.ProjectedGeometry),
            len(view.getVisibleEdges()),
            [view.getGeometryName("Edge%d" % i) for i in range(len(view.getEdgeNames()))],
            list(view.getVertexNames()),
            list(view.getFaceNames()),
        )

    def reopen(self, keepUpdated):
        self.page.KeepUpdated = keepUpdated
        FreeCAD.ActiveDocument.recompute()
        self.wait(500)
        before = self.snapshot(self.view)

        FreeCAD.ActiveDocument.saveAs(self.file)
        FreeCAD.closeDocument(self.docName)
        doc = FreeCAD.openDocument(self.file)
        self.wait(1000)
        return before, self.snapshot(doc.getObject("View"))

    def testAViewStoresWhatItProjected(self):
        """the projection is in the property, not only in memory"""
        edges, vertices, faces = self.view.ProjectedGeometry
        self.assertEqual(edges, len(self.view.getEdgeNames()))
        self.assertEqual(vertices, len(self.view.getVertexNames()))
        self.assertEqual(faces, len(self.view.getFaceNames()))
        self.assertTrue(edges > 0, "nothing was stored for a view that projected")

    def testTheProjectionSurvivesAReload(self):
        """same numbering, same names, element for element"""
        before, after = self.reopen(True)
        self.assertEqual(before, after)

    def testAPageThatCannotUpdateStillHasItsGeometry(self):
        """KeepUpdated off means nothing may project on restore, so geometry
        that is there can only have come out of the file"""
        before, after = self.reopen(False)
        self.assertEqual(before, after)
        self.assertTrue(after[1] > 0, "a page that cannot update came back empty")

    class _Recomputed:
        """the objects recomputed while it watches"""

        def __init__(self):
            self.names = []

        def slotRecomputedObject(self, obj):
            self.names.append(obj.Name)

    def openWatched(self):
        """save, close and open again, the objects the open recomputed
        recorded: a view recomputed is a view projected again"""
        FreeCAD.ActiveDocument.saveAs(self.file)
        FreeCAD.closeDocument(self.docName)
        watch = self._Recomputed()
        FreeCAD.addDocumentObserver(watch)
        try:
            doc = FreeCAD.openDocument(self.file)
        finally:
            FreeCAD.removeDocumentObserver(watch)
        self.wait(1000)
        return doc, watch.names

    def addSecondView(self):
        view2 = FreeCAD.ActiveDocument.addObject("TechDraw::DrawViewPart", "View2")
        self.page.addView(view2)
        view2.Source = [self.box]
        view2.Direction = (1.0, 0.0, 0.0)
        view2.X = 150.0
        view2.Y = 150.0
        FreeCAD.ActiveDocument.recompute()
        self.wait()
        return view2

    def testAnOpenDoesNotProjectAViewSavedUpToDate(self):
        """the views saved up to date are drawn from the store: the open
        projects none of them again (docs/TechDrawStoredGeometry.md sec 10).
        Every view used to count as saved out of date -- its restore touched
        it -- and every open projected every view."""
        self.addSecondView()
        self.assertFalse([o.Name for o in FreeCAD.ActiveDocument.Objects if "Touched" in o.State])
        before = self.snapshot(self.view)
        doc, made = self.openWatched()
        self.assertNotIn("View", made)
        self.assertNotIn("View2", made)
        self.assertEqual(before, self.snapshot(doc.getObject("View")))

    def testAViewSavedTouchedIsProjectedAgainAlone(self):
        """a view saved out of date projects again at the open, and only it"""
        view2 = self.addSecondView()
        view2.Rotation = 10.0  # not recomputed: saved touched
        self.assertIn("Touched", view2.State)
        self.assertNotIn("Touched", self.view.State)
        doc, made = self.openWatched()
        self.assertIn("View2", made)
        self.assertNotIn("View", made)

    def testAViewWithNothingStoredIsProjectedAsBefore(self):
        """with nothing stored the open projects the view, as it always did"""
        general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        had = general.GetBool("StoreProjectedGeometry", True)
        general.SetBool("StoreProjectedGeometry", False)
        try:
            self.view.touch()
            FreeCAD.ActiveDocument.recompute()
            self.wait()
            self.assertEqual(self.view.ProjectedGeometry, (0, 0, 0))
            doc, made = self.openWatched()
            self.assertIn("View", made)
            self.assertTrue(len(doc.getObject("View").getVisibleEdges()) > 0)
        finally:
            general.SetBool("StoreProjectedGeometry", had)

    def testASilhouetteIsNamedFromItsFaceAndSurvivesAReload(self):
        """a silhouette has no source edge; it is named from the face it
        lies on, and the face index is stored with the geometry"""
        cyl = FreeCAD.ActiveDocument.addObject("Part::Cylinder", "Cyl")
        self.view.Source = [cyl]
        self.view.Direction = (1.0, 0.0, 0.0)
        FreeCAD.ActiveDocument.recompute()
        self.wait()

        def silhouettes(view):
            return sorted(
                name for name, source, index in view.getEdgeNames()
                # the side, named by what it is since a022ec951f
                if index == 0 and source.startswith(("Face1", "Lateral"))
            )

        before = silhouettes(self.view)
        self.assertEqual(len(before), 2, self.view.getEdgeNames())
        # every projected edge of the cylinder has a source now
        self.assertTrue(all(source for _, source, _ in self.view.getEdgeNames()))
        self.page.KeepUpdated = False
        FreeCAD.ActiveDocument.saveAs(self.file)
        FreeCAD.closeDocument(self.docName)
        doc = FreeCAD.openDocument(self.file)
        self.wait(1000)
        self.assertEqual(silhouettes(doc.getObject("View")), before)

    def plateWithHole(self):
        """the view onto a 10 by 10 plate, 2 thick, with a hole through it"""
        plate = FreeCAD.ActiveDocument.addObject("Part::Box", "Plate")
        plate.Length = plate.Width = 10.0
        plate.Height = 2.0
        hole = FreeCAD.ActiveDocument.addObject("Part::Cylinder", "Hole")
        hole.Radius = 2.0
        hole.Height = 2.0
        hole.Placement.Base = FreeCAD.Vector(5.0, 5.0, 0.0)
        cut = FreeCAD.ActiveDocument.addObject("Part::Cut", "Holed")
        cut.Base = plate
        cut.Tool = hole
        self.view.Source = [cut]
        self.view.Direction = (0.0, 0.0, 1.0)
        FreeCAD.ActiveDocument.recompute()
        self.wait()

    def testFacesByWireJoiner(self):
        """docs/HandsOnQueue.md entry 148: the WireJoiner finder makes the
        plate a face with the hole as its hole, and the hole a face of its
        own -- every loop a face, as a sketch's internal faces are (the user
        2026-12-11); the finder of before made a face of each loop too"""
        self.assertTrue(self.view.UseWireJoiner, "a new view finds its faces the new way")
        self.plateWithHole()
        self.assertEqual(len(self.view.getFaceNames()), 2)

    def testEveryLoopIsAFace(self):
        """the user 2026-12-11 (Top003 of scanner.FCStd): a loop inside a
        face is that face's hole and a face of its own, at any depth. A
        plate with a pocket's outline, two holes in the pocket and two
        beside it: the plate, the pocket and the four holes, six faces.
        Keeping only every other depth gave three: the pocket and the two
        holes beside it were no face"""
        doc = FreeCAD.ActiveDocument
        plate = doc.addObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 60.0, 40.0, 10.0
        pocket = doc.addObject("Part::Box", "Pocket")
        pocket.Length, pocket.Width, pocket.Height = 30.0, 20.0, 5.0
        pocket.Placement.Base = FreeCAD.Vector(15.0, 10.0, 5.0)
        tools = [pocket]
        for i, (x, y) in enumerate(((22.0, 20.0), (38.0, 20.0), (6.0, 20.0), (54.0, 20.0))):
            hole = doc.addObject("Part::Cylinder", "Hole%d" % i)
            hole.Radius = 2.0
            hole.Height = 10.0
            hole.Placement.Base = FreeCAD.Vector(x, y, 0.0)
            tools.append(hole)
        fused = doc.addObject("Part::MultiFuse", "Tools")
        fused.Shapes = tools
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base = plate
        cut.Tool = fused
        self.view.Source = [cut]
        self.view.Direction = (0.0, 0.0, 1.0)
        doc.recompute()
        self.wait()
        self.assertTrue(self.view.UseWireJoiner)
        self.assertEqual(len(self.view.getFaceNames()), 6,
                         "the plate, the pocket and the four holes")

    def testAnOlderViewKeepsTheFormerFinder(self):
        """a view from a file without the property keeps the finder of
        before; one saved with it keeps its value"""
        import re
        import zipfile

        import ArchiveMembers

        self.page.KeepUpdated = False
        FreeCAD.ActiveDocument.saveAs(self.file)
        FreeCAD.closeDocument(self.docName)
        doc = FreeCAD.openDocument(self.file)
        self.wait(500)
        self.assertTrue(doc.getObject("View").UseWireJoiner)
        name = doc.Name
        FreeCAD.closeDocument(name)

        old = os.path.join(tempfile.gettempdir(), "TDStoredGeometryOld.FCStd")
        prop = re.compile(
            r'<Property name="UseWireJoiner" type="App::PropertyBool"[^>]*>.*?</Property>\s*', re.S)
        count = re.compile(r'<Properties Count="(\d+)"')
        with zipfile.ZipFile(old, "w", zipfile.ZIP_DEFLATED) as zout:
            for item, data in ArchiveMembers.members(self.file):
                if item.filename == "Document.xml":
                    xml = data.decode("utf-8")
                    found = list(prop.finditer(xml))
                    self.assertEqual(len(found), 1)
                    m = found[0]
                    # the object's property count, one less
                    heads = list(count.finditer(xml, 0, m.start()))
                    head = heads[-1]
                    xml = (xml[:head.start(1)] + str(int(head.group(1)) - 1)
                           + xml[head.end(1):m.start()] + xml[m.end():])
                    data = xml.encode("utf-8")
                zout.writestr(item, data)
        try:
            doc = FreeCAD.openDocument(old)
            self.wait(500)
            self.assertFalse(doc.getObject("View").UseWireJoiner)
            FreeCAD.closeDocument(doc.Name)
        finally:
            os.remove(old)


if __name__ == "__main__":
    unittest.main()
