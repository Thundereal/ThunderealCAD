# SPDX-License-Identifier: LGPL-2.1-or-later
"""What CAM writes to be given away names the project by its file's name.

Register 1015. G-code goes to a workshop and the report to whoever checks the
job. Both had the full path of the document, the home folder in it: the
"Project File" of every post processor of a job with a machine, the headers of
three scripts, and the report."""

import glob
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD
from Machine.models.machine import Machine, Toolhead, ToolheadType
from Path.Post.Processor import PostProcessorFactory
import Path.Main.Sanity.Sanity as Sanity

TELLING = "Telling-Folder-Xq7"
NAME = "project of mine.FCStd"
SCRIPTS = os.path.join(FreeCAD.getHomePath(), "Mod", "CAM", "Path", "Post", "scripts")


class NoImages:
    """Pictures of the report, which need a window"""

    def build_image(self, obj, image_name, as_bytes=False, view="default"):
        return b"" if as_bytes else ""


class TestNamesNoFolder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        FreeCAD.ConfigSet("SuppressRecomputeRequiredDialog", "True")
        cls.dir = tempfile.mkdtemp()
        cls.folder = os.path.join(cls.dir, TELLING)
        os.mkdir(cls.folder)
        path = os.path.join(cls.folder, NAME)
        shutil.copy(
            os.path.join(FreeCAD.getHomePath(), "Mod", "CAM", "CAMTests", "boxtest.fcstd"), path
        )
        cls.doc = FreeCAD.openDocument(path)
        cls.job = cls.doc.getObject("Job")

    @classmethod
    def tearDownClass(cls):
        FreeCAD.closeDocument(cls.doc.Name)
        shutil.rmtree(cls.dir, True)
        FreeCAD.ConfigSet("SuppressRecomputeRequiredDialog", "")

    def setUp(self):
        # rml_legacy writes the file it is given, "-", where the program is
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)

    def testProjectFileInHeader(self):
        machine = Machine.create_3axis_config()
        machine.name = "TestMachine"
        machine.toolheads = [
            Toolhead(
                name="Spindle",
                toolhead_type=ToolheadType.ROTARY,
                id="toolhead1",
                max_power_kw=2.2,
                max_rpm=24000,
                min_rpm=6000,
                tool_change="manual",
                toolhead_wait=1.0,
            )
        ]
        # what a new machine has
        self.assertTrue(machine.output.header.include_project_file)
        for name in ("generic", "linuxcnc", "grbl"):
            with self.subTest(post=name):
                post = PostProcessorFactory.get_post_processor(self.job, name)
                post._machine = machine
                text = "\n".join(str(section[1]) for section in post.export2())
                self.assertIn("(Project File: %s)" % NAME, text)
                self.assertNotIn(TELLING, text)

    def testScripts(self):
        """Every script there is, and the project still in those that named it"""
        name_it = {"uccnc_legacy", "philips_legacy", "nccad_legacy"}
        not_here = {
            "fablin_legacy": "asks in a window",
            "opensbp_legacy": "asks in a window",
            "snapmaker_legacy": "ends the program at arguments not its own",
            "heidenhain_legacy": "names a module that is gone, Path.Op.ProfileEdges",
        }
        names = {
            os.path.basename(p)[: -len("_post.py")]
            for p in glob.glob(os.path.join(SCRIPTS, "*_legacy_post.py"))
        }
        self.assertLessEqual(name_it | set(not_here), names)
        for name in sorted(names - set(not_here)):
            with self.subTest(post=name):
                post = PostProcessorFactory.get_post_processor(self.job, name)
                if name == "nccad_legacy":
                    # it gives back the name of the file it is given, not its text
                    path = os.path.join(self.dir, "nccad.knc")
                    for _, objects in post._buildPostList():
                        post.script_module.export(objects, path, "")
                    with open(path, encoding="utf-8") as f:
                        text = f.read()
                else:
                    text = "\n".join(str(gcode) for _, gcode in post.export())
                self.assertNotIn(TELLING, text)
                if name in name_it:
                    self.assertIn(NAME, text)

    def testReport(self):
        with patch(
            "Path.Main.Sanity.ImageBuilder.ImageBuilderFactory.get_image_builder",
            return_value=NoImages(),
        ):
            report = Sanity.CAMSanity(self.job, os.path.join(self.dir, "report.html"))
            self.assertEqual(report._designData()["FileName"], NAME)
            text = report.get_output_report()
        self.assertIn(NAME, text)
        self.assertNotIn(TELLING, text)
