# SPDX-License-Identifier: LGPL-2.1-or-later

"""Names, choices, formulas and numbers in the files of the solvers and meshers (1365)"""

import io
import os
import shutil
import tempfile
import types
import unittest

import FreeCAD

import ObjectsFem
from femtools import solvertexts

OTHER = "Of another program"
# Greek and Chinese: no code page of Windows has both, and the files are UTF-8 (1456)
FOREIGN = "\u0391\u03c4\u03c3\u03ac\u03bb\u03b9 \u94a2"


class _Texts(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="solver-texts-")
        self.doc = FreeCAD.newDocument("SolverTexts")
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def assertRefused(self, obj, what):
        """No file is written, and the error says of which object and which text"""
        with self.assertRaises(solvertexts.TextError) as caught:
            self.written()
        self.assertIn(obj.Name, str(caught.exception))
        self.assertIn(what, str(caught.exception))


class TestGmshTexts(_Texts):
    def setUp(self):
        super().setUp()
        self.mesh = ObjectsFem.makeMeshGmsh(self.doc, "Mesh")
        self.mesh.Shape = self.box
        self.mesh.WorkingDirectory = self.dir

    def written(self):
        """The file for Gmsh, no Gmsh needed"""
        from femmesh import gmshtools

        tools = gmshtools.GmshTools(self.mesh)
        tools.load_properties()
        tools.update_mesh_data()
        tools.get_tmp_file_paths()
        tools.write_geo()
        with open(os.path.join(self.dir, "shape2mesh.geo"), encoding="utf-8") as f:
            return f.read()

    def testAFolderOfAnyName(self):
        self.dir = os.path.join(self.dir, FOREIGN)
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        self.mesh.WorkingDirectory = self.dir
        self.assertIn(FOREIGN, self.written())

    def testGmshInAFolderOfAnyName(self):
        from femmesh import gmshtools

        try:
            gmshtools.GmshTools(self.mesh).get_gmsh_command()
        except gmshtools.GmshError:
            self.skipTest("no Gmsh")
        self.dir = os.path.join(self.dir, FOREIGN)
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        self.mesh.WorkingDirectory = self.dir
        gmshtools.GmshTools(self.mesh).create_mesh()
        self.assertGreater(self.mesh.FemMesh.NodeCount, 0)

    def testAResultIsConvertedInAFolderOfAnyName(self):
        """For an adaptive mesh: Gmsh makes the mesh of a result, and the field is put to it"""
        from femmesh import gmshtools

        tools = gmshtools.GmshTools(self.mesh)
        try:
            tools.get_gmsh_command()
        except gmshtools.GmshError:
            self.skipTest("no Gmsh")
        self.dir = os.path.join(self.dir, FOREIGN)
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        self.mesh.WorkingDirectory = self.dir
        with open(os.path.join(self.dir, "Result.vtk"), "w", encoding="ascii") as f:
            f.write("# vtk DataFile Version 2.0\nA tetrahedron\nASCII\nDATASET UNSTRUCTURED_GRID\n")
            f.write("POINTS 4 double\n0 0 0\n1 0 0\n0 1 0\n0 0 1\n")
            f.write("CELLS 1 5\n4 0 1 2 3\nCELL_TYPES 1\n10\n")
        with open(os.path.join(self.dir, "Result.elementdata"), "w", encoding="utf-8") as f:
            f.write(f"$NodeData\n1\n'{FOREIGN}'\n")
        tools.convert()
        with open(os.path.join(self.dir, "Result.msh"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("$Nodes\n", text)
        self.assertTrue(text.endswith(f"\n$NodeData\n1\n'{FOREIGN}'\n"), text[-200:])

    def refinement(self, make, *args):
        obj = make(self.doc, self.mesh, *args)
        self.doc.recompute()
        return obj

    def foreign(self, obj, what, value):
        """A choice that is not known here"""
        setattr(obj, what, [value])
        self.assertEqual(getattr(obj, what), value)

    def testTheChoicesOfTheMesh(self):
        self.written()
        for what in ("ElementOrder", "ElementDimension"):
            with self.subTest(what):
                was = getattr(self.mesh, what)
                known = self.mesh.getEnumerationsOfProperty(what)
                self.foreign(self.mesh, what, OTHER)
                self.assertRefused(self.mesh, what)
                for each in known:
                    setattr(self.mesh, what, known)
                    setattr(self.mesh, what, each)
                    self.written()
                setattr(self.mesh, what, was)

    def testTheChoicesOfTheRefinements(self):
        curve = self.refinement(ObjectsFem.makeMeshTransfiniteCurve)
        curve.References = [(self.box, "Edge1")]
        surface = self.refinement(ObjectsFem.makeMeshTransfiniteSurface)
        surface.References = [(self.box, "Face1")]
        for obj, what, sign in (
            (curve, "Distribution", " Using "),
            (surface, "TriangleOrientation", ""),
        ):
            known = obj.getEnumerationsOfProperty(what)
            for each in known:
                with self.subTest(what, value=each):
                    setattr(obj, what, each)
                    text = self.written()
                    if each != "Constant":
                        self.assertIn(sign + each, text)
            with self.subTest(what):
                self.foreign(obj, what, OTHER)
                self.assertRefused(obj, what)
            setattr(obj, what, known)

    def testTheKindOfAGradient(self):
        distance = self.refinement(ObjectsFem.makeMeshDistance)
        distance.References = [(self.box, "Face1")]
        gradient = self.refinement(ObjectsFem.makeMeshManipulate)
        gradient.Type = "Gradient"
        gradient.Refinement = distance
        for each in gradient.getEnumerationsOfProperty("Kind"):
            gradient.Kind = each
            self.assertIn(f"Kind = '{each}';", self.written())
        self.foreign(gradient, "Kind", OTHER)
        self.assertRefused(gradient, "Kind")

    def testTheFormulas(self):
        math = self.refinement(ObjectsFem.makeMeshAdvanced)
        math.Type = "MathEval"
        for text in (
            "1 + Sin(x)^2 * exp(-y/3) % 2",
            "Max(x, 0.5) + (z < 1) * Pi",
            "step(x) + Rand() + fac(3) + med(x, y, z)",
        ):
            with self.subTest(text):
                math.Equation = text
                self.assertIn(f"F = '{text}';", self.written())
        for text in ("x +\n1", "x'"):
            with self.subTest(text):
                math.Equation = text
                self.assertRefused(math, "Equation")

    def testTheFormulasOfATensor(self):
        math = self.refinement(ObjectsFem.makeMeshAdvanced)
        math.Type = "MathEvalAniso"
        for what in ("M11", "M12", "M13", "M22", "M23", "M33"):
            with self.subTest(what):
                setattr(math, what, "x + 1")
                self.assertIn(f"{what} = 'x + 1';", self.written())
                setattr(math, what, "x'")
                self.assertRefused(math, what)
                setattr(math, what, "1")

    def testChoicesOfAnEarlierVersion(self):
        text = self.written()
        for old in ("Auto", "Automatic"):
            with self.subTest(old):
                self.mesh.ElementOrder = [old, "1st", "2nd"]
                self.mesh.ElementDimension = [old, "1D", "2D", "3D"]
                self.assertEqual(self.written(), text)

    @unittest.skipUnless("BUILD_FEM_VTK_PYTHON" in FreeCAD.__cmake__, "no VTK for Python")
    def testAFieldOfAResult(self):
        from femmesh import adaptivetools
        from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
        from vtkmodules.vtkCommonDataModel import vtkUnstructuredGrid

        for field, line in (
            ("von Mises Stress", "'von_Mises_Stress'"),
            ("Tresca's\nstress", "'Tresca_s_stress'"),
            (FOREIGN, "'" + FOREIGN.replace(" ", "_") + "'"),
        ):
            with self.subTest(field):
                grid, points, values = vtkUnstructuredGrid(), vtkPoints(), vtkDoubleArray()
                points.InsertNextPoint(0, 0, 0)
                values.InsertNextValue(1.5)
                values.SetName(field)
                grid.SetPoints(points)
                grid.GetPointData().AddArray(values)
                path = os.path.join(self.dir, "Result.elementdata")
                if os.path.exists(path):
                    os.remove(path)
                adaptivetools.append_to_element_file("Result", grid, field, self.dir)
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(f.read().splitlines()[:4], ["$NodeData", "1", line, "1"])


class TestNetgenTexts(_Texts):
    def testNamesWithQuotes(self):
        """In the folder and in a value"""
        import ast
        from femmesh import netgentools

        # a folder on Windows has no double quote in its name
        name = "it's K\u00fcche" if os.name == "nt" else 'it\'s "K\u00fcche"'
        self.dir = os.path.join(self.dir, f"{name} {FOREIGN}")
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        mesh = ObjectsFem.makeMeshNetgen(self.doc, "Mesh")
        mesh.Shape = self.box
        mesh.WorkingDirectory = self.dir
        value = f"Tom's \"{FOREIGN}\""
        mesh.ZRefine = [value]
        netgentools.NetgenTools(mesh).prepare()
        with open(os.path.join(self.dir, "code.py"), encoding="utf-8") as f:
            text = f.read()
        texts = [n.value for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Constant)]
        self.assertIn(value, texts)
        self.assertIn(os.path.join(self.dir, "shape.brep"), texts)


class TestElmerTexts(_Texts):
    def setUp(self):
        import Fem

        super().setUp()
        self.analysis = ObjectsFem.makeAnalysis(self.doc, "Analysis")
        self.solver = ObjectsFem.makeSolverElmer(self.doc, "Solver")
        self.heat = ObjectsFem.makeEquationHeat(self.doc, self.solver)
        self.flow = ObjectsFem.makeEquationFlow(self.doc, self.solver)
        self.material = ObjectsFem.makeMaterialFluid(self.doc, "Water")
        self.set_name("Water")
        # a flow is written for a body with a fluid of its own
        self.material.References = [(self.box, "Solid1")]
        self.velocity = ObjectsFem.makeConstraintFlowVelocity(self.doc, "Inlet")
        self.velocity.References = [(self.box, "Face1")]
        self.velocity.VelocityXUnspecified = False
        self.mesh = ObjectsFem.makeMeshGmsh(self.doc, "Mesh")
        self.mesh.Shape = self.box
        mesh = Fem.FemMesh()
        for i, at in enumerate(((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))):
            mesh.addNode(*at, i + 1)
        mesh.addVolume([1, 2, 3, 4])
        mesh.addGroupElements(mesh.addGroup("Solid1", "Volume"), list(mesh.Volumes))
        self.mesh.FemMesh = mesh
        for obj in (self.solver, self.material, self.velocity, self.mesh):
            self.analysis.addObject(obj)
        self.doc.recompute()

    def set_name(self, name):
        card = self.material.Material
        card.update({"Name": name, "Density": "1000 kg/m^3", "DynamicViscosity": "1e-3 kg/m/s"})
        card.update({"ThermalConductivity": "0.6 W/m/K", "SpecificHeat": "4200 J/kg/K"})
        self.material.Material = card

    def written(self):
        from femsolver.elmer import writer

        writer.Writer(self.solver, self.dir).write_solver_input()
        with open(os.path.join(self.dir, "case.sif"), encoding="utf-8") as f:
            return f.read()

    def testTheNameOfAMaterial(self):
        plain = "Steel, S235 (hot rolled)", "Stahl f\u00fcr K\u00fcche", "X5-CrNi 18/10", FOREIGN
        for name in plain:
            with self.subTest(name):
                self.set_name(name)
                self.assertIn(f'Name = String "{name}"\n', self.written())
        for name, instead in (
            ("Water\nfrom the well", "Water from the well"),
            ('1/2" pipe', "1/2' pipe"),
            ("Alloy #2", "Alloy _2"),
            ("Water!", "Water_"),
            ("Variable mix", "Variable mix"),
        ):
            with self.subTest(name):
                self.set_name(name)
                self.assertIn(f'Name = String "{instead}"\n', self.written())

    def testTheChoices(self):
        for obj, names in (
            (self.solver, ("CoordinateSystem", "SimulationType")),
            (
                self.heat,
                (
                    "LinearIterativeMethod",
                    "LinearPreconditioning",
                    "Convection",
                    "PhaseChangeModel",
                    "LinearSolverType",
                ),
            ),
            (self.flow, ("FlowModel", "Convection")),
        ):
            for what in names:
                was = getattr(obj, what)
                known = obj.getEnumerationsOfProperty(what)
                for each in known:
                    with self.subTest(what, value=each):
                        setattr(obj, what, each)
                        self.written()
                with self.subTest(what):
                    setattr(obj, what, [OTHER])
                    self.assertRefused(obj, what)
                setattr(obj, what, known)
                setattr(obj, what, was)

    def testAChoiceOfAnEarlierVersion(self):
        self.heat.LinearSolverType = "Direct"
        self.heat.LinearDirectMethod = ["Banded", "umfpack"]
        self.heat.LinearDirectMethod = "umfpack"
        self.assertIn('Linear System Direct Method = String "Umfpack"\n', self.written())

    def testTheFlux(self):
        """Its two texts were free ones once: those are taken, no other is"""
        self.solver.removeObject(self.flow)
        flux = ObjectsFem.makeEquationFlux(self.doc, self.solver)
        for what, value in (
            ("FluxCoefficient", "Heat Conductivity"),
            ("FluxVariable", "Potential"),
        ):
            with self.subTest(what):
                known = flux.getEnumerationsOfProperty(what)
                setattr(flux, what, [OTHER])
                self.assertRefused(flux, what)
                flux.setPropertyStatus(what, "-LockDynamic")
                flux.removeProperty(what)
                flux.addProperty("App::PropertyString", what, "Flux")
                setattr(flux, what, value)
                self.assertIn(f'"{value}"', self.written())
                self.assertEqual(flux.getEnumerationsOfProperty(what), known)

    def testAVariablesName(self):
        self.flow.Variable = "Flow Solution[Velocity:3 Pressure:1]"
        self.written()
        self.flow.Variable = "Speed"
        self.assertIn('Variable = String "Speed"\n', self.written())
        self.flow.Variable = 'Speed"'
        self.assertRefused(self.flow, "Variable")

    def testTheElements(self):
        self.velocity.References = [(self.box, ("Face1", "Face2"))]
        text = self.written()
        self.assertIn('Name = String "Face2"\n', text)
        self.velocity.References = [(self.box, "Side")]
        self.assertRefused(self.velocity, "References")

    def formula(self, text):
        self.velocity.VelocityXHasFormula = True
        self.velocity.VelocityXFormula = text

    def testFormulas(self):
        for text in (
            'Variable Coordinate 2; Real MATC "10*(tx+50e-3)*(50e-3-tx)"',
            'Variable "time"; Real MATC "0.006*tx"',
            'Variable Coordinate 1, Coordinate 2; Real MATC "sqrt(tx(0)^2 + tx(1)^2)"',
            'Variable time; Real MATC "a = 2; b = sin(pi*tx); a*b"',
            'Variable time; Real MATC "if (tx < 1) { 2*tx } else { abs(-2.5e-1) }"',
            'Variable time; Real MATC "exp(-tx) * (tx >= 1 & tx <= 3) + atan2(1, 2) - ln(3)"',
            "Variable Time; Real; 0 0; 1 0.5; 2 1e-3; End",
            "Variable Time; Real Cubic; 0 0; 1 0.5; 2 1; End",
        ):
            with self.subTest(text):
                self.formula(text)
                self.assertIn(f"  Velocity 1 = {text}\n", self.written())

    def testNoFormulas(self):
        start = "Variable time; Real "
        for text in (
            # MATC has sin
            start + 'MATC "Sin(tx)"',
            start + 'MATC "tx + other"',
            start + 'MATC "tx',
            start + "; 0 0; 1 1",
            "tx\n+ 1",
        ):
            with self.subTest(text):
                self.formula(text)
                self.assertRefused(self.velocity, "VelocityXFormula")


    def testTheScalarsOfAnyBytes(self):
        """What the solver wrote is shown, whatever is in it"""
        from femsolver.elmer import elmertools

        self.solver.WorkingDirectory = self.dir
        with open(os.path.join(self.dir, "case.sif"), "w", encoding="utf-8") as f:
            f.write(f'! {FOREIGN}\n  Filename = "scalars.dat"\n')
        with open(os.path.join(self.dir, "scalars.dat"), "wb") as f:
            f.write(FOREIGN.encode("utf-8") + b" \xfc\x81 1.5\n")
        text = types.SimpleNamespace(Text="")
        elmertools.ElmerTools(self.solver)._collect_dat(text)
        self.assertIn(FOREIGN, text.Text)
        self.assertIn(" 1.5\n", text.Text)


    def testTheFolderForElmerGrid(self):
        """It cuts the name after -out at its last dot, unless a slash follows: a user's name with
        a dot, or the solver's label, left another folder"""
        from unittest import mock
        from femsolver.elmer import elmertools

        started = []

        class Process(elmertools.QProcess):
            def start(self, program, arguments):
                started.append((self.workingDirectory(), list(arguments)))

            def waitForFinished(self, msecs):
                return True

        self.dir = os.path.join(self.dir, "first.last")
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        self.solver.WorkingDirectory = self.dir
        tools = elmertools.ElmerTools(self.solver)
        with (
            mock.patch.object(elmertools, "QProcess", Process),
            mock.patch.object(elmertools.settings, "get_binary", return_value="ElmerGrid"),
        ):
            tools.prepare()
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "mesh.unv")))
        folder, arguments = started[0]
        self.assertTrue(os.path.samefile(folder, self.dir))
        self.assertEqual(arguments, ["8", "2", "mesh.unv", "-out", "./"])


class _MeshedTexts(_Texts):
    """A tetrahedron with a hold and a force on it"""

    solver_type = ""

    def setUp(self):
        import Fem

        super().setUp()
        self.analysis = ObjectsFem.makeAnalysis(self.doc, "Analysis")
        self.solver = getattr(ObjectsFem, self.solver_type)(self.doc, "Solver")
        self.material = ObjectsFem.makeMaterialSolid(self.doc, "Steel")
        card = self.material.Material
        card.update({"Name": "Steel", "YoungsModulus": "210000 MPa", "PoissonRatio": "0.30"})
        self.material.Material = card
        self.fixed = ObjectsFem.makeConstraintFixed(self.doc, "Fixed")
        self.fixed.References = [(self.box, "Face1")]
        self.force = ObjectsFem.makeConstraintForce(self.doc, "Force")
        self.force.References = [(self.box, "Vertex1")]
        self.force.Force = "100 N"
        self.mesh = ObjectsFem.makeMeshGmsh(self.doc, "Mesh")
        self.mesh.Shape = self.box
        mesh = Fem.FemMesh()
        for i, at in enumerate(((0, 0, 0), (0, 10, 0), (0, 0, 10), (10, 0, 0))):
            mesh.addNode(*at, i + 1)
        mesh.addVolume([1, 2, 3, 4])
        self.mesh.FemMesh = mesh
        for obj in (self.solver, self.material, self.fixed, self.force, self.mesh):
            self.analysis.addObject(obj)
        self.doc.recompute()

    def writer(self, kind):
        from femmesh import meshsetsgetter
        from femtools import membertools

        getter = meshsetsgetter.MeshSetsGetter(
            self.analysis, self.solver, self.mesh, membertools.AnalysisMember(self.analysis)
        )
        getter.get_mesh_sets()
        return kind(
            self.analysis, self.solver, self.mesh, getter.member, self.dir, getter.mat_geo_sets
        )

    def files(self):
        text = ""
        for name in sorted(os.listdir(self.dir)):
            with open(os.path.join(self.dir, name), encoding="utf-8") as f:
                text += f.read()
        return text


class TestCalculixTexts(_MeshedTexts):
    solver_type = "makeSolverCalculiXCcxTools"

    def written(self):
        from femsolver.calculix import writer

        self.writer(writer.FemInputWriterCcx).write_solver_input()
        return self.files()

    def testALabelStaysInItsComment(self):
        for obj in (self.material, self.fixed, self.force):
            for label, line in (
                ("Links, f\u00fcr K\u00fcche (2)", "Links, f\u00fcr K\u00fcche (2)"),
                ("Links\r\noben", "Links  oben"),
                (FOREIGN, FOREIGN),
            ):
                for split in (False, True):
                    with self.subTest(obj.Name, label=label, split=split):
                        obj.Label = label
                        self.solver.SplitInputWriter = split
                        self.assertIn(f"\n** {line}\n", self.written())

    def testTheNameOfAMaterial(self):
        card = self.material.Material
        for name, line in (
            ("Steel, S235", "Steel, S235"),
            ("Steel\nS235", "Steel S235"),
            (FOREIGN, FOREIGN),
        ):
            with self.subTest(name):
                card["Name"] = name
                self.material.Material = card
                self.assertIn(f"\n** FreeCAD material name: {line}\n", self.written())

    def testAnAmplitude(self):
        self.force.EnableAmplitude = True
        self.force.AmplitudeValues = ["0, 0", "0.5,1e-1", "", " 1.0, -1.", "2 , .5,"]
        self.assertIn("\n0, 0\n0.5,1e-1\n\n 1.0, -1.\n2 , .5,\n", self.written())
        for value in ("0, 0\n1, 1", "0, a"):
            with self.subTest(value):
                self.force.AmplitudeValues = ["0, 0", value]
                self.assertRefused(self.force, "AmplitudeValues")

    def testYieldPoints(self):
        self.solver.MaterialNonlinearity = True
        plastic = ObjectsFem.makeMaterialMechanicalNonlinear(self.doc, self.material, "Plastic")
        self.analysis.addObject(plastic)
        plastic.YieldPoints = ["240.0, 0.0", "270.0,0.025"]
        self.assertIn("\n240.0, 0.0\n270.0,0.025\n", self.written())
        plastic.YieldPoints = ["240.0, a"]
        self.assertRefused(plastic, "YieldPoints")

    def testTheControlsOfTheIterations(self):
        self.solver.IterationsControlParameterTimeUse = True
        times = "*CONTROLS, PARAMETERS=TIME INCREMENTATION\n"
        fields = "*CONTROLS, PARAMETERS=FIELD\n"
        self.assertIn(
            f"\n{times}4,8,9,16,10,4,,5,,\n0.25,0.5,0.75,0.85,,,1.5,\n"
            f"{fields}0.005,0.01,0.01, ,0.02,1e-05,0.001,1e-08\n",
            self.written(),
        )
        for kind in ("Iter", "Cutb", "Field"):
            what = "IterationsControlParameter" + kind
            stored = getattr(self.solver, what)
            for value in (stored + "\n1", "4, a"):
                with self.subTest(what, value=value):
                    setattr(self.solver, what, value)
                    self.assertRefused(self.solver, what)
            setattr(self.solver, what, stored)

    def testTheConductanceOfAContact(self):
        from femsolver.calculix import write_constraint_contact

        contact = ObjectsFem.makeConstraintContact(self.doc, "Contact")
        contact.EnableThermalContact = True

        def written():
            file = io.StringIO()
            write_constraint_contact.write_constraint(file, {}, contact, None)
            return file.getvalue()

        self.written = written
        contact.ThermalContactConductance = ["1000, 0.0, 293.15", "2e3,,300", ""]
        self.assertIn("*GAP CONDUCTANCE\n1000, 0.0, 293.15\n2e3,,300\n\n\n", self.written())
        for value in ("1000\n1", "1000, a"):
            with self.subTest(value):
                contact.ThermalContactConductance = ["1000", value]
                self.assertRefused(contact, "ThermalContactConductance")

    def testTheNameOfACavity(self):
        from femsolver.calculix import write_constraint_heatflux

        heat = ObjectsFem.makeConstraintHeatflux(self.doc, "Heat")
        heat.ConstraintType = "Radiation"
        heat.CavityRadiation = True

        def written():
            file = io.StringIO()
            write_constraint_heatflux.write_meshdata_constraint(
                file, {"HeatFluxFaces": []}, heat, None
            )
            return file.getvalue()

        self.written = written
        for name in ("cav", "The oven 2", "K\u00fcche"):
            with self.subTest(name):
                heat.CavityName = name
                self.assertEqual(self.written(), f"*RADIATE, CAVITY={name}\n")
        for name in ("The oven\n2", "Oven, left"):
            with self.subTest(name):
                heat.CavityName = name
                self.assertRefused(heat, "CavityName")

    def testTheTypeOfAFluidSection(self):
        from femsolver.calculix import write_femelement_geometry

        section = ObjectsFem.makeElementFluid1D(self.doc, "Pipe")
        sets = {"ccx_elset": [1], "ccx_elset_name": "Pipe", "mat_obj_name": "Water"}
        sets["fluidsection_obj"] = section

        def written():
            file = io.StringIO()
            write_femelement_geometry.write_femelement_geometry(
                file, types.SimpleNamespace(mat_geo_sets=[sets])
            )
            return file.getvalue()

        self.written = written
        known = section.getEnumerationsOfProperty("LiquidSectionType")
        for kind in known:
            with self.subTest(kind):
                section.LiquidSectionType = kind
                there = kind if kind not in ("PIPE INLET", "PIPE OUTLET") else "PIPE INOUT"
                self.assertIn(f"TYPE={there}, ", self.written())
        section.LiquidSectionType = [OTHER]
        self.assertRefused(section, "LiquidSectionType")


class TestZ88Texts(_MeshedTexts):
    solver_type = "makeSolverZ88"

    def written(self):
        from femsolver.z88 import writer

        self.solver.WorkingDirectory = self.dir
        # this one takes no sets of elements
        self.writer(lambda *args: writer.FemInputWriterZ88(*args[:5])).write_solver_input()
        return self.files()

    def testTheOrdersOfIntegration(self):
        what = "IntegrationOrderTetra"
        for order in self.solver.getEnumerationsOfProperty(what):
            with self.subTest(order):
                setattr(self.solver, what, order)
                self.assertIn(f" {order} 0\n", self.written())
        setattr(self.solver, what, [OTHER])
        self.assertRefused(self.solver, what)


class TestExportTexts(_MeshedTexts):
    """The files a mesh is exported to"""

    solver_type = "makeSolverMystran"

    def testAGroupInPython(self):
        """Python reads its files as UTF-8"""
        import Fem
        from feminout import importPyMesh

        name = f"Tom's {FOREIGN}"
        mesh = self.mesh.FemMesh.copy()
        mesh.addGroupElements(mesh.addGroup(name, "Node"), [1, 2])
        path = os.path.join(self.dir, "mesh.py")
        importPyMesh.write(mesh, path)
        with open(path, "rb") as f:
            made = {}
            exec(compile(f.read(), path, "exec"), made)
        again = Fem.FemMesh()
        made["create_nodes"](again)
        made["create_elements"](again)
        self.assertEqual([again.getGroupName(i) for i in again.Groups], [name])

    def testAFolderForNastran(self):
        """The name of the folder is in the Python file beside the mesh, and beside the input"""
        from unittest import mock
        from feminout import exportNastranMesh
        from femsolver.mystran import writer

        self.dir = os.path.join(self.dir, FOREIGN)
        os.mkdir(self.dir)
        self.addCleanup(shutil.rmtree, os.path.dirname(self.dir), True)
        # what the exporter runs imports it as well
        names = "pyNastran", "pyNastran.bdf", "pyNastran.bdf.bdf"
        there = {name: mock.MagicMock() for name in names}
        with (
            mock.patch.dict("sys.modules", there),
            mock.patch.object(exportNastranMesh, "BDF", _Model, create=True),
            mock.patch.object(writer, "BDF", _Model, create=True),
        ):
            exportNastranMesh.write(self.mesh.FemMesh, os.path.join(self.dir, "mesh.bdf"))
            text = self.files()
            self.assertIn(FOREIGN, text)
            compile(text, "mesh", "exec")
            os.remove(os.path.join(self.dir, "mesh.py"))
            self.writer(writer.FemInputWriterMystran).write_solver_input()
            text = self.files()
            self.assertIn(FOREIGN, text)
            compile(text, "input", "exec")


class _Model:
    """Keeps the calls that would fill pyNastran's model"""

    calls = []

    def __getattr__(self, name):
        return lambda *args, **kw: self.calls.append((name, args, kw))


class TestMystranTexts(_MeshedTexts):
    solver_type = "makeSolverMystran"

    def testTheModelIsFilledByCalls(self):
        """What the model is filled with, and the same from the file"""
        from femsolver.mystran import add_con_fixed, add_con_force
        from femsolver.mystran import add_femelement_geometry, add_femelement_material

        file, model = io.StringIO(), _Model()
        model.calls.clear()
        nodes = types.SimpleNamespace(member=types.SimpleNamespace())
        member = nodes.member
        member.mats_linear = [{"Object": self.material}]
        member.geos_beamsection = member.geos_shellthickness = []
        member.cons_fixed = [{"Object": self.fixed, "Nodes": [1, 2, 3]}]
        member.cons_force = [
            {"Object": self.force, "NodeLoadTable": [("Box:Vertex1", {1: 100.0})]}
        ]
        add_femelement_material.add_femelement_material(file, model, nodes)
        add_femelement_geometry.add_femelement_geometry(file, model, nodes)
        add_con_force.add_con_force(file, model, nodes)
        add_con_fixed.add_con_fixed(file, model, nodes)
        self.assertEqual(
            [name for name, args, kw in model.calls],
            ["add_mat1", "add_psolid", "add_force", "add_load", "add_spc1", "add_spcadd"],
        )
        self.assertEqual(model.calls[0][2], {"mid": 1, "E": 210000.0, "G": None, "nu": 0.3})
        self.assertEqual(model.calls[4][2], {"conid": 2, "components": 123456, "nodes": [1, 2, 3]})
        # the file does the same
        calls = list(model.calls)
        model.calls.clear()
        exec(file.getvalue(), {"model": model})
        self.assertEqual(model.calls, calls)
