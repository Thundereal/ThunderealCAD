# SPDX-License-Identifier: LGPL-2.1-or-later
"""An addon that is a part of the freecad package is there from the start.

Run headless with:  FreeCADCmd -t AddonsAtStart

Such an addon -- its code in <its folder>/freecad/<name>, as the gears and the
curves addons have it -- was not found: a module of ours had imported the
freecad package before the addon's folder was on the search path, and the
package looks for its parts once. A console program of its own is started here
with two of them in its Mod folder, one with an Init.py and one with a
package.xml, and says what it finds (register 1368).

The child has its parameter files by name and a home of its own: it never
touches the profile of whoever runs it.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import FreeCAD

PACKAGE = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<package format="1" xmlns="https://wiki.freecad.org/Package_Metadata">
  <name>Started B</name>
  <description>A test's</description>
  <version>1.0</version>
  <maintainer email="nobody@example.com">Nobody</maintainer>
  <license file="LICENSE">LGPL-2.1</license>
  <content><workbench><name>Started B</name><subdirectory>./</subdirectory></workbench></content>
</package>
"""


def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


class AddonsAtStart(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no FreeCADCmd beside this build")
        self.root = tempfile.mkdtemp(prefix="addonsatstart-")
        self.addCleanup(shutil.rmtree, self.root, True)
        # A folder with letters of its own, as a user's may be
        self.home = os.path.join(self.root, "h\u00f6me")
        self.write("Mod/StartedA/Init.py", "import freecad.started_a.part\n")
        self.write("Mod/StartedA/freecad/started_a/__init__.py", "")
        self.write("Mod/StartedA/freecad/started_a/part.py", "loaded = True\n")
        self.write("Mod/StartedB/package.xml", PACKAGE)
        self.write("Mod/StartedB/freecad/started_b/__init__.py", "")
        self.write("Mod/StartedB/freecad/started_b/init.py", "loaded = True\n")

    def write(self, name, text):
        path = os.path.join(self.home, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def testTheyAreFound(self):
        script = os.path.join(self.root, "say.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "import sys\n"
                # by its own Init.py, and by the program: its init module
                "for name in ('freecad.started_a.part', 'freecad.started_b.init'):\n"
                "    print('FOUND' if name in sys.modules else 'MISSED', name, flush=True)\n"
                "import freecad.params, freecad.started_a, freecad.started_b\n"
                "print('IMPORTED', flush=True)\n"
            )
        env = dict(os.environ, FREECAD_USER_HOME=self.home)
        env.pop("FREECAD_USER_DATA", None)
        env.pop("FREECAD_USER_TEMP", None)
        args = [self.exe,
                "-u", os.path.join(self.root, "user.cfg"),
                "-s", os.path.join(self.root, "system.cfg"),
                script]
        done = subprocess.run(args, env=env, capture_output=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        out = (done.stdout + done.stderr).decode(errors="replace")
        self.assertIn("FOUND freecad.started_a.part", out)
        self.assertIn("FOUND freecad.started_b.init", out)
        self.assertIn("IMPORTED", out)
