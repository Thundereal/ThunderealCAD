# SPDX-License-Identifier: LGPL-2.1-or-later
"""A solve that meets conflicting joints is a failed one: it reports -1 and
moves no part (register 436; docs/AssemblySolverInterface.md sec 6.28).

The case is TestSolveStatusByWorker's: two boxes, the second grounded, a
fixed joint between them and a second fixed joint at another place, which
conflicts with it. With both on, the solver usually fails to converge. But
the outcome hangs on round-off in where the parts start: for some starting
placements, a step of 1e-13 mm away from one that fails, the solver
converges on the equations it keeps once the conflicting ones are dropped,
and the solve said "solved" (SolverStatus 0) while it named both joints
conflicting, and moved Box 12-17 mm to satisfy neither joint as built. The
next solve, from there, failed: the status depended on the solve before
(opwin found it after a reopen, whose round-off differs).

A solve whose analysis names conflicting joints now ends as a failed one:
SolverStatus -1, no placement written, and a warning that says so. The
degrees of freedom of a failed solve are what the analysis says at the
point the solver stopped, and mean nothing.

The rows replay starting placements: the six measured on Linux that
reached the converged path, and twenty more from a seeded draw of the same
spread. A nudge reaches the case when the solve converged with conflicts:
before the fix, a status 0 with conflicting joints named; after it, the
warning. Every nudge must end at -1 with Box where it was. How many reach
the case is reported and not claimed: it is round-off, of the platform and
of all that is written on the way (a worker that no longer made the box
again for nothing, its corners the same but for the last digits, met it 0
times of the 26 where it had 3; register 1075).

That the case is met is claimed where it is made on purpose: two distances,
5 and 10, asked of the same two faces. The solver drops the second and
converges on the first from wherever Box starts, so every solve names a
conflict and has an answer to move Box by.
"""

import random
import unittest

import FreeCAD as App

import JointObject
from AssemblyTests.TestSolveStatusByWorker import _SolveStatusCase

V = App.Vector

# The warning AssemblyObject::solve() gives for the case
WARNING = "conflicting joints"

# Box's placement before both joints are on: (position, quaternion x y z w).
# Measured on Linux, each reached the converged path before the fix
MEASURED = (
    ((40.00000000000001, 50.000000000000064, 59.99999999999999),
     (-0.2912820184030125, -0.5421741855732275, -0.057072398422308435, -0.7860945742030027)),
    ((40.000000000000014, 49.99999999999997, 59.99999999999994),
     (0.29128201840305945, 0.5421741855732295, 0.057072398422348354, 0.786094574202981)),
    ((39.99999999999933, 50.00000000000025, 60.00000000000069),
     (-0.29128201840290857, -0.5421741855732455, -0.057072398422229324, -0.7860945742030345)),
    ((39.99999999999977, 50.00000000000028, 59.99999999999985),
     (-0.29128201840302065, -0.5421741855732393, -0.05707239842230094, -0.786094574202992)),
    ((39.99999999961977, 49.999999998852914, 60.000000000879275),
     (0.29128201892443256, 0.5421741855929795, 0.057072398506894724, 0.7860945739900297)),
    ((40.00000000006778, 49.999999999967855, 60.0000000000669),
     (-0.2912820184015259, -0.5421741855705671, -0.057072398420435225, -0.7860945742055242)),
)


def nudges():
    """The measured placements, then twenty drawn: Box's placement after the
    fixed joint's solve moved by 1e-14..1e-8 along and about a random axis"""
    out = [App.Placement(V(*base), App.Rotation(*q)) for base, q in MEASURED]
    draw = random.Random(436)
    for _ in range(20):
        e = 10 ** draw.uniform(-14, -8)
        move = V(draw.uniform(-e, e), draw.uniform(-e, e), draw.uniform(-e, e))
        axis = V(draw.random(), draw.random(), draw.random())
        angle = draw.uniform(-e, e) * 57
        out.append((move, axis, angle))
    return out


class TestConflictingSolve(_SolveStatusCase):
    def setUp(self):
        super().setUp()
        self.heard = []

        def observer(notifier, message, level):
            if WARNING in message:
                self.heard.append(message)

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)

    @staticmethod
    def place(box, nudge):
        if isinstance(nudge, App.Placement):
            box.Placement = nudge
            return
        move, axis, angle = nudge
        p = box.Placement
        p.Base = p.Base + move
        p.Rotation = p.Rotation.multiply(App.Rotation(axis, angle))
        box.Placement = p

    def byWorker(self, doc):
        pool = App.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual(info["ExecutedHere"], 0, info)

    def replay(self, name, recompute, reopen=False):
        """Each nudge: Box's placement, both joints on, one recompute. What
        it ended at, (index, reached the case, status, Box moved)"""
        seen = []
        for i, nudge in enumerate(nudges()):
            doc, asm, box, box2, fixed, second = self.make("%s%d" % (name, i))
            fixed.Suppressed = True
            doc.recompute()
            self.place(box, nudge)
            if reopen:
                import os
                import tempfile

                import shutil

                folder = tempfile.mkdtemp(prefix="fc-436-")
                self.addCleanup(shutil.rmtree, folder, True)
                path = os.path.join(folder, "saved.FCStd")
                doc.saveAs(path)
                # a copy, opened as another document: make()'s closes this one
                reopened = os.path.join(folder, "reopened.FCStd")
                shutil.copyfile(path, reopened)
                doc = App.openDocument(reopened)
                self.addCleanup(self.close, doc.Name)
                asm = doc.getObject("Assembly")
                box = doc.getObject("Box")
                fixed = doc.getObjectsByLabel("Fixed")[0]
                second = doc.getObjectsByLabel("Fixed2")[0]
            before = box.Placement
            heard = len(self.heard)
            fixed.Suppressed = False
            second.Suppressed = False
            recompute(doc)
            s = self.status(asm)
            reached = (s[1] == 0 and bool(s[2])) or len(self.heard) > heard
            seen.append((i, reached, s[1], not box.Placement.isSame(before, 1e-9)))
            # Each has workers of its own, about 400 MB: left open to the end,
            # 26 of them took 10 GB (register 1045)
            self.close(doc.Name)
        return seen

    def check(self, seen):
        hits = [i for i, reached, _, _ in seen if reached]
        print("register 436: %d of %d nudges reached the converged-with-conflicts case: %s"
              % (len(hits), len(seen), hits))
        wrong = [(i, status, moved) for i, _, status, moved in seen if status != -1 or moved]
        self.assertEqual(wrong, [], "(nudge, status, Box moved): failed and unmoved claimed")

    def testAConflictingSolveFailsAndMovesNothingHere(self):
        self.check(self.replay("ConflictHere", lambda doc: doc.recompute()))

    def testAConflictingSolveFailsAndMovesNothingByAWorker(self):
        """The worker solves as here: its result puts in no placement"""
        self.check(self.replay("ConflictWorker", self.byWorker))

    def testAConflictingSolveAfterAReopenFailsAndMovesNothing(self):
        """Reopened, the Python joints converted to the C++ joint (the
        default): the same, -1 and nothing moved"""
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        if "ConvertJointsOnOpen" in prefs.GetBools():
            self.addCleanup(prefs.SetBool, "ConvertJointsOnOpen",
                            prefs.GetBool("ConvertJointsOnOpen"))
            prefs.SetBool("ConvertJointsOnOpen", True)
        seen = self.replay("ConflictReopen", lambda doc: doc.recompute(), reopen=True)
        hits = [i for i, reached, _, _ in seen if reached]
        print("register 436, reopened: %d of %d nudges reached the case: %s"
              % (len(hits), len(seen), hits))
        wrong = [(i, status, moved) for i, _, status, moved in seen if status != -1 or moved]
        self.assertEqual(wrong, [], "(nudge, status, Box moved): failed and unmoved claimed")

    def twoDistances(self, name, start, recompute):
        """Two distances asked of the same two faces, Box at `start`. Whether
        the solve met the case, its status, and whether Box moved"""
        doc = App.newDocument(name)
        try:
            asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
            joints = asm.newObject("Assembly::JointGroup", "Joints")
            box = asm.newObject("Part::Box", "Box")
            box2 = asm.newObject("Part::Box", "Box2")
            doc.recompute()
            ground = joints.newObject("App::FeaturePython", "Ground")
            JointObject.GroundedJoint(ground, box2)
            faces = [[box2, ["Face6", "Vertex7"]], [box, ["Face6", "Vertex7"]]]
            pair = []
            for distance in (5, 10):
                joint = joints.newObject("App::FeaturePython", "Distance%d" % distance)
                JointObject.Joint(joint, JointObject.JointTypes.index("Distance"))
                joint.Proxy.setJointConnectors(joint, faces)
                joint.Distance = distance
                joint.Suppressed = True
                pair.append(joint)
            box.Placement = start
            doc.recompute()
            before = box.Placement
            heard = len(self.heard)
            for joint in pair:
                joint.Suppressed = False
            recompute(doc)
            s = self.status(asm)
            met = len(self.heard) > heard or (s[1] == 0 and bool(s[2]))
            return met, s[1], not box.Placement.isSame(before, 1e-9)
        finally:
            App.closeDocument(doc.Name)

    def testASolveThatConvergesOnPartOfAConflictMovesNothing(self):
        """The case made on purpose, here and by a worker: met every time,
        failed every time, nothing moved"""
        starts = (
            App.Placement(V(10, 20, 30), App.Rotation(15, 25, 35)),
            App.Placement(V(-40, 7, 12), App.Rotation(-60, 40, 5)),
            App.Placement(V(3, -25, -31), App.Rotation(80, -35, 70)),
        )
        for how, recompute in (("here", lambda doc: doc.recompute()), ("worker", self.byWorker)):
            for i, start in enumerate(starts):
                with self.subTest(by=how, start=i):
                    self.assertEqual(
                        self.twoDistances("TwoDistances", start, recompute),
                        (True, -1, False),
                        "(the case met, status, Box moved)",
                    )

    def redundantPair(self, name, recompute):
        """A second fixed joint the same as the first: redundant, not
        conflicting. Box set away from where they hold it, both on"""
        doc, asm, box, box2, fixed, second = self.make(name)
        held = box.Placement
        second.Proxy.setJointConnectors(
            second, [[box2, ["Face6", "Vertex7"]], [box, ["Face6", "Vertex7"]]]
        )
        fixed.Suppressed = True
        doc.recompute()
        box.Placement = App.Placement(V(-30, 5, 12), App.Rotation(10, 20, 30))
        fixed.Suppressed = False
        second.Suppressed = False
        recompute(doc)
        return self.status(asm), held, box.Placement

    def testARedundantPairStillSolvesAndMoves(self):
        """Redundant but consistent joints solve and move as before, here and
        by a worker"""
        for how, recompute in (("here", lambda doc: doc.recompute()),
                               ("by a worker", self.byWorker)):
            status, held, now = self.redundantPair("Redundant" + how.replace(" ", ""), recompute)
            self.assertEqual((how, status[1], status[2]), (how, 0, []))
            self.assertTrue(status[3], "%s: a joint named redundant" % how)
            self.assertTrue(now.isSame(held, 1e-6), "%s: Box held at %s, not %s" % (how, now, held))
            self.assertEqual(self.heard, [], how)


if __name__ == "__main__":
    unittest.main()
