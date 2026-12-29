# SPDX-License-Identifier: LGPL-2.1-or-later

"""The sections of a pipe network in CalculiX's input file"""

import io
import math
import os
import shutil
import tempfile
import types
import unittest

import FreeCAD

import ObjectsFem
from femsolver import settings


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

    def testANewPump(self):
        """Its curve in the units of the panel, mm^3/s and mm: up to 1.5 m^3/h and 30 m"""
        self.assertEqual(list(self.section.PumpFlowRate), [0, 1.04e5, 2.08e5, 3.13e5, 4.17e5])
        self.assertEqual(list(self.section.PumpHeadLoss), [30000, 29170, 26670, 23330, 18330])

    def testAPumpOfAnEarlierVersionKeepsItsCurve(self):
        doc = FreeCAD.openDocument(
            os.path.join(
                FreeCAD.getHomePath(), "Mod/Fem/femtest/data/open/all_objects_de9b3fb438.FCStd"
            )
        )
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        pumps = [obj for obj in doc.Objects if hasattr(obj, "PumpFlowRate")]
        self.assertEqual(len(pumps), 1)
        self.assertEqual(list(pumps[0].PumpFlowRate), [0, 1.04e-4, 2.08e-4, 3.13e-4, 4.17e-4])
        self.assertEqual(list(pumps[0].PumpHeadLoss), [30, 29.17, 26.67, 23.33, 18.33])

    @unittest.skipUnless(settings.get_binary("Calculix", silent=True), "no CalculiX")
    def testANewPumpAndAPipe(self):
        """The pump drives water through a pipe, from 0.1 MPa to 0.1 MPa. By hand: the friction of
        the pipe, by Colebrook, is the head of the curve"""
        for diameter, length, by_hand in ((4, 5, 0.05075), (8, 20, 0.1475), (16, 100, 0.3385)):
            with self.subTest(diameter=diameter, length=length):
                self.assertAlmostEqual(
                    self.flow(diameter, 1000 * length), by_hand, delta=0.005 * by_hand
                )

    def testTheFlowAPumpBeginsWith(self):
        """Half of the curve's largest one, 4.17e5 mm^3/s of water, at the pump's middle node"""
        fea = self.network(8, 20000)
        with open(fea.inp_file_name, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("\n*INITIAL CONDITIONS, TYPE=MASS FLOW\n4,0.0002085\n", text)
        self.assertLess(text.index("*INITIAL CONDITIONS"), text.index("*STEP"))
        self.section.Document.getObject("Pump").LiquidSectionType = "PIPE WHITE-COLEBROOK"
        fea.write_inp_file()
        with open(fea.inp_file_name, encoding="utf-8") as f:
            self.assertNotIn("*INITIAL CONDITIONS", f.read())

    def flow(self, diameter, length):
        """Of a new pump and a pipe, in kg/s"""
        fea = self.network(diameter, length)
        self.assertEqual(fea.ccx_run(), 0)
        fea.load_results()
        results = [obj for obj in fea.analysis.Group if obj.isDerivedFrom("Fem::FemResultObject")]
        self.assertEqual(len(results), 1)
        return max(abs(value) for value in results[0].MassFlowRate)

    def network(self, diameter, length):
        """Its input file written"""
        import Fem
        import Part
        from femtools import ccxtools

        folder = tempfile.mkdtemp(prefix="fluid-section-")
        self.addCleanup(shutil.rmtree, folder, True)
        ends = [0, 10, 20, 20 + length, 30 + length]
        at = [FreeCAD.Vector(0, y, 0) for y in ends]
        wire = self.doc.addObject("Part::Feature", "Wire")
        wire.Shape = Part.Wire([Part.makeLine(a, b) for a, b in zip(at, at[1:])])
        analysis = ObjectsFem.makeAnalysis(self.doc, "Analysis")
        solver = ObjectsFem.makeSolverCalculiXCcxTools(self.doc, "Solver")
        solver.AnalysisType = "thermomech"
        solver.ThermoMechType = "pure heat transfer"
        inlet, pump, outlet = (
            ObjectsFem.makeElementFluid1D(self.doc, name) for name in ("Inlet", "Pump", "Outlet")
        )
        pump.LiquidSectionType = "LIQUID PUMP"
        pipe = ObjectsFem.makeElementFluid1D(self.doc, "Pipe")
        pipe.LiquidSectionType = "PIPE WHITE-COLEBROOK"
        pipe.ColebrookeArea = math.pi * diameter**2 / 4
        pipe.ColebrookeRadius = diameter / 2
        outlet.LiquidSectionType = "PIPE OUTLET"
        inlet.InletPressure = outlet.OutletPressure = 0.1
        for i, section in enumerate((inlet, pump, pipe, outlet)):
            section.References = [(wire, f"Edge{i + 1}")]
        water = ObjectsFem.makeMaterialFluid(self.doc, "Water")
        card = water.Material
        card.update({"Name": "Water", "Density": "1000 kg/m^3", "SpecificHeat": "4217 J/kg/K"})
        card.update({"KinematicViscosity": "1 mm^2/s", "ThermalConductivity": "0.59 W/m/K"})
        water.Material = card
        gravity = ObjectsFem.makeConstraintSelfWeight(self.doc, "Gravity")
        gravity.GravityDirection = (-1, 0, 0)
        gravity.GravityAcceleration = "9810 mm/s^2"
        mesh = ObjectsFem.makeMeshGmsh(self.doc, "Mesh")
        nodes = Fem.FemMesh()
        for i in range(4):
            nodes.addNode(0, ends[i], 0, 2 * i + 1)
            nodes.addNode(0, (ends[i] + ends[i + 1]) / 2, 0, 2 * i + 2)
        nodes.addNode(0, ends[4], 0, 9)
        for i in range(4):
            nodes.addEdge([2 * i + 1, 2 * i + 3, 2 * i + 2])
        mesh.FemMesh = nodes
        for obj in (solver, inlet, pump, pipe, outlet, water, gravity, mesh):
            analysis.addObject(obj)
        self.doc.recompute()

        fea = ccxtools.FemToolsCcx(analysis, solver, test_mode=False)
        fea.update_objects()
        fea.setup_working_dir(folder)
        fea.setup_ccx()
        fea.write_inp_file()
        return fea
