# ***************************************************************************
# *   Copyright (c) 2018 Bernd Hahnebach <bernd@bimstatik.org>              *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************

__title__ = "Solver elmer FEM unit tests"
__author__ = "Bernd Hahnebach"
__url__ = "https://www.freecad.org"

import os
import unittest
from os.path import join

import FreeCAD

from femsolver.elmer import writer
from . import support_utils as testtools
from .support_utils import fcc_print
from .support_utils import get_namefromdef


class TestSolverElmer(unittest.TestCase):
    fcc_print("import TestSolverElmer")

    # ********************************************************************************************
    def setUp(self):
        # setUp is executed before every test

        # new document
        self.document = FreeCAD.newDocument(self.__class__.__name__)

        # more inits
        self.pre_dir_name = "solver_elmer_"
        self.ending = ".sif"
        self.infilename = "case"
        self.test_file_dir = join(testtools.get_fem_test_home_dir(), "elmer")
        # set Units
        # since in Elmer writer the FreeCAD pref is used, here we need to set the FreeCAD pref
        # the use of FreeCAD.Units.setScheme would not take affect because the pref is not changed
        # see https://forum.freecad.org/viewtopic.php?t=48451
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
        self.saved_unit_schema = param.GetInt("UserSchema")

    # ********************************************************************************************
    def tearDown(self):
        # set back unit unit schema
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
        unit_schema = param.GetInt("UserSchema")
        if unit_schema != self.saved_unit_schema:
            fcc_print(f"Reset unit schema back to {self.saved_unit_schema}")
            param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
            param.SetInt("UserSchema", self.saved_unit_schema)

        # tearDown is executed after every test
        FreeCAD.closeDocument(self.document.Name)
        fcc_print("")

    # ********************************************************************************************
    def test_00print(self):
        # since method name starts with 00 this will be run first
        # this test just prints a line with stars

        fcc_print(
            "\n{0}\n{1} run FEM TestSolverElmer tests {2}\n{0}".format(
                100 * "*", 10 * "*", 55 * "*"
            )
        )

    # ********************************************************************************************
    def set_unit_schema(self, new_unit_schema=0):
        fcc_print(
            "\nSaved unit schema: {}. Set unit schema to {}.".format(
                self.saved_unit_schema, new_unit_schema
            )
        )
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
        param.SetInt("UserSchema", new_unit_schema)

    # ********************************************************************************************
    def test_box_static_0_mm(self):
        fcc_print("")
        self.set_unit_schema(0)  # mm/kg/s

        # set up the Elmer static analysis example
        from femexamples.boxanalysis_static import setup

        setup(self.document, "elmer", test_mode=True)

        # for information:
        # elmer needs gmsh mesho object
        # FIXME error message on Python solver run
        # the examples do use a gmsh mesh object thus ok

        base_name = get_namefromdef("test_")
        analysis_dir = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + base_name)

        # save the file
        save_fc_file = join(analysis_dir, base_name + ".FCStd")
        # fcc_print("Save FreeCAD file to {}...".format(save_fc_file))
        self.document.saveAs(save_fc_file)

        # write input files
        # fcc_print("Checking FEM input file writing for Elmer solver framework solver ...")
        w = writer.Writer(self.document.SolverElmer, analysis_dir, testmode=True)
        w.write_solver_input()

        fcc_print("Test writing STARTINFO file")
        startinfo_given = join(self.test_file_dir, "ELMERSOLVER_STARTINFO")
        startinfo_totest = join(analysis_dir, "ELMERSOLVER_STARTINFO")
        # fcc_print("Comparing {} to {}".format(startinfo_given, startinfo_totest))
        ret = testtools.compare_files(startinfo_given, startinfo_totest)
        self.assertFalse(ret, f"STARTINFO write file test failed.\n{ret}")

        fcc_print("Test writing case file")
        casefile_given = join(self.test_file_dir, base_name + self.ending)
        casefile_totest = join(analysis_dir, self.infilename + self.ending)
        # fcc_print("Comparing {} to {}".format(casefile_given, casefile_totest))
        ret = testtools.compare_files(casefile_given, casefile_totest)
        self.assertFalse(ret, f"case write file test failed.\n{ret}")

    # ********************************************************************************************
    def test_ccxcantilever_faceload_0_mm(self):
        fcc_print("")
        self.set_unit_schema(0)  # mm/kg/s
        from femexamples.ccx_cantilever_faceload import setup

        setup(self.document, "elmer", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccxcantilever_faceload_1_si(self):
        fcc_print("")
        self.set_unit_schema(1)  # SI-units m/kg/s
        from femexamples.ccx_cantilever_faceload import setup

        setup(self.document, "elmer", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccxcantilever_nodeload_0_mm(self):
        fcc_print("")
        self.set_unit_schema(0)  # mm/kg/s
        from femexamples.ccx_cantilever_nodeload import setup

        setup(self.document, "elmer", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccxcantilever_prescribeddisplacement_0_mm(self):
        fcc_print("")
        self.set_unit_schema(0)  # mm/kg/s
        from femexamples.ccx_cantilever_prescribeddisplacement import setup

        setup(self.document, "elmer", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def input_file_writing_test(self, base_name):
        self.document.recompute()

        # get analysis working directory and save FreeCAD file
        working_dir = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + base_name)
        save_fc_file = join(working_dir, base_name + ".FCStd")
        # fcc_print("Save FreeCAD file to {} ...".format(save_fc_file))
        self.document.saveAs(save_fc_file)

        # write input file
        w = writer.Writer(self.document.SolverElmer, working_dir)
        w.write_solver_input()

        # compare input file with the given one
        inpfile_given = join(self.test_file_dir, base_name + self.ending)
        inpfile_totest = join(working_dir, self.infilename + self.ending)
        # fcc_print("Comparing {}  to  {}".format(inpfile_given, inpfile_totest))
        ret = testtools.compare_inp_files(inpfile_given, inpfile_totest)
        self.assertFalse(ret, f"Elmer write_inp_file for {base_name} test failed.\n{ret}")

    # ********************************************************************************************
    def _tool_with_case(self, name, case):
        """The box's Elmer solver, its tool, and its working folder with the
        case.sif given"""
        from femexamples.boxanalysis_static import setup
        from femsolver.elmer.elmertools import ElmerTools

        setup(self.document, "elmer", test_mode=True)
        base = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + name)
        work = join(base, "work")
        os.makedirs(work, exist_ok=True)
        self.document.SolverElmer.WorkingDirectory = work
        self._files(work, {"case.sif": case})
        return ElmerTools(self.document.SolverElmer), work

    def _files(self, work, files):
        """Files made in the folder, {name with "/": text}"""
        for name, text in files.items():
            path = join(work, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)

    def _there(self, work):
        """The files under the folder, with "/" """
        return sorted(
            os.path.relpath(join(where, f), work).replace(os.sep, "/")
            for where, _, files in os.walk(work)
            for f in files
        )

    # as the writer writes it, and as a user adds to it
    CASE = """Solver 1
  Filename = File "frequency.dat"
End
Solver 2
  Capacitance Matrix Filename = "cmatrix.dat"
End
Solver 3
  filename = lines.dat
End
Solver 4
  Filename = File "../outside.dat"
End
Solver 5
  Filename = "case.sif"
End
"""

    def test_run_leaves_the_other_files_of_its_folder(self):
        """A run removes what a run of the solver leaves, by its names, and no
        other file. The folders Result and Scalars went whole, and every .dat
        beside them (register 1351)"""
        tool, work = self._tool_with_case("other_files", self.CASE)
        own = [
            "Result/FreeCAD.pvd",
            "Result/FreeCAD_t0001.vtu",
            "Result/FreeCAD_2np1_t0001.vtu",
            "Scalars/frequency.dat",
            "Scalars/frequency.dat.names",
            "Scalars/scanning.dat",
            "cmatrix.dat",
            "lines.dat",
        ]
        others = [
            "Result/chart.vtu",
            "Result/notes.txt",
            "Scalars/measured.dat",
            "case.sif",
            "measured.dat",
            "mesh.unv",
        ]
        self._files(work, {name: "x" for name in own + others if name != "case.sif"})
        self._files(os.path.dirname(work), {"outside.dat": "x"})
        tool._clear_results()
        self.assertEqual(self._there(work), sorted(others))
        self.assertTrue(os.path.isfile(join(os.path.dirname(work), "outside.dat")))

    def test_run_removes_its_own_folders_when_empty(self):
        """Nothing of another's in them: the folders go as before"""
        tool, work = self._tool_with_case("own_folders", self.CASE)
        self._files(work, {"Result/FreeCAD0001.vtu": "x", "Scalars/frequency.dat": "x"})
        tool._clear_results()
        self.assertEqual(os.listdir(work), ["case.sif"])

    def test_run_loads_its_own_output(self):
        """The text of the output is of the files the case names, those an older
        version's run left among them, and of no other (register 1351)"""
        tool, work = self._tool_with_case("own_output", self.CASE)
        self._files(
            work,
            {
                "Scalars/frequency.dat": "of the run: 12.5",
                "Scalars/frequency.dat.names": "of the run: names",
                "Scalars/measured.dat": "of the user",
                "cmatrix.dat": "of the run: matrix",
                "measured.dat": "of the user",
            },
        )
        dat = self.document.addObject("App::TextDocument", "Output")
        tool._collect_dat(dat)
        for text in ("12.5", "names", "matrix"):
            self.assertIn("of the run: " + text, dat.Text)
        self.assertNotIn("of the user", dat.Text)

    def test_run_loads_its_own_result(self):
        """The result is the run's, whatever other .vtu stands beside it"""
        tool, work = self._tool_with_case("own_result", self.CASE)
        self._files(work, {"Result/FreeCAD_t0001.vtu": "x", "Result/0chart.vtu": "x"})
        tool._result_format = ".vtu"

        class Pipeline:
            read_files = []

            def read(self, *args):
                self.read_files.append(args[0])

        tool.frames_info = [None, None, None]
        tool._collect_multiframe(Pipeline())
        self.assertEqual(
            Pipeline.read_files, [join(work, "Result", "FreeCAD_t0001.vtu")]
        )

    def test_current_density_of_a_body(self):
        """A current density given by its components is written, each component
        that is enabled, and its imaginary part in a harmonic equation (1511)"""
        from types import SimpleNamespace

        import ObjectsFem
        from femsolver.elmer.equations.magnetodynamic_writer import MgDynwriter

        current = ObjectsFem.makeConstraintCurrentDensity(self.document)
        current.Mode = "Custom"
        for axis in (1, 2, 3):
            setattr(current, "CurrentDensity_re_%d" % axis, "%d A/m^2" % axis)
            setattr(current, "CurrentDensity_im_%d" % axis, "%d A/m^2" % (axis * 10))
        current.EnableCurrentDensity_1 = True
        current.EnableCurrentDensity_3 = True
        for harmonic in (False, True):
            written = {}
            write = SimpleNamespace(
                bodyForce=lambda body, key, value: written.update({(body, key): value})
            )
            equation = SimpleNamespace(IsHarmonic=harmonic)
            writer_ = MgDynwriter(write, None)
            writer_._outputMagnetodynamicBodyForce(current, "Solid1", equation)
            expected = {"Current Density 1": 1, "Current Density 3": 3}
            if harmonic:
                expected.update({"Current Density Im 1": 10, "Current Density Im 3": 30})
            self.assertEqual({key for body, key in written}, set(expected))
            for key, value in expected.items():
                self.assertAlmostEqual(float(written["Solid1", key]), value)
