#***************************************************************************
#*   Copyright (c) 2011 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
#*                                                                         *
#*   This program is free software; you can redistribute it and/or modify  *
#*   it under the terms of the GNU Lesser General Public License (LGPL)    *
#*   as published by the Free Software Foundation; either version 2 of     *
#*   the License, or (at your option) any later version.                   *
#*   for detail see the LICENCE text file.                                 *
#*                                                                         *
#*   This program is distributed in the hope that it will be useful,       *
#*   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
#*   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
#*   GNU Library General Public License for more details.                  *
#*                                                                         *
#*   You should have received a copy of the GNU Library General Public     *
#*   License along with this program; if not, write to the Free Software   *
#*   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
#*   USA                                                                   *
#*                                                                         *
#***************************************************************************

import os
import tempfile
import unittest

import FreeCAD
import TestSketcherApp

App = FreeCAD

class TestMultiTransform(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestMultiTransform")

    def testMultiTransform(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        # Make first offset cube Pad
        self.PadSketch = self.Doc.addObject('Sketcher::SketchObject', 'SketchPad')
        self.Body.addObject(self.PadSketch)
        TestSketcherApp.CreateRectangleSketch(self.PadSketch, (0, 0), (10, 10))
        self.Doc.recompute()
        self.Pad = self.Doc.addObject("PartDesign::Pad", "Pad")
        self.Body.addObject(self.Pad)
        self.Pad.Profile = self.PadSketch
        self.Pad.Length = 10
        self.Doc.recompute()
        self.MultiTransform = self.Doc.addObject("PartDesign::MultiTransform","MultiTransform")
        self.Doc.recompute()
        self.MultiTransform.Originals = [self.Pad]
        self.MultiTransform.Shape = self.Pad.Shape
        self.Body.addObject(self.MultiTransform)
        self.Doc.recompute()
        self.Mirrored = self.Doc.addObject("PartDesign::Mirrored","Mirrored")
        self.Mirrored.MirrorPlane = (self.PadSketch, ["H_Axis"])
        self.Body.addObject(self.Mirrored)
        self.LinearPattern = self.Doc.addObject("PartDesign::LinearPattern","LinearPattern")
        self.LinearPattern.Direction = (self.PadSketch, ["H_Axis"])
        self.LinearPattern.Length = 20
        self.LinearPattern.Occurrences = 3
        self.Body.addObject(self.LinearPattern)
        self.PolarPattern = self.Doc.addObject("PartDesign::PolarPattern","PolarPattern")
        self.PolarPattern.Axis = (self.PadSketch, ["N_Axis"])
        self.PolarPattern.Angle = 360
        self.PolarPattern.Occurrences = 4
        self.Body.addObject(self.PolarPattern)
        self.MultiTransform.Transformations = [self.Mirrored,self.LinearPattern,self.PolarPattern]
        self.Doc.recompute()
        self.assertAlmostEqual(self.MultiTransform.Shape.Volume, 20000)

    def block(self):
        """A block with a hole in its corner; the body and the hole"""
        body = self.Doc.addObject("PartDesign::Body", "Body")
        block = body.newObject("PartDesign::AdditiveBox", "Block")
        block.Length, block.Width, block.Height = 40, 40, 10
        hole = body.newObject("PartDesign::SubtractiveBox", "Hole")
        hole.Length, hole.Width, hole.Height = 2, 2, 10
        hole.Placement.Base = App.Vector(4, 4, 0)
        self.Doc.recompute()
        return body, hole

    def steps(self, body):
        """Two patterns made one after the other, as features of the body"""
        origin = {o.Role: o for o in body.Origin.OriginFeatures}
        first = body.newObject("PartDesign::LinearPattern", "AlongX")
        first.Direction = (origin["X_Axis"], [""])
        second = body.newObject("PartDesign::LinearPattern", "AlongY")
        second.Direction = (origin["Y_Axis"], [""])
        for step in (first, second):
            step.Length, step.Occurrences = 20, 2
        return [first, second]

    def testStepsMadeBeforeItAreNotItsBase(self):
        for order in (1, -1):
            with self.subTest(order=order):
                body, hole = self.block()
                steps = self.steps(body)
                multi = body.newObject("PartDesign::MultiTransform", "Multi")
                multi.Originals = [hole]
                self.assertEqual(multi.BaseFeature, steps[1])
                multi.Transformations = steps[::order]
                self.assertEqual(multi.BaseFeature, hole)
                self.assertEqual([s.BaseFeature for s in steps], [None, None])
                self.Doc.recompute()
                self.assertTrue(multi.isValid(), multi.State)
                self.assertAlmostEqual(multi.Shape.Volume, 16000 - 4 * 40)

    def shown(self, body):
        """The features shown that are no step of a MultiTransform"""
        inner = [s for o in body.Group for s in getattr(o, "Transformations", [])]
        return [o.Name.rstrip("0123456789") for o in body.Group
                if o.Visibility and o.isDerivedFrom("PartDesign::Feature") and o not in inner]

    def testASolidIsShownWhenWhatItWasSeenThroughIsAStep(self):
        """1698: a new feature hides the one before it, and a step shows nothing"""
        self.Doc.UndoMode = 1
        # the MultiTransform first, its steps taken in at once or one by one
        for at_once in (True, False):
            with self.subTest(at_once=at_once):
                body, hole = self.block()
                multi = body.newObject("PartDesign::MultiTransform", "Multi")
                multi.Originals = [hole]
                self.assertEqual(self.shown(body), ["Multi"])
                if at_once:
                    steps = self.steps(body)
                    self.assertEqual(self.shown(body), ["AlongY"])
                    self.Doc.openTransaction("Take in")
                    multi.Transformations = steps
                    self.Doc.commitTransaction()
                    self.assertEqual(self.shown(body), ["Multi"])
                    self.Doc.undo()
                    self.assertEqual(self.shown(body), ["AlongY"])
                    self.Doc.redo()
                else:
                    for kind in ("PartDesign::Mirrored", "PartDesign::Scaled"):
                        step = body.newObject(kind, "Step")
                        self.assertEqual(self.shown(body), ["Step"])
                        multi.Transformations = multi.Transformations + [step]
                        self.assertEqual(self.shown(body), ["Multi"])
                self.assertEqual(self.shown(body), ["Multi"])
        # the steps first
        body, hole = self.block()
        steps = self.steps(body)
        multi = body.newObject("PartDesign::MultiTransform", "Multi")
        multi.Transformations = steps
        self.assertEqual(self.shown(body), ["Multi"])

    def testUndoOfTakingInAfterAReopen(self):
        """What is shown is the same as in the session that made the file"""
        body, hole = self.block()
        multi = body.newObject("PartDesign::MultiTransform", "Multi")
        multi.Originals = [hole]
        self.steps(body)
        self.Doc.recompute()
        with tempfile.TemporaryDirectory() as folder:
            for end in (".FCStd", ".TStd"):
                with self.subTest(end=end):
                    path = os.path.join(folder, "multi" + end)
                    self.Doc.saveCopy(path)
                    doc = App.openDocument(path)
                    try:
                        doc.UndoMode = 1
                        body, multi = doc.Body, doc.Multi
                        self.assertEqual(self.shown(body), ["AlongY"])
                        doc.openTransaction("Take in")
                        multi.Transformations = [doc.AlongX, doc.AlongY]
                        doc.recompute()
                        doc.commitTransaction()
                        self.assertTrue(multi.isValid(), multi.State)
                        for _ in range(2):
                            self.assertEqual(self.shown(body), ["Multi"])
                            doc.undo()
                            self.assertEqual(self.shown(body), ["AlongY"])
                            self.assertEqual(doc.AlongY.BaseFeature, doc.AlongX)
                            self.assertEqual(doc.AlongX.BaseFeature, multi)
                            doc.redo()
                            self.assertEqual(multi.BaseFeature, doc.Hole)
                        # and with its steps in the file
                        doc.save()
                        App.closeDocument(doc.Name)
                        doc = App.openDocument(path)
                        self.assertEqual(self.shown(doc.Body), ["Multi"])
                        self.assertEqual(doc.Multi.BaseFeature, doc.Hole)
                    finally:
                        App.closeDocument(doc.Name)

    def testStepsDoNotShowWhatIsHiddenOnPurpose(self):
        body, hole = self.block()
        multi = body.newObject("PartDesign::MultiTransform", "Multi")
        multi.Originals = [hole]
        steps = self.steps(body)
        multi.Transformations = steps
        # a feature after it is what the solid is seen through
        after = body.newObject("PartDesign::AdditiveBox", "After")
        self.Doc.recompute()
        self.assertEqual(self.shown(body), ["After"])
        multi.Transformations = steps[::-1]
        self.assertEqual(self.shown(body), ["After"])
        after.Visibility = False
        multi.Transformations = steps
        self.assertEqual(self.shown(body), [])
        # a step made after that one: the last feature is shown again, not this
        after.Visibility = True
        step = body.newObject("PartDesign::Mirrored", "Step")
        self.assertEqual(self.shown(body), ["Step"])
        multi.Transformations = steps + [step]
        self.assertEqual(self.shown(body), ["After"])

    def tearDown(self):
        #closing doc
        FreeCAD.closeDocument("PartDesignTestMultiTransform")
        #print ("omit closing document for debugging")

