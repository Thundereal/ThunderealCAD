# SPDX-License-Identifier: LGPL-2.1-or-later

"""A constraint whose face or edge is gone from the model (register 1375)"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import ObjectsFem
import Part

from FreeCAD import Vector


class TestConstraintReferences(unittest.TestCase):
    """
    The block has a round hole and a slot. Moved away, their faces are gone from
    the model; moved back, they are there again
    """

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.doc = FreeCAD.newDocument("ConstraintReferences")
        self.doc.UndoMode = 1
        box = self.doc.addObject("Part::Box", "Block")
        box.Length = 40
        self.drill = self.doc.addObject("Part::Cylinder", "Drill")
        self.drill.Placement.Base = Vector(5, 5, 0)
        self.slot = self.doc.addObject("Part::Box", "Slot")
        self.slot.Placement.Base = Vector(20, 0, 6)
        first = self.doc.addObject("Part::Cut", "First")
        first.Base, first.Tool = box, self.slot
        self.cut = self.doc.addObject("Part::Cut", "Cut")
        self.cut.Base, self.cut.Tool = first, self.drill
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def face(self, wanted):
        """The name of the first face of which wanted is true"""
        for index, face in enumerate(self.cut.Shape.Faces):
            if wanted(face):
                return "Face{}".format(index + 1)
        return None

    def hole(self):
        return self.face(lambda face: isinstance(face.Surface, Part.Cylinder))

    def floor(self):
        """The slot's floor"""
        return self.face(lambda f: f.BoundBox.ZLength < 1e-6 and abs(f.CenterOfMass.z - 6) < 1e-6)

    def outside(self):
        """A face that is always there"""
        return self.face(lambda f: f.BoundBox.XMax < 1e-6)

    def drill_at(self, x):
        self.drill.Placement.Base = Vector(x, 5, 0)
        self.doc.recompute()

    def whole(self):
        """Hole and slot are where they were at first"""
        self.drill.Placement.Base = Vector(5, 5, 0)
        self.slot.Placement.Base = Vector(20, 0, 6)
        self.doc.recompute()

    def make(self, name, sub=None):
        constraint = getattr(ObjectsFem, "makeConstraint" + name)(self.doc, name)
        if name == "Transform":
            constraint.TransformType = "Cylindrical"
        constraint.References = [(self.cut, sub or self.hole())]
        self.doc.recompute()
        self.check_good(constraint)
        return constraint

    def check_good(self, constraint):
        self.assertNotIn("Invalid", constraint.State, constraint.getStatusString())

    def check_lost(self, constraint, name):
        """The constraint is in error, and the text says which face of which object"""
        self.assertIn("Invalid", constraint.State)
        text = constraint.getStatusString()
        self.assertIn(name, text)
        self.assertNotIn("?", text)
        self.assertIn(self.cut.Label, text)
        # what the constraint sits on is not at fault
        self.assertNotIn("Invalid", self.cut.State)

    def check_seat(self, constraint, x):
        self.assertAlmostEqual(constraint.BasePoint.x, x)
        self.assertAlmostEqual(constraint.BasePoint.y, 5)
        self.assertAlmostEqual(abs(constraint.Axis.z), 1)

    def there_and_back(self, name):
        constraint = self.make(name)
        lost = self.hole()
        self.drill_at(500)
        self.assertIsNone(self.hole())
        self.check_lost(constraint, lost)
        self.drill_at(10)
        self.check_good(constraint)
        self.assertEqual(constraint.References, [(self.cut, (self.hole(),))])
        return constraint

    def test_transform(self):
        self.check_seat(self.there_and_back("Transform"), 10)

    def test_bearing(self):
        self.check_seat(self.there_and_back("Bearing"), 10)

    def test_gear(self):
        self.check_seat(self.there_and_back("Gear"), 10)

    def test_pulley(self):
        self.check_seat(self.there_and_back("Pulley"), 10)

    def test_others(self):
        for name in ("Fixed", "Pressure", "Heatflux", "Force", "PlaneRotation"):
            with self.subTest(name):
                self.whole()
                self.there_and_back(name)

    def test_undo_and_redo(self):
        constraint = self.make("Transform")
        lost = self.hole()
        self.doc.openTransaction("away")
        self.drill_at(500)
        self.doc.commitTransaction()
        self.check_lost(constraint, lost)
        self.doc.undo()
        self.doc.recompute()
        self.check_good(constraint)
        self.check_seat(constraint, 5)
        self.assertEqual(constraint.References, [(self.cut, (self.hole(),))])
        self.doc.redo()
        self.doc.recompute()
        self.check_lost(constraint, lost)

    def test_saved_and_opened(self):
        for name in ("Transform", "Bearing"):
            with self.subTest(name):
                self.whole()
                constraint = self.make(name)
                lost = self.hole()
                self.drill_at(500)
                path = os.path.join(self.dir, name + ".FCStd")
                self.doc.saveAs(path)
                FreeCAD.closeDocument(self.doc.Name)
                self.doc = FreeCAD.openDocument(path)
                self.drill, self.slot, self.cut = self.doc.Drill, self.doc.Slot, self.doc.Cut
                constraint = self.doc.getObject(name)
                self.assertIn("Invalid", constraint.State)
                self.doc.recompute(None, True)
                self.check_lost(constraint, lost)
                self.drill_at(5)
                self.check_good(constraint)
                self.check_seat(constraint, 5)

    def test_a_face_that_never_was(self):
        for name in ("Transform", "Bearing"):
            with self.subTest(name):
                self.whole()
                constraint = self.make(name)
                constraint.References = [(self.cut, "Face99")]
                self.doc.recompute()
                self.check_lost(constraint, "Face99")

    def test_one_of_two(self):
        """The first face is there, the second is not"""
        constraint = self.make("Fixed")
        lost = self.hole()
        constraint.References = [(self.cut, self.outside()), (self.cut, lost)]
        self.doc.recompute()
        self.check_good(constraint)
        self.drill_at(500)
        self.check_lost(constraint, lost)

    def test_values_while_the_face_is_gone(self):
        """Its other values can be changed"""
        constraint = self.make("Bearing")
        lost = self.hole()
        constraint.Location = (self.cut, [self.floor()])
        self.doc.recompute()
        self.check_good(constraint)
        self.drill_at(500)
        constraint.Dist = 3
        self.doc.recompute()
        self.check_lost(constraint, lost)

    def test_location_gone(self):
        constraint = self.make("Bearing")
        lost = self.floor()
        constraint.Location = (self.cut, [lost])
        self.doc.recompute()
        self.check_good(constraint)
        self.assertAlmostEqual(constraint.BasePoint.z, 6)
        self.slot.Placement.Base = Vector(500, 0, 6)
        self.doc.recompute()
        self.assertIsNone(self.floor())
        self.check_lost(constraint, lost)
        constraint.Dist = 3
        self.slot.Placement.Base = Vector(20, 0, 6)
        constraint.Dist = 0
        self.doc.recompute()
        self.check_good(constraint)
        self.assertAlmostEqual(constraint.BasePoint.z, 6)

    def test_direction_gone(self):
        for name in ("Force", "Gear"):
            with self.subTest(name):
                self.whole()
                constraint = self.make(name)
                lost = self.floor()
                constraint.Direction = (self.cut, [lost])
                self.doc.recompute()
                self.check_good(constraint)
                self.assertAlmostEqual(abs(constraint.DirectionVector.z), 1)
                self.slot.Placement.Base = Vector(500, 0, 6)
                self.doc.recompute()
                self.check_lost(constraint, lost)
                self.slot.Placement.Base = Vector(20, 0, 6)
                self.doc.recompute()
                self.check_good(constraint)
                self.assertAlmostEqual(abs(constraint.DirectionVector.z), 1)
