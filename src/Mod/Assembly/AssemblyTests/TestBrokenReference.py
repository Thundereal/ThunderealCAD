# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

"""A Python joint whose reference is missing (register 454).

The joint's error names the side and the element as the user sees them, in
the C++ joint's words (docs/AssemblyObjectModel.md sec 4.5), and every
element of a joint's reference -- the element and its vertex -- is checked
for the missing marker, not only the first; an exploded view's step keeps its
old check. A missing element the naming history traces to exactly one is
followed, as Part::Element follows it (register 457); none or several is
missing. A recompute runs the joint once, after the body it reads, here
and by a worker (register 459): a reference the recompute itself renumbers
does not run it again inside, as a pick in the panel does.
"""

import unittest

import FreeCAD as App

import CommandCreateView
import JointObject
import UtilsAssembly


def endsWith(side, elements, label):
    return (
        'The %s side\'s reference, %s of "%s", is missing. '
        "Edit the joint and pick that side again" % (side, elements, label)
    )


class TestBrokenReference(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        doc = App.newDocument("BrokenReference")
        self.doc = doc
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        self.base = asm.newObject("Part::Box", "Base")
        self.body = asm.newObject("PartDesign::Body", "Body")
        self.box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        self.body.Placement = App.Placement(App.Vector(30, 0, 0), App.Rotation())
        doc.recompute()
        shape = self.body.Shape
        self.top = next(
            "Face%d" % (i + 1)
            for i, f in enumerate(shape.Faces)
            if abs(f.CenterOfMass.z - 10) < 1e-9
        )
        self.corner = next(
            "Vertex%d" % (i + 1)
            for i, v in enumerate(shape.Vertexes)
            if v.Point.isEqual(App.Vector(40, 10, 10), 1e-9)
        )
        gj = asm.getGroup("Joints", True).newObject("App::FeaturePython", "GroundedJoint")
        JointObject.GroundedJoint(gj, self.base)
        j = asm.getGroup("Joints").newObject("App::FeaturePython", "Fixed")
        JointObject.Joint(j, JointObject.JointTypes.index("Fixed"))
        j.Proxy.setJointConnectors(
            j, [[self.body, [self.top, self.corner]], [self.base, ["Face6", "Vertex8"]]]
        )
        self.joint = j
        doc.recompute()

    def local(self):
        """The body's shape where the body is not placed: the solve moves it"""
        shape = self.body.Shape.copy()
        shape.Placement = App.Placement(App.Vector(30, 0, 0), App.Rotation())
        return shape

    def faceAt(self, z):
        """The body's face whose centre is at height z, by its name now"""
        names = [
            "Face%d" % (i + 1)
            for i, f in enumerate(self.local().Faces)
            if abs(f.CenterOfMass.z - z) < 1e-6 and abs(f.normalAt(0, 0).z - 1) < 1e-9
        ]
        self.assertEqual(len(names), 1, names)
        return names[0]

    def vertexAt(self, x, y, z):
        return next(
            "Vertex%d" % (i + 1)
            for i, v in enumerate(self.local().Vertexes)
            if v.Point.isEqual(App.Vector(x, y, z), 1e-9)
        )

    def chamfer(self, x, y, recompute=True):
        """The box's vertical edge at (x, y), chamfered"""
        edge = next(
            "Edge%d" % (i + 1)
            for i, e in enumerate(self.box.Shape.Edges)
            if all(abs(v.Point.x - x) < 1e-9 and abs(v.Point.y - y) < 1e-9 for v in e.Vertexes)
        )
        chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (self.box, [edge])
        chamfer.Size = 2
        if recompute:
            self.doc.recompute()

    def chamferBottom(self):
        """A chamfer that leaves the joint's face and corner as they are"""
        edge = next(
            "Edge%d" % (i + 1)
            for i, e in enumerate(self.box.Shape.Edges)
            if all(abs(v.Point.z) < 1e-9 and abs(v.Point.y) < 1e-9 for v in e.Vertexes)
        )
        chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (self.box, [edge])
        chamfer.Size = 2

    def recordExecutes(self):
        """The joint's executes here, each with its Reference2 as it met it"""
        seen = []
        execute = JointObject.Joint.execute

        def recorded(proxy, joint):
            seen.append(list(joint.Reference2[1]))
            return execute(proxy, joint)

        JointObject.Joint.execute = recorded
        self.addCleanup(setattr, JointObject.Joint, "execute", execute)
        # Its hooks are looked up when the proxy is set: set again
        self.joint.Proxy = self.joint.Proxy
        return seen

    def recordOrder(self):
        """The objects of this document as the recompute finishes them"""
        order = []
        doc = self.doc

        class Observer:
            def slotRecomputedObject(self, obj):
                if obj.Document == doc:
                    order.append(obj.Name)

        observer = Observer()
        App.addDocumentObserver(observer)
        self.addCleanup(App.removeDocumentObserver, observer)
        return order

    def byWorker(self):
        workers = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        workers.SetInt("Workers", 1)
        self.addCleanup(workers.RemInt, "Workers")
        pool = App.workerPool(self.doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertGreaterEqual(info["Applied"], 1, info)
        return info

    def tearDown(self):
        App.closeDocument(self.doc.Name)
        self.params.SetBool("SolveInJointCreation", self._solveInCreation)

    def test_the_sides_are_as_set(self):
        # The grounded part is the first side: what the messages below name
        self.assertEqual(self.joint.Reference1[0], self.base)
        self.assertEqual(self.joint.Reference2[0], self.body)
        self.assertEqual(list(self.joint.Reference2[1]), [self.top, self.corner])
        self.assertNotIn("Invalid", self.joint.State)

    def test_a_chamfered_corner_names_the_side_and_its_element(self):
        self.chamfer(10, 10)
        # The top face is cut at the corner, not split: its naming history
        # traces it to the one face, followed. The corner is gone: missing.
        top = self.faceAt(10)
        self.assertEqual(list(self.joint.Reference2[1]), [top, "?" + self.corner])
        self.assertIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getStatusString(), endsWith("second", self.corner, "Body"))

    def test_a_chamfer_elsewhere_leaves_the_face_followed(self):
        self.chamfer(0, 0)
        top = self.faceAt(10)
        self.assertEqual(list(self.joint.Reference2[1]), [top, self.vertexAt(40, 10, 10)])
        self.assertNotIn("Invalid", self.joint.State)

    def test_the_follow_runs_once_and_adds_no_undo_step(self):
        # The joint writes Reference2 in its execute(): no recompute after
        # it, and nothing on the undo stack but the user's step, inside it
        # or after it; its undo is the reference as it was
        for inside in (False, True):
            with self.subTest(recomputeInsideTheStep=inside):
                if inside:
                    self.tearDown()
                    self.setUp()
                doc = self.doc
                doc.UndoMode = 1
                before = doc.UndoCount
                doc.openTransaction("Chamfer")
                self.chamfer(0, 0, recompute=inside)
                doc.commitTransaction()
                if not inside:
                    doc.recompute()
                self.assertEqual(
                    list(self.joint.Reference2[1]), [self.faceAt(10), self.vertexAt(40, 10, 10)]
                )
                self.assertEqual(doc.recompute(), 0, "nothing to recompute after the follow")
                self.assertEqual(doc.UndoCount, before + 1, doc.UndoNames)
                self.assertEqual(doc.UndoNames[0], "Chamfer")
                doc.undo()
                self.assertEqual(list(self.joint.Reference2[1]), [self.top, self.corner])

    def test_a_worker_follows_as_here(self):
        # The worker follows the face and makes the joint; what it puts in
        # carries the followed Reference2, and nothing of it is made here
        seen = self.recordExecutes()
        self.chamfer(0, 0, recompute=False)
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(seen, [])
        followed = [self.faceAt(10), self.vertexAt(40, 10, 10)]
        self.assertEqual(list(self.joint.Reference2[1]), followed)
        self.assertNotIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getReferencesElsewhere(), [])
        self.assertEqual(self.doc.recompute(), 0, "nothing left to recompute here")

    def test_a_new_feature_runs_the_joint_once_after_the_body(self):
        seen = self.recordExecutes()
        order = self.recordOrder()
        self.chamferBottom()
        self.doc.recompute()
        self.assertEqual(len(seen), 1, seen)
        self.assertEqual(order.count("Fixed"), 1, order)
        self.assertLess(order.index("Body"), order.index("Fixed"), order)
        self.assertEqual(self.joint.getReferencesElsewhere(), [])
        self.assertNotIn("Invalid", self.joint.State)

    def test_a_worker_runs_the_joint_there_keeping_no_reference_as_moved(self):
        # By a worker, the joint is made there and put in at its turn,
        # after the body: nothing of it made here. And the body's check of
        # the references on it meets the joint's as it was, not as the
        # worker renumbered it: no reference is kept as moved off its
        # element
        seen = self.recordExecutes()
        self.chamferBottom()
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(seen, [])
        self.assertEqual(self.joint.getReferencesElsewhere(), [])
        self.assertEqual(
            list(self.joint.Reference2[1]), [self.faceAt(10), self.vertexAt(40, 10, 10)]
        )
        self.assertNotIn("Invalid", self.joint.State)
        self.assertEqual(self.doc.recompute(), 0, "nothing left to recompute here")

    def test_a_pick_outside_a_recompute_runs_the_joint_at_once(self):
        # As the panel picks a side: the joint is run on the new reference
        # there and then, before any recompute of the document
        seen = self.recordExecutes()
        side = next(
            "Face%d" % (i + 1)
            for i, f in enumerate(self.local().Faces)
            if abs(f.CenterOfMass.x - 40) < 1e-6
        )
        self.joint.Reference2 = (self.body, [side, self.corner])
        self.assertEqual(seen, [[side, self.corner]])

    def test_a_slot_splitting_the_face_leaves_it_missing(self):
        slot = self.body.newObject("PartDesign::SubtractiveBox", "Slot")
        slot.Length, slot.Width, slot.Height = 2, 12, 5
        slot.Placement.Base = App.Vector(4, -1, 8)
        self.doc.recompute()
        self.assertEqual(self.joint.Reference2[1][0], "?" + self.top)
        self.assertIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getStatusString(), endsWith("second", self.top, "Body"))

    def test_a_missing_vertex_is_the_second_sides_error(self):
        self.body.Label = " Body -"
        self.joint.Reference2 = (self.body, [self.top, "?" + self.corner])
        self.joint.touch()
        self.doc.recompute()
        self.assertIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getStatusString(), endsWith("second", self.corner, "Body"))

    def test_a_missing_vertex_is_the_first_sides_error(self):
        self.joint.Reference1 = (self.base, ["Face6", "?Vertex8"])
        self.joint.touch()
        self.doc.recompute()
        self.assertIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getStatusString(), endsWith("first", "Vertex8", "Base"))

    def test_both_elements_missing_are_named(self):
        self.joint.Reference2 = (self.body, ["?" + self.top, "?" + self.corner])
        self.joint.touch()
        self.doc.recompute()
        self.assertEqual(
            self.joint.getStatusString(),
            endsWith("second", "%s and %s" % (self.top, self.corner), "Body"),
        )

    def test_a_side_with_no_elements_is_skipped_quietly(self):
        # A side holding its part but no element yet is no broken one: the
        # joint is recomputed without an error, as before register 454
        self.joint.Reference1 = (self.base, [])
        self.joint.touch()
        self.doc.recompute()
        self.assertNotIn("Invalid", self.joint.State)
        self.assertEqual(self.joint.getStatusString(), "Valid")

    def test_isRefValid_takes_an_empty_element_list(self):
        # None asked for and none marked missing: valid; one asked for: not
        body = self.body
        self.assertTrue(UtilsAssembly.isRefValid([body, []], 0))
        self.assertFalse(UtilsAssembly.isRefValid([body, []], 1))
        self.assertTrue(UtilsAssembly.isJointRefValid([body, []], 0))
        self.assertFalse(UtilsAssembly.isJointRefValid([body, []], 2))

    def test_isJointRefValid_checks_every_element(self):
        body, top, corner = self.body, self.top, self.corner
        self.assertTrue(UtilsAssembly.isJointRefValid([body, [top, corner]], 2))
        self.assertFalse(UtilsAssembly.isJointRefValid([body, ["?" + top, corner]], 2))
        self.assertFalse(UtilsAssembly.isJointRefValid([body, [top, "?" + corner]], 2))
        self.assertFalse(UtilsAssembly.isJointRefValid([body, [top, "Box.?" + corner]], 1))
        # findPlacement does not raise on it: no placement from a missing vertex
        UtilsAssembly.findPlacement([body, [top, "?" + corner]])

    def test_an_exploded_step_keeps_its_old_check(self):
        # A step with one part's element missing still moves its other
        # parts: only a missing first element stops it, as before
        body, top = self.body, self.top
        self.assertTrue(UtilsAssembly.isRefValid([body, [top, "?Vertex99"]], 1))
        self.assertFalse(UtilsAssembly.isRefValid([body, ["?" + top, "Vertex1"]], 1))
        asm = self.doc.getObject("Assembly")
        step = asm.newObject("Assembly::ExplodedViewStepPython", "Move")
        CommandCreateView.ExplodedViewStep(step, 0)
        step.References = [asm, ["Base.", "Body.?Face99"]]
        objs, _refs = CommandCreateView.moveObjectsAndReferences(step)
        self.assertIn(self.base, objs)
