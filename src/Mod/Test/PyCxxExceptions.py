# SPDX-License-Identifier: LGPL-2.1-or-later
"""A C++ exception thrown from a PyCXX method reaches Python as a Python
exception (docs/PythonBindings.md, "The PyCXX hook").

PyCXX's dispatchers caught only Py::BaseException. Fem's
StdMeshers_MaxElementArea.setMaxArea, a PyCXX method with no catch of its
own, hands a non-positive area to SMESH, which throws SALOME_Exception: before
the hook that went through the interpreter -- in FreeCADCmd the script stopped
with "Unknown exception while processing file", its except and the line after
it never reached; in a plain Python that imports FreeCAD the process
terminated (SIGABRT). Each case runs in a child process of its own, so the
failure before the hook fails the test and not the test run.
"""

import ast
import importlib.machinery
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import FreeCAD

LIMIT = 120

CALL = """
seen = []
try:
    Fem.StdMeshers_MaxElementArea(1, Fem.FemMesh()).setMaxArea(-1.0)
    seen.append("returned")
except BaseException as e:
    seen.append(type(e).__name__)
    seen.append(str(e))
seen.append("after")
print("SEEN", repr(seen), flush=True)
"""


def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


def moduleDir():
    """The directory FreeCAD's own module file is in, as this program has it:
    lib in a Linux or macOS build, bin in a Windows one, wherever an install
    puts it -- the one a plain Python is to import it from. Its __file__
    where the module has one, else the first of this program's sys.path
    holding a FreeCAD extension module file (FreeCAD.so, FreeCAD.pyd, ...)"""
    where = getattr(FreeCAD, "__file__", None)
    if where and os.path.isfile(where):
        return os.path.dirname(os.path.abspath(where))
    for folder in sys.path:
        for suffix in importlib.machinery.EXTENSION_SUFFIXES:
            if folder and os.path.isfile(os.path.join(folder, "FreeCAD" + suffix)):
                return os.path.abspath(folder)
    return None


def plainPython():
    """A plain interpreter: under FreeCADCmd sys.executable is FreeCAD."""
    for candidate in (
        os.path.join(sys.base_prefix, "bin", "python3"),
        os.path.join(sys.base_prefix, "python.exe"),
        shutil.which("python3"),
        shutil.which("python"),
    ):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def femBuilt():
    try:
        import Fem  # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(femBuilt(), "Fem is not built")
class PyCxxExceptions(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="pycxxexc-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def runChild(self, args, script):
        path = os.path.join(self.root, "child.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(script)
        home = os.path.join(self.root, "home")
        os.makedirs(home, exist_ok=True)
        env = dict(os.environ)
        env["FREECAD_USER_HOME"] = home
        out = subprocess.run(
            args + [path],
            capture_output=True,
            text=True,
            errors="replace",
            env=env,
            timeout=LIMIT,
        )
        text = out.stdout + out.stderr
        seen = None
        for line in text.splitlines():
            if line.startswith("SEEN "):
                seen = ast.literal_eval(line[5:])
        return out.returncode, seen, text

    def checkSeen(self, seen, text):
        self.assertIsNotNone(
            seen, "the child never reached the line after the try:\n" + text[-800:]
        )
        self.assertEqual(seen[0], "FreeCADError", seen)
        self.assertIn("maxArea must be positive", seen[1])
        self.assertEqual(seen[-1], "after", seen)

    def testInFreeCADCmdTheExceptAndTheLineAfterAreReached(self):
        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        rc, seen, text = self.runChild([exe], "import FreeCAD, Fem\n" + CALL)
        self.checkSeen(seen, text)
        self.assertEqual(rc, 0, text[-800:])

    def testInAPlainPythonThatImportsFreeCAD(self):
        python = plainPython()
        if not python:
            self.skipTest("no plain Python interpreter found")
        lib = moduleDir()
        # every build has the module: none found is a wrong lookup, not a skip
        self.assertIsNotNone(lib, "no FreeCAD module file on %s" % sys.path)
        # The bare import first, in a child of its own. Where that alone dies
        # by a signal, the interpreter cannot load FreeCAD at all -- on macOS
        # conda's python3 has the interpreter built in while FreeCAD.so links
        # libpython, two runtimes in one process, and PyInit_FreeCAD faults in
        # PySys_GetObject -- and nothing about the hook can be judged here.
        # Decided by what the child does, not by the platform: the day the
        # import works the body below runs by itself.
        probe = "import sys\nsys.path.append(%r)\nimport FreeCAD\nprint('IMPORTED', flush=True)\n"
        rc, _, text = self.runChild([python], probe % lib)
        if rc < 0 and "IMPORTED" not in text:
            self.skipTest(
                "a plain Python cannot import FreeCAD here: the bare import died by signal %d"
                " (FreeCAD.so links libpython while %s has its own built in)" % (-rc, python)
            )
        script = "import sys\nsys.path.append(%r)\nimport FreeCAD, Fem\n" % lib + CALL
        rc, seen, text = self.runChild([python], script)
        self.checkSeen(seen, text)
        self.assertEqual(rc, 0, text[-800:])
