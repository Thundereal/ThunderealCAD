# SPDX-License-Identifier: LGPL-2.1-or-later

"""A solve that leaves a joint outside its limits says so (register 750).

A plain solve does not hold a joint's limits: only a drag and a simulation
stop at them. So an edit can leave a joint outside its range -- a slide
limited to 0..5 above a plate stays where it was when the plate is made
thicker, 5 inside it -- and the solve said nothing. It now warns, naming
the joint and its value against its range, keeps the joints it found for
the joint's tree icon (getViolatedLimits()), and moves nothing for them."""

import FreeCAD as App

from AssemblyTests.TestJoints import JointTestBase, plc


class TestViolatedLimits(JointTestBase):
    def setUp(self):
        super().setUp()
        self.heard = []

        def observer(notifier, message, level):
            if "is outside its" in message:
                self.heard.append(message)

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)

    def slider(self):
        """A 60 x 40 x 10 plate, grounded; a 10 mm cube on its top on a
        Slider limited to 0..5, raised 5 to its limit"""
        plate = self.box("Plate")
        plate.Length, plate.Width, plate.Height = 60, 40, 10
        slide = self.box("Slide", plc(25, 15, 10))  # on the top: a slider leaves z free
        self.ground(plate)
        joint = self.assembly.makeJoint("Slider", (plate, "Face6"), (slide, "Face5"))
        joint.Label = "Slider"
        joint.EnableLengthMin = True
        joint.EnableLengthMax = True
        joint.LengthMin = 0
        joint.LengthMax = 5
        self.solve()
        self.assertAlmostEqual(slide.Shape.optimalBoundingBox().ZMin, 10, places=6)
        raised = App.Placement(slide.Placement)
        raised.Base.z += 5
        slide.Placement = raised
        self.solve()
        self.assertAlmostEqual(slide.Shape.optimalBoundingBox().ZMin, 15, places=6)
        return plate, slide, joint

    def testWithinRange(self):
        """At its limit, not past it: nothing said"""
        self.slider()
        self.assertEqual(self.assembly.getViolatedLimits(), [])
        self.assertEqual(self.heard, [])

    def testEditLeavesTheSlideOutside(self):
        """The plate made 20 thick: the solve names Slider, -5 against
        0..5, and moves nothing for it"""
        plate, slide, joint = self.slider()
        plate.Height = 20
        self.doc.recompute()
        start = App.Placement(slide.Placement)
        del self.heard[:]
        self.assertEqual(self.assembly.solve(), 0)
        found = self.assembly.getViolatedLimits()
        self.assertEqual(len(found), 1, found)
        v = found[0]
        self.assertEqual(v["Joint"], joint)
        self.assertEqual(v["Kind"], "Length")
        self.assertAlmostEqual(v["Value"], -5, places=6)
        self.assertEqual((v["Min"], v["Max"]), (0, 5))
        for text in ("Slider", "-5 mm", "0..5 mm"):
            self.assertIn(text, v["Message"])
        self.assertEqual(len(self.heard), 1, self.heard)
        self.assertIn(v["Message"], self.heard[0])
        self.assertTrue(slide.Placement.isSame(start, 1e-9), slide.Placement)

        # back within range: nothing said again
        plate.Height = 10
        self.doc.recompute()
        del self.heard[:]
        self.assertEqual(self.assembly.solve(), 0)
        self.assertEqual(self.assembly.getViolatedLimits(), [])
        self.assertEqual(self.heard, [])
