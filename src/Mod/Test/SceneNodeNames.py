# SPDX-License-Identifier: LGPL-2.1-or-later
"""An unknown node leaves the scene as it was (register 1413).

Node types are the registered ones: ours and pivy's all are. Claims:
  - an unknown node that says which fields it has is passed over as an unknown one, with the
    nodes beside it there; one that does not say so ends the reading, with its name;
  - Coin takes it from the registered types only;
  - a user's own setting stays.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

import FreeCAD

SCRIPT = r'''
import ctypes, os, sys

def variable(name):
    # As Coin reads it: os.environ is a copy from the start of Python
    if sys.platform == "win32":
        text = ctypes.create_unicode_buffer(100)
        found = ctypes.windll.kernel32.GetEnvironmentVariableW(name, text, 100)
        return text.value if found else None
    get = ctypes.CDLL(None).getenv
    get.restype = ctypes.c_char_p
    value = get(name.encode())
    return value.decode() if value is not None else None

def say(text):
    sys.stdout.flush()
    sys.stderr.flush()
    os.write(1, (text + "\n").encode())

say("SETTING %s" % variable("COIN_NO_SOTYPE_DYNLOAD"))
from pivy import coin
for title, text in (
    ("inventor", "#Inventor V2.1 ascii\nSeparator { NoSuchNode { fields [ SFFloat size ] size 1 } "
                 "Cube { } }\n"),
    ("vrml", "#VRML V2.0 utf8\nGroup { children [ NoSuchNode { } Shape { geometry Box { } } ] }\n"),
):
    say("STEP " + title)
    source = coin.SoInput()
    source.setBuffer(text.encode())
    root = coin.SoDB.readAll(source)
    kinds = []
    def walk(node):
        kinds.append(node.getTypeId().getName().getString())
        children = node.getChildren()
        for i in range(children.getLength() if children else 0):
            walk(children[i])
    if root:
        root.ref()
        walk(root)
    say("KINDS " + " ".join(kinds))
    say("DONE " + title)
os._exit(0)
'''


class SceneNodeNamesCases(unittest.TestCase):
    def setUp(self):
        try:
            import pivy.coin  # noqa: F401
        except ImportError:
            self.skipTest("no pivy here")
        self.root = tempfile.mkdtemp(prefix="scene-node-names-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def run_(self, **settings):
        base = os.path.join(FreeCAD.getHomePath(), "bin", FreeCAD.ConfigGet("ExeName"))
        ending = ".exe" if os.name == "nt" else ""
        tried = [os.path.join(FreeCAD.getHomePath(), "bin", name + ending)
                 for name in (os.path.basename(base) + "Cmd", "FreeCADCmd")]
        exe = next((exe for exe in tried if os.path.isfile(exe)), None)
        if not exe:
            self.skipTest("no console program beside this build")
        home = os.path.join(self.root, "home")
        os.makedirs(home, exist_ok=True)
        script = os.path.join(self.root, "reads.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SCRIPT)
        env = {k: v for k, v in os.environ.items()
               if k not in ("COIN_NO_SOTYPE_DYNLOAD", "COIN_SOTYPE_DYNLOAD")}
        env.update(FREECAD_USER_HOME=home, COIN_DEBUG_DL="1", **settings)
        done = subprocess.run([exe, "-u", os.path.join(home, "user.cfg"),
                               "-s", os.path.join(home, "system.cfg"), script],
                              env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=300)
        return done.stdout.decode("utf-8", "replace").replace("\r", "")

    def testAnUnknownNodeLeavesTheSceneAsItWas(self):
        text = self.run_()
        self.assertIn("SETTING 1\n", text, text[-2500:])
        for title, name, kinds in (("inventor", None, "Separator UnknownNode Cube"),
                                   ("vrml", "NoSuchNode", "")):
            with self.subTest(title):
                self.assertIn("DONE " + title + "\n", text, text[-2500:])
                part = text.split("STEP " + title + "\n", 1)[1].split("DONE " + title, 1)[0]
                self.assertNotIn("cc_dl_open", part)
                self.assertEqual(part.split("KINDS ", 1)[1].split("\n", 1)[0], kinds)
                if name:
                    self.assertIn('Node type "%s" not recognized' % name, part)

    def testTheSettingOfAUserStays(self):
        self.assertIn("SETTING 0\n", self.run_(COIN_NO_SOTYPE_DYNLOAD="0"))
        self.assertIn("SETTING None\n", self.run_(COIN_SOTYPE_DYNLOAD="1"))
        self.assertIn("SETTING 1\n", self.run_(COIN_SOTYPE_DYNLOAD="0"))


if __name__ == "__main__":
    unittest.main()
