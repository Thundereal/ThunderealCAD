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
element of a reference -- the element and its vertex -- is checked for the
missing marker, not only the first.
"""

import unittest

import FreeCAD as App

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
        edge = next(
            "Edge%d" % (i + 1)
            for i, e in enumerate(self.box.Shape.Edges)
            if all(abs(v.Point.x - 10) < 1e-9 and abs(v.Point.y - 10) < 1e-9 for v in e.Vertexes)
        )
        chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (self.box, [edge])
        chamfer.Size = 2
        self.doc.recompute()
        self.assertIn("?" + self.corner, self.joint.Reference2[1])
        self.assertIn("Invalid", self.joint.State)
        status = self.joint.getStatusString()
        self.assertTrue(status.startswith("The second side's reference, "), status)
        self.assertIn(self.corner, status)
        self.assertIn(' of "Body", is missing. ', status)
        self.assertTrue(status.endswith("Edit the joint and pick that side again"), status)
        self.assertNotIn("Reference2", status)
        self.assertNotIn("?", status)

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

    def test_isRefValid_checks_every_element(self):
        body, top, corner = self.body, self.top, self.corner
        self.assertTrue(UtilsAssembly.isRefValid([body, [top, corner]], 2))
        self.assertFalse(UtilsAssembly.isRefValid([body, ["?" + top, corner]], 2))
        self.assertFalse(UtilsAssembly.isRefValid([body, [top, "?" + corner]], 2))
        self.assertFalse(UtilsAssembly.isRefValid([body, [top, "Box.?" + corner]], 1))
        # findPlacement does not raise on it: no placement from a missing vertex
        UtilsAssembly.findPlacement([body, [top, "?" + corner]])
