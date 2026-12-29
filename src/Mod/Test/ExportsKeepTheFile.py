# SPDX-License-Identifier: LGPL-2.1-or-later
"""An export over a file that is there and fails half way leaves that file
(register 902): DXF, meshes, Draft's and BIM's exporters written in Python; and
an export that fails says so. STEP, IGES, BREP and glTF: Part's own test, 900.

Each has a good file first, then an export over it that is made to fail once it
has begun: by something in the list that cannot be written, or by a step of the
exporter that raises."""

import os
import shutil
import stat
import sys
import tempfile
import unittest

import FreeCAD as App
import Mesh
import Part
from freecad import writewhole

GOOD = b"GOOD " * 2000


class Boom(Exception):
    pass


class KeepsTheFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(self.clean)

    def clean(self):
        for name in os.listdir(self.dir):
            os.chmod(os.path.join(self.dir, name), stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(self.dir, True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def read(self, name):
        with open(self.path(name), "rb") as f:
            return f.read()

    def put(self, name, data=GOOD):
        with open(self.path(name), "wb") as f:
            f.write(data)

    def boomAfter(self, module, name, times):
        """module.name raises once it has been called `times` times"""
        real, count = getattr(module, name), [0]

        def call(*args, **kwds):
            count[0] += 1
            if count[0] > times:
                raise Boom("half way in " + name)
            return real(*args, **kwds)

        setattr(module, name, call)
        self.addCleanup(setattr, module, name, real)
        return count

    def keeps(self, name, export, error, others=()):
        """export(path) raises error, and what was there is there, nothing else"""
        names = sorted((name,) + tuple(others))
        for n in names:
            self.put(n)
        with self.assertRaises(error) as said:
            export(self.path(name))
        self.assertEqual(sorted(os.listdir(self.dir)), names)
        for n in names:
            self.assertEqual(self.read(n), GOOD, n)
        for n in names:
            os.remove(self.path(n))
        # and where there was none, none is left
        with self.assertRaises(error):
            export(self.path(name))
        self.assertEqual(os.listdir(self.dir), [])
        return str(said.exception)


class WriteWhole(KeepsTheFile):
    """freecad.writewhole by itself, the rules of Base::writeWhole()"""

    def write(self, path, data=b"new", fail=False):
        with writewhole.whole(path) as part:
            with open(part, "wb") as f:
                f.write(data)
                if fail:
                    raise Boom("half way")

    def testGood(self):
        self.put("a.svg")
        self.write(self.path("a.svg"))
        self.write(self.path("b.svg"))
        self.assertEqual((self.read("a.svg"), self.read("b.svg")), (b"new", b"new"))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.svg", "b.svg"])

    def testFailing(self):
        self.keeps("a.svg", lambda p: self.write(p, fail=True), Boom)

    def testNothingWritten(self):
        def none(path):
            with writewhole.whole(path):
                pass

        self.keeps("a.svg", none, OSError)

    def testReadOnlyIsNotAsked(self):
        self.put("a.svg")
        os.chmod(self.path("a.svg"), stat.S_IREAD)
        if os.access(self.path("a.svg"), os.W_OK):
            self.skipTest("this user writes read-only files")
        asked = []
        with self.assertRaises(PermissionError):
            with writewhole.whole(self.path("a.svg")) as part:
                asked.append(part)
        self.assertEqual(asked, [])
        self.assertEqual(self.read("a.svg"), GOOD)
        self.assertEqual(os.listdir(self.dir), ["a.svg"])

    def testOthersWithIt(self):
        def write(path, fail=False):
            with writewhole.whole_with_others(path) as part:
                self.assertEqual(os.path.basename(part), "a.obj")
                for name in (part, part[:-4] + ".mtl"):
                    with open(name, "wb") as f:
                        f.write(b"new")
                if fail:
                    raise Boom("after both")

        self.keeps("a.obj", lambda p: write(p, True), Boom, ("a.mtl",))
        self.put("a.mtl")
        write(self.path("a.obj"))
        self.assertEqual((self.read("a.obj"), self.read("a.mtl")), (b"new", b"new"))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.mtl", "a.obj"])

    @unittest.skipIf(sys.platform == "win32", "POSIX rights and links")
    def testRightsAndLinks(self):
        self.put("a.svg")
        os.chmod(self.path("a.svg"), 0o640)
        os.symlink("a.svg", self.path("link.svg"))
        self.write(self.path("link.svg"))
        self.assertTrue(os.path.islink(self.path("link.svg")))
        self.assertEqual(self.read("a.svg"), b"new")
        self.assertEqual(stat.S_IMODE(os.stat(self.path("a.svg")).st_mode), 0o640)

    @unittest.skipUnless(sys.platform == "win32", "Windows holds an open file")
    def testHeldByAnother(self):
        """Open elsewhere, for reading and to be written: written over"""
        self.put("a.svg")
        with open(self.path("a.svg"), "rb"):
            self.write(self.path("a.svg"))
        self.assertEqual(self.read("a.svg"), b"new")
        self.assertEqual(os.listdir(self.dir), ["a.svg"])


class Exporters(KeepsTheFile):
    def setUp(self):
        super().setUp()
        self.doc = App.newDocument("ExportsKeepTheFile")
        self.addCleanup(App.closeDocument, self.doc.Name)
        self.box = self.shaped("Box", Part.makeBox(10, 10, 10))
        self.flat = self.shaped("Flat", Part.makePlane(10, 10))
        self.other = self.shaped("Other", Part.makePlane(5, 5))
        self.none = self.doc.addObject("Part::Feature", "HasNothing")
        self.doc.recompute()

    def shaped(self, name, shape):
        obj = self.doc.addObject("Part::Feature", name)
        obj.Shape = shape
        return obj

    def testDxf(self):
        import Import

        self.keeps("a.dxf", lambda p: Import.writeDXFObject([self.box, "no shape"], p), Exception)
        self.put("a.dxf")
        Import.writeDXFObject([self.box], self.path("a.dxf"))
        self.assertTrue(self.read("a.dxf").rstrip().endswith(b"EOF"))
        self.assertEqual(os.listdir(self.dir), ["a.dxf"])

    def testMeshOfNothing(self):
        """Nothing in the list to export: refused, by name; it was an empty file.
        3MF and AMF have begun to write by then."""
        for name in ("a.stl", "a.ast", "a.obj", "a.ply", "a.off", "a.3mf", "a.amf", "a.wrl"):
            with self.subTest(name):
                self.clean()
                os.mkdir(self.dir)
                said = self.keeps(name, lambda p: Mesh.export([self.none], p), ValueError)
                self.assertIn("HasNothing", said)

    def testMeshThatFails(self):
        """What cannot be written in the format"""
        for name in ("a.ast", "a.wrl", "a.x3d", "a.nas", "a.py"):
            with self.subTest(name):
                said = self.keeps(name, lambda p: Mesh.Mesh().write(p), Exception)
                self.assertIn(name, said)

    def testMeshOfSome(self):
        """One of two has nothing: the other is exported"""
        for name in ("a.stl", "a.3mf", "a.amf"):
            with self.subTest(name):
                Mesh.export([self.none, self.box], self.path(name))
                self.assertGreater(len(self.read(name)), 100)

    def testMeshGood(self):
        for name in ("a.stl", "a.ast", "a.bms", "a.obj", "a.smf", "a.ply", "a.off", "a.iv", "a.wrl",
                     "a.x3d", "a.nas", "a.3mf", "a.amf", "a.asy"):
            with self.subTest(name):
                self.clean()
                os.mkdir(self.dir)
                self.put(name)
                Mesh.export([self.box], self.path(name))
                self.assertNotEqual(self.read(name), GOOD)
                self.assertGreater(len(self.read(name)), 100)
                self.assertEqual(os.listdir(self.dir), [name])
                if name[2:] in ("stl", "ast", "bms", "obj", "smf", "ply", "off", "nas", "3mf"):
                    self.assertEqual(Mesh.Mesh(self.path(name)).CountFacets, 12)

    def testAmfZipNamesTheFile(self):
        """Compressed, the entry has the file's own name, not the one beside it"""
        import zipfile

        Mesh.export([self.box], self.path("a.amf"), exportAmfCompressed=True)
        with zipfile.ZipFile(self.path("a.amf")) as z:
            self.assertEqual(z.namelist(), ["a.amf"])

    def testObjWithColours(self):
        """An OBJ's materials are a file of their own beside it"""
        mesh = self.box.Shape.copy()
        mesh = Mesh.Mesh(mesh.tessellate(0.1))
        material = {"diffuseColor": [(1.0, 0.0, 0.0)] * mesh.CountFacets}
        self.put("a.obj")
        self.put("a.mtl")
        mesh.write(Filename=self.path("a.obj"), Material=material["diffuseColor"])
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.mtl", "a.obj"])
        self.assertIn(b"mtllib a.mtl", self.read("a.obj"))
        self.assertIn(b"newmtl", self.read("a.mtl"))

    def testDraftSvg(self):
        import importSVG

        importSVG.export([self.flat], self.path("good.svg"))
        self.assertTrue(self.read("good.svg").rstrip().endswith(b"</svg>"))
        os.remove(self.path("good.svg"))
        count = self.boomAfter(importSVG, "get_svg", 1)

        def export(path):
            count[0] = 0
            importSVG.export([self.flat, self.other], path)

        self.keeps("a.svg", export, Boom)

    def testDraftOca(self):
        import importOCA

        count = self.boomAfter(importOCA, "writepoint", 3)

        def export(path):
            count[0] = 0
            importOCA.export([self.flat, self.other], path)

        self.keeps("a.oca", export, Boom)

    def testBimObj(self):
        """The .mtl beside it stays too"""
        try:
            from importers import importOBJ
        except ImportError as e:
            self.skipTest(str(e))
        count = self.boomAfter(importOBJ, "getIndices", 1)

        def export(path):
            count[0] = 0
            importOBJ.export([self.box, self.other], path)

        self.keeps("a.obj", export, Boom, ("a.mtl",))

    def testBimJson(self):
        try:
            from importers import importJSON
        except ImportError as e:
            self.skipTest(str(e))

        class Half:
            def dump(self, data, f, **kwds):
                f.write('{"half":')
                raise Boom("half way")

        self.addCleanup(setattr, importJSON, "json", importJSON.json)
        importJSON.json = Half()
        self.keeps("a.json", lambda p: importJSON.export([self.box], p), Boom)

    def testNativeIfcSave(self):
        """A native IFC project is saved over the user's own file"""
        try:
            from nativeifc import ifc_tools
        except ImportError as e:
            self.skipTest(str(e))

        class Model:
            def by_type(self, _name):
                return []  # no property set made of an object's looks

        class Half(Model):
            def write(self, path):
                with open(path, "wb") as f:
                    f.write(b"ISO-10303-21;")
                raise Boom("half way in the library")

        class Whole(Model):
            def write(self, path):
                with open(path, "wb") as f:
                    f.write(b"whole")

        real = ifc_tools.get_ifcfile
        self.addCleanup(setattr, ifc_tools, "get_ifcfile", real)
        ifc_tools.get_ifcfile = lambda obj: Half()
        self.keeps("a.ifc", lambda p: ifc_tools.save_ifc(self.box, p), Boom)
        ifc_tools.get_ifcfile = lambda obj: Whole()
        self.put("a.ifc")
        ifc_tools.save_ifc(self.box, self.path("a.ifc"))
        self.assertEqual(self.read("a.ifc"), b"whole")
