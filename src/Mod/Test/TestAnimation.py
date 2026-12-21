# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# ***************************************************************************

"""App::Animation, headless (docs/Animation.md sections 3 to 5, phase 2)."""

import math
import os
import shutil
import sys
import tempfile
import unittest

import FreeCAD as App

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove


class TestAnimation(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("TestAnimation")
        self.doc.UndoMode = 1
        obj = self.doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyFloat", "F")
        obj.addProperty("App::PropertyLength", "L")
        obj.addProperty("App::PropertyBool", "B")
        obj.addProperty("App::PropertyInteger", "I")
        obj.addProperty("App::PropertyPlacement", "P")
        obj.addProperty("App::PropertyFloat", "G")
        obj.F = 1.0
        obj.L = 4.0
        obj.I = 3
        self.obj = obj
        self.anim = self.doc.addObject("App::Animation", "Anim")
        self.doc.recompute()
        self.files = []

    def tearDown(self):
        App.closeDocument(self.doc.Name)
        for f in self.files:
            try:
                os.remove(f)
            except OSError:
                pass

    def tempFile(self):
        # A name in a folder of its own, no file there yet: saved over the
        # empty file mkstemp() made, the save kept that as a backup beside it,
        # tmpXXXX.<stamp>.FCBak, which nothing removed (the temp census,
        # 2026-11-28)
        name = os.path.join(_temp.mkdtemp(), "anim.FCStd")
        self.files.append(name)
        return name

    def reopen(self):
        name = self.tempFile()
        self.doc.saveAs(name)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(name)
        self.obj = self.doc.getObject("Obj")
        self.anim = self.doc.getObject("Anim")

    # -- evaluation --------------------------------------------------------

    def testLinearFloat(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 2.0, 10.0)
        self.anim.Time = 1.0
        self.assertTrue(self.anim.Active)
        self.assertAlmostEqual(self.obj.F, 5.0)
        self.anim.Time = 3.0
        self.assertAlmostEqual(self.obj.F, 10.0)  # Constant after the last key
        self.anim.stop()
        self.assertFalse(self.anim.Active)
        self.assertAlmostEqual(self.obj.F, 1.0)  # the rest value

    def testKeyTheCurrentValue(self):
        self.anim.addKey("Obj.L", 0.0)
        self.obj.L = 8.0
        self.anim.addKey("Obj.L", 1.0)
        self.assertEqual([k[0] for k in self.anim.keys("Obj.L")], [0.0, 1.0])
        self.assertAlmostEqual(self.anim.value("Obj.L", 0.5).Value, 6.0)
        self.anim.addKey("Obj.L", 0.5, "1 cm")
        self.assertAlmostEqual(self.anim.value("Obj.L", 0.5).Value, 10.0)

    def testValueWritesNothing(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 2.0)
        self.assertAlmostEqual(self.anim.value("Obj.F", 0.5), 1.0)
        self.assertAlmostEqual(self.obj.F, 1.0)
        self.assertFalse(self.anim.Active)

    def testIntegerRounds(self):
        self.anim.addKey("Obj.I", 0.0, 0)
        self.anim.addKey("Obj.I", 1.0, 3)
        self.anim.Time = 0.5
        self.assertEqual(self.obj.I, 2)

    def testPythonInterpolation(self):
        # The span's progress u eased by an expression of it
        self.anim.addKey("Obj.F", 0.0, 0.0, python="u * u")
        self.anim.addKey("Obj.F", 2.0, 10.0)
        self.assertEqual(self.anim.keys("Obj.F")[0][2], "Python")
        self.assertEqual(self.anim.track("Obj.F")["Keys"][0]["Python"], "u * u")
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.F, 2.5)
        self.anim.Time = 1.5
        self.assertAlmostEqual(self.obj.F, 5.625)
        # setInterp, and an expression that calls a function
        self.anim.setInterp("Obj.F", 0.0, "Python", python="1 - (1 - u) ** 3")
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.F, 8.75)
        # Saved and read back
        self.anim.stop()
        self.reopen()
        self.assertEqual(self.anim.track("Obj.F")["Keys"][0]["Python"], "1 - (1 - u) ** 3")
        # The Time it was saved at: shown again by activating, not by setting it
        self.assertAlmostEqual(self.anim.Time.Value, 1.0)
        self.anim.activate()
        self.assertAlmostEqual(self.obj.F, 8.75)

    def testPythonInterpolationThatFailsIsLinear(self):
        self.anim.addKey("Obj.F", 0.0, 0.0, python="no_such_name(u)")
        self.anim.addKey("Obj.F", 2.0, 10.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 2.5)
        # And one with nothing to evaluate is refused
        with self.assertRaises(ValueError):
            self.anim.addKey("Obj.F", 1.0, 3.0, interp="Python")
        with self.assertRaises(ValueError):
            self.anim.setInterp("Obj.F", 0.0, "Python")

    def bezierThree(self):
        """Three Bezier keys on Obj.F: 0 at 0 s, 10 at 1 s, 4 at 3 s"""
        for t, v in ((0.0, 0.0), (1.0, 10.0), (3.0, 4.0)):
            self.anim.addKey("Obj.F", t, v, interp="Bezier")

    def slopes(self, t, h=1e-4):
        """The curve's slope just before and just after t"""
        f = lambda x: self.anim.value("Obj.F", x)
        return (f(t) - f(t - h)) / h, (f(t + h) - f(t)) / h

    def testHandlesAreTheCurves(self):
        self.bezierThree()
        left, right = self.anim.handles("Obj.F", 1.0)
        # Auto clamped at a peak: flat, a third of each span long
        self.assertEqual((left[0], right[0]), ("AutoClamped", "AutoClamped"))
        self.assertAlmostEqual(left[1], -1.0 / 3)
        self.assertAlmostEqual(right[1], 2.0 / 3)
        self.assertAlmostEqual(left[2][0], 0.0)
        self.assertAlmostEqual(right[2][0], 0.0)
        with self.assertRaises(IndexError):
            self.anim.handles("Obj.F", 2.0)

    def testAnAlignedHandleTurnsTheOtherOntoItsLine(self):
        self.bezierThree()
        # The left handle given, rising: the right, computed, becomes
        # Aligned and follows, its own reach kept
        self.anim.setHandles("Obj.F", 1.0, left=("Aligned", -0.25, -1.0))
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertEqual((left[0], right[0]), ("Aligned", "Aligned"))
        self.assertAlmostEqual(left[1], -0.25)
        self.assertAlmostEqual(left[2][0], -1.0)
        self.assertAlmostEqual(right[1], 2.0 / 3)
        self.assertAlmostEqual(right[2][0] / right[1], left[2][0] / left[1])
        # So the curve goes through the key smoothly, at that slope
        before, after = self.slopes(1.0)
        self.assertAlmostEqual(before, 4.0, delta=0.05)
        self.assertAlmostEqual(after, 4.0, delta=0.05)
        # And the right given: the left follows it now
        self.anim.setHandles("Obj.F", 1.0, right=("Aligned", 0.5, -1.0))
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertAlmostEqual(left[1], -0.25)
        self.assertAlmostEqual(left[2][0], 0.5)
        before, after = self.slopes(1.0)
        self.assertAlmostEqual(before, after, delta=0.05)
        # Kept through a save
        self.reopen()
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertEqual((left[0], right[0]), ("Aligned", "Aligned"))
        self.assertAlmostEqual(left[2][0], 0.5)
        self.assertAlmostEqual(right[2][0], -1.0)

    def testAFreeHandleIsOnItsOwn(self):
        self.bezierThree()
        self.anim.setHandles("Obj.F", 1.0, left=("Free", -0.25, -1.0))
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertEqual((left[0], right[0]), ("Free", "AutoClamped"))
        self.assertAlmostEqual(right[2][0], 0.0)
        before, after = self.slopes(1.0)
        self.assertAlmostEqual(before, 4.0, delta=0.05)
        self.assertAlmostEqual(after, 0.0, delta=0.05)

    def testAnAlignedHandleOppositeAComputedOneFollowsIt(self):
        self.bezierThree()
        # Both given: the left Aligned, the right Vector -- the left lies on
        # the right's line, pointing away from the key at 3 s
        self.anim.setHandles("Obj.F", 1.0, left=("Aligned", -0.25, 5.0), right="Vector")
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertEqual((left[0], right[0]), ("Aligned", "Vector"))
        self.assertAlmostEqual(right[2][0], (4.0 - 10.0) / 3)
        self.assertAlmostEqual(left[2][0] / left[1], right[2][0] / right[1])
        before, after = self.slopes(1.0)
        self.assertAlmostEqual(before, after, delta=0.05)

    def testAHandleTypeByNameStartsWhereTheCurveIs(self):
        self.bezierThree()
        was = [self.anim.value("Obj.F", t / 10.0) for t in range(31)]
        self.anim.setHandles("Obj.F", 1.0, left="Free", right="Free")
        left, right = self.anim.handles("Obj.F", 1.0)
        self.assertEqual((left[0], right[0]), ("Free", "Free"))
        now = [self.anim.value("Obj.F", t / 10.0) for t in range(31)]
        for a, b in zip(was, now):
            self.assertAlmostEqual(a, b)
        with self.assertRaises(ValueError):
            self.anim.setHandles("Obj.F", 1.0, left=("Free", -0.2, (1.0, 2.0)))
        with self.assertRaises(Exception):
            self.anim.setHandles("Obj.F", 1.0, left="Sideways")

    def testEasing(self):
        self.anim.addKey("Obj.F", 0.0, 0.0, easing=("Quad", "In"))
        self.anim.addKey("Obj.F", 1.0, 1.0)
        self.assertEqual(self.anim.track("Obj.F")["Keys"][0]["Interp"], "Easing")
        self.assertAlmostEqual(self.anim.value("Obj.F", 0.5), 0.25)
        self.anim.setInterp("Obj.F", 0.0, "Constant")
        self.assertAlmostEqual(self.anim.value("Obj.F", 0.5), 0.0)

    def testStepped(self):
        self.anim.addKey("Obj.B", 0.0, True)
        self.anim.addKey("Obj.B", 1.0, False)
        self.assertTrue(self.anim.track("Obj.B")["Stepped"])
        self.anim.Time = 1.5
        self.assertFalse(self.obj.B)
        self.anim.Time = 0.5
        self.assertTrue(self.obj.B)
        self.anim.stop()
        self.assertFalse(self.obj.B)

    def testExtrapolation(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 1.0)
        self.anim.setTrack("Obj.F", extrapolation=("Constant", "Cycle"))
        self.assertAlmostEqual(self.anim.value("Obj.F", 1.25), 0.25)
        self.anim.setTrack("Obj.F", extrapolation="Linear")
        self.assertAlmostEqual(self.anim.value("Obj.F", 3.0), 3.0)
        self.assertAlmostEqual(self.anim.value("Obj.F", -1.0), -1.0)

    def testPlacementWholeAndPart(self):
        rot = App.Rotation(App.Vector(0, 0, 1), 90)
        self.anim.addKey("Obj.P", 0.0, App.Placement(App.Vector(0, 0, 0), App.Rotation()))
        self.anim.addKey("Obj.P", 2.0, App.Placement(App.Vector(10, 0, 0), rot))
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.P.Base.x, 5.0)
        self.assertAlmostEqual(self.obj.P.Rotation.Angle, math.radians(45))
        # A part applied after the whole
        self.anim.addKey("Obj.P.Base.z", 0.0, 0.0)
        self.anim.addKey("Obj.P.Base.z", 2.0, 20.0)
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.P.Base.x, 5.0)
        self.assertAlmostEqual(self.obj.P.Base.z, 10.0)
        self.anim.stop()
        self.assertTrue(self.obj.P.isSame(App.Placement()))

    def testAnglePart(self):
        self.anim.addKey("Obj.P.Rotation.Angle", 0.0, 0.0)
        self.anim.addKey("Obj.P.Rotation.Angle", 1.0, 90.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(math.degrees(self.obj.P.Rotation.Angle), 45.0)

    def testTwoTurns(self):
        # An angle part is a scalar: 720 deg is two turns
        self.anim.addKey("Obj.P.Rotation.Angle", 0.0, 0.0)
        self.anim.addKey("Obj.P.Rotation.Angle", 1.0, 720.0)
        self.anim.Time = 0.25
        self.assertAlmostEqual(math.degrees(self.obj.P.Rotation.Angle), 180.0, places=5)

    def testRotationModeConverts(self):
        rot = App.Rotation(App.Vector(0, 0, 1), 60)
        self.anim.addKey("Obj.P", 0.0, App.Placement(App.Vector(), App.Rotation()))
        self.anim.addKey("Obj.P", 1.0, App.Placement(App.Vector(), rot))
        self.anim.setTrack("Obj.P", rotation="Euler")
        self.assertEqual(len(self.anim.track("Obj.P")["Keys"][1]["Numbers"]), 6)
        self.assertTrue(self.anim.value("Obj.P", 1.0).Rotation.isSame(rot, 1e-9))
        self.assertAlmostEqual(math.degrees(self.anim.value("Obj.P", 0.5).Rotation.Angle), 30.0)

    def testFrames(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 1.0)
        self.anim.FrameRate = 4
        self.assertEqual(self.anim.frames(), [0.0, 0.25, 0.5, 0.75, 1.0])

    # -- not an edit -------------------------------------------------------

    def testPlayingMakesNoUndoStep(self):
        self.doc.openTransaction("keys")
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 2.0)
        self.doc.commitTransaction()
        count = self.doc.UndoCount
        for t in (0.1, 0.5, 0.9):
            self.anim.Time = t
        self.anim.stop()
        self.assertEqual(self.doc.UndoCount, count)

    def testUndoOfAnEditOfAShapedPartWhilePlaying(self):
        """A part whose shape follows its placement: an edit of the placement
        while it plays records the design's placement and shape as the values
        before, so its undo puts the design back, not the pose"""
        box = self.doc.addObject("Part::Box", "Box")
        box.Placement = App.Placement(App.Vector(30, 0, 0), App.Rotation())
        self.anim.addKey("Box.Placement", 0.0, App.Placement(App.Vector(30, 0, 0), App.Rotation()))
        self.anim.addKey("Box.Placement", 1.0, App.Placement(App.Vector(30, 0, 20), App.Rotation()))
        self.doc.recompute()
        if self.doc.HasPendingTransaction:
            self.doc.commitTransaction()
        self.anim.Time = 1.0
        self.assertAlmostEqual(box.Placement.Base.z, 20)
        self.doc.openTransaction("move")
        box.Placement = App.Placement(App.Vector(0, 0, 100), App.Rotation())
        self.doc.commitTransaction()
        self.anim.stop()
        self.assertAlmostEqual(box.Placement.Base.z, 100)
        self.doc.undo()
        self.assertTrue(box.Placement.Base.isEqual(App.Vector(30, 0, 0), 1e-9), box.Placement)
        self.assertAlmostEqual(box.Shape.BoundBox.XMin, 30)

    def testUndoKeyEdit(self):
        self.doc.openTransaction("key 1")
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.doc.commitTransaction()
        self.doc.openTransaction("key 2")
        self.anim.addKey("Obj.F", 1.0, 2.0)
        self.doc.commitTransaction()
        self.assertEqual(len(self.anim.keys("Obj.F")), 2)
        self.doc.undo()
        self.assertEqual(len(self.anim.keys("Obj.F")), 1)
        self.doc.redo()
        self.assertEqual(len(self.anim.keys("Obj.F")), 2)

    def testEditWhileActiveIsTheDesign(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 4.0)
        self.anim.Time = 0.5
        self.doc.openTransaction("edit")
        self.obj.F = 7.0
        self.doc.commitTransaction()
        self.anim.Time = 0.75
        self.assertAlmostEqual(self.obj.F, 3.0)
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 7.0)  # the edit, not the pose

    def testUndoWhileActiveActsOnTheDesign(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 4.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 2.0)
        self.doc.openTransaction("edit")
        self.obj.F = 7.0
        self.doc.commitTransaction()
        self.doc.undo()
        # The value before the edit is the rest value, not the pose
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 1.0)
        self.doc.redo()
        self.assertAlmostEqual(self.obj.F, 7.0)

    def testSaveWritesTheRestValues(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 4.0)
        self.anim.Recompute = "Never"
        self.anim.Time = 0.5
        name = self.tempFile()
        self.doc.saveAs(name)
        self.assertAlmostEqual(self.obj.F, 2.0)  # the pose is back after the save
        self.anim.stop()
        self.anim.Active = True  # saved active: evaluates once when opened
        self.doc.save()
        App.closeDocument(self.doc.Name)
        doc = App.openDocument(name)
        try:
            anim = doc.getObject("Anim")
            obj = doc.getObject("Obj")
            self.assertTrue(anim.Active)
            self.assertAlmostEqual(obj.F, 2.0)  # the pose at Time
            anim.stop()
            self.assertAlmostEqual(obj.F, 1.0)  # its rest value: the original 1.0
            anim.Time = 0.0
            self.assertAlmostEqual(obj.F, 0.0)
            anim.stop()
            self.assertAlmostEqual(obj.F, 1.0)
        finally:
            App.closeDocument(doc.Name)
            self.doc = App.newDocument("TestAnimation")

    def testTracksRoundTrip(self):
        self.anim.addKey("Obj.F", 0.0, 0.0, interp="Bezier")
        self.anim.addKey("Obj.F", 1.0, 2.0, easing=("Elastic", "OutIn", 1.5, 0.4, 2.0))
        self.anim.addKey("Obj.F", 3.0, -1.0)
        self.anim.setTrack("Obj.F", label="the float", mute=False,
                           extrapolation=("PingPong", "CycleOffset"))
        self.anim.addKey("Obj.B", 0.5, True)
        self.anim.addKey("Obj.P", 0.0, App.Placement(App.Vector(1, 2, 3), App.Rotation(10, 20, 30)))
        self.anim.setTrack("Obj.P", rotation="Euler")
        self.anim.addKey("Obj.P.Base.z", 2.0, 5.0)
        before = {p: self.anim.track(p) for p in ("Obj.F", "Obj.B", "Obj.P", "Obj.P.Base.z")}
        values = [self.anim.value("Obj.F", t / 10.0) for t in range(-10, 50)]
        self.reopen()
        after = {p: self.anim.track(p) for p in before}
        self.assertEqual(before, after)
        self.assertEqual(values, [self.anim.value("Obj.F", t / 10.0) for t in range(-10, 50)])

    # -- the document ------------------------------------------------------

    def testOneActive(self):
        other = self.doc.addObject("App::Animation", "Anim2")
        self.anim.addKey("Obj.F", 0.0, 5.0)
        other.addKey("Obj.L", 0.0, 9.0)
        # Time is 0 already: an equal write changes nothing, so activate()
        self.anim.activate()
        self.assertTrue(self.anim.Active)
        self.assertAlmostEqual(self.obj.F, 5.0)
        other.activate()
        self.assertFalse(self.anim.Active)
        self.assertAlmostEqual(self.obj.F, 1.0)  # put back by the switch
        self.assertAlmostEqual(self.obj.L.Value, 9.0)

    def testDriver(self):
        self.obj.setExpression("G", "Anim.Time * 2")
        self.doc.recompute()
        self.anim.Time = 3.0
        self.assertAlmostEqual(self.obj.G, 6.0)
        self.anim.Time = 1.5
        self.assertAlmostEqual(self.obj.G, 3.0)

    def testDrivenIsWrittenAndWarned(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.assertEqual(self.anim.state("Obj.F"), "Ok")
        self.obj.setExpression("F", "4")
        self.assertEqual(self.anim.state("Obj.F"), "Driven")

    def testDeletedTargetIsUnresolved(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 4.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 2.0)
        self.doc.openTransaction("delete")
        self.doc.removeObject("Obj")
        self.doc.commitTransaction()
        self.assertEqual(self.anim.state("Obj.F"), "Unresolved")
        self.anim.Time = 0.75  # skipped, not an error
        self.doc.undo()
        obj = self.doc.getObject("Obj")
        self.assertEqual(self.anim.state("Obj.F"), "Ok")
        self.anim.stop()
        self.assertAlmostEqual(obj.F, 1.0)

    def testRemovedPropertyIsUnresolved(self):
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.Time = 0.0
        self.obj.removeProperty("F")
        self.assertEqual(self.anim.state("Obj.F"), "Unresolved")
        self.anim.Time = 0.5
        self.anim.stop()

    def testDeletingTheAnimationPutsTheDesignBack(self):
        self.anim.addKey("Obj.F", 0.0, 3.0)
        self.anim.activate()
        self.assertAlmostEqual(self.obj.F, 3.0)
        self.doc.removeObject("Anim")
        self.assertAlmostEqual(self.obj.F, 1.0)

    # -- making keys -------------------------------------------------------

    def testKeyStateAndKeyNow(self):
        self.assertEqual(self.anim.keyState("Obj.F"), "None")
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 2.0, 4.0)
        self.anim.Time = 1.0
        self.assertEqual(self.anim.keyState("Obj.F"), "Animated")
        self.obj.F = 9.0  # Record off: the design, shown until the next evaluation
        self.assertEqual(self.anim.keyState("Obj.F"), "Changed")
        self.anim.keyNow("Obj.F")
        self.assertEqual(self.anim.keyState("Obj.F"), "Keyed")
        self.assertAlmostEqual(self.anim.value("Obj.F", 1.0), 9.0)
        self.assertEqual(self.anim.nextKeyTime(), 2.0)
        self.assertEqual(self.anim.nextKeyTime(False), 0.0)

    def testKeyNowKeysMovedParts(self):
        self.anim.addKey("Obj.P", 0.0, App.Placement())
        self.anim.addKey("Obj.P.Base.z", 0.0, 0.0)
        self.anim.addKey("Obj.P.Base.z", 2.0, 10.0)
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.P.Base.z, 5.0)
        self.obj.P = App.Placement(App.Vector(3, 0, 20), App.Rotation())
        self.anim.keyNow("Obj.P")
        self.anim.Time = 0.5
        self.anim.Time = 1.0
        # The part keyed with its piece: the pose stays as posed
        self.assertAlmostEqual(self.obj.P.Base.x, 3.0)
        self.assertAlmostEqual(self.obj.P.Base.z, 20.0)

    def testRecord(self):
        self.anim.Recording = True
        self.assertTrue(self.anim.Active)
        self.anim.Time = 0.5  # nothing animated yet
        self.doc.openTransaction("pose 1")
        self.obj.F = 3.0
        self.doc.commitTransaction()
        self.anim.Time = 1.5
        self.doc.openTransaction("pose 2")
        self.obj.F = 6.0
        self.obj.F = 7.0  # a drag: one key, the last value
        self.doc.commitTransaction()
        self.assertEqual([k[0] for k in self.anim.keys("Obj.F")], [0.5, 1.5])
        self.assertAlmostEqual(self.anim.value("Obj.F", 1.5), 7.0)
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.F, 5.0)
        self.anim.Recording = False
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 1.0)  # posing while recording is not the design
        # Skipped: what Record never keys
        self.anim.Exclude = ["Obj.L"]
        self.anim.Recording = True
        self.obj.L = 6.0
        self.obj.Label = "Renamed"
        self.anim.Recording = False
        paths = [t["Path"] for t in self.anim.Tracks]
        self.assertEqual(paths, ["Obj.F"])

    def testRecordUndo(self):
        self.anim.Recording = True
        self.anim.Time = 1.0
        self.doc.openTransaction("pose")
        self.obj.F = 3.0
        self.doc.commitTransaction()
        self.assertEqual(len(self.anim.keys("Obj.F")), 1)
        self.doc.undo()  # the track Record made, its key and the pose: one step
        self.assertEqual(len(self.anim.Tracks), 0)
        self.assertAlmostEqual(self.obj.F, 1.0)

    # -- strips -------------------------------------------------------------

    def strips(self):
        a1 = self.doc.addObject("App::Animation", "A1")
        a1.addKey("Obj.F", 0.0, 0.0)
        a1.addKey("Obj.F", 1.0, 10.0)
        a2 = self.doc.addObject("App::Animation", "A2")
        a2.addKey("Obj.F", 0.0, 10.0)
        a2.addKey("Obj.F", 2.0, 20.0)
        return a1, a2

    def testStripsInSequence(self):
        a1, a2 = self.strips()
        self.anim.addStrip(a1)
        self.anim.addStrip(a2)  # After: when the first ends
        spans = [(s["Begin"], s["End"]) for s in self.anim.strips()]
        self.assertEqual(spans, [(0.0, 1.0), (1.0, 3.0)])
        self.assertEqual(self.anim.frames()[-1], 3.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 5.0)
        self.anim.Time = 1.5
        self.assertAlmostEqual(self.obj.F, 12.5)
        self.anim.Time = 4.0
        self.assertAlmostEqual(self.obj.F, 20.0)  # the last pose held
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 1.0)

    def testStripWith(self):
        a1, a2 = self.strips()
        self.anim.addStrip(a1)
        self.anim.addStrip(a2, start="With", offset=0.5)
        self.assertEqual([s["Begin"] for s in self.anim.strips()], [0.0, 0.5])
        self.anim.Time = 0.25
        self.assertAlmostEqual(self.obj.F, 2.5)  # the second not started
        self.anim.Time = 1.0
        self.assertAlmostEqual(self.obj.F, 12.5)  # the second over the first

    def testStripTiming(self):
        a1, _ = self.strips()
        self.anim.addStrip(a1, reverse=True)
        self.anim.Time = 0.25
        self.assertAlmostEqual(self.obj.F, 7.5)
        self.anim.setStrip(a1, reverse=False, scale=2.0)
        self.assertEqual(self.anim.strips()[0]["End"], 2.0)
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 2.5)
        self.anim.setStrip(a1, scale=1.0, repeat=3)
        self.assertEqual(self.anim.strips()[0]["End"], 3.0)
        self.anim.Time = 2.25
        self.assertAlmostEqual(self.obj.F, 2.5)

    def testStripAdd(self):
        # This one's own: the part slides 100 along x in 2 s
        self.anim.addKey("Obj.P", 0.0, App.Placement())
        self.anim.addKey("Obj.P", 2.0, App.Placement(App.Vector(100, 0, 0), App.Rotation()))
        # A strip added on top: a hop of 5 up and back, and a quarter turn
        hop = self.doc.addObject("App::Animation", "Hop")
        hop.addKey("Obj.P", 0.0, App.Placement())
        hop.addKey("Obj.P", 0.5, App.Placement(App.Vector(0, 0, 5),
                                               App.Rotation(App.Vector(0, 0, 1), 90)))
        hop.addKey("Obj.P", 1.0, App.Placement())
        self.anim.addStrip(hop, start="At", blend="Add")
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.P.Base.x, 25.0)
        self.assertAlmostEqual(self.obj.P.Base.z, 5.0)
        self.assertAlmostEqual(math.degrees(self.obj.P.Rotation.Angle), 90.0, places=5)
        self.anim.Time = 1.5
        self.assertAlmostEqual(self.obj.P.Base.x, 75.0)
        self.assertAlmostEqual(self.obj.P.Base.z, 0.0)
        # Alone, an Add strip adds to the rest value
        self.anim.removeTrack("Obj.P")
        self.obj.P = App.Placement(App.Vector(1, 2, 3), App.Rotation())
        self.anim.Time = 0.5
        self.assertTrue(self.obj.P.Base.isEqual(App.Vector(1, 2, 8), 1e-9), self.obj.P.Base)
        self.anim.Time = 0.25
        self.anim.Time = 0.5  # and does not pile up frame after frame
        self.assertTrue(self.obj.P.Base.isEqual(App.Vector(1, 2, 8), 1e-9), self.obj.P.Base)

    def testClickPointsAndSave(self):
        a1, a2 = self.strips()
        self.anim.addStrip(a1)
        self.anim.addStrip(a2, start="Click", offset=0.5, repeat=2, blend="Replace")
        self.assertEqual(self.anim.clickPoints(), [1.5])
        before = self.anim.strips()
        self.reopen()
        self.assertEqual(self.anim.strips(), before)
        self.assertEqual(self.anim.state("Strip:A2"), "Ok")

    def testStripCycleRefused(self):
        a1, a2 = self.strips()
        a1.addStrip(a2)
        with self.assertRaises(Exception):
            a2.addStrip(a1)
        with self.assertRaises(Exception):
            a1.addStrip(a1)

    # -- the transaction log -----------------------------------------------

    def loggedAfter(self, prop):
        """The value the transaction log holds for Obj.prop at the row the
        document is on, as its XML"""
        self.doc.resolveTransactionLog()
        ref = self.doc.getTransactionValueAt(self.obj, prop)
        if not ref:
            self.skipTest("the transaction log is off")
        return self.doc.getTransactionValue(ref)[0]

    def testTheLogKeepsTheDesignsValueNotThePoseOfAnEditPlayedInItsTransaction(self):
        # An edit, then the Animation played, in one transaction: the row
        # says what was typed, not the pose the Animation shows at commit
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 10.0)
        self.doc.openTransaction("edit and play")
        self.obj.F = 3.0
        self.anim.Time = 0.5
        self.assertAlmostEqual(self.obj.F, 5.0)
        self.doc.commitTransaction()
        self.assertIn('value="3', self.loggedAfter("F"))
        self.assertAlmostEqual(self.obj.F, 5.0)
        # And the pose stays a pose: stopped, the design's value is back
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 3.0)

    # -- export ------------------------------------------------------------

    def gltfScene(self):
        try:
            import Part  # noqa: F401
        except ImportError:
            self.skipTest("the glTF export meshes shapes with Part")
        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        still = self.doc.addObject("Part::Sphere", "Still")
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Box.Placement", 0.0)
        self.anim.addKey(
            "Box.Placement", 1.0, App.Placement(App.Vector(0, 0, 50), App.Rotation())
        )
        self.anim.addKey("Cyl.Visibility", 0.0, True)
        self.anim.addKey("Cyl.Visibility", 0.5, False)
        return box, cyl, still

    def readGltf(self, name):
        import json
        import struct

        with open(name, "rb") as f:
            gltf = json.load(f)
        with open(os.path.splitext(name)[0] + ".bin", "rb") as f:
            blob = f.read()

        def values(index):
            acc = gltf["accessors"][index]
            view = gltf["bufferViews"][acc["bufferView"]]
            width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[acc["type"]]
            flat = struct.unpack_from(
                "<%df" % (acc["count"] * width), blob, view.get("byteOffset", 0)
            )
            return [flat[i : i + width] for i in range(0, len(flat), width)]

        return gltf, values

    def testGltfExport(self):
        from freecad import animationgltf

        box, cyl, _still = self.gltfScene()
        folder = _temp.mkdtemp(prefix="AnimGltf")
        name = os.path.join(folder, "anim.gltf")
        self.files += [name, os.path.join(folder, "anim.bin")]
        done = animationgltf.exportGltf(self.anim, name)
        self.assertEqual(done["Frames"], 11)
        self.assertEqual(done["Animated"], 2)
        self.assertEqual(done["Keyed"], 1)
        self.assertEqual(done["Meshes"], 3)
        self.assertEqual(done["Skipped"], [])
        # The design is as it was, the animation stopped
        self.assertFalse(self.anim.Active)
        self.assertAlmostEqual(box.Placement.Base.z, 0.0)
        self.assertTrue(cyl.Visibility)

        gltf, values = self.readGltf(name)
        nodes = {n["name"]: i for i, n in enumerate(gltf["nodes"])}
        self.assertEqual(set(nodes), {self.doc.Name, "Box", "Cyl", "Still"})
        anim = gltf["animations"][0]
        by = {}
        for ch in anim["channels"]:
            sampler = anim["samplers"][ch["sampler"]]
            by[(ch["target"]["node"], ch["target"]["path"])] = sampler
        self.assertEqual(
            set(by),
            {
                (nodes["Box"], "translation"),
                (nodes["Box"], "rotation"),
                (nodes["Cyl"], "scale"),
            },
        )
        # Two Linear keys: the channel is the keys
        move = by[(nodes["Box"], "translation")]
        self.assertEqual(move["interpolation"], "LINEAR")
        times = [v[0] for v in values(move["input"])]
        self.assertEqual(len(times), 2)
        self.assertAlmostEqual(times[0], 0.0)
        self.assertAlmostEqual(times[-1], 1.0, places=5)
        # Metres
        z = [v[2] for v in values(move["output"])]
        self.assertAlmostEqual(z[0], 0.0)
        self.assertAlmostEqual(z[-1], 0.05, places=5)
        # The visibility where it switches
        hide = by[(nodes["Cyl"], "scale")]
        self.assertEqual(hide["interpolation"], "STEP")
        self.assertEqual([round(v[0], 5) for v in values(hide["input"])], [0.0, 0.5])
        shown = [v[0] for v in values(hide["output"])]
        self.assertEqual(shown, [1.0, 0.0])

    def gltfMove(self, name):
        """The Box's translation and rotation samplers of an export, and
        the accessor reader"""
        from freecad import animationgltf

        folder = _temp.mkdtemp(prefix="AnimGltf")
        path = os.path.join(folder, name + ".gltf")
        self.files += [path, os.path.join(folder, name + ".bin")]
        done = animationgltf.exportGltf(self.anim, path)
        gltf, values = self.readGltf(path)
        box = [i for i, n in enumerate(gltf["nodes"]) if n["name"] == "Box"][0]
        anim = gltf["animations"][0]
        by = {}
        for ch in anim["channels"]:
            if ch["target"]["node"] == box:
                by[ch["target"]["path"]] = anim["samplers"][ch["sampler"]]
        return done, by["translation"], by["rotation"], values

    def boxAt(self, t):
        """The Box's translation (m) and rotation at t, from the document"""
        self.anim.Time = t
        p = self.doc.getObject("Box").Placement
        b, q = p.Base, p.Rotation.Q
        out = [b.x * 1e-3, b.y * 1e-3, b.z * 1e-3], list(q)
        return out

    def testGltfConstantKeysAreAStepOnTheKeys(self):
        self.gltfScene()
        self.anim.setInterp("Box.Placement", 0.0, "Constant")
        done, move, _turn, values = self.gltfMove("step")
        self.assertEqual(done["Keyed"], 1)
        self.assertEqual(move["interpolation"], "STEP")
        self.assertEqual(len(values(move["input"])), 2)

    def testGltfBezierKeysAreACubicSplineThatGivesBackEveryFrame(self):
        self.gltfScene()
        self.anim.addKey(
            "Box.Placement",
            0.5,
            App.Placement(App.Vector(20, 0, 10), App.Rotation(App.Vector(0, 0, 1), 30)),
        )
        for t in (0.0, 0.5):
            self.anim.setInterp("Box.Placement", t, "Bezier")
        done, move, turn, values = self.gltfMove("bezier")
        self.assertEqual(move["interpolation"], "CUBICSPLINE", done)
        self.assertEqual(turn["interpolation"], "CUBICSPLINE")
        keys = [v[0] for v in values(move["input"])]
        self.assertEqual(len(keys), 3)
        out = values(move["output"])
        self.assertEqual(len(out), 9)
        # Between the keys, off the frames too, the Hermite curve glTF draws
        # is where the document puts the box
        for t in (0.13, 0.37, 0.71, 0.94):
            k = 0 if t < keys[1] else 1
            t0, t1 = keys[k], keys[k + 1]
            u, span = (t - t0) / (t1 - t0), t1 - t0
            h = (
                2 * u**3 - 3 * u**2 + 1,
                span * (u**3 - 2 * u**2 + u),
                -2 * u**3 + 3 * u**2,
                span * (u**3 - u**2),
            )
            got = [
                h[0] * out[3 * k + 1][i]
                + h[1] * out[3 * k + 2][i]
                + h[2] * out[3 * k + 4][i]
                + h[3] * out[3 * k + 3][i]
                for i in range(3)
            ]
            want, _q = self.boxAt(t)
            for a, b in zip(got, want):
                self.assertAlmostEqual(a, b, delta=2e-5, msg="at %s" % t)

    def testGltfTheFirstFrameIsTheAnimationsNotTheRest(self):
        from freecad import animationgltf

        box, _cyl, _still = self.gltfScene()
        # Keyed away from where it rests, the Time already at the start
        self.anim.addKey("Box.Placement", 0.0, App.Placement(App.Vector(0, 0, 20), App.Rotation()))
        self.assertAlmostEqual(self.anim.Time.Value, 0.0)
        self.assertFalse(self.anim.Active)
        folder = _temp.mkdtemp(prefix="AnimGltf")
        name = os.path.join(folder, "first.gltf")
        self.files += [name, os.path.join(folder, "first.bin")]
        animationgltf.exportGltf(self.anim, name)
        gltf, values = self.readGltf(name)
        node = [n for n in gltf["nodes"] if n["name"] == "Box"][0]
        self.assertAlmostEqual(node["translation"][2], 0.02, places=6)
        anim = gltf["animations"][0]
        index = gltf["nodes"].index(node)
        for ch in anim["channels"]:
            if ch["target"] == {"node": index, "path": "translation"}:
                out = values(anim["samplers"][ch["sampler"]]["output"])
                self.assertAlmostEqual(out[0][2], 0.02, places=6)
        self.assertAlmostEqual(box.Placement.Base.z, 0.0)

    def testGltfALargeBezierTurnIsSampledAndItsMoveKeyed(self):
        # The user manual's lid: open 110 deg by 1.5 s, held, closed at 5 s
        self.gltfScene()
        self.anim.removeKey("Box.Placement", 1.0)
        self.anim.FrameRate = 30
        self.anim.End = 5.0
        closed = App.Placement(App.Vector(0, 40, 30), App.Rotation())
        opened = App.Placement(App.Vector(0, 40, 30), App.Rotation(App.Vector(1, 0, 0), -110))
        self.anim.addKey("Box.Placement", 0.0, closed, interp="Bezier")
        self.anim.addKey("Box.Placement", 1.5, opened, interp="Bezier")
        self.anim.addKey("Box.Placement", 4.0, opened, interp="Bezier")
        self.anim.addKey("Box.Placement", 5.0, closed)
        done, move, turn, values = self.gltfMove("bigturn")
        self.assertEqual(done["Keyed"], 0)
        self.assertEqual(done["PartlyKeyed"], 1)
        self.assertEqual(move["interpolation"], "CUBICSPLINE")
        self.assertEqual(turn["interpolation"], "LINEAR")
        self.assertEqual(len(values(turn["input"])), 151)

    def testGltfEasedKeysAreSampledAtEveryFrame(self):
        self.gltfScene()
        self.anim.setInterp("Box.Placement", 0.0, "Easing", easing=("Bounce", "Out"))
        done, move, _turn, values = self.gltfMove("eased")
        self.assertEqual(done["Keyed"], 0)
        self.assertEqual(move["interpolation"], "LINEAR")
        self.assertEqual(len(values(move["input"])), 11)

    def testGltfAPartTrackBesideTheKeysIsSampled(self):
        self.gltfScene()
        self.anim.addKey("Box.Placement.Base.x", 0.0, 0.0)
        self.anim.addKey("Box.Placement.Base.x", 0.7, 30.0)
        done, move, _turn, values = self.gltfMove("part")
        self.assertEqual(done["Keyed"], 0)
        self.assertEqual(len(values(move["input"])), 11)
        xs = [v[0] for v in values(move["output"])]
        self.assertAlmostEqual(xs[7], 0.03, places=5)

    def testGltfATurnOnLinearKeysIsKeyedWhereItTurnsAsGltfDoes(self):
        self.gltfScene()
        self.anim.addKey(
            "Box.Placement",
            1.0,
            App.Placement(App.Vector(0, 0, 50), App.Rotation(App.Vector(0, 0, 1), 90)),
        )
        done, move, turn, values = self.gltfMove("turn")
        # Whichever it is written as, every frame is where the box is
        times = [v[0] for v in values(turn["input"])]
        quats = values(turn["output"])
        for i in range(11):
            t = i / 10.0
            _m, want = self.boxAt(t)
            k = max(j for j in range(len(times)) if times[j] <= t + 1e-9)
            if k + 1 < len(times):
                u = (t - times[k]) / (times[k + 1] - times[k])
                a, b = quats[k], quats[k + 1]
                import math

                d = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
                ang = math.acos(d)
                if ang > 1e-6:
                    got = [
                        (math.sin((1 - u) * ang) * x + math.sin(u * ang) * y) / math.sin(ang)
                        for x, y in zip(a, b)
                    ]
                else:
                    got = list(a)
            else:
                got = list(quats[k])
            dot = abs(sum(x * y for x, y in zip(got, want)))
            self.assertAlmostEqual(dot, 1.0, places=6, msg="at %s" % t)
        self.assertEqual(done["Keyed"], 1 if len(times) == 2 else 0)

    def testGltfARebuiltShapeIsAMeshAShapeShownAtItsFrames(self):
        from freecad import animationgltf

        box, _cyl, _still = self.gltfScene()
        # 10 high, 30 from 0.5 s, 10 again at 1 s: two shapes over 11 frames
        self.anim.addKey("Box.Height", 0.0, 10, interp="Constant")
        self.anim.addKey("Box.Height", 0.5, 30, interp="Constant")
        self.anim.addKey("Box.Height", 1.0, 10)
        folder = _temp.mkdtemp(prefix="AnimGltf")
        name = os.path.join(folder, "rebuilt.gltf")
        self.files += [name, os.path.join(folder, "rebuilt.bin")]
        done = animationgltf.exportGltf(self.anim, name)
        self.assertEqual(done["Skipped"], [])
        self.assertEqual(done["Rebuilt"], 1)
        self.assertEqual(done["Shapes"], 2)
        self.assertAlmostEqual(box.Height.Value, 10.0)

        gltf, values = self.readGltf(name)
        nodes = gltf["nodes"]
        boxNode = [n for n in nodes if n["name"] == "Box"][0]
        # The object's node keeps its move and holds no mesh of its own
        self.assertNotIn("mesh", boxNode)
        children = [nodes[i] for i in boxNode["children"]]
        self.assertEqual(len(children), 2)
        tops = []
        for child in children:
            prim = gltf["meshes"][child["mesh"]]["primitives"][0]
            tops.append(round(gltf["accessors"][prim["attributes"]["POSITION"]]["max"][2], 6))
        self.assertEqual(tops, [0.01, 0.03])
        # The first shown at the start, the second not
        self.assertNotIn("scale", children[0])
        self.assertEqual(children[1]["scale"], [0.0, 0.0, 0.0])
        anim = gltf["animations"][0]
        switch = {}
        for ch in anim["channels"]:
            target = ch["target"]
            if target.get("path") == "scale":
                switch[target["node"]] = anim["samplers"][ch["sampler"]]
        for i, shown in zip(boxNode["children"], ([1.0, 0.0, 1.0], [0.0, 1.0, 0.0])):
            sampler = switch[i]
            self.assertEqual(sampler["interpolation"], "STEP")
            self.assertEqual([round(v[0], 5) for v in values(sampler["input"])], [0.0, 0.5, 1.0])
            self.assertEqual([v[0] for v in values(sampler["output"])], shown)

    def testGltfAShapeEveryFrameIsAMeshAFrameAndOneThatRecursIsOne(self):
        from freecad import animationgltf

        self.gltfScene()
        # Up and back down: frames 0.2 s and 0.8 s rebuild the same box
        self.anim.addKey("Box.Height", 0.0, 10)
        self.anim.addKey("Box.Height", 0.5, 20)
        self.anim.addKey("Box.Height", 1.0, 10)
        folder = _temp.mkdtemp(prefix="AnimGltf")
        name = os.path.join(folder, "heights.glb")
        self.files.append(name)
        done = animationgltf.exportGltf(self.anim, name)
        self.assertEqual(done["Rebuilt"], 1)
        # 0, 0.1, ... 0.5: six heights, the way down the same six
        self.assertEqual(done["Shapes"], 6)
        with open(name, "rb") as f:
            self.assertEqual(f.read(4), b"glTF")

    def testGltfAShapeRebuiltTheSameIsNotRebuilt(self):
        from freecad import animationgltf

        self.gltfScene()
        self.anim.addKey("Box.Height", 0.0, 10)
        self.anim.addKey("Box.Height", 1.0, 10)
        self.anim.Recompute = "Full"
        folder = _temp.mkdtemp(prefix="AnimGltf")
        name = os.path.join(folder, "same.glb")
        self.files.append(name)
        done = animationgltf.exportGltf(self.anim, name)
        self.assertEqual(done["Rebuilt"], 0)
        self.assertEqual(done["Shapes"], 0)
        self.assertEqual(done["Meshes"], 3)

    # -- the frame cache ---------------------------------------------------

    def cacheScene(self, slow=0.0):
        """Obj.G is twice Obj.F, by an execute that counts itself"""
        import time

        class Twice:
            def __init__(self):
                self.count = 0

            def execute(self, obj):
                self.count += 1
                if slow:
                    time.sleep(slow)
                obj.G = obj.F * 2

        self.obj.Proxy = Twice()
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Obj.F", 0.0, 0.0)
        self.anim.addKey("Obj.F", 1.0, 10.0)
        return self.obj.Proxy

    def testCacheReplaysWhatAFrameRecomputedTo(self):
        proxy = self.cacheScene()
        self.anim.Cache = True
        self.anim.activate()
        times = self.anim.frames()
        self.assertEqual(len(times), 11)
        for t in times:
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.G, 2 * self.obj.F)
        info = self.anim.cacheInfo()
        self.assertEqual(len(info["Times"]), 11)
        self.assertEqual(info["Stored"], 11)
        self.assertEqual(info["Replayed"], 0)
        self.assertGreater(info["Bytes"], 0)
        executed = proxy.count
        undo = self.doc.UndoCount
        for t in reversed(times):
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.F, 10 * t)
            self.assertAlmostEqual(self.obj.G, 20 * t)
            self.assertNotIn("Touched", self.obj.State)
        info = self.anim.cacheInfo()
        self.assertEqual(info["Replayed"], 10)  # the last was on show already
        self.assertEqual(info["Stored"], 11)
        self.assertEqual(proxy.count, executed)  # nothing was recomputed
        self.assertEqual(self.doc.UndoCount, undo)
        # Stopping is a recompute of the design, as ever
        self.anim.stop()
        self.assertAlmostEqual(self.obj.F, 1.0)
        self.assertAlmostEqual(self.obj.G, 2.0)
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)

    def testCacheKeepsFramesOnly(self):
        proxy = self.cacheScene()
        self.anim.Cache = True
        self.anim.activate()
        self.anim.Time = 0.5
        self.anim.Time = 0.55  # between two frames: recomputed, not kept
        self.assertAlmostEqual(self.obj.G, 11.0)
        self.assertEqual(self.anim.cacheInfo()["Times"], [0.0, 0.5])
        self.anim.Time = 0.5  # put back
        executed = proxy.count
        self.anim.Time = 0.55  # recomputed again
        self.assertGreater(proxy.count, executed)
        self.assertEqual(self.anim.cacheInfo()["Replayed"], 1)

    def testCacheOffKeepsNothing(self):
        proxy = self.cacheScene()
        for t in self.anim.frames():
            self.anim.Time = t
        executed = proxy.count
        self.anim.Time = 0.5
        self.assertGreater(proxy.count, executed)
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        self.anim.Cache = True
        self.anim.activate()
        self.anim.Recompute = "Never"  # nothing is recomputed: nothing to keep
        self.anim.Time = 0.4
        self.assertEqual(self.anim.cacheInfo()["Times"], [])

    def testCacheDroppedByAnEditOfTheDesign(self):
        proxy = self.cacheScene()
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        self.obj.L = 5.0  # an edit: nothing kept is known to stand
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        executed = proxy.count
        self.anim.Time = 0.3
        self.assertGreater(proxy.count, executed)
        self.assertEqual(self.anim.cacheInfo()["Times"], [0.3])
        # A key moved is another animation
        self.anim.addKey("Obj.F", 1.0, 20.0)
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 1)  # evaluated again, at 0.3
        self.assertAlmostEqual(self.obj.G, 12.0)
        self.anim.Time = 0.3
        self.assertAlmostEqual(self.obj.G, 12.0)
        self.anim.clearCache()
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        # A new object, an undo
        self.anim.Time = 0.3
        self.doc.addObject("App::FeaturePython", "Other")
        self.assertEqual(self.anim.cacheInfo()["Times"], [])

    def testCacheKeepsTheFramesAnEditDoesNotReach(self):
        proxy = self.cacheScene()
        other = self.doc.addObject("App::FeaturePython", "Other")
        other.addProperty("App::PropertyFloat", "X")
        source = self.doc.addObject("App::FeaturePython", "Source")
        source.addProperty("App::PropertyLength", "Y")
        source.Y = 2.0
        self.obj.setExpression("L", "Source.Y")
        self.doc.recompute()
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        # An object no frame's recompute meets, nor depends on
        other.X = 4.0
        self.doc.recompute()
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        executed = proxy.count
        self.anim.Time = 0.3
        self.assertEqual(proxy.count, executed)  # put back, not recomputed
        self.assertAlmostEqual(self.obj.G, 6.0)
        # One a frame's object depends on: those frames go
        source.Y = 3.0
        self.assertEqual(self.anim.cacheInfo()["Times"], [])

    def testCacheFrameReachedFromElsewhere(self):
        # A frame kept when only one object changed on the way to it is not
        # the whole answer when two differ: it is recomputed then
        proxy = self.cacheScene()

        class Thrice:
            def execute(self, obj):
                obj.G = obj.F * 3

        other = self.doc.addObject("App::FeaturePython", "Other")
        other.addProperty("App::PropertyFloat", "F")
        other.addProperty("App::PropertyFloat", "G")
        other.Proxy = Thrice()
        self.doc.recompute()
        self.anim.addKey("Other.F", 0.0, 0.0)
        self.anim.addKey("Other.F", 0.5, 5.0)  # and held from there
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        for t in (0.1, 0.9, 0.2, 1.0, 0.0, 0.7, 0.4, 0.8, 0.3):
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.G, 20 * t)
            self.assertAlmostEqual(other.G, 3 * min(5.0, 10 * t))
        self.assertGreater(self.anim.cacheInfo()["Replayed"], 0)
        self.assertGreater(proxy.count, 0)

    def showHideScene(self):
        """A plate cut by a chain: a hole, a hole, then a group of two holes
        (an App::Part, whose shape is gathered from its shown children); a
        feature whose expression reads the second hole's Visibility; the
        plate's thickness keyed. Every frame recomputes all of them"""
        import Part  # noqa: F401

        def hole(name, x, y):
            cyl = self.doc.addObject("Part::Cylinder", name)
            cyl.Radius = 2
            cyl.Height = 40
            cyl.Placement.Base = App.Vector(x, y, -5)
            return cyl

        box = self.doc.addObject("Part::Box", "Plate")
        box.Length = box.Width = 40
        first, second = hole("First", 5, 5), hole("Second", 15, 5)
        cut1 = self.doc.addObject("Part::Cut", "Cut1")
        cut1.Base, cut1.Tool = box, first
        cut2 = self.doc.addObject("Part::Cut", "Cut2")
        cut2.Base, cut2.Tool = cut1, second
        group = self.doc.addObject("App::Part", "Holes")
        grouped = [hole("Third", 25, 5), hole("Fourth", 35, 5)]
        group.addObjects(grouped)
        cut3 = self.doc.addObject("Part::Cut", "Cut3")
        cut3.Base, cut3.Tool = cut2, group
        reader = self.doc.addObject("App::FeatureTest", "Reader")
        reader.setExpression("Float", "Plate.Height * (Second.Visibility ? 1 : 2)")
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Plate.Height", 0.0, 5.0)
        self.anim.addKey("Plate.Height", 1.0, 15.0)
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        return first, second, grouped, cut3, reader

    def testCacheKeepsItsFramesWhenAStepIsShownOrHidden(self):
        """docs/WorkerProcess.md sec 17: showing or hiding a step of a chain
        changes no frame; what reads a Visibility -- an expression naming
        it, a group gathering its shown children -- drops what it reaches"""
        first, second, grouped, cut3, reader = self.showHideScene()
        times = self.anim.frames()
        self.anim.Time = times[3]
        volume = cut3.Shape.Volume
        stored = self.anim.cacheInfo()["Stored"]
        # A step of the chain: no result reads it
        first.Visibility = False
        first.Visibility = True
        first.Visibility = False
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        self.anim.Time = times[3]
        self.assertEqual(self.anim.cacheInfo()["Stored"], stored)  # put back, not made again
        self.assertAlmostEqual(cut3.Shape.Volume, volume)
        # An expression reading it: the frames with the reader go, and are
        # made again with what it reads now
        second.Visibility = False
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        self.anim.Time = times[5]  # Time at times[3] already sets nothing
        self.anim.Time = times[3]
        self.assertAlmostEqual(reader.Float, 2 * (5.0 + 10.0 * times[3]))
        self.assertAlmostEqual(cut3.Shape.Volume, volume)  # the shape no different
        for t in times:
            self.anim.Time = t
        # A child of a group whose shape is gathered from what it shows: the
        # cut taking the group goes, and has one hole fewer made again
        grouped[0].Visibility = False
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        self.anim.Time = times[3]
        self.assertGreater(cut3.Shape.Volume, volume + 1.0)

    def testCacheKeepsABodysFramesWhenAFeatureIsShownOrHidden(self):
        """A Body keeps its own shape, its tip's: a feature shown or hidden in
        it changes nothing a frame holds (docs/WorkerProcess.md sec 17)"""
        import PartDesign  # noqa: F401

        body = self.doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Pad")
        box.Length = box.Width = 20
        hole = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius = 3
        hole.Height = 40
        hole.Placement.Base = App.Vector(10, 10, -5)
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Pad.Height", 0.0, 5.0)
        self.anim.addKey("Pad.Height", 1.0, 15.0)
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        box.Visibility = False
        box.Visibility = True
        hole.Visibility = False
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), 11)
        stored = self.anim.cacheInfo()["Stored"]
        self.anim.Time = self.anim.frames()[4]
        self.assertEqual(self.anim.cacheInfo()["Stored"], stored)
        self.assertTrue(body.Shape.isValid())

    def testShowAtWithNoViewIsTimeSet(self):
        # docs/WorkerProcess.md sec 16: showAt() holds back the geometry no
        # view draws. With no GUI no module says what a view draws, so
        # nothing is held back: a frame shown is a frame put back whole
        try:
            import Part  # noqa: F401
        except ImportError:
            self.skipTest("shapes are Part's")
        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = cyl
        self.doc.recompute()
        self.anim.FrameRate = 5
        self.anim.addKey("Box.Height", 0.0, 10.0)
        self.anim.addKey("Box.Height", 1.0, 20.0)
        self.anim.Cache = True
        self.anim.activate()
        volumes = {}
        for t in self.anim.frames():
            self.anim.Time = t
            volumes[t] = (box.Shape.Volume, cut.Shape.Volume)
        for t in reversed(self.anim.frames()[:-1]):
            self.anim.showAt(t)
            self.assertAlmostEqual(box.Shape.Volume, volumes[t][0], 6)
            self.assertAlmostEqual(cut.Shape.Volume, volumes[t][1], 6)
        info = self.anim.cacheInfo()
        self.assertEqual(info["Owed"], 0)
        self.assertEqual(info["Deferred"], 0)
        # The last on show already; the first the design as it rests, with
        # nothing recomputed to keep
        self.assertEqual(info["Replayed"], len(self.anim.frames()) - 2)
        self.anim.settle()  # nothing to put in
        self.assertEqual(self.anim.cacheInfo()["Settled"], 0)

    def testCacheKeepsAShapeWithItsMesh(self):
        try:
            import Part  # noqa: F401
        except ImportError:
            self.skipTest("shapes are Part's")
        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = cyl
        self.doc.recompute()
        rest = cut.Shape.Volume
        self.anim.FrameRate = 5
        self.anim.addKey("Box.Height", 0.0, 10.0)
        self.anim.addKey("Box.Height", 1.0, 20.0)
        self.anim.Cache = True
        self.anim.activate()
        kept = []
        for t in self.anim.frames():
            self.anim.Time = t
            cut.Shape.tessellate(0.1)  # as a view would
            kept.append((cut.Shape, cut.Shape.Volume))
        self.assertGreater(kept[-1][1], kept[0][1] * 1.5)
        for k, ((shape, volume), t) in enumerate(zip(kept, self.anim.frames())):
            self.anim.Time = t
            self.assertAlmostEqual(cut.Shape.Volume, volume, 6)
            self.assertAlmostEqual(box.Height.Value, 10 + 10 * t)
            # The very shape, so the mesh it was shown with comes with it.
            # Not the first: nothing was recomputed for it when the design
            # was already there, so coming back to it is its first recompute
            if k:
                self.assertTrue(cut.Shape.isPartner(shape))
        self.assertEqual(self.anim.cacheInfo()["Replayed"], len(kept) - 1)
        self.anim.Time = 0.0
        first = cut.Shape
        self.anim.Time = self.anim.frames()[-1]
        self.anim.Time = 0.0
        self.assertTrue(cut.Shape.isPartner(first))
        self.anim.stop()
        self.assertAlmostEqual(cut.Shape.Volume, rest, 6)

    def cacheLimits(self, memory=None, disk=None, always=False):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Animation")
        if always:
            group.SetBool("CacheDiskAlways", True)
        else:
            group.RemBool("CacheDiskAlways")
        # By each property's own count while a test sets limits in bytes:
        # the heap's growth is the truth, and not the same twice
        if memory is None:
            group.RemBool("CacheMeasure")
        else:
            group.SetBool("CacheMeasure", False)
        for name, value in (("CacheLimitBytes", memory), ("CacheDiskLimitBytes", disk)):
            if value is None:
                group.RemInt(name)
            else:
                group.SetInt(name, value)

    def testCacheGoesToDiskOverItsMemory(self):
        # Slow enough to recompute that a frame is worth a file: one that
        # is quicker made again than read back is dropped instead
        proxy = self.cacheScene(slow=0.01)
        self.addCleanup(self.cacheLimits)
        self.cacheLimits(memory=1 << 30)
        self.anim.Cache = True
        self.anim.activate()
        one = self.anim.cacheInfo()["Bytes"]
        self.assertGreater(one, 0)
        self.cacheLimits(memory=3 * one + one // 2)  # three frames' worth
        times = self.anim.frames()
        for t in times:
            self.anim.Time = t
        info = self.anim.cacheInfo()
        self.assertEqual(len(info["Times"]), 11)  # none lost
        self.assertEqual(len(info["OnDisk"]), 8)
        self.assertLessEqual(info["Bytes"], 3 * one + one // 2)
        self.assertGreater(info["DiskBytes"], 0)
        self.assertEqual(info["Spilled"], 8)
        self.assertEqual(info["OnDisk"], times[:8])  # shown longest ago
        files = os.path.join(self.doc.TransientDir, "AnimationCache", "Anim")
        self.assertEqual(len(os.listdir(files)), 8)
        executed = proxy.count
        for t in times:
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.F, 10 * t)
            self.assertAlmostEqual(self.obj.G, 20 * t)
            self.assertNotIn("Touched", self.obj.State)
        info = self.anim.cacheInfo()
        self.assertEqual(proxy.count, executed)  # read back, not recomputed
        self.assertGreaterEqual(info["Loaded"], 8)
        self.assertEqual(len(info["Times"]), 11)
        self.assertLessEqual(info["Bytes"], 3 * one + one // 2)
        # The disk has a budget as well: over it the oldest are dropped
        self.cacheLimits(memory=3 * one + one // 2, disk=info["DiskBytes"] // 3)
        self.anim.Time = times[5]
        info = self.anim.cacheInfo()
        self.assertLess(len(info["Times"]), 11)
        self.assertLessEqual(info["DiskBytes"], info["DiskBytes"] // 3 * 3 + 1)
        for t in times:
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.G, 20 * t)
        # No disk at all: what does not fit is dropped
        self.anim.clearCache()
        self.assertEqual(os.listdir(files), [])
        self.cacheLimits(memory=3 * one + one // 2, disk=0)
        for t in times:
            self.anim.Time = t
        info = self.anim.cacheInfo()
        self.assertEqual(len(info["Times"]), 3)
        self.assertEqual(info["OnDisk"], [])
        self.assertEqual(os.listdir(files), [])
        # An edit takes the files with the frames
        self.cacheLimits(memory=3 * one + one // 2)
        for t in times:
            self.anim.Time = t
        self.assertGreater(len(os.listdir(files)), 0)
        self.obj.L = 6.0
        self.assertEqual(os.listdir(files), [])
        self.assertEqual(self.anim.cacheInfo()["DiskBytes"], 0)

    def testCacheShapeBackFromDisk(self):
        try:
            import Part  # noqa: F401
        except ImportError:
            self.skipTest("shapes are Part's")
        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = cyl
        self.doc.recompute()
        rest = cut.Shape.Volume
        self.anim.FrameRate = 5
        self.anim.addKey("Box.Height", 0.0, 10.0)
        self.anim.addKey("Box.Height", 1.0, 20.0)
        self.addCleanup(self.cacheLimits)
        # The frame on show, and no more; to disk however quick the cut is
        self.cacheLimits(memory=1, always=True)
        self.anim.Cache = True
        self.anim.activate()
        kept = []
        for t in self.anim.frames():
            self.anim.Time = t
            kept.append((cut.Shape.Volume, len(cut.Shape.Faces),
                         cut.Shape.getElementName("Face1")))
        info = self.anim.cacheInfo()
        self.assertEqual(len(info["OnDisk"]), len(kept) - 1)
        for (volume, faces, name), t in zip(kept, self.anim.frames()):
            self.anim.Time = t
            self.assertAlmostEqual(cut.Shape.Volume, volume, 6)
            self.assertEqual(len(cut.Shape.Faces), faces)
            self.assertEqual(cut.Shape.getElementName("Face1"), name)
            self.assertTrue(cut.Shape.isValid())
            self.assertAlmostEqual(box.Height.Value, 10 + 10 * t)
            self.assertNotIn("Touched", cut.State)
        info = self.anim.cacheInfo()
        self.assertEqual(info["Stored"], len(kept) + 1)  # the first, come back to
        self.assertGreaterEqual(info["Loaded"], len(kept) - 2)
        self.anim.stop()
        self.assertAlmostEqual(cut.Shape.Volume, rest, 6)

    def testCacheCountsWhatAFrameReallyHolds(self):
        try:
            import Part  # noqa: F401
        except ImportError:
            self.skipTest("shapes are Part's")
        box = self.doc.addObject("Part::Box", "Box")
        tools = []
        for i in range(9):
            cyl = self.doc.addObject("Part::Cylinder", "Cyl")
            cyl.Radius = 0.4
            cyl.Placement.Base = App.Vector(1 + 3 * (i % 3), 1 + 3 * (i // 3), -1)
            tools.append(cyl)
        tool = self.doc.addObject("Part::Compound", "Tool")
        tool.Links = tools
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = tool
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Box.Height", 0.0, 10.0)
        self.anim.addKey("Box.Height", 1.0, 20.0)
        own = cut.Shape.MemSize + box.Shape.MemSize  # what the properties say
        self.anim.Cache = True
        self.anim.activate()
        for t in self.anim.frames():
            self.anim.Time = t
        info = self.anim.cacheInfo()
        if info["Bytes"] <= 10 * own:
            self.skipTest("the heap is not measured on this platform")
        # A shape is its curves, its pcurves and its names as well: several
        # times what its property counts, and the cache counts that
        self.assertGreater(info["Bytes"], 10 * 5 * own)
        self.assertLess(info["Bytes"], 10 * 2000 * own)

    def workerSettings(self, workers, idle=0):
        """At most `workers` worker processes, each let go as soon as it has
        nothing to do (or after `idle` seconds): a test's share of the
        machine"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", workers)
        group.SetFloat("IdleSeconds", idle)
        self.addCleanup(group.RemInt, "Workers")
        self.addCleanup(group.RemFloat, "IdleSeconds")

    def workerScene(self, workers=2):
        """A plate with holes whose thickness and one hole's radius are
        keyed: frames worth handing to worker processes (docs/Animation.md
        sec 4.2), two of them at most"""
        import Part  # noqa: F401

        self.workerSettings(workers)
        box = self.doc.addObject("Part::Box", "Box")
        box.Length = 30
        box.Width = 30
        tools = []
        for i in range(9):
            cyl = self.doc.addObject("Part::Cylinder", "Cyl")
            cyl.Radius = 2
            cyl.Height = 40
            cyl.Placement.Base = App.Vector(5 + 10 * (i % 3), 5 + 10 * (i // 3), -5)
            tools.append(cyl)
        tool = self.doc.addObject("Part::Compound", "Tool")
        tool.Links = tools
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = tool
        self.doc.recompute()
        self.anim.FrameRate = 10
        self.anim.addKey("Box.Height", 0.0, 10.0)
        self.anim.addKey("Box.Height", 1.0, 20.0)
        self.anim.addKey("%s.Radius" % tools[4].Name, 0.0, 1.0)
        self.anim.addKey("%s.Radius" % tools[4].Name, 1.0, 4.0)
        return box, cut

    @staticmethod
    def frameFacts(cut):
        shape = cut.Shape
        names = [shape.getElementName("Face%d" % (i + 1)) for i in range(len(shape.Faces))]
        return round(shape.Volume, 6), len(shape.Faces), names

    def framesHere(self, cut):
        """Each frame made in this process: what it is, with its shape kept
        so the strings its names use stay under the ids they have"""
        kept = []
        for t in self.anim.frames():
            self.anim.Time = t
            kept.append((cut.Shape, self.frameFacts(cut)))
        return kept

    def workerFiles(self):
        frames = os.path.join(self.doc.TransientDir, "AnimationCache", "Anim")
        names = os.listdir(frames) if os.path.isdir(frames) else []
        return [n for n in names if n.endswith(".wframe") or n.endswith(".part")]

    def testWorkersMakeTheFramesTheCacheTakes(self):
        box, cut = self.workerScene()
        self.anim.Cache = True
        self.anim.activate()
        times = self.anim.frames()
        kept = self.framesHere(cut)
        self.anim.Time = times[0]
        self.anim.clearCache()
        stored = self.anim.cacheInfo()["Stored"]
        started = self.anim.prepareFrames(force=True)
        self.assertGreater(started, 0, self.anim.workerInfo()["Reason"])
        # The copy the workers open is a version of the log: the design,
        # with nothing put back and nothing made again here
        self.assertGreater(App.workerPool(self.doc).info()["Version"], 0)
        self.assertEqual(self.anim.cacheInfo()["Stored"], stored)
        self.assertTrue(self.anim.waitWorkers(300))
        info = self.anim.workerInfo()
        self.assertEqual(info["Failed"], 0, info["Reason"])
        self.assertGreater(info["Limit"], 0)
        cache = self.anim.cacheInfo()
        # Every frame, the one on show too: nothing made it again here
        self.assertEqual(cache["Prepared"], len(times), info)
        self.assertEqual(cache["Times"], times)
        self.assertEqual(cache["OnDisk"], times)  # in files, read when shown
        self.assertEqual(len(self.workerFiles()), len(times))
        # Let go of once they had nothing to do; the pool's copy of the
        # document stands for the next, and goes when the pool stops
        pool = App.workerPool(self.doc)
        for _ in range(200):  # told to go, and gone once they have exited
            if pool.info()["Workers"] == 0:
                break
            pool.poll(50)
        self.assertEqual(pool.info()["Workers"], 0)
        copy = pool.info()["Copy"]
        self.assertTrue(os.path.isdir(copy))
        pool.stop()
        self.assertFalse(os.path.exists(copy))
        for (_shape, facts), t in zip(kept, times):
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut), facts)
            self.assertTrue(cut.Shape.isValid())
            self.assertAlmostEqual(box.Height.Value, 10 + 10 * t)
            self.assertNotIn("Touched", cut.State)
        cache = self.anim.cacheInfo()
        self.assertEqual(cache["Stored"], stored)  # none made here
        self.assertGreaterEqual(cache["Loaded"], len(times) - 2)
        # A save writes the design, and keeps the workers' frames: they name
        # their strings in tables of their own, not the file's
        path = os.path.join(_temp.folder(), "TestAnimationWorkers.FCStd")
        self.files.append(path)
        self.doc.saveAs(path)
        self.assertEqual(len(self.anim.cacheInfo()["Times"]), len(times))
        for (_shape, facts), t in list(zip(kept, times))[1:]:
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut)[:2], facts[:2])
        self.assertEqual(self.anim.cacheInfo()["Stored"], stored)
        self.anim.clearCache()
        self.assertEqual(self.workerFiles(), [])

    def testWorkersFromAVersionTakenMidPose(self):
        """The log records a posed property as its rest value: a version
        taken while the Animation shows a frame is the design, and every
        frame made from it is the frame made here (docs/WorkerProcess.md
        sec 3)"""
        box, cut = self.workerScene()
        self.anim.Cache = True
        self.anim.activate()
        times = self.anim.frames()
        kept = self.framesHere(cut)
        self.anim.clearCache()
        middle = times[len(times) // 2]
        self.anim.Time = middle
        self.assertAlmostEqual(box.Height.Value, 10 + 10 * middle)  # posed
        self.assertGreater(self.anim.prepareFrames(force=True), 0, self.anim.workerInfo())
        self.assertGreater(App.workerPool(self.doc).info()["Version"], 0)
        self.assertTrue(self.anim.waitWorkers(300))
        self.assertEqual(self.anim.workerInfo()["Failed"], 0, self.anim.workerInfo())
        self.assertEqual(self.anim.cacheInfo()["Prepared"], len(times) - 1)
        for (_shape, facts), t in zip(kept, times):
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut), facts, t)
        self.anim.stop()
        self.assertAlmostEqual(box.Height.Value, 10)  # the design, untouched

    def testWorkersStringsComeBackUnderTheirIds(self):
        """A worker gives its new strings ids this file's table leased it,
        and the cache takes them in under those ids: no frame is read by
        content. Leases kept small, so a worker runs out in a frame and asks
        for more (docs/WorkerProcess.md sec 15)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("IdBlock", 16)
        self.addCleanup(group.RemInt, "IdBlock")
        # One worker: two would each give their own ids to a string both
        # make, and the second frame read would go by content
        box, cut = self.workerScene(workers=1)
        # Past the tools' tops the holes are blind, their bottoms faces the
        # version never had: strings the worker makes
        self.anim.addKey("Box.Height", 2.0, 50.0)
        self.anim.Cache = True
        self.anim.activate()
        times = self.anim.frames()
        self.anim.Time = times[0]
        self.anim.clearCache()
        self.assertGreater(self.anim.prepareFrames(force=True), 0, self.anim.workerInfo())
        self.assertTrue(self.anim.waitWorkers(300))
        info = self.anim.workerInfo()
        self.assertEqual(info["Failed"], 0, info["Reason"])
        pool = App.workerPool(self.doc).info()
        self.assertGreater(pool["LeasesAsked"], 0, pool)
        made = []
        for t in times[1:]:
            self.anim.Time = t
            self.assertTrue(cut.Shape.isValid())
            made.append(self.frameFacts(cut))
        cache = self.anim.cacheInfo()
        self.assertGreaterEqual(cache["Loaded"], len(times) - 2)
        self.assertEqual(cache["StringsByContent"], 0, cache)
        self.assertEqual(cache["StringsById"], cache["Loaded"], cache)
        # The same frames made here find those strings, not make others: the
        # names are the names the workers gave
        App.workerPool(self.doc).stop()
        self.anim.clearCache()
        self.anim.Cache = False
        for facts, t in zip(made, times[1:]):
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut), facts, t)
        # And they are the file's: saved, and back as they were
        self.anim.stop()
        path = os.path.join(_temp.folder(), "TestAnimationWorkerIds.FCStd")
        self.files.append(path)
        self.doc.saveAs(path)
        cutName = cut.Name
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.anim = self.doc.getObject("Anim")
        cut = self.doc.getObject(cutName)
        self.anim.Time = times[-1]
        self.anim.activate()
        self.assertEqual(self.frameFacts(cut), made[-1])

    def testWorkersAndThisProcessMakeEachFrameOnce(self):
        _box, cut = self.workerScene()
        self.anim.FrameRate = 30
        self.anim.Cache = True
        self.anim.activate()
        times = self.anim.frames()
        kept = self.framesHere(cut)
        self.anim.Time = times[0]
        self.anim.clearCache()
        stored = self.anim.cacheInfo()["Stored"]
        self.assertGreater(self.anim.prepareFrames(force=True), 0)
        # Shown at once: a frame still queued is made here and taken off
        # the queue, one a worker is making is waited for
        for (_shape, facts), t in zip(kept, times):
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut), facts)
        self.anim.waitWorkers(300)
        cache = self.anim.cacheInfo()
        self.assertEqual(cache["Times"], times)
        self.assertEqual(cache["Stored"] - stored + cache["Prepared"], len(times))
        self.assertEqual(len(self.workerFiles()), cache["Prepared"])

    def testAnEditDropsTheFramesItReachesAndTheWorkersMove(self):
        """An edit of what the frames are made from drops them and the jobs
        for them; the workers stay, and the next pass is made by them on
        the design as it is now, moved there along the log
        (docs/WorkerProcess.md sec 4)"""
        box, cut = self.workerScene()
        self.workerSettings(2, idle=60)
        self.anim.Cache = True
        self.anim.activate()
        self.assertGreater(self.anim.prepareFrames(force=True), 0)
        self.assertTrue(self.anim.waitWorkers(300))
        self.assertEqual(self.anim.cacheInfo()["Times"], self.anim.frames())
        pool = App.workerPool(self.doc)
        workers = pool.info()["Pids"]
        self.assertTrue(workers)
        self.doc.openTransaction("Edit")
        box.Length = 40  # what every frame is made from
        self.doc.commitTransaction()
        info = self.anim.workerInfo()
        self.assertFalse(info["Running"])
        self.assertTrue(pool.info()["Started"])
        self.assertTrue(pool.info()["Stale"])
        self.assertEqual(pool.info()["Pids"], workers)  # they stay
        self.assertEqual(self.anim.cacheInfo()["Times"], [])
        self.assertEqual(self.workerFiles(), [])
        self.doc.recompute()
        self.assertGreater(self.anim.prepareFrames(force=True), 0, self.anim.workerInfo())
        self.assertTrue(self.anim.workerInfo()["Running"])
        self.assertTrue(self.anim.waitWorkers(300))
        self.assertEqual(self.anim.workerInfo()["Failed"], 0, self.anim.workerInfo())
        info = pool.info()
        self.assertGreaterEqual(info["Moves"], 1, info)
        self.assertEqual(info["Reopens"], 0, info)
        self.assertGreater(self.anim.cacheInfo()["Prepared"], 0)
        times = self.anim.frames()
        theirs = []
        for t in times:
            self.anim.Time = t
            theirs.append(self.frameFacts(cut))
            self.assertAlmostEqual(cut.Shape.BoundBox.XLength, 40)
        # Each the frame made here
        self.anim.Cache = False
        for facts, t in zip(theirs, times):
            self.anim.Time = t
            self.assertEqual(self.frameFacts(cut), facts, t)
        self.anim.stop()
        self.assertAlmostEqual(box.Length.Value, 40)

    def testAFrameMeshedAsTheViewMeshesIt(self):
        """A worker told how the view meshes an object writes its shape with
        that mesh (docs/WorkerProcess.md sec 14): the view taking the frame
        finds it made. Here the file is the proof, near three times the size;
        the pictures are tests/gui/animation-workers.py's"""
        _box, cut = self.workerScene()
        self.anim.activate()
        tables = _temp.mkdtemp(prefix="TestAnimationTables")
        self.addCleanup(shutil.rmtree, tables, True)
        sizes = {}
        for kind, display in (("plain", {}), ("meshed", {"Cut": "mesh 0.5 28.5"}),
                              ("unknown", {"Cut": "something else"})):
            path = os.path.join(tables, kind + ".wframe")
            # From another frame: one written again where it stands
            # recomputes nothing, and writes nothing
            self.anim.writeFrame(0, os.path.join(tables, "between.wframe"), tables)
            written = self.anim.writeFrame(3, path, tables, display)
            self.assertEqual(written["Bytes"], os.path.getsize(path))
            sizes[kind] = written["Bytes"]
        self.assertGreater(sizes["meshed"], 2 * sizes["plain"], sizes)
        self.assertEqual(sizes["unknown"], sizes["plain"], sizes)
        self.assertTrue(cut.Shape.isValid())

    def testAnEditBesideTheFramesLeavesThem(self):
        """An edit of what no frame is made from drops nothing: the jobs
        run on, on the copy they were queued for"""
        _box, cut = self.workerScene()
        beside = self.doc.addObject("App::FeatureTest", "Beside")
        self.doc.recompute()
        self.anim.Cache = True
        self.anim.activate()
        self.assertGreater(self.anim.prepareFrames(force=True), 0)
        self.doc.openTransaction("Edit")
        beside.Integer = 3
        self.doc.commitTransaction()
        self.assertTrue(self.anim.workerInfo()["Running"])
        self.assertTrue(App.workerPool(self.doc).info()["Stale"])
        self.assertTrue(self.anim.waitWorkers(300))
        info = self.anim.workerInfo()
        self.assertEqual(info["Failed"], 0, info)
        self.assertEqual(self.anim.cacheInfo()["Times"], self.anim.frames())
        self.assertGreater(self.anim.cacheInfo()["Prepared"], 0)
        self.assertTrue(cut.Shape.isValid())

    def testAStepShownOrHiddenLeavesTheJobs(self):
        """What no result reads, the Visibility of a step of the chain,
        drops no job and no frame (docs/WorkerProcess.md sec 17)"""
        box, cut = self.workerScene()
        self.anim.Cache = True
        self.anim.activate()
        self.assertGreater(self.anim.prepareFrames(force=True), 0)
        box.Visibility = False
        self.assertTrue(self.anim.workerInfo()["Running"])
        self.assertTrue(self.anim.waitWorkers(300))
        info = self.anim.workerInfo()
        self.assertEqual(info["Failed"], 0, info)
        self.assertEqual(self.anim.cacheInfo()["Times"], self.anim.frames())
        box.Visibility = True
        self.assertEqual(self.anim.cacheInfo()["Times"], self.anim.frames())
        self.assertTrue(cut.Shape.isValid())

    def testWorkersRefuseWhatTheyCannotRecompute(self):
        # A Python feature of a class only this process has
        self.cacheScene()
        self.workerSettings(1)
        self.anim.Cache = True
        self.anim.activate()
        self.assertEqual(self.anim.prepareFrames(force=True), 1)
        self.anim.waitWorkers(120)
        info = self.anim.workerInfo()
        self.assertFalse(info["Running"])
        # The copy's restore names the class it could not make
        # (docs/WorkerProcess.md sec 72)
        self.assertIn("TestAnimation.Twice) cannot be restored in a worker", info["Reason"])
        self.assertEqual(self.anim.cacheInfo()["Prepared"], 0)
        for t in self.anim.frames():
            self.anim.Time = t
            self.assertAlmostEqual(self.obj.G, 2 * self.obj.F)

    def testWorkersOnlyWhereTheyPay(self):
        _box, cut = self.workerScene()
        self.anim.activate()
        self.assertEqual(self.anim.prepareFrames(force=True), 0)
        self.assertIn("Cache is off", self.anim.workerInfo()["Reason"])
        self.anim.Cache = True
        self.framesHere(cut)
        kept = self.anim.cacheInfo()["Times"]
        self.assertEqual(self.anim.prepareFrames(kept, force=True), 0)
        self.assertEqual(self.anim.workerInfo()["Reason"], "every frame is kept")
        # Frames this quick are made here sooner than a process starts
        keep = self.anim.cacheInfo()["Times"][0]
        self.anim.Time = keep
        self.anim.clearCache()
        self.anim.Time = keep + 0.1
        self.assertEqual(self.anim.prepareFrames(), 0)
        self.assertIn("quicker", self.anim.workerInfo()["Reason"])
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 0)
        self.assertEqual(self.anim.prepareFrames(force=True), 0)
        self.assertIn("workers are off", self.anim.workerInfo()["Reason"])
        self.assertEqual(self.anim.prepareFrames([], force=True), 0)

    def testVideoFormats(self):
        from freecad import videoexport

        known = videoexport.formats()
        self.assertEqual(known[-1], ("PNG image sequence", ".png"))
        self.assertEqual(videoexport.frameName("/tmp/out.png", 7), "/tmp/out_00007.png")
        with self.assertRaises(ValueError):
            videoexport.encode("/tmp/out.xyz", ["a.png"], 10)
        with self.assertRaises(ValueError):
            videoexport.encode("/tmp/out.gif", [], 10)

    def _videoSetup(self, codecs, kind):
        """-> (videoexport, encoder, PNG frames) for a video test, failing
        with what there is when no encoder of `codecs` is to be had"""
        from freecad import videoexport
        from PIL import Image

        encoder = videoexport.videoEncoder()
        self.assertIsNotNone(
            encoder,
            "no video encoder: no PyAV, and no ffmpeg at %s or on the PATH"
            % os.path.join(os.path.dirname(sys.executable), "ffmpeg"),
        )
        av = videoexport._av()
        if av is not None:
            have = [c for c in codecs if c in av.codecs_available]
            there = sorted(
                c
                for c in av.codecs_available
                if any(k in c for k in ("264", "mpeg4", "vpx", "vp9", "av1"))
            )
        else:
            have = [c for c in codecs if videoexport._ffmpegHas(c)]
            there = "ffmpeg -encoders"
        self.assertTrue(have, "no %s encoder by %s; there are %s" % (kind, encoder, there))

        folder = _temp.mkdtemp(prefix="Video")
        files = []
        for i in range(12):
            files.append(os.path.join(folder, "f%02d.png" % i))
            Image.new("RGB", (64, 48), (20 * i, 100, 255 - 20 * i)).save(files[-1])
        return videoexport, encoder, files

    @staticmethod
    def _videoOf(videoexport, path):
        """-> (codec, frames decoded) of the file's video"""
        import re

        from freecad import hiddenprocess

        av = videoexport._av()
        if av is not None:
            with av.open(path) as f:
                s = f.streams.video[0]
                # the codec's own name, not its decoder's (libdav1d for av1)
                return s.codec_context.codec.canonical_name, sum(1 for _ in f.decode(s))
        out = hiddenprocess.run(
            [videoexport._ffmpeg(), "-hide_banner", "-i", path, "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=False,
        ).stderr
        name = re.findall(r"Video: (\w+)", out)
        frames = re.findall(r"frame=\s*(\d+)", out)
        return (name[0] if name else None), (int(frames[-1]) if frames else 0)

    def testMp4IsH264(self):
        """An .mp4 is H.264, which every web browser plays, whenever an H.264
        encoder is to be had -- openh264, in the LGPL ffmpeg we ship, or
        x264 in a GPL one; and when it falls back to MPEG-4 Part 2, which
        browsers do not play, the Report view says so (794)."""
        from unittest import mock

        videoexport, encoder, files = self._videoSetup(("libopenh264", "libx264"), "H.264")
        folder = os.path.dirname(files[0])

        mp4 = os.path.join(folder, "out.mp4")
        with mock.patch.object(videoexport.App.Console, "PrintWarning") as warned:
            self.assertEqual(videoexport.encode(mp4, files, 10), encoder)
        self.assertEqual(self._videoOf(videoexport, mp4), ("h264", 12))
        warned.assert_not_called()

        # No H.264 to be had: MPEG-4 Part 2, and the Report view says so
        old = os.path.join(folder, "old.mp4")
        with mock.patch.dict(videoexport.CODECS, {".mp4": ("mpeg4",)}):
            with mock.patch.object(videoexport.App.Console, "PrintWarning") as warned:
                videoexport.encode(old, files, 10)
        self.assertEqual(self._videoOf(videoexport, old), ("mpeg4", 12))
        self.assertEqual(warned.call_count, 1)
        self.assertIn("web browsers may not play", warned.call_args[0][0])

    def testWebmIsWritten(self):
        """A .webm is written in our build too: VP9 where libvpx is, else
        AV1 by SVT-AV1 or libaom, which the LGPL ffmpeg has (794)."""
        from unittest import mock

        codecs = ("libvpx-vp9", "libsvtav1", "libaom-av1")
        videoexport, encoder, files = self._videoSetup(codecs, "WebM (VP9 or AV1)")
        self.assertIn(".webm", [ext for _label, ext in videoexport.formats()])
        av = videoexport._av()
        vp9 = (av is not None and "libvpx-vp9" in av.codecs_available) or (
            av is None and videoexport._ffmpegHas("libvpx-vp9")
        )

        webm = os.path.join(os.path.dirname(files[0]), "out.webm")
        self.assertEqual(videoexport.encode(webm, files, 10), encoder)
        self.assertEqual(self._videoOf(videoexport, webm), ("vp9" if vp9 else "av1", 12))

        # each AV1 encoder there is, on its own
        for codec in codecs[1:]:
            if av is not None and codec not in av.codecs_available:
                continue
            if av is None and not videoexport._ffmpegHas(codec):
                continue
            path = os.path.join(os.path.dirname(files[0]), codec + ".webm")
            with mock.patch.dict(videoexport.CODECS, {".webm": (codec,)}):
                videoexport.encode(path, files, 10)
            self.assertEqual(self._videoOf(videoexport, path), ("av1", 12), codec)

    def testErrors(self):
        with self.assertRaises(Exception):
            self.anim.addKey("Nothing.F", 0.0)
        with self.assertRaises(Exception):
            self.anim.addKey("Obj.F", 0.0, interp="Wobbly")
        with self.assertRaises(Exception):
            self.anim.addKey("Anim.Speed", 0.0)
        with self.assertRaises(Exception):
            self.anim.removeKey("Obj.F", 0.0)
        with self.assertRaises(TypeError):
            self.anim.Tracks = []


if __name__ == "__main__":
    unittest.main()
