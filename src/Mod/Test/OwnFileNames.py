# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document file that this program names itself has the ending of its format (register 1224).

A new document is in the compact format, whose ending is .TStd. Under .FCStd another FreeCAD
opens such a file as an empty document, without a word, and saves that over it. The Save dialog
gives the ending that goes with the format; these places had .FCStd written in. Claims:
  - a STEP file imported with one document for each part, in each of the four ways: the parts
    are in the format of the document they are imported into, under its ending, and so linked;
  - the same file imported a second time leaves the first one's files as they are;
  - the bytes of a CAM tool shape, which go into a library shared with FreeCAD, are a standard
    file's, and making them says nothing;
  - an example of FEM is saved under the ending of its format.
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

IMPORT = "User parameter:BaseApp/Preferences/Mod/Import"


def isCompact(source):
    with zipfile.ZipFile(source) as archive:
        return b"<FCDocument " in archive.read("Document.xml")[:1000]


def documents(folder):
    """{path below `folder`: digest} of the document files there"""
    found = {}
    for root, _, names in os.walk(folder):
        for name in names:
            if name.lower().endswith((".fcstd", ".tstd")):
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    found[os.path.relpath(path, folder)] = hashlib.sha1(f.read()).hexdigest()
    return found


class OwnFileNamesCases(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="own-file-names-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.before = set(FreeCAD.listDocuments())
        self.addCleanup(self.closeNew)

    def closeNew(self):
        # Those that link to others first
        for name in reversed([n for n in FreeCAD.listDocuments() if n not in self.before]):
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def stepFile(self):
        import Import

        doc = FreeCAD.newDocument("OwnStep")
        whole = doc.addObject("App::Part", "Whole")
        for index, name in enumerate(("PartA", "PartB")):
            part = doc.addObject("App::Part", name)
            box = doc.addObject("Part::Box", name + "Box")
            box.Placement.Base.x = 30 * index
            part.addObject(box)
            whole.addObject(part)
        doc.recompute()
        path = os.path.join(self.root, "two.step")
        Import.export([whole], path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def importInto(self, step, folder, name, schema):
        import Import

        doc = FreeCAD.newDocument("OwnInto")
        doc.SaveSchemaVersion = schema
        doc.saveAs(os.path.join(folder, name + (".TStd" if schema >= 5 else ".FCStd")))
        Import.insert(step, doc.Name)
        doc.recompute()
        for other in [d for n, d in FreeCAD.listDocuments().items() if n not in self.before]:
            other.save()
        return doc

    def testAnImportedPartsFile(self):
        step = self.stepFile()
        params = FreeCAD.ParamGet(IMPORT)
        had, was = "ImportMode" in params.GetInts(), params.GetInt("ImportMode", 0)
        self.addCleanup(lambda: params.SetInt("ImportMode", was) if had
                        else params.RemInt("ImportMode"))
        for mode in (1, 2, 3, 4):
            for schema in (5, 4):
                with self.subTest(mode=mode, schema=schema):
                    params.SetInt("ImportMode", mode)
                    folder = os.path.join(self.root, "mode%d-%d" % (mode, schema))
                    os.makedirs(folder)
                    ending = ".TStd" if schema >= 5 else ".FCStd"
                    doc = self.importInto(step, folder, "first", schema)
                    first = documents(folder)
                    self.assertGreater(len(first), 2, "no file for a part")
                    for path in first:
                        self.assertTrue(path.endswith(ending), path)
                        self.assertEqual(isCompact(os.path.join(folder, path)), schema >= 5, path)
                    volume = sum(o.Shape.Volume for o in doc.RootObjects)
                    self.closeNew()

                    self.importInto(step, folder, "second", schema)
                    self.closeNew()
                    after = documents(folder)
                    self.assertGreater(len(after), len(first))
                    self.assertEqual({path: after.get(path) for path in first}, first)

                    again = FreeCAD.openDocument(os.path.join(folder, "first" + ending))
                    self.assertAlmostEqual(
                        sum(o.Shape.Volume for o in again.RootObjects), volume, 6)
                    self.closeNew()

    def testACamToolShape(self):
        import pathlib

        shipped = pathlib.Path(FreeCAD.getHomePath(), "Mod", "CAM", "Tools", "Shape",
                               "endmill.fcstd")
        if not shipped.is_file():
            self.skipTest("no CAM in this build")
        from Path.Tool.assets import DummyAssetSerializer
        from Path.Tool.shape import ToolBitShape

        shape = ToolBitShape.from_file(shipped)
        data = shape.to_bytes(DummyAssetSerializer)
        self.assertFalse(isCompact(io.BytesIO(data)), "a compact file in a shared library")
        again = ToolBitShape.from_bytes(data, "own", {}, DummyAssetSerializer)
        self.assertEqual(again.get_parameters(), shape.get_parameters())

    def testAnExampleOfFem(self):
        try:
            from femexamples import manager
        except ImportError as e:
            self.skipTest("no FEM: %s" % e)
        import ObjectsFem

        for schema, ending in ((5, ".TStd"), (4, ".FCStd")):
            with self.subTest(schema=schema):
                doc = FreeCAD.newDocument("OwnExample")
                doc.SaveSchemaVersion = schema
                analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
                analysis.addObject(ObjectsFem.makeSolverCalculiX(doc, "Solver"))
                folder = os.path.join(self.root, "example%d" % schema)
                manager.run_analysis(doc, "own", filepath=folder, run_solver=False)
                self.assertEqual(sorted(documents(folder)), ["own" + ending])
                self.assertEqual(isCompact(os.path.join(folder, "own" + ending)), schema >= 5)
                self.closeNew()


NAMED = r"""
import FreeCAD, os, zipfile, hashlib
root = os.environ["NAMED_FORMATS"]
path = lambda name: os.path.join(root, name)

def kind(name):
    if not os.path.exists(path(name)):
        return "none"
    with zipfile.ZipFile(path(name)) as archive:
        return "compact" if b"<FCDocument " in archive.read("Document.xml")[:1000] else "standard"

def digest(name):
    with open(path(name), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()

def step(name, call, doc, *files):
    print("STEP " + name, flush=True)
    try:
        call()
    except Exception as e:
        print("RAISED " + type(e).__name__, flush=True)
    facts = [os.path.basename(doc.FileName), str(doc.SaveSchemaVersion)]
    facts += [f + "=" + kind(f) for f in files]
    print("FACTS " + " ".join(facts), flush=True)
    print("DONE " + name, flush=True)

def new(name):
    doc = FreeCAD.newDocument(name)
    doc.addObject("App::FeaturePython", "Object")
    return doc

def change(doc, value):
    if not hasattr(doc.Object, "Count"):
        doc.Object.addProperty("App::PropertyInteger", "Count")
    doc.Object.Count = value

doc = new("Plain")
step("common name", lambda: doc.saveAs(path("a.FCStd")), doc, "a.FCStd", "a.TStd")
change(doc, 3)
step("saved again", doc.save, doc, "a.FCStd", "a.TStd")
step("own name", lambda: doc.saveAs(path("b.TStd")), doc, "b.TStd")
step("no ending", lambda: doc.saveAs(path("c")), doc, "c.TStd", "c.FCStd")
step("a copy", lambda: doc.saveCopy(path("copy.FCStd")), doc, "copy.FCStd")
step("a second copy", lambda: doc.saveCopy(path("copy2.FCStd")), doc, "copy2.FCStd")
step("after the copy", doc.save, doc, "c.TStd", "c.FCStd")
# (a.FCStd is a file, and no folder)
step("nowhere", lambda: doc.saveAs(path("a.FCStd/x.FCStd")), doc)

doc = new("Told")
doc.SaveSchemaVersion = 4
step("name over setting", lambda: doc.saveAs(path("d.TStd")), doc, "d.TStd")
step("lowered", lambda: doc.saveAs(path("e.FCStd")), doc, "e.FCStd")

doc = new("Versioned")
step("with nothing to lose", lambda: doc.saveAs(path("f1.FCStd")), doc, "f1.FCStd")
print("NAMED %d" % doc.nameTransactionVersion(doc.getTransactionVersions()[-1]["num"], "Milestone"),
      flush=True)
step("named version", lambda: doc.saveAs(path("f.FCStd")), doc, "f.FCStd")

try:
    import Materials, Part
    doc = new("Solid")
    doc.addObject("Part::Box", "Box")
    step("a solid", lambda: doc.saveAs(path("l.FCStd")), doc, "l.FCStd")
    doc = new("OwnCard")
    card = Materials.MaterialManager().getMaterial("92589471-a6cb-4bbc-b748-d425a17dea7d")
    card.Name = "Steel, but denser"
    card.setPhysicalValue("Density", "12345.0 kg/m^3")
    doc.addObject("Part::Box", "Box").ShapeMaterial = card
    step("a card of one's own", lambda: doc.saveAs(path("m.FCStd")), doc, "m.FCStd")
except ImportError:
    print("NO PART", flush=True)

doc = new("NameSet")
doc.FileName = path("g.FCStd")
step("name set", doc.save, doc, "g.FCStd", "g.TStd")

FreeCAD.closeDocument("Plain")
print("STEP opened", flush=True)
doc = FreeCAD.openDocument(path("a.FCStd"))
print("FACTS " + os.path.basename(doc.FileName) + "\nDONE opened", flush=True)
change(doc, 7)
step("opened and saved", doc.save, doc, "a.FCStd", "a.TStd")
print("VERSIONS %d" % (len(doc.getTransactionVersions()) > 1), flush=True)
FreeCAD.closeDocument(doc.Name)
doc = FreeCAD.openDocument(path("a.FCStd"))
print("COUNT %d" % doc.Object.Count, flush=True)
FreeCAD.closeDocument(doc.Name)

for name in ("h", "i"):
    doc = new(name.upper())
    doc.saveAs(path(name + ".TStd"))
    FreeCAD.closeDocument(doc.Name)
    os.rename(path(name + ".TStd"), path(name + ".FCStd"))
doc = FreeCAD.openDocument(path("h.FCStd"))
was = digest("h.FCStd")
step("renamed to the common name", doc.save, doc, "h.FCStd", "h.TStd")
print("KEPT %d" % (digest("h.FCStd") == was), flush=True)

doc = FreeCAD.openDocument(path("i.FCStd"))
other = new("Other")
other.saveAs(path("i.TStd"))
FreeCAD.closeDocument(other.Name)
was = digest("i.TStd")
change(doc, 9)
step("right name taken", doc.save, doc, "i.FCStd", "i.TStd")
print("KEPT %d" % (digest("i.TStd") == was), flush=True)

doc = new("Set")
doc.saveAs(path("j.TStd"))
FreeCAD.closeDocument(doc.Name)
os.rename(path("j.TStd"), path("k.FCStd"))
doc = FreeCAD.openDocument(path("k.FCStd"))
step("set", lambda: doc.exportLinkedSet(path("set")), doc, "set/k.TStd", "set/k.FCStd")
print("ALL THROUGH", flush=True)
"""


class NamedFormatCases(unittest.TestCase):
    """The name a script gives a file decides its format (register 1220): x.FCStd is a standard
    file, which every FreeCAD opens, and x.TStd a compact one. So a script finds what it saved
    under the name it gave, and no file's name is untrue. What a standard file does not hold is
    said once for a document, and not of the few steps every new one has"""

    @classmethod
    def setUpClass(cls):
        base = os.path.splitext(os.path.basename(sys.executable))[0]
        ext = ".exe" if sys.platform == "win32" else ""
        tried = [os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
                 for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd")]
        exe = next((exe for exe in tried if os.path.isfile(exe)), None)
        if not exe:
            raise unittest.SkipTest("no console program beside this build")
        root = tempfile.mkdtemp(prefix="named-formats-")
        cls.addClassCleanup(shutil.rmtree, root, True)
        home = os.path.join(root, "home")
        os.makedirs(home)
        script = os.path.join(root, "saves.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NAMED)
        env = dict(os.environ, FREECAD_USER_HOME=home, NAMED_FORMATS=root)
        done = subprocess.run([exe, "-u", os.path.join(home, "user.cfg"),
                               "-s", os.path.join(home, "system.cfg"), script],
                              env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=300)
        cls.text = done.stdout.decode("utf-8", "replace")

    def step(self, name):
        """What a step printed, and what is there after it"""
        self.assertIn("DONE " + name + "\n", self.text.replace("\r", ""), self.text[-2500:])
        text = self.text.replace("\r", "")
        part = text.split("STEP " + name + "\n", 1)[1].split("DONE " + name + "\n", 1)[0]
        return part, part.split("FACTS ", 1)[1].split("\n", 1)[0].split()

    def after(self, name):
        """The number printed right after a step"""
        return self.text.replace("\r", "").split("DONE " + name + "\n", 1)[1].split("\n", 1)[0]

    def check(self, name, *facts, said=()):
        part, found = self.step(name)
        self.assertEqual(found, list(facts), part)
        for word in said:
            self.assertIn(word, part)
        if not said:
            self.assertNotIn("standard format", part)
        return part

    def testTheNameDecides(self):
        self.check("common name", "a.FCStd", "4", "a.FCStd=standard", "a.TStd=none")
        self.check("saved again", "a.FCStd", "4", "a.FCStd=standard", "a.TStd=none")
        self.check("own name", "b.TStd", "5", "b.TStd=compact")
        self.check("no ending", "c.TStd", "5", "c.TStd=compact", "c.FCStd=none")
        self.check("name over setting", "d.TStd", "5", "d.TStd=compact")
        self.check("name set", "g.FCStd", "5", "g.FCStd=standard", "g.TStd=none")

    def testACopyLeavesTheDocumentItsFormat(self):
        said = ("copy.FCStd", "standard format", "history", "copy.TStd")
        self.check("a copy", "c.TStd", "5", "copy.FCStd=standard", said=said)
        self.check("a second copy", "c.TStd", "5", "copy2.FCStd=standard")
        self.check("after the copy", "c.TStd", "5", "c.TStd=compact", "c.FCStd=none")

    def testALossIsSaid(self):
        self.check("lowered", "e.FCStd", "4", "e.FCStd=standard",
                   said=("e.FCStd", "standard format", "history", "e.TStd"))
        self.check("with nothing to lose", "f1.FCStd", "4", "f1.FCStd=standard")
        self.assertEqual(self.after("with nothing to lose"), "NAMED 1")
        self.check("named version", "f.FCStd", "4", "f.FCStd=standard",
                   said=("standard format", "history"))

    def testASolidOfTheLibrarysMaterialLosesNothing(self):
        if "NO PART" in self.text:
            self.skipTest("no Part")
        self.check("a solid", "l.FCStd", "4", "l.FCStd=standard")
        self.check("a card of one's own", "m.FCStd", "4", "m.FCStd=standard",
                   said=("standard format", "materials of your own", "m.TStd"))

    def testASaveThatFailsChangesNoFormat(self):
        part, facts = self.step("nowhere")
        self.assertIn("RAISED", part)
        self.assertEqual(facts, ["c.TStd", "5"])

    def testAStandardFileAScriptOpenedStaysOne(self):
        part, facts = self.step("opened")
        self.assertNotIn("older file format", part, "no window: nothing raises it")
        self.check("opened and saved", "a.FCStd", "5", "a.FCStd=standard", "a.TStd=none")
        self.assertIn("VERSIONS 1\nCOUNT 7\n", self.text.replace("\r", ""))

    def testAFileOfTheWrongNameIsSavedBeside(self):
        part = self.check("renamed to the common name", "h.TStd", "5", "h.FCStd=compact",
                          "h.TStd=compact")
        self.assertIn("left as it was", part)
        self.assertEqual(self.after("renamed to the common name"), "KEPT 1")

    def testAFileUnderTheRightNameIsNotWrittenOver(self):
        part = self.check("right name taken", "i.FCStd", "5", "i.FCStd=compact",
                          "i.TStd=compact")
        self.assertIn("there already", part)
        self.assertIn("Save As", part)
        self.assertEqual(self.after("right name taken"), "KEPT 1")

    def testAnExportedSetHasTheRightNames(self):
        self.check("set", "k.FCStd", "5", "set/k.TStd=compact", "set/k.FCStd=none")
        self.assertIn("ALL THROUGH", self.text)
