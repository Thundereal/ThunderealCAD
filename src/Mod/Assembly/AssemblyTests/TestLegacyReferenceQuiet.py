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

"""A joint's side with fewer than two names is not broken (register 746).

Upstream's joint fixes the names of its references when a file is opened
(JointObject.migrationScript4: a body's extra feature taken out of a name). It
read both names of a side, the element and the vertex, and warned "has an
invalid 'Reference1' or related attributes. list index out of range" for a
side holding fewer -- a side with no element picked yet, or an element and no
vertex, both of which this fork writes. The Assembly GUI rows printed 8, 2 and
2 of these lines on every run. By register 719's ruling a side with nothing
picked yet is not broken: such a side is fixed as far as it goes, quietly. A
reference that is not a list of names still warns.
"""

import os

import FreeCAD as App

import JointObject

from AssemblyTests.TestJoints import JointTestBase

from TempFolders import TempFolders

_temp = TempFolders("fc-asmtest-")
tearDownModule = _temp.remove

INVALID = "has an invalid"


class _StandIn:
    """What migrationScript4 reads of a joint, with a reference no property holds"""

    def __init__(self, ref):
        self.Name = "StandIn"
        self.Label = "StandIn"
        self.InList = []
        self.Reference1 = ref
        self.Reference2 = None


class TestLegacyReferenceQuiet(JointTestBase):
    def setUp(self):
        super().setUp()
        self.heard = []

        def observer(notifier, message, level):
            if INVALID in message:
                self.heard.append(message.strip())

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._convert = self.params.GetBool("ConvertJointsOnOpen", True)

    def tearDown(self):
        self.params.SetBool("ConvertJointsOnOpen", self._convert)
        super().tearDown()

    def pythonJoint(self, ref1, ref2):
        """Upstream's joint, its sides set as they are stored"""
        j = self.jointgroup.newObject("App::FeaturePython", "Fixed")
        JointObject.Joint(j, JointObject.JointTypes.index("Fixed"))
        j.Reference1 = ref1
        j.Reference2 = ref2
        return j

    def flush(self):
        # a console observer hears on the main thread's next round
        App.Console.PrintLog("")

    def testShortSidesAreQuiet(self):
        """A side with one name, and one with none: no warning, nothing changed"""
        a = self.box("A")
        b = self.box("B")
        j = self.pythonJoint((a, ["Face1"]), (b, []))
        del self.heard[:]
        j.Proxy.migrationScript4(j)
        self.flush()
        self.assertEqual(self.heard, [])
        self.assertEqual(j.Reference1, (a, ["Face1"]))
        self.assertEqual(j.Reference2, (b, []))

    def testShortSidesAreQuietThroughAReopen(self):
        """The same sides, saved and opened again as upstream's joint"""
        a = self.box("A")
        b = self.box("B")
        self.pythonJoint((a, ["Face1"]), (b, []))
        self.params.SetBool("ConvertJointsOnOpen", False)
        path = os.path.join(_temp.mkdtemp(), "Quiet.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        del self.heard[:]
        self.doc = App.openDocument(path)
        self.flush()
        self.assertEqual(self.heard, [])
        joint = [o for o in self.doc.Objects if o.Name.startswith("Fixed")][0]
        self.assertEqual(joint.Reference1[1], ["Face1"])

    def testOneNameIsStillFixed(self):
        """A side of one name still has a body's extra feature taken out of it"""
        body = self.assembly.newObject("PartDesign::Body", "Body")
        feature = body.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        b = self.box("B")
        sub = "%s.%s.Face1" % (body.Name, feature.Name)
        j = self.pythonJoint((self.assembly, [sub]), (b, ["Face1"]))
        del self.heard[:]
        j.Proxy.migrationScript4(j)
        self.flush()
        self.assertEqual(self.heard, [])
        self.assertEqual(j.Reference1[1], ["%s.Face1" % body.Name])

    def testAMalformedReferenceStillWarns(self):
        """Names that are not a list of names: warned, as before"""
        a = self.box("A")
        standIn = _StandIn((a, None))
        del self.heard[:]
        JointObject.Joint.migrationScript4(None, standIn)
        self.flush()
        self.assertEqual(len(self.heard), 1, self.heard)
        self.assertIn("'Reference1'", self.heard[0])
