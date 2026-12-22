# SPDX-License-Identifier: LGPL-2.1-or-later
"""An export over a file that is there (register 900): the new one whole in its
place, or the old one as it was; nothing else left in the folder."""

import json
import os
import shutil
import stat
import tempfile
import unittest

import FreeCAD as App
import Part


class ExportKeepsFileTest(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("ExportKeepsFile")
        self.addCleanup(App.closeDocument, self.doc.Name)
        self.box = self.doc.addObject("Part::Feature", "Box")
        shape = Part.makeBox(10, 20, 30)
        # glTF writes the mesh a shape has, which nothing draws here
        shape.tessellate(0.1)
        self.box.Shape = shape
        self.dir = tempfile.mkdtemp()
        self.addCleanup(self.clean)

    def clean(self):
        for name in os.listdir(self.dir):
            os.chmod(os.path.join(self.dir, name), stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(self.dir, True)

    def export(self, name):
        """The box to \a name in the folder, by the exporter of its kind"""
        path = os.path.join(self.dir, name)
        if name.endswith(".brep"):
            self.box.Shape.exportBrep(path)
        elif name.startswith("shape"):
            getattr(self.box.Shape, "exportStep" if name.endswith("step") else "exportIges")(path)
        else:
            import Import

            Import.export([self.box], path)
        return path

    def read(self, name):
        with open(os.path.join(self.dir, name), "rb") as f:
            return f.read()

    def put(self, name, data):
        with open(os.path.join(self.dir, name), "wb") as f:
            f.write(data)

    NAMES = ("box.step", "box.iges", "box.glb", "shape.step", "shape.iges", "shape.brep",
             "Teil " + chr(0xFC) + ".step")

    def testOverAnOldFile(self):
        for name in self.NAMES:
            with self.subTest(name):
                self.export(name)
                size = len(self.read(name))
                self.assertGreater(size, 500)
                self.put(name, b"old " * 100000)
                self.export(name)
                self.assertLess(abs(len(self.read(name)) - size), 200)
                self.assertEqual(os.listdir(self.dir), [name])
            for left in os.listdir(self.dir):
                os.remove(os.path.join(self.dir, left))

    def testReadOnlyStays(self):
        for name in self.NAMES + ("box.gltf",):
            with self.subTest(name):
                self.put(name, b"good")
                path = os.path.join(self.dir, name)
                os.chmod(path, stat.S_IREAD)
                if os.access(path, os.W_OK):
                    self.skipTest("this user writes read-only files")
                with self.assertRaises(Exception):
                    self.export(name)
                self.assertEqual(self.read(name), b"good")
                self.assertEqual(os.listdir(self.dir), [name])
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                os.remove(path)

    def testGltfWithItsData(self):
        """The .gltf names its .bin, which is there under that name, both new"""
        self.put("box.gltf", b"old")
        self.put("box.bin", b"old")
        self.export("box.gltf")
        self.assertEqual(sorted(os.listdir(self.dir)), ["box.bin", "box.gltf"])
        buffer = json.loads(self.read("box.gltf").decode("utf-8"))["buffers"][0]
        self.assertEqual(buffer["uri"], "box.bin")
        self.assertEqual(buffer["byteLength"], len(self.read("box.bin")))
        import Import

        back = App.newDocument("ExportKeepsFileBack")
        self.addCleanup(App.closeDocument, back.Name)
        Import.insert(os.path.join(self.dir, "box.gltf"), back.Name)
        self.assertTrue(back.Objects)
