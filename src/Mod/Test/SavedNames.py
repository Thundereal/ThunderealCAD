# SPDX-License-Identifier: LGPL-2.1-or-later
"""A module and a class that a file names: what freecad.savednames gives for it

Run with FreeCADCmd -t SavedNames (register 1353).
"""

import os
import sys
import tempfile
import unittest

import FreeCAD
from freecad import savednames

ADDON = '''
from savednames_other import PassedOn

class Mine:
    pass

class Special(Mine):
    pass

def edit(vobj):
    pass
'''


class TestSavedNames(unittest.TestCase):
    """An addon's folder with a package in it"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addon = os.path.join(folder.name, "Mod", "Addon")
        self.write(self.addon, "savednames_addon.py", ADDON)
        self.write(self.addon, "savednames_other.py", "class PassedOn:\n    pass\n")
        self.write(self.addon, "savednames_package/__init__.py", "")
        self.write(self.addon, "savednames_package/inner.py", "class Inner:\n    pass\n")
        # restored whole: the folders and the names are this test's
        path, dirs = list(sys.path), list(FreeCAD.__ModDirs__)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))
        self.addCleanup(lambda: FreeCAD.__ModDirs__.__setitem__(slice(None), dirs))
        self.addCleanup(self.forget)
        sys.path.insert(0, self.addon)
        FreeCAD.__ModDirs__.append(self.addon)

    @staticmethod
    def forget():
        for name in [n for n in sys.modules if n.startswith("savednames_")]:
            del sys.modules[name]

    @staticmethod
    def write(folder, name, text):
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def testAClassOfAnAddon(self):
        import_module = savednames.importlib.import_module
        found = savednames.cls("savednames_addon", "Mine")
        self.assertIs(found, import_module("savednames_addon").Mine)
        self.assertEqual(
            savednames.cls("savednames_package.inner", "Inner").__name__, "Inner"
        )
        self.assertEqual(savednames.function("savednames_addon", "edit").__name__, "edit")

    def testAClassOfTheProgram(self):
        self.assertEqual(savednames.cls("Draft", "Wire").__module__, "draftobjects.wire")
        self.assertEqual(savednames.cls("draftobjects.wire", "Wire").__name__, "Wire")

    def testOnePassedOnFromAnotherOfThem(self):
        """As an older program's file names it: moved since, still to be had"""
        self.assertEqual(
            savednames.cls("savednames_addon", "PassedOn").__module__, "savednames_other"
        )

    def testOneOfAnotherKind(self):
        base = savednames.cls("savednames_addon", "Mine")
        self.assertTrue(issubclass(savednames.cls("savednames_addon", "Special", base), base))
        with self.assertRaises(savednames.RefusedName):
            savednames.cls("savednames_addon", "PassedOn", base)
