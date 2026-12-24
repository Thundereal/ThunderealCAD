# SPDX-License-Identifier: LGPL-2.1-or-later
"""An assembly's solve status is the same after a recompute made by a worker
as after one made here (register 314; docs/WorkerProcess.md sec 114).

A recompute by a worker solves the assembly there. What the solve leaves
beside the design -- the degrees of freedom, whether the solve failed, the
names of the conflicting, redundant, partially redundant and malformed
joints -- has to come back with it; the parts' placements and the joints'
frames are properties, and come back as any value does.

The case: two boxes, the second grounded, a fixed joint between them and a
second fixed joint at another place, suppressed. Joints solve only in the
recompute here (SolveInJointCreation off), so each change reaches the solve
by the recompute alone: here (the reference), then by a worker.
  - the fixed joint suppressed: 6 degrees of freedom;
  - both joints on: the solve fails, both joints named;
  - the second joint suppressed: solved, nothing named;
  - the fixed joint made a revolute one: 1 degree of freedom.
Each step's status differs from the one before, so a status left from
before shows. The last step changes no joint's suppression: it reaches the
solve by a changed joint alone. The degrees of freedom after the failed
solve are not compared: a failed solve's are what the analysis says where
the solver stopped, and they hang on round-off in where the parts start --
a step of 1e-13 mm turns 0 into 1 (register 436; TestConflictingSolve) --
and a worker's copy starts from the placements as saved, whose round-off
differs. Nothing else of the solve before carries over. And the frames: the
grounded box made longer moves the joints' frames and the other box; by a
worker they are what they are here.
"""
import unittest

import FreeCAD as App

import JointObject

V = App.Vector


class _SolveStatusCase(unittest.TestCase):
    def setUp(self):
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        prefs.SetBool("SolveInJointCreation", False)
        self.addCleanup(prefs.RemBool, "SolveInJointCreation")
        workers = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        workers.SetInt("Workers", 1)
        self.addCleanup(workers.RemInt, "Workers")

    @staticmethod
    def close(name):
        """Closed, if it is not yet: a test may close its document early"""
        if name in App.listDocuments():
            App.closeDocument(name)

    def make(self, name):
        doc = App.newDocument(name)
        self.addCleanup(self.close, doc.Name)
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        joints = asm.newObject("Assembly::JointGroup", "Joints")
        box = asm.newObject("Part::Box", "Box")
        box2 = asm.newObject("Part::Box", "Box2")
        box.Placement = App.Placement(V(10, 20, 30), App.Rotation(15, 25, 35))
        box2.Placement = App.Placement(V(40, 50, 60), App.Rotation(45, 55, 65))
        doc.recompute()
        ground = joints.newObject("App::FeaturePython", "Ground")
        JointObject.GroundedJoint(ground, box2)
        fixed = joints.newObject("App::FeaturePython", "Fixed")
        JointObject.Joint(fixed, 0)
        fixed.Proxy.setJointConnectors(
            fixed, [[box2, ["Face6", "Vertex7"]], [box, ["Face6", "Vertex7"]]]
        )
        second = joints.newObject("App::FeaturePython", "Fixed2")
        JointObject.Joint(second, 0)
        second.Proxy.setJointConnectors(
            second, [[box2, ["Face1", "Vertex1"]], [box, ["Face2", "Vertex5"]]]
        )
        second.Suppressed = True
        doc.recompute()
        return doc, asm, box, box2, fixed, second

    @staticmethod
    def status(asm):
        s = asm.getSolveStatus()
        return (
            s["DoF"],
            s["SolverStatus"],
            sorted(s["Conflicting"]),
            sorted(s["Redundant"]),
            sorted(s["PartiallyRedundant"]),
            sorted(s["Malformed"]),
        )

    @staticmethod
    def kept(asm):
        """The status as its properties hold it, in status()'s order"""
        return (
            asm.SolverDoF,
            asm.SolverStatus,
            sorted(asm.SolverConflicting),
            sorted(asm.SolverRedundant),
            sorted(asm.SolverPartiallyRedundant),
            sorted(asm.SolverMalformed),
        )


class TestSolveStatusByWorker(_SolveStatusCase):
    def byWorker(self, doc):
        pool = App.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertGreaterEqual(info["Applied"], 1, info)

    def steps(self, name, recompute):
        doc, asm, box, box2, fixed, second = self.make(name)
        seen = [("made: solved", self.status(asm))]
        for what, change in (
            ("the fixed joint suppressed", lambda: setattr(fixed, "Suppressed", True)),
            (
                "both joints on: in conflict",
                lambda: (setattr(fixed, "Suppressed", False), setattr(second, "Suppressed", False)),
            ),
            ("the second joint suppressed", lambda: setattr(second, "Suppressed", True)),
            ("the fixed joint made revolute", lambda: setattr(fixed, "JointType", "Revolute")),
        ):
            change()
            recompute(doc)
            seen.append((what, self.status(asm)))
        return seen

    def testByAWorkerAsHere(self):
        here = self.steps("SolveStatusHere", lambda doc: doc.recompute())
        for before, after in zip(here, here[1:]):
            self.assertNotEqual(before[1], after[1], "here: %s differs" % after[0])
        worker = self.steps("SolveStatusByWorker", self.byWorker)
        for h, w in zip(here, worker):
            if h[1][1] == -1:
                # failed: the status and the joints, not the degrees of freedom
                self.assertEqual((h[0], w[1][1:]), (h[0], h[1][1:]), h[0])
            else:
                self.assertEqual(w, h, h[0])

    def frames(self, name, recompute):
        doc, asm, box, box2, fixed, second = self.make(name)
        before = (box.Placement, fixed.Placement1, fixed.Placement2)
        box2.Length = 25
        recompute(doc)
        return before, (box.Placement, fixed.Placement1, fixed.Placement2)

    def testJointFramesComeBack(self):
        """The joints' frames and the placements are properties: carried
        already, and so the same by a worker as here"""
        here_before, here = self.frames("FramesHere", lambda doc: doc.recompute())
        self.assertFalse(here[0].isSame(here_before[0], 1e-6), "here: the box moved")
        self.assertFalse(
            here[1].isSame(here_before[1], 1e-6) and here[2].isSame(here_before[2], 1e-6),
            "here: a frame moved",
        )
        _, worker = self.frames("FramesByWorker", self.byWorker)
        for name, h, w in zip(("the box", "Placement1", "Placement2"), here, worker):
            self.assertTrue(w.isSame(h, 1e-6), "%s: %s by a worker, %s here" % (name, w, h))


class TestSolveStatusKept(_SolveStatusCase):
    """The status as properties, here: an undo and a redo put back what
    the step's solve wrote and say so once; a drag's undo takes back the
    placements and the status together; a file holds none of it.

    What the solver messages panel shows follows what the assembly says
    (AssemblyApp._solverUpdates counts it); the properties and the values
    the panel reads (getSolveStatus) never part.
    """

    def testAnUndoAndARedoSayTheStatusOnce(self):
        import AssemblyApp

        doc, asm, box, box2, fixed, second = self.make("StatusUndo")
        doc.UndoMode = 1
        doc.openTransaction("Suppress")
        fixed.Suppressed = True
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(self.status(asm)[:2], (6, 0))
        for what, act, dof in (("undo", doc.undo, 0), ("redo", doc.redo, 6)):
            told = AssemblyApp._solverUpdates()
            act()
            told = AssemblyApp._solverUpdates() - told
            self.assertEqual(
                (what, self.status(asm)[:2], self.kept(asm)[:2], told),
                (what, (dof, 0), (dof, 0), 1),
            )

    def testADragsUndoKeepsTheStatusOfTheJoints(self):
        """A drag's solve writes the status as a recompute's does. The drag's
        undo puts the placements back and leaves the joints as they are, so
        the status is still what a solve of them says, the properties and
        getSolveStatus() alike -- not one from before the drag that no solve
        of these joints gave"""
        doc, asm, box, box2, fixed, second = self.make("DragUndo")
        doc.UndoMode = 1
        # a revolute joint, not recomputed: the status still says the fixed
        # joint's, so the drag's solve changes it
        doc.openTransaction("Revolute")
        fixed.JointType = "Revolute"
        doc.commitTransaction()
        before = (box.Placement, self.status(asm), self.kept(asm))
        self.assertEqual(before[1][:2], (0, 0))
        self.assertEqual(before[1], before[2])
        doc.openTransaction("Move part")
        asm.preDrag([box])
        moved = (box.Placement, self.status(asm), self.kept(asm))
        self.assertEqual(moved[1][:2], (1, 0), "the drag's solve: one degree of freedom")
        self.assertEqual(moved[1], moved[2])
        box.Placement = App.Placement(V(5, 5, 5), App.Rotation()).multiply(box.Placement)
        asm.doDragStep()
        asm.postDrag()
        doc.commitTransaction()
        doc.undo()
        after = (box.Placement, self.status(asm), self.kept(asm))
        self.assertTrue(after[0].isSame(before[0], 1e-6), "%s, before %s" % (after[0], before[0]))
        self.assertEqual(after[1], after[2])
        self.assertEqual(after[1][:2], (1, 0))
        asm.solve()
        self.assertEqual((after[1], after[2]), (self.status(asm), self.kept(asm)),
                         "the status after the undo is what a solve of the joints says")

    def testAFileHoldsNoSolveStatus(self):
        import os
        import tempfile
        import zipfile

        doc, asm, box, box2, fixed, second = self.make("StatusFile")
        fixed.Suppressed = True
        doc.recompute()
        self.assertEqual(self.kept(asm)[:2], (6, 0))
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "StatusFile.FCStd")
        doc.saveAs(path)
        with zipfile.ZipFile(path) as z:
            xml = z.read("Document.xml").decode("utf-8")
        self.assertIn('name="Assembly"', xml)
        for name in ("SolverDoF", "SolverStatus", "SolverConflicting", "SolverRedundant",
                     "SolverPartiallyRedundant", "SolverMalformed"):
            self.assertNotIn('"%s"' % name, xml, name)
