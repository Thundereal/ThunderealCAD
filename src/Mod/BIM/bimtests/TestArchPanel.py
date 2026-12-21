# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2025 Furgo                                              *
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
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

import FreeCAD
import Part
import Arch
import ArchCommands
from bimtests import TestArchBase


class TestArchPanel(TestArchBase.TestArchBase):

    def test_makePanel(self):
        """Test the makePanel function."""
        operation = "Testing makePanel function"
        self.printTestMessage(operation)

        panel = Arch.makePanel(name="TestPanel")
        self.assertIsNotNone(panel, "makePanel failed to create a panel object.")
        self.assertEqual(panel.Label, "TestPanel", "Panel label is incorrect.")

    def _outline_with_hole(self):
        """A 100 x 60 closed outline with a 30 x 20 hole, as wires with no face."""
        V = FreeCAD.Vector
        outer = Part.makePolygon([V(0, 0, 0), V(100, 0, 0), V(100, 60, 0), V(0, 60, 0), V(0, 0, 0)])
        hole = Part.makePolygon([V(30, 20, 0), V(60, 20, 0), V(60, 40, 0), V(30, 40, 0), V(30, 20, 0)])
        outline = self.document.addObject("Part::Feature", "Outline")
        outline.Shape = Part.Compound([outer, hole])
        self.document.recompute()
        return outline

    def test_makePanelOnWireOutline(self):
        """A panel on closed wires with no face is the outline less its hole (769)."""
        operation = "Testing a panel on a wire outline with a hole"
        self.printTestMessage(operation)

        outline = self._outline_with_hole()
        panel = Arch.makePanel(outline, thickness=10)
        panel.FaceMaker = "None"
        self.document.recompute()
        self.assertNotIn("Invalid", panel.State, "The panel failed to recompute.")
        self.assertFalse(panel.Shape.isNull(), "The panel has no shape.")
        self.assertAlmostEqual(panel.Shape.Volume, (6000 - 600) * 10, places=3)

    def test_makeFaceTakesAnyListOfWires(self):
        """ArchCommands.makeFace takes a shape's Wires, a list or a tuple of wires (769)."""
        operation = "Testing ArchCommands.makeFace on sequences of wires"
        self.printTestMessage(operation)

        wires = self._outline_with_hole().Shape.Wires
        for label, arg in (("Shape.Wires", wires), ("list", list(wires)), ("tuple", tuple(wires))):
            face = ArchCommands.makeFace(arg)
            self.assertAlmostEqual(face.Area, 5400, places=3, msg="Wrong face from " + label)
        face = ArchCommands.makeFace(wires[0])
        self.assertAlmostEqual(face.Area, 6000, places=3, msg="Wrong face from a single wire")

    # TODO: remove NOT_ prefix once it is understood why Arch.makePanelCut fails
    def NOT_test_makePanelCut(self):
        """Test the makePanelCut function."""
        operation = "Testing makePanelCut function"
        self.printTestMessage(operation)

        panel = Arch.makePanel(name="TestPanel")
        panel_cut = Arch.makePanelCut(panel, name="TestPanelCut")
        self.assertIsNotNone(panel_cut, "makePanelCut failed to create a panel cut object.")
        self.assertEqual(panel_cut.Label, "TestPanelCut", "Panel cut label is incorrect.")

    # TODO: remove NOT_ prefix once it is understood why Arch.makePanelSheet fails
    def NOT_test_makePanelSheet(self):
        """Test the makePanelSheet function."""
        operation = "Testing makePanelSheet function"
        self.printTestMessage(operation)

        panel_sheet = Arch.makePanelSheet(name="TestPanelSheet")
        self.assertIsNotNone(panel_sheet, "makePanelSheet failed to create a panel sheet object.")
        self.assertEqual(panel_sheet.Label, "TestPanelSheet", "Panel sheet label is incorrect.")
