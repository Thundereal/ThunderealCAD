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

"""A part moved in its own file, with an assembly that links it open beside.

Register 1033, follow-up. An assembly hears every placement written in the
program, to know that its joints' frames are drawn where a part no longer
is. For a placement written in ANOTHER file it has to ask whether the
object is one of its own, and the answer is a walk up from the object
through everything that links it. Asked at every write, a part dragged in
its own file paid that walk at every move: 92 us a write with 1,000 links
to it in the assembly, against 8 without.

Claimed here: once the frames are known to be stale, the assembly does not
ask again until they were drawn; and a write of an object that is not the
assembly's makes nothing stale.
"""

import os
import unittest

import FreeCAD as App

import AssemblyApp
import JointObject

from TempFolders import TempFolders

_temp = TempFolders("fc-asmtest-")
tearDownModule = _temp.remove


def plc(x=0, y=0, z=0):
    return App.Placement(App.Vector(x, y, z), App.Rotation())


class TestFramesStale(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        folder = _temp.mkdtemp(prefix="asmstale")
        self.lib = App.newDocument("StaleLib")
        self.part = self.lib.addObject("Part::Box", "Part")
        self.other = self.lib.addObject("Part::Box", "Other")
        self.lib.recompute()
        self.lib.saveAs(os.path.join(folder, "StaleLib.FCStd"))
        self.doc = App.newDocument("StaleMain")
        self.assembly = self.doc.addObject("Assembly::AssemblyObject", "Assembly")
        base = self.assembly.newObject("Part::Box", "Base")
        joints = self.assembly.getGroup("Joints", True)
        ground = joints.newObject("Assembly::GroundedJointPython", "GroundedJoint")
        JointObject.GroundedJoint(ground, base)
        self.links = []
        for i in range(20):
            link = self.assembly.newObject("App::Link", "Link%d" % i)
            link.LinkedObject = self.part
            link.Placement = plc(20 * (i + 1), 0, 0)
            self.links.append(link)
        self.doc.recompute()
        self.doc.saveAs(os.path.join(folder, "StaleMain.FCStd"))

    def tearDown(self):
        self.params.SetBool("SolveInJointCreation", self._solveInCreation)
        for name in ("StaleMain", "StaleLib"):
            if name in App.listDocuments():
                App.closeDocument(name)

    def asked(self):
        count = getattr(AssemblyApp, "_staleQuestions", None)
        self.assertIsNotNone(count, "nothing counts what the assembly asks")
        return count()

    def drawn(self):
        """The frames drawn where the parts are: a solve does it"""
        self.assembly.solve()

    def testAPartDraggedInItsOwnFile(self):
        self.drawn()
        before = self.asked()
        for i in range(200):
            self.part.Placement = plc(0, 0, 0.1 * (i + 1))
        with self.subTest(claim="200 moves of the part: asked once whose it is"):
            self.assertEqual(self.asked() - before, 1)
        self.drawn()
        before = self.asked()
        self.part.Placement = plc(0, 0, 50)
        self.part.Placement = plc(0, 0, 51)
        with self.subTest(claim="the frames drawn since: asked again, once"):
            self.assertEqual(self.asked() - before, 1)

    def testAnObjectTheAssemblyDoesNotLink(self):
        self.drawn()
        before = self.asked()
        for i in range(5):
            self.other.Placement = plc(0, 0, 0.1 * (i + 1))
        with self.subTest(claim="not the assembly's: asked each time, nothing stale"):
            self.assertEqual(self.asked() - before, 5)
        self.part.Placement = plc(0, 0, 60)
        with self.subTest(claim="and the part's move after it is asked about"):
            self.assertEqual(self.asked() - before, 6)
