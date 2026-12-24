# SPDX-License-Identifier: LGPL-2.1-or-later
"""An assembly recomputed by a worker moves its parts as a recompute here
does, also when the only change is a joint suppressed (register 437).

The worker brings its long-lived copy of the document to the row of the
change. A suppressed joint's own recompute writes nothing, so the assembly
sees the change only through its Group link (the joint's revision moved).
The walk set the assembly to the clean state the row before recorded, and
purged that link with the joint's new revision taken as seen: the worker
skipped the assembly, solved nothing, and the part stayed where it was.

The model: two boxes, the second grounded, a fixed joint F and a fixed
joint F2 at another place, suppressed. Joints solve only in the recompute
(SolveInJointCreation off). Steps, here and then by a worker:
  - F suppressed and the box moved away (nothing holds it);
  - F and F2 on: they conflict, the solve fails, nothing moves;
  - F2 suppressed: F alone holds the box, which moves back to it.
Then the box alone pulled away, F holding it (register 1075).
And, in this process, undo and redo of a switch that moves the box (F off,
F2 on), the recompute inside the step or after it: they leave the box where
the step left it and nothing to recompute -- unchanged by the fix.
"""
import unittest

import FreeCAD as App

import JointObject

V = App.Vector


class TestWorkerCatchUp(unittest.TestCase):
    def setUp(self):
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        prefs.SetBool("SolveInJointCreation", False)
        self.addCleanup(prefs.RemBool, "SolveInJointCreation")
        workers = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        workers.SetInt("Workers", 1)
        self.addCleanup(workers.RemInt, "Workers")

    def make(self, name):
        doc = App.newDocument(name)
        self.addCleanup(App.closeDocument, doc.Name)
        doc.UndoMode = 1
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        joints = asm.newObject("Assembly::JointGroup", "Joints")
        box = asm.newObject("Part::Box", "Box")
        box2 = asm.newObject("Part::Box", "Box2")
        box.Placement = App.Placement(V(10, 20, 30), App.Rotation(15, 25, 35))
        box2.Placement = App.Placement(V(40, 50, 60), App.Rotation(45, 55, 65))
        doc.recompute()
        ground = joints.newObject("App::FeaturePython", "Ground")
        JointObject.GroundedJoint(ground, box2)
        f = joints.newObject("App::FeaturePython", "F")
        JointObject.Joint(f, 0)
        f.Proxy.setJointConnectors(f, [[box2, ["Face6", "Vertex7"]], [box, ["Face6", "Vertex7"]]])
        f2 = joints.newObject("App::FeaturePython", "F2")
        JointObject.Joint(f2, 0)
        f2.Proxy.setJointConnectors(f2, [[box2, ["Face1", "Vertex1"]], [box, ["Face2", "Vertex5"]]])
        f2.Suppressed = True
        doc.recompute()
        return doc, box, f, f2

    def byWorker(self, doc):
        pool = App.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertGreaterEqual(info["Applied"], 1, info)

    def steps(self, name, recompute):
        doc, box, f, f2 = self.make(name)
        away = App.Placement(V(0, 0, 0), App.Rotation())
        seen = []
        for what, change in (
            (
                "F suppressed, the box moved away",
                lambda: (setattr(f, "Suppressed", True), setattr(box, "Placement", away)),
            ),
            (
                "F and F2 on: in conflict",
                lambda: (setattr(f, "Suppressed", False), setattr(f2, "Suppressed", False)),
            ),
            ("F2 suppressed: F holds the box", lambda: setattr(f2, "Suppressed", True)),
        ):
            change()
            recompute(doc)
            seen.append((what, box.Placement))
        return seen

    def testAPartMovesByAWorkerAsHere(self):
        here = self.steps("CatchUpHere", lambda doc: doc.recompute())
        self.assertFalse(here[2][1].isSame(here[1][1], 1e-6), "here: the box moves back at the end")
        worker = self.steps("CatchUpByWorker", self.byWorker)
        for (what, h), (_, w) in zip(here, worker):
            self.assertTrue(w.isSame(h, 1e-6), "%s: the box at %s by a worker, %s here" % (what, w, h))

    def testAPartPulledAwayComesBackByAWorkerAsHere(self):
        """The one change a part pulled from where its joint holds it: the
        part is touched and need not be made, the assembly reading it solves
        and puts it back. A worker was asked nothing (register 1075)"""
        for by, recompute in (("here", lambda doc: doc.recompute()), ("worker", self.byWorker)):
            doc, box, f, f2 = self.make("Pulled_" + by)
            held = box.Placement
            box.Placement = App.Placement(V(100, 0, 0), App.Rotation())
            recompute(doc)
            self.assertTrue(box.Placement.isSame(held, 1e-6), "%s: %s" % (by, box.Placement))
            self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [], by)

    def testUndoAndRedoLeaveTheBoxAsTheStepLeftIt(self):
        for inside in (False, True):
            with self.subTest(recomputeInsideTheStep=inside):
                doc, box, f, f2 = self.make("UndoRedo%d" % inside)
                start = box.Placement
                doc.openTransaction("switch")
                f.Suppressed = True
                f2.Suppressed = False
                if inside:
                    doc.recompute()
                doc.commitTransaction()
                if not inside:
                    doc.recompute()
                moved = box.Placement
                self.assertFalse(moved.isSame(start, 1e-6), "the switch moves the box")
                doc.undo()
                self.assertTrue(box.Placement.isSame(start, 1e-6), "undo: back")
                self.assertEqual(doc.recompute(), 0, "undo: nothing to recompute")
                doc.redo()
                self.assertTrue(box.Placement.isSame(moved, 1e-6), "redo: moved again")
                self.assertEqual(doc.recompute(), 0, "redo: nothing to recompute")
