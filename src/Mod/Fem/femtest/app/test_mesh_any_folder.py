# SPDX-License-Identifier: LGPL-2.1-or-later

"""A mesh is written, and saved with its document, whatever the folder is called (register 1458)."""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import Fem

# Letters of one western code page, and such as no code page has together
NAMES = ("M\u00fcller", "\u0391\u03c4\u03c3\u03ac\u03bb\u03b9 \u94a2")


def mesh(nodes=4):
    data = Fem.FemMesh()
    for i in range(nodes):
        data.addNode(i % 2, i // 2 % 2, i // 4, i + 1)
    data.addVolume([1, 2, 3, 5] if nodes > 4 else [1, 2, 3, 4], 1)
    return data


class TestMeshInAnyFolder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fem-any-folder-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(FreeCAD.ConfigSet, "AppTempPath", FreeCAD.ConfigGet("AppTempPath"))

    def folder(self, name):
        path = os.path.join(self.dir, name)
        os.makedirs(path, exist_ok=True)
        return path

    def temporary(self, path):
        FreeCAD.ConfigSet("AppTempPath", path.replace("\\", "/") + "/")

    def testExported(self):
        for name in NAMES:
            with self.subTest(ascii(name)):
                path = os.path.join(self.folder(name), "mesh.unv")
                mesh().write(path)
                self.assertEqual(Fem.read(path).NodeCount, 4)

    def testAFileThatCannotBeOpenedIsNamed(self):
        path = os.path.join(self.folder("mesh.unv"), "none", "mesh.unv")
        with self.assertRaises(Exception) as said:
            mesh().write(path)
        self.assertIn("cannot be opened for writing", str(said.exception))
        self.assertIn("none/mesh.unv", str(said.exception).replace("\\", "/"))

    def testMedIsWrittenOrRefused(self):
        """A mesh library without MED writes no file, and reads none, without a word (1459)"""
        path = os.path.join(self.dir, "mesh.med")
        old = b"of another program"
        with open(path, "wb") as f:
            f.write(old)
        try:
            mesh().write(path)
        except Exception as e:
            self.assertIn("without support for MED", str(e))
            with self.assertRaisesRegex(Exception, "without support for MED"):
                Fem.read(path)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), old)
        else:
            self.assertEqual(Fem.read(path).NodeCount, 4)

    def testSavedWithItsDocument(self):
        """The mesh goes by a file in the temporary folder"""
        for ext in ("FCStd", "TStd"):
            for name in NAMES:
                with self.subTest(ext=ext, name=ascii(name)):
                    self.saveTwice(os.path.join(self.dir, f"{len(name)}.{ext}"), self.folder(name))

    def saveTwice(self, path, temporary):
        before = FreeCAD.ConfigGet("AppTempPath")
        doc = FreeCAD.newDocument("AnyFolder")
        try:
            obj = doc.addObject("Fem::FemMeshObject", "Mesh")
            obj.FemMesh = mesh()
            self.temporary(temporary)
            doc.saveAs(path)
            self.assertEqual(self.nodes(path), 4)
            # over that file, first where the mesh finds no room: it stays
            with open(path, "rb") as f:
                first = f.read()
            obj.FemMesh = mesh(8)
            self.temporary(os.path.join(self.dir, "none"))
            with self.assertRaises(Exception):
                doc.save()
            with open(path, "rb") as f:
                self.assertEqual(f.read(), first)
            self.temporary(temporary)
            doc.save()
            self.assertEqual(self.nodes(path), 8)
        finally:
            FreeCAD.ConfigSet("AppTempPath", before)
            FreeCAD.closeDocument(doc.Name)

    def nodes(self, path):
        copy = os.path.join(self.dir, "copy" + os.path.splitext(path)[1])
        shutil.copyfile(path, copy)
        doc = FreeCAD.openDocument(copy)
        try:
            return doc.Mesh.FemMesh.NodeCount
        finally:
            FreeCAD.closeDocument(doc.Name)
