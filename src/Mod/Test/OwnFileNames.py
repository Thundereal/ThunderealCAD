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
