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

"""An older step of an assembly undone after one of its parts changed in the
part's own file.

Register 1088. An assembly of 60 parts linked from 12 other files, one
grounded, two joined. One part is changed in its file and the assembly
updated; then an older step of the assembly's own is undone. What the
assembly keeps of that part comes back as it was made of the part as it was,
and the rows say it was clean.

Claimed here: of the 60 links none waits but the one of the part that
changed; the joint on it, which names the link and nothing of the other file,
is made again of the part as it stands; and an undo with no part changed
makes nothing wait.
"""

import os
import unittest

import FreeCAD as App
import Part

import JointObject

from TempFolders import TempFolders

_temp = TempFolders("fc-asmtest-")
tearDownModule = _temp.remove

FILES = 12
EACH = 5


def plc(x=0, y=0, z=0):
    return App.Placement(App.Vector(x, y, z), App.Rotation())


def top(shape):
    return None if shape.isNull() else round(shape.BoundBox.ZMax, 6)


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


class Made:
    """The objects a recompute ran, by name"""

    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


class TestUndoAcrossFiles(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        kept = getattr(App, "_seenAcrossFiles", None)
        self.statesBefore = kept()["states"] if kept else 0
        folder = _temp.mkdtemp(prefix="asmundo")
        self.libs = []
        self.parts = []
        for f in range(FILES):
            lib = App.newDocument("UndoLib%d" % f)
            lib.UndoMode = 1
            for i in range(EACH):
                self.parts.append(lib.addObject("Part::Box", "P%d" % i))
            lib.recompute()
            lib.saveAs(os.path.join(folder, "UndoLib%d.FCStd" % f))
            self.libs.append(lib)
        self.doc = App.newDocument("UndoMain")
        self.doc.UndoMode = 1
        self.doc.openTransaction("Make")
        self.assembly = self.doc.addObject("Assembly::AssemblyObject", "Assembly")
        self.links = []
        for n, part in enumerate(self.parts):
            link = self.assembly.newObject("App::Link", "L%d" % n)
            link.LinkedObject = part
            link.Placement = plc(30 * (n % 10), 30 * (n // 10), 0)
            self.links.append(link)
        joints = self.assembly.getGroup("Joints", True)
        ground = joints.newObject("Assembly::GroundedJointPython", "GroundedJoint")
        JointObject.GroundedJoint(ground, self.links[0])
        self.assembly.makeJoint("Fixed", (self.links[11], "Face2"), (self.links[12], "Face1"))
        self.joint = [o for o in joints.Group if o is not ground][-1]
        self.own = self.doc.addObject("Part::Box", "Own")
        self.doc.commitTransaction()
        self.doc.recompute()
        self.doc.saveAs(os.path.join(folder, "UndoMain.FCStd"))
        self.made = Made()
        App.addDocumentObserver(self.made)
        self.addCleanup(App.removeDocumentObserver, self.made)

    def tearDown(self):
        self.params.SetBool("SolveInJointCreation", self._solveInCreation)
        for name in list(App.listDocuments()):
            if name.startswith("Undo"):
                App.closeDocument(name)

    def older(self):
        self.doc.openTransaction("Older")
        self.own.Height = 20
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assertEqual(touched(self.doc), [])

    def back(self):
        count = 0
        while self.own.Height.Value != 10.0 and count < 4:
            self.doc.undo()
            count += 1
        self.assertEqual(self.own.Height.Value, 10.0, "the older step is not taken back")

    def change(self, part, height):
        lib = part.Document
        lib.openTransaction("Change")
        part.Height = height
        lib.commitTransaction()
        lib.recompute()

    def kept(self):
        """What the joint keeps of the two parts: where it sits on each"""
        return [
            tuple(round(v, 6) for v in p.Base) + tuple(round(v, 6) for v in p.Rotation.Q)
            for p in (self.joint.Placement1, self.joint.Placement2)
        ]

    def testOnePartOfSixtyChanged(self):
        self.older()
        before = self.kept()
        part = self.parts[12]  # the joined one
        reader = self.links[12]
        self.change(part, 30)
        self.doc.recompute()
        self.assertEqual(touched(self.doc), [])
        self.assertEqual(top(Part.getShape(reader)), 30.0)
        want = self.kept()
        self.assertNotEqual(want, before, "the joint keeps nothing of the part's height")
        self.back()
        waiting = touched(self.doc)
        with self.subTest(claim="the joint on the part that changed waits"):
            self.assertIn(self.joint.Name, waiting)
        with self.subTest(claim="of the 60 links none but that part's"):
            self.assertEqual([n for n in waiting if n.startswith("L") and n != reader.Name], [])
        del self.made.names[:]
        self.doc.recompute()
        with self.subTest(claim="the joint is made of the part as it stands"):
            self.assertEqual(self.kept(), want)
        with self.subTest(claim="no link ran but that part's"):
            self.assertEqual(
                [n for n in self.made.names if n.startswith("L") and n != reader.Name], []
            )
        with self.subTest(claim="the assembly is solved once at most"):
            self.assertLessEqual(self.made.names.count(self.assembly.Name), 1)
        with self.subTest(claim="nothing is left waiting, the part read as it stands"):
            self.assertEqual(touched(self.doc), [])
            self.assertEqual(top(Part.getShape(reader)), 30.0)

    def testAnOlderStepThatSetOnlyAJoint(self):
        """The older step sets a joint and nothing else. The joint names two
        links of its own file and nothing of another; what it keeps of the
        part is where it sits on the part's face, half the part's height up"""
        joint = self.joint
        part = self.parts[12]
        self.assertEqual(round(joint.Placement2.Base.z, 6), 5.0)
        self.doc.openTransaction("Joint")
        joint.Distance = 2
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assertEqual(touched(self.doc), [])
        self.change(part, 30)
        self.doc.recompute()
        self.assertEqual(touched(self.doc), [])
        self.assertEqual(round(joint.Placement2.Base.z, 6), 15.0)
        count = 0
        while joint.Distance.Value != 0.0 and count < 4:
            self.doc.undo()
            count += 1
        self.assertEqual(joint.Distance.Value, 0.0, "the older step is not taken back")
        waiting = touched(self.doc)
        with self.subTest(claim="the joint waits"):
            self.assertIn(joint.Name, waiting)
        with self.subTest(claim="what reads neither the part nor the joint does not"):
            others = [o.Name for o in self.links if o not in (self.links[11], self.links[12])]
            others += ["Own", "GroundedJoint"]
            self.assertEqual([n for n in others if n in waiting], [])
        self.doc.recompute()
        with self.subTest(claim="after the recompute it sits where the part is now"):
            self.assertEqual(round(joint.Placement2.Base.z, 6), 15.0)
        with self.subTest(claim="nothing is left waiting"):
            self.assertEqual(touched(self.doc), [])

    def testALongSessionKeepsOneRecord(self):
        """500 steps of the assembly's own with its 60 parts standing still:
        one record, not 500. And 100 times a step undone and another made in
        its place: the states no step leads to any more are forgotten (the
        store runs at most 16 behind)"""
        kept = getattr(App, "_seenAcrossFiles", None)
        self.assertIsNotNone(kept, "nothing is kept of what the readers read, by the state")
        before = kept()
        mine = before["states"] - self.statesBefore
        for i in range(500):
            self.doc.openTransaction("Step")
            self.own.Height = 20 + i
            self.doc.commitTransaction()
            self.doc.recompute()
        now = kept()
        with self.subTest(claim="500 steps: no record made"):
            self.assertEqual(now["made"] - before["made"], 0)
        with self.subTest(claim="the states share the one record of the 60 parts"):
            self.assertEqual(
                (now["records"], now["objects"]), (before["records"], before["objects"])
            )
            self.assertGreaterEqual(before["objects"], len(self.parts))
        for i in range(100):
            self.doc.undo()
            self.doc.openTransaction("Other")
            self.own.Height = 1000 + i
            self.doc.commitTransaction()
            self.doc.recompute()
        after = kept()
        steps = len(self.doc.UndoNames) + len(self.doc.RedoNames)
        with self.subTest(claim="a state no step leads to any more is forgotten"):
            # without those the tests before this one left behind
            self.assertLessEqual(after["states"] - self.statesBefore, 2 * steps + 17)
            self.assertLessEqual(after["states"] - now["states"], 16)
        with self.subTest(claim="still the one record"):
            self.assertEqual(after["records"], before["records"])
        name = self.doc.Name
        App.closeDocument(name)
        with self.subTest(claim="all of it gone with the document"):
            self.assertEqual(kept()["states"], before["states"] - mine)

    def testNoPartChanged(self):
        self.older()
        self.back()
        with self.subTest(claim="nothing waits"):
            self.assertEqual(touched(self.doc), [])
        del self.made.names[:]
        self.doc.recompute()
        with self.subTest(claim="nothing runs"):
            self.assertEqual(self.made.names, [])
