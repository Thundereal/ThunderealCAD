# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document file cut short opens with an error, not a crash.

Register 495. Run headless with:  FreeCADCmd -t TruncatedDocument

A document's Document.xml cut short -- a disk that filled, a save that was killed -- took
the application down: the XML reader turned the parser's fatal error into an exception,
the restore of a property caught it and went on, and the next read asked the parser,
already failed, for more, which crashed in it (SIGSEGV in xerces' ReaderMgr).

Each case writes a document, cuts its Document.xml, and opens the cut file in a console
program of its own, so that a crash ends that program and not this one. Claims, for a
Document.xml cut in the list of objects and one cut inside an object's properties:
  - the program ends by itself, without a crash;
  - the open raises an error that names the file and says it is incomplete or damaged,
    with the line where it ends;
  - no document is left open.

The child is given its parameter files by name and its own FREECAD_USER_HOME: it never
touches the profile of whoever runs it.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

LIMIT = 120

CHILD = r"""
import FreeCAD, os
path = os.environ["TRUNCATED_DOCUMENT"]
try:
    FreeCAD.openDocument(path)
    print("OPENED", flush=True)
except Exception as e:
    print("OPEN FAILED: %s: %s" % (type(e).__name__, e), flush=True)
print("DOCS %s" % sorted(FreeCAD.listDocuments()), flush=True)
"""


def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


class TruncatedDocument(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no FreeCADCmd beside this build")
        self.root = tempfile.mkdtemp(prefix="truncated-")
        self.addCleanup(shutil.rmtree, self.root, True)
        doc = FreeCAD.newDocument("TruncatedSource")
        box = doc.addObject("Part::Box", "Box")
        cyl = doc.addObject("Part::Cylinder", "Cylinder")
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, cyl
        doc.recompute()
        self.whole = os.path.join(self.root, "whole.FCStd")
        doc.saveAs(self.whole)
        FreeCAD.closeDocument(doc.Name)

    def cut(self, name, where):
        """the document with its Document.xml cut at `where` (bytes -> offset); the
        entries Python's zipfile cannot read are left out, the cut is what matters"""
        path = os.path.join(self.root, name)
        with zipfile.ZipFile(self.whole) as src, zipfile.ZipFile(path, "w") as dst:
            for info in src.infolist():
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    continue
                data = src.read(info.filename)
                if info.filename == "Document.xml":
                    at = where(data)
                    self.assertGreater(at, 0, "no place to cut Document.xml")
                    data = data[:at]
                dst.writestr(info.filename, data)
        return path

    def open(self, path):
        home = os.path.join(self.root, "home-" + os.path.basename(path))
        os.makedirs(home)
        script = os.path.join(self.root, "open.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(CHILD)
        env = dict(os.environ)
        env["FREECAD_USER_HOME"] = home
        env.pop("FREECAD_USER_DATA", None)
        env.pop("FREECAD_USER_TEMP", None)
        env["TRUNCATED_DOCUMENT"] = path
        args = [self.exe,
                "-u", os.path.join(home, "user.cfg"),
                "-s", os.path.join(home, "system.cfg"),
                script]
        try:
            done = subprocess.run(args, env=env, capture_output=True, timeout=LIMIT,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as e:
            self.fail("the program was still running after %d s; its output:\n%s"
                      % (LIMIT, (e.stdout or b"")[-1500:].decode(errors="replace")))
        out = (done.stdout + done.stderr).decode(errors="replace")
        return done.returncode, out

    def assertOpensWithAnError(self, path):
        code, out = self.open(path)
        tail = out[-2000:]
        self.assertNotIn("SIGSEGV", out, "the open crashed:\n" + tail)
        self.assertEqual(code, 0, "the program ended with %d:\n%s" % (code, tail))
        failed = [l for l in out.splitlines() if l.startswith("OPEN FAILED")]
        self.assertTrue(failed, "the open raised nothing:\n" + tail)
        self.assertIn("incomplete or damaged", failed[0], failed[0])
        self.assertIn(os.path.basename(path), failed[0], failed[0])
        self.assertIn("line", failed[0], failed[0])
        docs = [l for l in out.splitlines() if l.startswith("DOCS ")]
        self.assertEqual(docs, ["DOCS []"], "a document was left open:\n" + tail)

    def testCutInTheListOfObjects(self):
        """Document.xml cut short in the list of objects"""
        path = self.cut("objects.FCStd",
                        lambda data: data.find(b'name="Cylinder"') + 20)
        self.assertOpensWithAnError(path)

    def testCutInsideAnObjectsProperties(self):
        """Document.xml cut short inside an object's properties"""
        path = self.cut("properties.FCStd",
                        lambda data: data.find(b"<Part ElementMap") + 200)
        self.assertOpensWithAnError(path)
