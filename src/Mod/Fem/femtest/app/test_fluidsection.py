# SPDX-License-Identifier: LGPL-2.1-or-later

"""The sections of a pipe network in CalculiX's input file"""

import io
import types
import unittest

import FreeCAD

import ObjectsFem


class TestFluidSection(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("FluidSection")
        self.section = ObjectsFem.makeElementFluid1D(self.doc, "Pipe")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def written(self, kind):
        """The lines under the section's card"""
        from femsolver.calculix import write_femelement_geometry

        self.section.LiquidSectionType = kind
        sets = {"ccx_elset": [1], "ccx_elset_name": "Pipe", "mat_obj_name": "Water"}
        sets["fluidsection_obj"] = self.section
        file = io.StringIO()
        write_femelement_geometry.write_femelement_geometry(
            file, types.SimpleNamespace(mat_geo_sets=[sets])
        )
        lines = file.getvalue().splitlines()
        cards = [i for i, line in enumerate(lines) if line.startswith("*FLUID SECTION")]
        self.assertEqual(len(cards), 1)
        return [line for line in lines[cards[0] + 1 :] if line]

    def testEveryKindIsWritten(self):
        for kind in self.section.getEnumerationsOfProperty("LiquidSectionType"):
            with self.subTest(kind):
                for line in self.written(kind):
                    # a pump's first value is empty
                    self.assertTrue([float(value) for value in line.split(",") if value])

    def testAPipeByWhiteColebrook(self):
        """Area, diameter, length (ccx takes the element's), grain diameter, form factor"""
        self.section.ColebrookeArea = "20 mm^2"
        self.section.ColebrookeRadius = "1.5 mm"
        self.section.ColebrookeGrainDiameter = "0.0025 mm"
        self.section.ColebrookeFormFactor = 1.0
        self.assertEqual(self.written("PIPE WHITE-COLEBROOK"), ["20,3,-1,0.0025,1"])

    def testAPump(self):
        """An empty value, then flow and head by turns, eight values in each line but the last"""
        self.section.PumpFlowRate = [0, 1, 2, 3, 4]
        self.section.PumpHeadLoss = [30, 29.5, 26, 23, 18]
        self.assertEqual(self.written("LIQUID PUMP"), [",0,30,1,29.5,2,26,3", "23,4,18"])
        self.section.PumpFlowRate = [0, 1, 2, 3]
        self.section.PumpHeadLoss = [30, 29, 26, 23]
        self.assertEqual(self.written("LIQUID PUMP"), [",0,30,1,29,2,26,3", "23"])
