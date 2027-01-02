# What the program says of the geometry kernel it runs on (register 1713):
# the version the library loaded says of itself, and whether every function
# of the OCCT fork's that the program asks for is there. The About window
# gives the same line: tests/gui/about-says-the-kernel.py.

import os
import subprocess
import sys
import tempfile
import unittest

import FreeCAD as App
import Part

from parttests.occt_fork import needsOCCTFork


def consoleProgram():
    """FreeCADCmd beside the running program, or None"""
    here = os.path.join(App.getHomePath(), "bin")
    base, ext = os.path.splitext(os.path.basename(sys.executable))
    ext = ext if ext == ".exe" else ""
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        path = os.path.join(here, name + ext)
        if os.path.exists(path):
            return path
    return None


class KernelReportTest(unittest.TestCase):
    def testSaysTheVersionLoaded(self):
        report = Part.kernelReport()
        self.assertTrue(report["text"].startswith("OCC " + report["version"]), report["text"])
        self.assertEqual(report["built"], Part.OCC_VERSION)
        self.assertEqual(
            "built with" in report["text"], report["version"] != report["built"], report["text"]
        )

    @needsOCCTFork("every function the program asks for")
    def testEveryFunctionIsThere(self):
        report = Part.kernelReport()
        self.assertEqual(report["missing"], [])
        self.assertIn("all %d functions of our own found" % report["functions"], report["text"])

    @needsOCCTFork("all its functions but the made-up one")
    def testAMissingFunctionIsNamed(self):
        asked = Part.kernelReport()["functions"]
        report = Part.kernelReport([("TKBRep", "NoSuchFunctionOfOurs")])
        self.assertEqual(report["functions"], asked + 1)
        self.assertEqual(report["missing"], ["NoSuchFunctionOfOurs"])
        self.assertIn(
            "1 of %d functions of our own missing: NoSuchFunctionOfOurs" % (asked + 1),
            report["text"],
        )

    def testNoFolderIsNamed(self):
        text = Part.kernelReport([("TKBRep", "NoSuchFunctionOfOurs")])["text"]
        self.assertNotIn("/", text)
        self.assertNotIn("\\", text)

    def testTheLogHasIt(self):
        program = consoleProgram()
        if program is None:
            self.skipTest("no FreeCADCmd beside this build")
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "run.log")
            env = dict(os.environ, FREECAD_USER_HOME=folder)
            subprocess.run(
                [program, "--log-file", log, "-c", "import Part"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )
            with open(log, encoding="utf-8", errors="replace") as f:
                lines = [line for line in f if "Kernel: OCC " in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn(Part.kernelReport()["text"], lines[0])
