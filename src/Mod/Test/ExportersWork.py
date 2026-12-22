# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exporters and importers that raised for every document: BIM's OBJ export and
the pairs it shares with DAE (register 913), BIM's OBJ import and its .mtl,
OpenSCAD's CSG export (register 914). A real box and a small file each."""

import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Mesh


def bim(name):
    """The module of BIM's, or the test skipped where BIM is not built"""
    try:
        return __import__("importers." + name, fromlist=[name])
    except ImportError as e:
        if "importers" in str(e) or "Arch" in str(e):
            raise unittest.SkipTest(str(e))
        raise


class ExportersWork(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("ExportersWork")
        self.addCleanup(self.closeAll, set(App.listDocuments()) - {self.doc.Name})
        self.box = self.doc.addObject("Part::Box", "Box")
        self.box.Placement.Base.x = 100
        self.doc.recompute()
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    @staticmethod
    def closeAll(others):
        for name in set(App.listDocuments()) - others:
            App.closeDocument(name)

    def path(self, name):
        return os.path.join(self.dir, name)

    def boxes(self, *objs):
        """OBJ of the objects, read back: the least corner of each body in it,
        rounded; every one is a box of 12 facets"""
        bim("importOBJ").export(list(objs), self.path("a.obj"))
        mesh = Mesh.Mesh(self.path("a.obj"))
        found = []
        for part in mesh.getSeparateComponents():
            self.assertEqual(part.CountFacets, 12)
            b = part.BoundBox
            found.append((round(b.XMin), round(b.YMin), round(b.ZMin)))
        return sorted(found)

    def testObjOfABox(self):
        self.assertEqual(self.boxes(self.box), [(100, 0, 0)])

    def testObjOfAGroupOnce(self):
        """What is in a group, once: a group has its children's shape too"""
        other = self.doc.addObject("Part::Box", "Other")
        group = self.doc.addObject("App::DocumentObjectGroup", "Group")
        group.Group = [self.box, other]
        self.doc.recompute()
        self.assertEqual(self.boxes(group), [(0, 0, 0), (100, 0, 0)])
        self.assertEqual(self.boxes(group, self.box), [(0, 0, 0), (100, 0, 0)])

    def testObjWhereALinkIs(self):
        part = self.doc.addObject("App::Part", "Part")
        part.addObject(self.box)
        part.Placement.Base.y = 50
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = part
        link.Placement.Base.z = 70
        self.doc.recompute()
        self.assertEqual(self.boxes(part), [(100, 50, 0)])
        self.assertEqual(self.boxes(link), [(100, 0, 70)])

    def testObjWithItsMaterials(self):
        importOBJ = bim("importOBJ")
        self.box.Label = "Bo" + chr(0xEE) + "te"
        importOBJ.export([self.box], self.path("a.obj"), {"Box": (1.0, 0.5, 0.0)})
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.mtl", "a.obj"])
        with open(self.path("a.mtl"), encoding="utf8") as f:
            text = f.read()
        self.assertIn("newmtl color_ff7f00", text.lower().replace("ff8000", "ff7f00"))

    def testObjOpened(self):
        importOBJ = bim("importOBJ")
        with open(self.path("tri.obj"), "w") as f:
            f.write("o Tri\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        importOBJ.open(self.path("tri.obj"))
        meshes = [o for o in App.ActiveDocument.Objects if o.isDerivedFrom("Mesh::Feature")]
        self.assertEqual([m.Mesh.CountFacets for m in meshes], [1])

    def testPairs(self):
        """What DAE's exporter gets too"""
        expand = bim("exportItems").expand
        group = self.doc.addObject("App::DocumentObjectGroup", "Group")
        group.Group = [self.box]
        self.assertEqual(expand([(self.box, "")]), [(self.box, "")])
        self.assertEqual(expand([(group, ""), (self.box, "")]), [(self.box, "")])

    def testWallWithItsWindow(self):
        expand = bim("exportItems").expand
        import Arch

        wall = Arch.makeWall(length=1000, width=200, height=2000)
        level = Arch.makeBuildingPart([wall])
        self.doc.recompute()
        self.assertEqual(expand([(level, "")]), [(wall, "")])

    def testGbxmlSaysItIsNotFinished(self):
        """And touches no file (register 915)"""
        with open(self.path("a.xml"), "wb") as f:
            f.write(b"good")
        with self.assertRaisesRegex(NotImplementedError, "gbXML"):
            bim("importGBXML").export([self.box], self.path("a.xml"))
        with open(self.path("a.xml"), "rb") as f:
            self.assertEqual(f.read(), b"good")

    def testCsg(self):
        try:
            import exportCSG
            import importCSG
        except ImportError as e:
            self.skipTest(str(e))
        exportCSG.export([self.box], self.path("a.csg"))
        with open(self.path("a.csg"), encoding="utf8") as f:
            text = f.read()
        self.assertIn("cube", text)
        importCSG.open(self.path("a.csg"))
        App.ActiveDocument.recompute()
        volumes = [round(o.Shape.Volume) for o in App.ActiveDocument.Objects
                   if o.isDerivedFrom("Part::Feature") and not o.InList]
        self.assertEqual(volumes, [1000])
