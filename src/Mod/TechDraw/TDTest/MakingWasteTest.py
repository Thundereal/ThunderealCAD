import os
import tempfile
import time
import unittest

import FreeCAD
import Part
import TechDraw

from .TechDrawTestUtilities import createPageWithSVGTemplate

GENERAL = "User parameter:BaseApp/Preferences/Mod/TechDraw/General"


class MakingWasteTest(unittest.TestCase):
    """Makings nobody draws are not made (docs/TechDrawStoredGeometry.md
    secs 11 and 12): one a later making superseded while it waited in the
    thread pool is dropped there, and an open makes a projection group item
    once."""

    def setUp(self):
        self.docName = "TDMakingWaste"
        self.file = os.path.join(tempfile.gettempdir(), "TDMakingWaste.FCStd")
        self.doc = FreeCAD.newDocument(self.docName)
        FreeCAD.setActiveDocument(self.docName)
        self.general = FreeCAD.ParamGet(GENERAL)
        self.hadInline = self.general.GetBools().count("MakeInline") > 0
        self.inline = self.general.GetBool("MakeInline", False)
        self.hadStore = self.general.GetBools().count("StoreProjectedGeometry") > 0
        self.store = self.general.GetBool("StoreProjectedGeometry", True)

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(self.docName):
                FreeCAD.closeDocument(name)
        if os.path.exists(self.file):
            os.remove(self.file)
        for key, had, value in (
            ("MakeInline", self.hadInline, self.inline),
            ("StoreProjectedGeometry", self.hadStore, self.store),
        ):
            if had:
                self.general.SetBool(key, value)
            else:
                self.general.RemBool(key)

    def plate(self):
        """a plate with 49 holes: long enough to project that a pool of two
        threads still has makings waiting when the next recompute comes"""
        doc = self.doc
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 70, 70, 5
        holes = doc.addObject("Part::Feature", "Holes")
        holes.Shape = Part.makeCompound(
            [
                Part.makeCylinder(3, 20, FreeCAD.Vector(5 + 10 * i, 5 + 10 * j, -5))
                for i in range(7)
                for j in range(7)
            ]
        )
        cut = doc.addObject("Part::Cut", "Plate")
        cut.Base, cut.Tool = box, holes
        return cut

    def addView(self, page, source, name, direction):
        view = self.doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(view)
        view.Source = [source]
        view.Direction = direction
        return view

    def settle(self, views, most=120):
        from PySide import QtWidgets

        end = time.time() + most
        while time.time() < end:
            QtWidgets.QApplication.processEvents()
            if not any(v.waitingForResult() for v in views) and all(
                v.getVisibleEdges() for v in views
            ):
                return True
            time.sleep(0.02)
        return False

    @unittest.skipUnless(FreeCAD.GuiUp, "views are made in threads only with the GUI")
    def testAMakingSupersededInThePoolIsNotBegun(self):
        """Eight views on a pool of two threads, recomputed and at once
        recomputed again: the first recompute's makings still waiting in
        the pool are superseded there. They are dropped, not begun; those
        already running run to their end (counted, not asserted: how many
        had begun depends on the box); and every view ends drawn by the
        second."""
        from PySide import QtCore

        self.general.SetBool("MakeInline", False)
        pool = QtCore.QThreadPool.globalInstance()
        threads = pool.maxThreadCount()
        pool.setMaxThreadCount(2)
        try:
            cut = self.plate()
            self.doc.recompute()
            page = createPageWithSVGTemplate(self.doc)
            directions = [
                (0, 0, 1),
                (1, 0, 0),
                (0, 1, 0),
                (1, 1, 1),
                (-1, 1, 1),
                (1, -1, 1),
                (1, 1, -1),
                (1, 2, 3),
            ]
            views = [self.addView(page, cut, "View%d" % i, d) for i, d in enumerate(directions)]
            TechDraw._makingCounts(True)
            self.doc.recompute()
            for view in views:
                view.touch()
            self.doc.recompute()
            self.assertTrue(self.settle(views), "a view was not drawn by the second recompute")
            counts = TechDraw._makingCounts(True)
        finally:
            pool.setMaxThreadCount(threads)
        self.assertEqual(counts["projections"], 2 * len(views), counts)
        self.assertGreaterEqual(counts["supersededDropped"], 1, counts)

    def testAnOpenMakesAGroupItemOnce(self):
        """Made inline, a projection group's items were made twice by an
        open with nothing stored: by their own restore and again by the
        page's. Now one view and three items: four projections."""
        self.general.SetBool("MakeInline", True)
        self.general.SetBool("StoreProjectedGeometry", False)
        cut = self.plate()
        page = createPageWithSVGTemplate(self.doc)
        view = self.addView(page, cut, "View", (1, 1, 1))
        group = self.doc.addObject("TechDraw::DrawProjGroup", "Group")
        page.addView(group)
        group.Source = [cut]
        for item in ("Front", "Top", "Right"):
            group.addProjection(item)
        self.doc.recompute()
        self.assertTrue(view.getVisibleEdges())
        self.doc.saveAs(self.file)
        FreeCAD.closeDocument(self.docName)
        TechDraw._makingCounts(True)
        doc = FreeCAD.openDocument(self.file)
        counts = TechDraw._makingCounts(True)
        items = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawProjGroupItem")]
        self.assertEqual(len(items), 3)
        self.assertTrue(all(o.getVisibleEdges() for o in items + [doc.getObject("View")]))
        self.assertEqual(counts["projections"], 4, counts)
