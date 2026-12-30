# ***************************************************************************
# *   Copyright (c) 2015 Przemo Firszt <przemo@firszt.eu>                   *
# *   Copyright (c) 2015 Bernd Hahnebach <bernd@bimstatik.org>              *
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

__title__ = "CcxTools FEM unit tests"
__author__ = "Bernd Hahnebach"
__url__ = "https://www.freecad.org"

import subprocess
import unittest
from os.path import join
from unittest import mock

import FreeCAD

from . import support_utils as testtools
from .support_utils import fcc_print
from .support_utils import get_namefromdef
from femtools import ccxtools


class TestCcxTools(unittest.TestCase):
    fcc_print("import TestCcxTools")

    # ********************************************************************************************
    def setUp(self):
        # a solver's or mesher's working folder made in the run: removed after it
        testtools.remove_new_fem_work_dirs(self)
        # setUp is executed before every test

        # new document
        self.document = FreeCAD.newDocument(self.__class__.__name__)

        # directory pre face in name
        self.pre_dir_name = "ccxtools_"

        # more inits
        self.mesh_name = "Mesh"
        self.test_file_dir = join(
            testtools.get_fem_test_home_dir(),
            "calculix",  # TODO rename directory to "ccxtools" or rename the solver to calculix
        )

    # ********************************************************************************************
    def tearDown(self):
        # tearDown is executed after every test
        FreeCAD.closeDocument(self.document.Name)

    # ********************************************************************************************
    def test_00print(self):
        # since method name starts with 00 this will be run first
        # this test just prints a line with stars

        fcc_print(
            "\n{0}\n{1} run FEM TestCcxTools tests {2}\n{0}".format(100 * "*", 10 * "*", 62 * "*")
        )

    # ********************************************************************************************
    def test_box_frequency(self):
        # set up
        from femexamples.boxanalysis_frequency import setup

        setup(self.document, "ccxtools", test_mode=True)
        base_name = get_namefromdef("test_")
        res_obj_name = "CCX_EigenMode_1_Results"
        analysis_dir = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + base_name)

        # test input file writing
        fea = self.input_file_writing_test(
            base_name,
            analysis_dir=analysis_dir,
            test_end=True,
        )

        # test result reading
        self.result_reading_test(
            base_name,
            analysis_dir=analysis_dir,
            fea=fea,
            res_obj_name=res_obj_name,
        )

    def test_box_static(self):
        # set up
        from femexamples.boxanalysis_static import setup

        setup(self.document, "ccxtools", test_mode=True)
        base_name = get_namefromdef("test_")
        res_obj_name = "CCX_Results"
        analysis_dir = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + base_name)

        # test input file writing
        fea = self.input_file_writing_test(
            base_name,
            analysis_dir=analysis_dir,
            test_end=True,
        )

        # test result reading
        self.result_reading_test(
            base_name,
            analysis_dir=analysis_dir,
            fea=fea,
            res_obj_name=res_obj_name,
        )

    # ********************************************************************************************
    def _calculix_solver_on_box(self):
        """The box static analysis with the CalculiX solver (femsolver), not
        the ccxtools one, and its mesh object"""
        import ObjectsFem
        from femexamples.boxanalysis_static import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.document.removeObject("CalculiXCcxTools")
        solver = ObjectsFem.makeSolverCalculiX(self.document, "CalculiX")
        self.document.Analysis.addObject(solver)
        self.document.recompute()
        mesh = [o for o in self.document.Analysis.Group if o.isDerivedFrom("Fem::FemMeshObject")]
        return solver, mesh[0]

    def _ask_a_stand_in(self, *answers):
        """Whether what gives `answers`, one a start, is taken for ccx, how often it was started
        and what was told"""
        import ObjectsFem

        said = []
        starts = []

        class Popen:
            def __init__(self, args, **kwargs):
                starts.append(args)
                self.args = args
                self.answer, self.returncode = answers[min(len(starts), len(answers)) - 1]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def communicate(self, *args, **kwargs):
                return self.answer, b""

            def poll(self):
                return self.returncode

        analysis = ObjectsFem.makeAnalysis(self.document, "Asked")
        solver = ObjectsFem.makeSolverCalculiXCcxTools(self.document, "AskedSolver")
        analysis.addObject(solver)
        fea = ccxtools.FemToolsCcx(analysis, solver)
        console = mock.Mock(wraps=FreeCAD.Console)
        console.PrintError = said.append
        console.PrintWarning = said.append
        with (
            mock.patch.object(subprocess, "Popen", Popen),
            mock.patch.object(ccxtools.shutil, "which", lambda name: name),
            mock.patch.object(FreeCAD, "Console", console),
        ):
            fea.setup_ccx("ccx")
            count = len(starts)
            version = fea.get_ccx_version()
        return fea.ccx_binary_present, count, "".join(said), version

    def test_ccx_that_loses_its_answer_is_asked_again(self):
        """ccx 2.24 for Windows ends in one of ten starts before it has written its few lines"""
        lost = (b"", 201)
        usage = (b"Usage: CalculiX.exe -i jobname\n", 201)
        self.assertEqual(self._ask_a_stand_in(usage)[:3], (True, 1, ""))
        self.assertEqual(self._ask_a_stand_in(lost, lost, usage)[:3], (True, 3, ""))
        version = self._ask_a_stand_in(usage, usage, lost, (b"\nThis is Version 2.24\n\n", 201))[3]
        self.assertEqual(version, (2, 24))

    def test_ccx_that_never_answers_is_run_all_the_same(self):
        present, count, said, version = self._ask_a_stand_in((b"", 201))
        self.assertTrue(present)
        self.assertEqual(count, 5)
        self.assertIn("gave no answer", said)
        self.assertNotIn("wrong ccx binary", said)

    def test_another_program_than_ccx_is_refused_at_once(self):
        for answer in ((b"Usage: other\n", 201), (b"Usage: other\n", 0), (b"", 0), (b"", 1)):
            with self.subTest(answer):
                present, count, said, version = self._ask_a_stand_in(answer)
                self.assertFalse(present)
                self.assertEqual(count, 1)
                self.assertIn("wrong ccx binary", said)

    def test_solver_deck_path_past_127_characters(self):
        """The CalculiX solver runs in a working folder deep enough that its
        input deck's path is past the 127 characters CalculiX takes for the
        deck's name, and its result is loaded from that folder (register 829).
        The deck went to ccx with its whole path, and ccx stopped at once:
        exit 201, "the number of characters in the name of the input deck
        (without .inp) exceeds 127 characters"."""
        import os
        from femsolver import settings
        from femsolver.calculix.calculixtools import CalculiXTools

        if not settings.get_binary("Calculix", silent=True):
            self.skipTest("no CalculiX binary")
        solver, mesh = self._calculix_solver_on_box()
        # the deck is named after the mesh object
        deck = mesh.Name
        base = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "deck_past_127")
        work = join(base, "deep_" + "d" * max(1, 140 - len(join(base, "deep_", deck))))
        os.makedirs(work)
        self.assertGreater(len(join(work, deck)), 127)
        solver.WorkingDirectory = work

        tool = CalculiXTools(solver)
        # False for a ccx that did not start, whose exit code reads 0
        self.assertTrue(tool.run(blocking=True), tool.process.errorString())
        out = tool.process.readAllStandardOutput().data().decode(errors="replace")
        self.assertEqual(
            (tool.process.exitStatus(), tool.process.exitCode()),
            (tool.process.ExitStatus.NormalExit, 0),
            "ccx: " + out.strip()[-400:],
        )
        # its results are written beside the deck, and read from there
        for ext in (".frd", ".dat", ".sta"):
            self.assertTrue(os.path.isfile(join(work, deck + ext)), deck + ext)
        pipelines = [r for r in solver.Results if r.isDerivedFrom("Fem::FemPostPipeline")]
        self.assertEqual(len(pipelines), 1)
        self.assertGreater(pipelines[0].Data.GetNumberOfPoints(), 0)

    def _run_a_stand_in(self, work, leaves=()):
        """The box's CalculiX solver run with a program in the solver's place
        that ends with 0 and leaves copies of the files given, {ending: path},
        and no other. The solver, the deck's name, the tool"""
        import os
        import stat
        from femsolver.calculix.calculixtools import CalculiXTools

        windows = os.name == "nt"
        solver, mesh = self._calculix_solver_on_box()
        os.makedirs(work, exist_ok=True)
        solver.WorkingDirectory = work
        path = join(work, "stand-in" + (".cmd" if windows else ""))

        def source(name):
            # The program runs in `work`. cmd.exe reads a file in the code page
            # of the console, which has not every letter of a folder's name
            return os.path.basename(name) if os.path.dirname(name) == work else name

        lines = [
            ('copy /y "%s" %s%s > nul' if windows else 'cp "%s" %s%s')
            % (os.path.normpath(source(leaves[ext])), mesh.Name, ext)
            for ext in leaves
        ]
        with open(path, "w", newline="") as f:
            f.write("\r\n".join(["@echo off"] + lines + ["exit /b 0", ""]) if windows
                    else "\n".join(["#!/bin/sh"] + lines + ["exit 0", ""]))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem/Ccx")
        before = param.GetString("ccxBinaryPath", "")
        param.SetString("ccxBinaryPath", path)
        try:
            tool = CalculiXTools(solver)
            self.document.UndoMode = 1
            self.document.clearUndos()
            self.objects = [o.Name for o in self.document.Objects]
            self.assertTrue(tool.run(blocking=True), tool.process.errorString())
            self.assertEqual(tool.process.exitCode(), 0)
        finally:
            if before:
                param.SetString("ccxBinaryPath", before)
            else:
                param.RemString("ccxBinaryPath")
        return solver, mesh.Name, tool

    def test_solver_ends_without_a_result(self):
        """A solver that ends with 0 and leaves no result: said in words, and
        nothing made in the document (register 1119). A result object was made
        first, and then a file read that was not there, a traceback"""
        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "no_result")
        solver, deck, tool = self._run_a_stand_in(work)
        self.assertEqual([o.Name for o in self.document.Objects], self.objects)
        self.assertEqual(solver.Results, [])
        self.assertEqual(self.document.UndoNames, [])
        self.assertIn("ended without a result", tool.result_problem)
        self.assertIn(deck + ".frd", tool.result_problem)
        self.assertIn(work, tool.result_problem)

    def test_solver_without_a_result_does_not_give_the_last_one(self):
        """The result of the run before is not taken for this one's, whose
        solver left none (register 1119)"""
        import os

        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "last_result")
        os.makedirs(work, exist_ok=True)
        # the deck is named after the mesh object, which has this name
        old = join(work, "Mesh.frd")
        with open(old, "w") as f:
            f.write("the result of the run before\n")
        other = join(work, "Another.frd")
        with open(other, "w") as f:
            f.write("another model's result\n")
        solver, deck, tool = self._run_a_stand_in(work)
        self.assertEqual(deck, "Mesh")
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(other))
        self.assertIn("ended without a result", tool.result_problem)
        self.assertEqual([o.Name for o in self.document.Objects], self.objects)

    def test_solver_leaves_a_result_and_no_output_file(self):
        """The .frd is there and the .dat is not: the result is loaded and the
        missing file told, nothing is refused (register 1119)"""
        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "no_dat")
        frd = join(testtools.get_fem_test_home_dir(), "calculix", "box_static.frd")
        solver, deck, tool = self._run_a_stand_in(work, {".frd": frd})
        self.assertEqual(tool.result_problem, "")
        self.assertIn("no " + deck + ".dat in " + work, tool.result_note)
        self.assertEqual([r.TypeId for r in solver.Results], ["Fem::FemPostPipeline"])
        self.assertGreater(solver.Results[0].Data.GetNumberOfPoints(), 0)
        # and an earlier run's output does not stand beside the new result
        text = self.document.addObject("App::TextDocument", "Output")
        text.Text = "the output of the run before"
        solver.Results = solver.Results + [text]
        tool.update_properties()
        self.assertEqual(text.Text, "")

    def test_solver_leaves_a_result_cut_short(self):
        """A result file that ends in the middle: said in words, and nothing
        made in the document (register 1199)"""
        import os

        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "cut_short")
        os.makedirs(work, exist_ok=True)
        frd = join(testtools.get_fem_test_home_dir(), "calculix", "box_static.frd")
        cut = join(work, "cut.result")
        with open(frd, "rb") as whole, open(cut, "wb") as part:
            part.write(whole.read(30000))
        solver, deck, tool = self._run_a_stand_in(work, {".frd": cut})
        self.assertIn("cannot be read", tool.result_problem)
        self.assertIn("not whole", tool.result_problem)
        self.assertIn(deck + ".frd", tool.result_problem)
        self.assertEqual(solver.Results, [])
        self.assertEqual([o.Name for o in self.document.Objects], self.objects)

    # what CalculiX and the reading of its result leave for a deck named Mesh
    VTM = """<?xml version="1.0"?>
<VTKFile type="vtkMultiBlockDataSet" version="1.0"><vtkMultiBlockDataSet/></VTKFile>
"""

    def _write(self, *path, text="a file of the user's"):
        """A file made, with its folder"""
        import os

        name = join(*path)
        os.makedirs(os.path.dirname(name), exist_ok=True)
        with open(name, "w") as f:
            f.write(text)
        return name

    def _static_result(self):
        """{ending: path} of a result of the box"""
        data = join(testtools.get_fem_test_home_dir(), "calculix")
        return {ext: join(data, "box_static" + ext) for ext in (".frd", ".dat")}

    def test_solver_leaves_the_other_files_of_its_folder(self):
        """A run removes what the last run left and no other file, and what it
        loads is its own (register 1351). Every .dat and .vtm of the folder
        went, with the folder beside each .vtm, and the first ones found were
        taken for the result"""
        import os

        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "other_files")
        others = [
            self._write(work, "0measured.dat"),
            self._write(work, "zmeasured.dat"),
            self._write(work, "Mesh2.dat"),
            self._write(work, "0stage.vtm", text=self.VTM),
            self._write(work, "0stage", "notes.txt"),
            self._write(work, "stage.vtm", text=self.VTM),
            self._write(work, "MeshStaticOld.vtm", text=self.VTM),
            self._write(work, "Another.frd"),
            # in the folder of the result, and none of it
            self._write(work, "MeshStatic", "notes.txt"),
        ]
        # of a run before this one, of the same mesh
        old = [
            self._write(work, "Mesh.dat", text="the output of the run before"),
            self._write(work, "MeshTimeStep.vtm", text=self.VTM),
            self._write(work, "MeshTimeStep", "MeshTimeStep_0.vtu"),
        ]
        solver, deck, tool = self._run_a_stand_in(work, self._static_result())
        self.assertEqual(deck, "Mesh")
        self.assertEqual(tool.result_problem, "")
        self.assertEqual([p for p in others if not os.path.isfile(p)], [])
        self.assertEqual([p for p in old[1:] if os.path.exists(p)], [])
        self.assertFalse(os.path.exists(join(work, "MeshTimeStep")))
        self.assertTrue(os.path.isfile(join(work, "MeshStatic.vtm")))
        text = [r for r in solver.Results if r.isDerivedFrom("App::TextDocument")]
        self.assertEqual(len(text), 1)
        self.assertIn("displacements", text[0].Text)
        pipeline = [r for r in solver.Results if r.isDerivedFrom("Fem::FemPostPipeline")]
        self.assertEqual(len(pipeline), 1)
        self.assertGreater(pipeline[0].Data.GetNumberOfPoints(), 0)

    def test_solver_loads_a_folder_an_earlier_version_left(self):
        """The input written again beside the files of a run made before, and
        its result loaded without a new run: all of it is still there (register
        1351). Writing the input removed the output"""
        import os
        import shutil
        from femsolver.calculix.calculixtools import CalculiXTools

        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "earlier")
        solver, mesh = self._calculix_solver_on_box()
        self._write(work, "MeshStatic.vtm", text=self.VTM)
        self._write(work, "MeshStatic", "MeshStatic_0.vtu")
        for ext, path in self._static_result().items():
            shutil.copyfile(path, join(work, "Mesh" + ext))
        solver.WorkingDirectory = work
        tool = CalculiXTools(solver)
        tool.prepare()
        self.assertEqual(tool.input_deck, "Mesh")
        # the deck stays in the folder, whatever the mesh object is called
        self.assertEqual(os.path.dirname(tool.model_file), work)
        tool.update_properties()
        self.assertEqual(tool.result_problem, "")
        text = [r for r in solver.Results if r.isDerivedFrom("App::TextDocument")]
        self.assertEqual(len(text), 1)
        self.assertIn("displacements", text[0].Text)
        pipeline = [r for r in solver.Results if r.isDerivedFrom("Fem::FemPostPipeline")]
        self.assertGreater(pipeline[0].Data.GetNumberOfPoints(), 0)

    def test_solver_follows_no_link_out_of_its_folder(self):
        """A folder of the result's name that is a link to another one: the
        link goes, what it leads to stays (register 1351)"""
        import os

        base = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "a_link")
        work = join(base, "work")
        elsewhere = self._write(base, "elsewhere", "MeshStatic_0.vtu")
        os.makedirs(work, exist_ok=True)
        self._write(work, "MeshStatic.vtm", text=self.VTM)
        try:
            os.symlink(os.path.dirname(elsewhere), join(work, "MeshStatic"), True)
        except OSError as e:
            self.skipTest("no links here: {}".format(e))
        solver, deck, tool = self._run_a_stand_in(work, self._static_result())
        self.assertEqual(tool.result_problem, "")
        with open(elsewhere) as f:
            self.assertEqual(f.read(), "a file of the user's")
        self.assertFalse(os.path.islink(join(work, "MeshStatic")))
        self.assertEqual(len(solver.Results), 2)

    def test_solver_does_not_start_beside_a_result_that_stays(self):
        """What the last run left cannot be removed: the run says which file
        and does not start, or it would be taken for its own (register 1351)"""
        import os
        from femsolver.calculix.calculixtools import CalculiXTools

        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "not_removed")
        solver, mesh = self._calculix_solver_on_box()
        # no program removes a folder as a file
        self._write(work, mesh.Name + ".dat", "inside.txt")
        solver.WorkingDirectory = work
        tool = CalculiXTools(solver)
        with self.assertRaisesRegex(RuntimeError, "Mesh.dat.*cannot be removed"):
            tool.run(blocking=True)
        self.assertEqual(tool.process.state(), tool.process.ProcessState.NotRunning)
        self.assertTrue(os.path.isfile(join(work, mesh.Name + ".dat", "inside.txt")))
        self.assertEqual(solver.Results, [])

    def test_solver_deck_name_past_127_characters(self):
        """A mesh whose name alone is past the 127 characters CalculiX takes
        for the input deck's name: the solver says so, in words, and does not
        start ccx (register 829)"""
        import os
        import ObjectsFem
        from femsolver.calculix.calculixtools import CalculiXTools

        solver, mesh = self._calculix_solver_on_box()
        long_mesh = ObjectsFem.makeMeshGmsh(self.document, "M" * 130)
        long_mesh.Shape = mesh.Shape
        long_mesh.FemMesh = mesh.FemMesh
        self.document.Analysis.addObject(long_mesh)
        self.document.removeObject(mesh.Name)
        self.document.recompute()
        work = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + "deck_name_long")
        os.makedirs(work, exist_ok=True)
        solver.WorkingDirectory = work

        tool = CalculiXTools(solver)
        with self.assertRaisesRegex(RuntimeError, "too long"):
            tool.run(blocking=True)
        self.assertEqual(tool.process.state(), tool.process.ProcessState.NotRunning)

    # ********************************************************************************************
    def test_ccx_buckling_flexuralbuckling(self):
        from femexamples.ccx_buckling_flexuralbuckling import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_beam_circle(self):
        from femexamples.ccx_cantilever_beam_circle import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_beam_pipe(self):
        from femexamples.ccx_cantilever_beam_pipe import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_beam_rect(self):
        from femexamples.ccx_cantilever_beam_rect import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_hexa20(self):
        from femexamples.ccx_cantilever_ele_hexa20 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_quad4(self):
        from femexamples.ccx_cantilever_ele_quad4 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_quad8(self):
        from femexamples.ccx_cantilever_ele_quad8 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_seg2(self):
        from femexamples.ccx_cantilever_ele_seg2 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_seg3(self):
        from femexamples.ccx_cantilever_ele_seg3 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_tria3(self):
        from femexamples.ccx_cantilever_ele_tria3 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_ele_tria6(self):
        from femexamples.ccx_cantilever_ele_tria6 import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_faceload(self):
        from femexamples.ccx_cantilever_faceload import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_nodeload(self):
        from femexamples.ccx_cantilever_nodeload import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_ccx_cantilever_prescribeddisplacement(self):
        from femexamples.ccx_cantilever_prescribeddisplacement import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_centrif(self):
        # TODO does pass on my local machine, but not on ci
        return

        from femexamples.constraint_centrif import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_contact_shell_shell(self):
        from femexamples.constraint_contact_shell_shell import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_contact_solid_solid(self):
        # TODO does pass on my local machine, but not on ci
        return

        from femexamples.constraint_contact_solid_solid import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_sectionprint(self):
        from femexamples.constraint_section_print import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_selfweight_cantilever(self):
        from femexamples.constraint_selfweight_cantilever import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_tie(self):
        from femexamples.constraint_tie import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_transform_beam_hinged(self):
        from femexamples.constraint_transform_beam_hinged import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_constraint_transform_torque(self):
        from femexamples.constraint_transform_torque import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_frequency_beamsimple(self):
        from femexamples.frequency_beamsimple import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_material_multiple_bendingbeam_fiveboxes(self):
        from femexamples.material_multiple_bendingbeam_fiveboxes import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_material_multiple_bendingbeam_fivefaces(self):
        from femexamples.material_multiple_bendingbeam_fivefaces import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_material_multiple_tensionrod_twoboxes(self):
        from femexamples.material_multiple_tensionrod_twoboxes import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_material_nonlinear(self):
        from femexamples.material_nl_platewithhole import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_square_pipe_end_twisted_edgeforces(self):
        from femexamples.square_pipe_end_twisted_edgeforces import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_square_pipe_end_twisted_nodeforces(self):
        from femexamples.square_pipe_end_twisted_nodeforces import setup

        setup(self.document, "ccxtools")
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def test_thermomech_bimetal(self):
        from femexamples.thermomech_bimetal import setup

        setup(self.document, "ccxtools", test_mode=True)
        self.input_file_writing_test(get_namefromdef("test_"))

    # ********************************************************************************************
    def input_file_writing_test(
        self,
        base_name,
        analysis_dir=None,
        test_end=False,
    ):
        fcc_print(f"\n--------------- Start of FEM ccxtools {base_name} test---------------")

        if analysis_dir is None:
            analysis_dir = testtools.get_fem_test_tmp_dir_for(self, self.pre_dir_name + base_name)
        analysis = self.document.Analysis
        solver_object = self.document.CalculiXCcxTools
        fea = ccxtools.FemToolsCcx(analysis, solver_object, test_mode=True)
        fea.update_objects()

        fcc_print(f"Setting up working directory {analysis_dir}")
        fea.setup_working_dir(analysis_dir)
        self.assertTrue(
            True if fea.working_dir == analysis_dir else False,
            f"Setting working directory {analysis_dir} failed",
        )

        fcc_print(f"Checking FEM inp file prerequisites for {base_name} ...")
        error = fea.check_prerequisites()
        self.assertFalse(
            error,
            f"ccxtools check_prerequisites returned error message: {error}",
        )

        inpfile_given = join(self.test_file_dir, (base_name + ".inp"))
        inpfile_totest = join(analysis_dir, (self.mesh_name + ".inp"))
        fcc_print("Checking FEM inp file write...")
        fcc_print(f"Writing {inpfile_totest} for {base_name}")
        error = fea.write_inp_file()
        self.assertFalse(error, "Writing failed")

        fcc_print(f"Comparing {inpfile_given} to {inpfile_totest}")
        ret = testtools.compare_inp_files(inpfile_given, inpfile_totest)
        self.assertFalse(ret, f"ccxtools write_inp_file test failed.\n{ret}")

        if test_end is True:
            # do not save and print End of tests
            return fea

        save_fc_file = join(analysis_dir, base_name + ".FCStd")
        fcc_print(f"Save FreeCAD file for {base_name} to {save_fc_file}...")
        self.document.saveAs(save_fc_file)

        fcc_print(f"\n--------------- End of FEM ccxtools {base_name}---------------")

    # ********************************************************************************************
    def result_reading_test(
        self,
        base_name,
        analysis_dir,
        fea,
        res_obj_name,
    ):
        inpfile_given = join(self.test_file_dir, (base_name + ".inp"))

        fcc_print(
            "Setting up working directory to {} in order to read simulated calculations".format(
                self.test_file_dir
            )
        )
        fea.setup_working_dir(self.test_file_dir)
        self.assertTrue(
            True if fea.working_dir == self.test_file_dir else False,
            f"Setting working directory {self.test_file_dir} failed",
        )

        fcc_print(f"Setting base name to read test {base_name}.frd file...")
        fea.set_base_name(base_name)
        self.assertTrue(
            True if fea.base_name == base_name else False,
            f"Setting base name to {base_name} failed",
        )

        fcc_print(f"Setting inp file name to read test {base_name}.frd file...")
        fea.set_inp_file_name()
        self.assertTrue(
            True if fea.inp_file_name == inpfile_given else False,
            f"Setting inp file name to {inpfile_given} failed",
        )

        fcc_print(f"Checking FEM frd file read from {base_name}...")
        fea.load_results()
        self.assertTrue(
            fea.results_present,
            f"Cannot read results from {fea.base_name}.frd frd file",
        )

        fcc_print(f"Reading stats from result object for {base_name}...")
        expected_values = join(self.test_file_dir, base_name + "_expected_values")
        ret = testtools.compare_stats(fea, expected_values, res_obj_name)
        self.assertFalse(ret, "Invalid results read from .frd file")

        save_fc_file = join(analysis_dir, base_name + ".FCStd")
        fcc_print(f"Save FreeCAD file for {base_name} to {save_fc_file}...")
        self.document.saveAs(save_fc_file)

        fcc_print(f"--------------- End of {base_name} -------------------")


# ************************************************************************************************
def create_test_results():
    import os
    import shutil
    import unittest

    import FemGui
    from femresult import resulttools
    from femtools import ccxtools

    temp_dir = testtools.get_fem_test_tmp_dir()
    test_class = "femtest.app.test_ccxtools.TestCcxTools"  # unit test class
    stat_types = [
        "U1",
        "U2",
        "U3",
        "Uabs",
        "Sabs",
        "MaxPrin",
        "MidPrin",
        "MinPrin",
        "MaxShear",
        "Peeq",
        "Temp",
        "MFlow",
        "NPress",
    ]

    # ****************************************************************************
    # static cube
    print("create static result files")
    unittest.TextTestRunner().run(
        unittest.TestLoader().loadTestsFromName(test_class + ".test_static_analysis")
    )
    static_analysis_dir = join(temp_dir, "FEM_ccx_static")
    doc_static_cube = FreeCAD.open(join(static_analysis_dir, "cube_static.FCStd"))
    FemGui.setActiveAnalysis(doc_static_cube.Analysis)
    fea = ccxtools.FemToolsCcx()
    fea.update_objects()

    fea.reset_all()
    fea.run()
    fea.load_results()
    stats_static = []
    res_obj_static = doc_static_cube.getObject("CCX_Results")
    for s in stat_types:
        statval = resulttools.get_stats(res_obj_static, s)
        stats_static.append(f"{s}: ({statval[0]:.14g}, {statval[1]:.14g}, )\n")
    static_expected_values_file = join(static_analysis_dir, "cube_static_expected_values")
    f = open(static_expected_values_file, "w")
    for s in stats_static:
        f.write(s)
    f.close()
    frd_result_file = os.path.splitext(fea.inp_file_name)[0] + ".frd"
    dat_result_file = os.path.splitext(fea.inp_file_name)[0] + ".dat"
    frd_static_test_result_file = join(static_analysis_dir, "cube_static.frd")
    dat_static_test_result_file = join(static_analysis_dir, "cube_static.dat")
    shutil.copyfile(frd_result_file, frd_static_test_result_file)
    shutil.copyfile(dat_result_file, dat_static_test_result_file)
    print("Results copied to the appropriate FEM test dirs in: " + temp_dir)

    # ****************************************************************************
    # frequency cube
    print("create frequency result files")
    unittest.TextTestRunner().run(
        unittest.TestLoader().loadTestsFromName(test_class + ".test_freq_analysis")
    )
    frequency_analysis_dir = join(temp_dir, "FEM_ccx_frequency")
    doc_frequency_cube = FreeCAD.open(join(frequency_analysis_dir, "cube_frequency.FCStd"))
    FemGui.setActiveAnalysis(doc_frequency_cube.Analysis)
    fea = ccxtools.FemToolsCcx()
    fea.update_objects()
    fea.reset_all()
    # we should only have one result object 1 to 6 will be less than 0.01 and ignored
    fea.solver.EigenmodesCount = 7
    doc_frequency_cube.recompute()
    fea.run()
    fea.load_results()
    stats_frequency = []
    res_obj_freq = doc_frequency_cube.getObject("CCX_Mode7_Results")
    for s in stat_types:
        statval = resulttools.get_stats(res_obj_freq, s)
        stats_frequency.append(f"{s}: ({statval[0]:.14g}, {statval[1]:.14g})\n")
    frequency_expected_values_file = join(frequency_analysis_dir, "cube_frequency_expected_values")
    f = open(frequency_expected_values_file, "w")
    for s in stats_frequency:
        f.write(s)
    f.close()
    frd_result_file = os.path.splitext(fea.inp_file_name)[0] + ".frd"
    dat_result_file = os.path.splitext(fea.inp_file_name)[0] + ".dat"
    frd_frequency_test_result_file = join(frequency_analysis_dir, "cube_frequency.frd")
    dat_frequency_test_result_file = join(frequency_analysis_dir, "cube_frequency.dat")
    shutil.copyfile(frd_result_file, frd_frequency_test_result_file)
    shutil.copyfile(dat_result_file, dat_frequency_test_result_file)
    print("Results copied to the appropriate FEM test dirs in: " + temp_dir)


"""
update the results of FEM ccxtools unit tests:

from femtest.app.test_ccxtools import create_test_results
create_test_results()

copy result files
from unit_test_temp_directory/FEM_unittests/specific_test into the src directory
compare the results with git difftool
run make
start FreeCAD and run FEM unit test
if FEM unit test is fine --> commit new FEM unit test results

TODO compare the inp file of the helper with the inp file of FEM unit tests
TODO the better way: move the result creation inside the TestFem
and add some preference to deactivate this because it needs ccx
"""
