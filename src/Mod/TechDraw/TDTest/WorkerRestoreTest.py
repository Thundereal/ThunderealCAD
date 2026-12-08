"""A drawing restored in a worker process makes no view until a job reads
it (docs/WorkerProcess.md sec 97)."""

import os
import tempfile
import unittest

import FreeCAD
import TechDraw

from .TechDrawTestUtilities import createPageWithSVGTemplate

V = FreeCAD.Vector


def build(name):
    """Fuse of a cut block and a box, drawn from the top with a dimension on
    each of its first four edges, and Other, an object nothing reads"""
    doc = FreeCAD.newDocument(name)
    FreeCAD.setActiveDocument(name)
    a = doc.addObject("Part::Box", "A")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    step = doc.addObject("Part::Box", "Step")
    step.Length = 4
    step.Width = 3
    step.Height = 20
    step.Placement.Base = V(3, -1, 8)
    tools = doc.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = [hole, step]
    body = doc.addObject("Part::Cut", "Body")
    body.Base = a
    body.Tool = tools
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = V(10, 0, 0)
    fuse = doc.addObject("Part::MultiFuse", "Fuse")
    fuse.Shapes = [body, b]
    fuse.Refine = True
    page = createPageWithSVGTemplate()
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [fuse]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    for i in range(4):
        d = doc.addObject("TechDraw::DrawViewDimension", "D%d" % i)
        d.Type = "Distance"
        d.References2D = [(view, "Edge%d" % i)]
        page.addView(d)
    doc.addObject("App::FeatureTest", "Other")
    doc.recompute()
    return doc


def pend(doc):
    """the Refine toggle and a step move, not recomputed"""
    doc.Fuse.Refine = False
    doc.Step.Placement.Base = V(3, -1, 7)


def end(doc):
    """what a recompute left: the view's numbering verdict, and each
    dimension's state, reference and value"""
    renumbering = doc.View.getRenumbering()
    dims = []
    for i in range(4):
        d = doc.getObject("D%d" % i)
        dims.append(("Invalid" in d.State, d.References2D[0][1][0], round(d.getRawValue(), 6)))
    return renumbering, dims, len(doc.View.getVisibleEdges()), doc.View.ProjectedGeometry


class WorkerRestoreTest(unittest.TestCase):
    def setUp(self):
        self.name = "TDWorkerRestore"
        self.file = os.path.join(tempfile.gettempdir(), self.name + ".FCStd")
        pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        if "StoreProjectedGeometry" in pref.GetBools():
            self.addCleanup(pref.SetBool, "StoreProjectedGeometry",
                            pref.GetBool("StoreProjectedGeometry"))
        else:
            self.addCleanup(pref.RemBool, "StoreProjectedGeometry")
        # a view whose projection is not stored is made by a restore
        pref.SetBool("StoreProjectedGeometry", False)
        self.addCleanup(TechDraw._deferRestoreMakings, False)

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(self.name):
                FreeCAD.closeDocument(name)
        if os.path.exists(self.file):
            os.remove(self.file)

    def saved(self):
        doc = build(self.name)
        pend(doc)
        doc.saveAs(self.file)
        FreeCAD.closeDocument(doc.Name)
        return self.file

    def testARestoreInAWorkerMakesNoView(self):
        """The view and the dimensions read off it are noted, not made; a
        job that reads none of them makes none"""
        path = self.saved()
        TechDraw._deferRestoreMakings(True)
        doc = FreeCAD.openDocument(path)
        self.assertEqual(sorted(TechDraw._deferredMakings(doc)),
                         ["D0", "D1", "D2", "D3", "View"])
        self.assertEqual(len(doc.View.getVisibleEdges()), 0)
        self.assertEqual(TechDraw._makeDeferredForJob(doc, [doc.Other]), 0)
        self.assertEqual(len(TechDraw._deferredMakings(doc)), 5)

    def testTheWorkerRouteEndsAsTheInlineOne(self):
        """Made just before the job instead of by the restore, the view
        measures its renumbering against the same table: the verdict, and
        where the dimensions end, are the inline route's"""
        path = self.saved()
        doc = FreeCAD.openDocument(path)
        doc.recompute()
        inline = end(doc)
        FreeCAD.closeDocument(doc.Name)

        TechDraw._deferRestoreMakings(True)
        doc = FreeCAD.openDocument(path)
        TechDraw._deferRestoreMakings(False)
        self.assertEqual(TechDraw._makeDeferredForJob(doc), 5)
        self.assertEqual(TechDraw._deferredMakings(doc), [])
        doc.recompute()
        self.assertEqual(end(doc), inline)
        self.assertNotEqual(inline[0]["Measured"], "", inline)


class WorkerRestoreByWorkerTest(unittest.TestCase):
    """The same by a worker process of the pool"""

    def setUp(self):
        self.name = "TDWorkerRestorePool"
        pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        if "StoreProjectedGeometry" in pref.GetBools():
            self.addCleanup(pref.SetBool, "StoreProjectedGeometry",
                            pref.GetBool("StoreProjectedGeometry"))
        else:
            self.addCleanup(pref.RemBool, "StoreProjectedGeometry")
        pref.SetBool("StoreProjectedGeometry", False)
        sandbox = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Expression/Sandbox")
        if "Evaluate" in sandbox.GetBools():
            self.addCleanup(sandbox.SetBool, "Evaluate", sandbox.GetBool("Evaluate"))
        else:
            self.addCleanup(sandbox.RemBool, "Evaluate")
        sandbox.SetBool("Evaluate", False)
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(self.name):
                FreeCAD.closeDocument(name)

    def byWorker(self, doc):
        pool = FreeCAD.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        return pool.recomputeInfo()

    def testAJobMakesFirstTheViewsItReads(self):
        """The model under the view changed: the worker's copy restored
        with the view and its dimensions unmade, the job made them first;
        the end is the in-process recompute's"""
        here = build(self.name + "Here")
        pend(here)
        here.recompute()
        inline = end(here)
        doc = build(self.name)
        pend(doc)
        info = self.byWorker(doc)
        self.assertEqual((info["Started"], info["Applied"], info["Failed"]), (1, 1, 0), info)
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [])
        # the put-in draws the worker's projection, measured there
        self.assertEqual(end(doc)[1:], inline[1:], info)
        self.assertEqual((info["Unmade"], info["MadeFirst"]), (5, 5), info)

    def testAJobThatReadsNoViewMakesNone(self):
        """Only Other changed: the views stay unmade in the worker, and the
        drawing here is as it was"""
        doc = build(self.name)
        before = end(doc)
        doc.Other.Integer = 5
        info = self.byWorker(doc)
        self.assertEqual((info["Started"], info["Applied"], info["Failed"]), (1, 1, 0), info)
        self.assertEqual((info["Unmade"], info["MadeFirst"]), (5, 0), info)
        self.assertEqual(doc.Other.Integer, 5)
        self.assertEqual(end(doc)[1:], before[1:])
