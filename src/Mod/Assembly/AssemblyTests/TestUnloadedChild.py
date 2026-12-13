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

"""A joint on a child assembly that is not loaded.

docs/AssemblyObjectModel.md sec 4.4. The element binding keeps its copy and
says it is unresolved, not broken; the link to the child is still a
component, and the joint is solved on the frame it last had relative to it.
The child closing and coming back is followed.
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD as App

import JointObject

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-asmtest-")
tearDownModule = _temp.remove


def plc(x=0, y=0, z=0):
    return App.Placement(App.Vector(x, y, z), App.Rotation())


class TestUnloadedChild(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        self.tmp = _temp.mkdtemp(prefix="asmunloaded")
        self.childPath = os.path.join(self.tmp, "UnloadedChild.FCStd")
        self.parentPath = os.path.join(self.tmp, "UnloadedParent.FCStd")
        self.build()

    def tearDown(self):
        self.params.SetBool("SolveInJointCreation", self._solveInCreation)
        for name in list(App.listDocuments()):
            if name.startswith("Unloaded"):
                App.closeDocument(name)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def grounded(self, assembly, obj):
        joints = assembly.getGroup("Joints", True)
        ground = joints.newObject("Assembly::GroundedJointPython", "GroundedJoint")
        JointObject.GroundedJoint(ground, obj)

    def build(self):
        """A child assembly with a box, and a parent whose assembly links to
        it, with a joint between the child's top face and a grounded base;
        solved, saved and closed"""
        child = App.newDocument("UnloadedChild")
        sub = child.addObject("Assembly::AssemblyObject", "Sub")
        box = sub.newObject("Part::Box", "Box")
        self.grounded(sub, box)
        child.recompute()
        child.saveAs(self.childPath)

        parent = App.newDocument("UnloadedParent")
        top = parent.addObject("Assembly::AssemblyObject", "Top")
        base = top.newObject("Part::Box", "Base")
        self.grounded(top, base)
        link = top.newObject("App::Link", "SubLink")
        link.LinkedObject = sub
        link.Placement = plc(50, 0, 0)
        parent.recompute()
        top.makeJoint("Fixed", (link, "Box.Face5"), (base, "Face6"))
        parent.recompute()
        self.assertEqual(top.solve(), 0)
        parent.recompute()
        self.solved = link.Placement
        child.save()
        parent.saveAs(self.parentPath)
        App.closeDocument(parent.Name)
        App.closeDocument(child.Name)

    def openParent(self):
        parent = App.openDocument(self.parentPath)
        return parent, parent.getObject("Top"), parent.getObject("SubLink")

    def childLink(self, parent, link):
        """The element binding on the child's element"""
        links = [
            o
            for o in parent.Objects
            if o.isDerivedFrom("Part::ElementBinding") and o.Element[0] == link
        ]
        self.assertEqual(len(links), 1)
        return links[0]

    def assertSolvesBack(self, parent, top, link):
        link.Placement = plc(80, 30, 0)
        parent.recompute()
        self.assertEqual(top.solve(), 0)
        self.assertTrue(link.Placement.isSame(self.solved, 1e-6), link.Placement)

    def testAJointSolvesOnAChildThatIsMissing(self):
        os.rename(self.childPath, self.childPath + ".moved")
        parent, top, link = self.openParent()
        self.assertIsNone(link.LinkedObject)
        binding = self.childLink(parent, link)
        self.assertTrue(binding.Unresolved)
        self.assertFalse(binding.Shape.isNull())
        self.assertNotIn("Invalid", binding.State)
        # Recomputed, it keeps the copy and is no error
        binding.touch()
        parent.recompute()
        self.assertTrue(binding.Unresolved)
        self.assertFalse(binding.Shape.isNull())
        self.assertNotIn("Invalid", binding.State)
        self.assertNotIn("Error", binding.State)
        self.assertSolvesBack(parent, top, link)

    def testTheChildClosingAndComingBackIsFollowed(self):
        parent, top, link = self.openParent()
        self.assertIsNotNone(link.LinkedObject)
        binding = self.childLink(parent, link)
        self.assertFalse(binding.Unresolved)
        App.closeDocument("UnloadedChild")
        self.assertIsNone(link.LinkedObject)
        self.assertTrue(binding.Unresolved)
        self.assertSolvesBack(parent, top, link)
        App.openDocument(self.childPath)
        self.assertIsNotNone(link.LinkedObject)
        self.assertFalse(binding.Unresolved)
        parent.recompute()
        self.assertFalse(binding.Unresolved)
        self.assertSolvesBack(parent, top, link)

    def testAnElementNotThereIsStillAnError(self):
        parent, top, link = self.openParent()
        binding = self.childLink(parent, link)
        binding.Element = (link, "$$Elements.$NoSuchElement.")
        parent.recompute()
        self.assertFalse(binding.Unresolved)
        self.assertIn("Invalid", binding.State)

    def testABrokenReferenceIsAnErrorNotTheCopy(self):
        # The child loaded, its element's target names a face that is not
        # there, and no face has the geometry it had either (a name alone is
        # found again by the copy's exact geometry): the element is in error,
        # and that is the only error -- a recompute does not execute what
        # depends on an object in error, so the binding and the joint are
        # left as they were, the component where it was (notes' ruling,
        # 2026-12-13). Recomputed by itself, the binding says the element it
        # binds is in error: its copy serves a component not loaded, never a
        # broken reference (the user, 2026-12-13)
        parent, top, link = self.openParent()
        child = App.getDocument("UnloadedChild")
        sub = child.getObject("Sub")
        self.assertEqual(len(sub.Elements.Group), 1)
        element = sub.Elements.Group[0]
        box = child.getObject("Box")
        element.Target = (box, ["Face99"])
        box.Length, box.Width, box.Height = box.Length + 3, box.Width + 4, box.Height + 5
        child.recompute()
        self.assertIn("Invalid", element.State)
        self.assertIn("missing", element.getStatusString())
        binding = self.childLink(parent, link)
        joints = [
            o
            for o in parent.Objects
            if o.isDerivedFrom("Assembly::Joint") and not o.Name.startswith("GroundedJoint")
        ]
        self.assertEqual(len(joints), 1)
        joint = joints[0]
        where = App.Placement(link.Placement)
        for obj in (binding, joint):
            obj.touch()
        parent.recompute()
        self.assertFalse(binding.Unresolved)
        for obj in (binding, joint):
            self.assertIn("Touched", obj.State)
            self.assertNotIn("Invalid", obj.State)
        self.assertTrue(link.Placement.isSame(where, 1e-9))
        binding.recompute()
        self.assertIn("Invalid", binding.State)
        why = binding.getStatusString()
        self.assertIn('The element it binds, "%s", is in error' % element.Label, why)
        self.assertIn("missing", why)


if __name__ == "__main__":
    unittest.main()
