# SPDX-License-Identifier: LGPL-2.1-or-later

"""The bill of materials lists an assembly's components only (register 749).

A joint's two sides are element bindings (Part::ElementBinding), children of
the assembly and shapes, so the BOM's walk over the assembly's children took
each one for a part: an assembly of 6 parts and 5 joints listed 16 rows. The
assembly itself does not count them as components."""

import UtilsAssembly

from AssemblyTests.TestJoints import JointTestBase, plc


class TestBomComponents(JointTestBase):
    def build(self):
        parts = [self.box("Box%d" % i, plc(40 * i, 0, 0)) for i in range(4)]
        parts += [
            self.cylinder("CylA", 5, 20, plc(0, 60, 0)),
            self.cylinder("CylB", 8, 6, plc(40, 60, 0)),
        ]
        a = self.assembly
        a.makeJoint("Fixed", (parts[0], "Face6"), (parts[1], "Face5"))
        a.makeJoint("Revolute", (parts[1], "Face6"), (parts[2], "Face5"))
        a.makeJoint("Slider", (parts[2], "Face6"), (parts[3], "Face5"))
        a.makeJoint("Revolute", (parts[3], "Face6"), (parts[4], "Face3"))
        a.makeJoint("Cylindrical", (parts[4], "Face1"), (parts[5], "Face1"))
        self.doc.recompute()
        return parts

    def testComponentsOnly(self):
        """6 parts and 5 joints: the BOM has 6 rows, the parts"""
        parts = self.build()
        bindings = [o for o in self.doc.Objects if o.isDerivedFrom("Part::ElementBinding")]
        self.assertEqual(len(bindings), 10)
        bom = UtilsAssembly.getBomGroup(self.assembly).newObject(
            "Assembly::BomObject", "Bill of Materials"
        )
        bom.recompute()
        rows = bom.getRows()
        self.assertEqual(
            sorted(obj.Name for _, obj in rows),
            sorted(p.Name for p in parts),
            [(index, obj.Name, obj.TypeId) for index, obj in rows],
        )
        self.assertEqual([index for index, _ in rows], [str(i + 1) for i in range(6)])
