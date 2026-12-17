# SPDX-License-Identifier: LGPL-2.1-or-later

"""An undo out of an error recomputes the object (register 636).

The undo leaves the touched state the rows record (docs/TransactionLogDesign.md
2.3): for an edit a recompute followed, the clean state before it. The rows do
not carry the error, so a box put in error and the edit undone was left Invalid
and untouched, and no recompute ran it again. Now a walk that leaves an object
in error touches it last."""

import unittest

import FreeCAD as App


class UndoOutOfErrorTest(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("UndoOutOfError")
        self.doc.UndoMode = 1
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def put_in_error(self):
        self.doc.openTransaction("length 0")
        self.box.Length = 0
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assertFalse(self.box.isValid())

    def testAnUndoOutOfAnErrorRecomputesIt(self):
        self.put_in_error()
        self.doc.undo()
        self.assertAlmostEqual(self.box.Length.Value, 10.0)
        self.assertIn("Touched", self.box.State)
        self.assertEqual(self.doc.recompute(), 1)
        self.assertTrue(self.box.isValid(), self.box.getStatusString())
        self.assertAlmostEqual(self.box.Shape.Volume, 1000.0)

    def testARedoAndAnUndoAgain(self):
        self.put_in_error()
        self.doc.undo()
        self.doc.recompute()
        self.doc.redo()
        self.doc.recompute()
        self.assertFalse(self.box.isValid())
        self.doc.undo()
        self.doc.recompute()
        self.assertTrue(self.box.isValid(), self.box.getStatusString())

    def testAnUndoOfAnUnrelatedEditLeavesTheErrorAsItIs(self):
        """an object in error that the undo does not write, nor anything it
        depends on, stays in error"""
        self.put_in_error()
        other = self.doc.addObject("Part::Cylinder", "Cyl")
        self.doc.recompute()
        self.doc.openTransaction("radius")
        other.Radius = 3
        self.doc.commitTransaction()
        self.doc.recompute()
        self.doc.undo()
        self.doc.recompute()
        self.assertAlmostEqual(self.box.Length.Value, 0.0)
        self.assertFalse(self.box.isValid())
