# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exporters and importers that raised for every document: BIM's OBJ export and
the pairs it shares with DAE (register 913), BIM's OBJ import and its .mtl,
OpenSCAD's CSG export (register 914), BIM's DAE export and what else takes its
facets, IFC's and removeCurves() (register 1016). A real box and a small file
each. And a reader that is made with a file it cannot read (register 1559)."""

import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Mesh
from Document import consoleExe


def bim(name):
    """The module of BIM's, or the test skipped where BIM is not built"""
    if "importers.exportIFC" not in str(App.getExportType()):
        raise unittest.SkipTest("BIM is not built")
    return __import__("importers." + name, fromlist=[name])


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

    def testMadeWithAFileThatCannotBeRead(self):
        """It raises what a script can catch. It went past every except and ended the script"""
        import Import
        import Points

        other = os.path.join(self.dir, "other.txt")
        with open(other, "w", encoding="ascii") as out:
            out.write("no points, no shape\n")
        for made in (Points.Points, Import.StepShape):
            for file in (other, os.path.join(self.dir, "none.txt")):
                with self.subTest(made=made.__name__, file=os.path.basename(file)):
                    with self.assertRaises(Exception) as told:
                        made(file)
                    self.assertTrue(str(told.exception))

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

    def testEachBimModuleFirst(self):
        """What a file of BIM's kinds is opened, imported or exported with, the
        first of BIM's a program loads: DAE's needs Arch, which needs DAE's"""
        bim("exportIFC")
        exe = consoleExe()
        if not exe:
            self.skipTest("no console program beside this build")
        kinds = list(App.getImportType().values()) + list(App.getExportType().values())
        names = {n for k in kinds for n in (k if isinstance(k, list) else [k])}
        names = sorted(n for n in names if n.startswith("importers."))
        self.assertIn("importers.importDAE", names)
        for name in names:
            with self.subTest(module=name):
                home = tempfile.mkdtemp(dir=self.dir)
                done = subprocess.run(
                    [exe, "-c", "import %s; print('it' + ' loads')" % name],
                    env=dict(os.environ, FREECAD_USER_HOME=home), stdin=subprocess.DEVNULL,
                    capture_output=True, timeout=300)
                self.assertIn(b"it loads", done.stdout, done.stderr[-1500:])

    def testDaeHandsOnWhatItIsGiven(self):
        """export() to the function that writes, which takes what it is handed:
        it raised for everything. The library that writes DAE is not needed"""
        importDAE = bim("importDAE")
        for colors in (None, {"Box": (1.0, 0.0, 0.0)}):
            with mock.patch.object(importDAE, "_export", autospec=True) as write:
                importDAE.export([self.box], self.path("a.dae"), colors=colors)
            (pairs, path, given), _ = write.call_args
            self.assertEqual(pairs, {(self.box, "")})
            self.assertEqual(path, self.path("a.dae"))
            self.assertEqual(given, {self.box.FullName: colors["Box"]} if colors else {})

    def testDaeWithoutItsLibrary(self):
        """Says so to who asked for the file, by an error, which a window shows:
        it printed a line and left no file"""
        importDAE = bim("importDAE")
        with mock.patch.object(importDAE, "checkCollada", return_value=False):
            with self.assertRaisesRegex(ImportError, "pycollada"):
                importDAE.export([self.box], self.path("a.dae"))
        self.assertEqual(os.listdir(self.dir), [])

    def testDaeOfTwoBoxes(self):
        """Written, and read back by the library itself: where each is, and its
        colour where one is given"""
        importDAE = bim("importDAE")
        try:
            import collada
        except ImportError as e:
            self.skipTest(str(e))
        other = self.doc.addObject("Part::Box", "Other")
        other.Length = 20
        self.doc.recompute()
        for colors in (None, {"Box": (1.0, 0.5, 0.0)}):
            importDAE.export([self.box, other], self.path("a.dae"), colors=colors)
            with open(self.path("a.dae"), "rb") as f:
                scene = collada.Collada(f).scene
            found = {}
            for body in scene.objects("geometry"):
                points = [v for p in body.primitives() for t in p.vertex[p.vertex_index] for v in t]
                diffuse = {tuple(round(c, 2) for c in p.material.effect.diffuse[:3])
                           for p in body.primitives()}
                # in metres
                least, most = min(p[0] for p in points), max(p[0] for p in points)
                found[round(least * 1000), round(most * 1000)] = diffuse
            self.assertEqual(sorted(found), [(0, 20), (100, 110)])
            if colors:
                self.assertEqual(found[100, 110], {(1.0, 0.5, 0.0)})
                self.assertNotEqual(found[0, 20], {(1.0, 0.5, 0.0)})

    def testDaeOpened(self):
        """One shape three times, as it is, moved and larger, and another: what
        is exported comes back where it was, with links for the same shape and
        without"""
        importDAE = bim("importDAE")
        try:
            import collada  # noqa: F401
        except ImportError as e:
            self.skipTest(str(e))
        cylinder = self.doc.addObject("Part::Cylinder", "Cylinder")
        above = self.doc.addObject("App::Link", "Above")
        above.LinkedObject = self.box
        above.Placement.Base.z = 50
        larger = self.doc.addObject("App::Link", "Larger")
        larger.LinkedObject = self.box
        larger.Placement.Base.y = 200
        larger.Scale = 2
        self.doc.recompute()
        importDAE.export([self.box, cylinder, above, larger], self.path("a.dae"))
        preferences = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
        name = "ColladaImportInstances"
        self.addCleanup(preferences.SetBool, name, preferences.GetBool(name, True))
        for linked in (True, False):
            with self.subTest(linked=linked):
                preferences.SetBool(name, linked)
                importDAE.open(self.path("a.dae"))
                doc = App.ActiveDocument
                found = sorted(
                    tuple(round(v) for v in (b.XMin, b.YMin, b.ZMin, b.XLength))
                    for b in map(self.bounds, doc.Objects))
                App.closeDocument(doc.Name)
                self.assertEqual(found, [(-2, -2, 0, 4), (0, 0, 50, 10), (0, 200, 0, 20),
                                         (100, 0, 0, 10)])

    @staticmethod
    def bounds(obj):
        """Of a mesh, or of a link to one, where it stands"""
        whole, matrix = obj.getSubObject("", retType=1, matrix=App.Matrix())
        whole, matrix = whole.getLinkedObject(recursive=True, matrix=matrix, transform=False)
        mesh = whole.Mesh.copy()
        mesh.Placement = App.Placement()
        mesh.transform(matrix)
        return mesh.BoundBox

    def testFacetsByDaeOptions(self):
        import Arch

        cylinder = self.doc.addObject("Part::Cylinder", "Cylinder")
        self.doc.recompute()
        solid = Arch.removeCurves(cylinder.Shape, dae=True)
        self.assertTrue(solid and solid.isClosed())
        self.assertEqual({f.Surface.TypeId for f in solid.Faces}, {"Part::GeomPlane"})
        self.assertAlmostEqual(solid.Volume / cylinder.Shape.Volume, 1, delta=0.1)

    def testIfcByDaeOptions(self):
        """A curved solid, its facets by the DAE options"""
        exportIFC = bim("exportIFC")
        try:
            import ifcopenshell
        except ImportError as e:
            self.skipTest(str(e))
        ball = self.doc.addObject("Part::Sphere", "Ball")
        self.doc.recompute()
        preferences = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
        for name in ("ifcUseDaeOptions", "ifcJoinCoplanarFacets"):
            if name in preferences.GetBools():
                self.addCleanup(preferences.SetBool, name, preferences.GetBool(name))
            else:
                self.addCleanup(preferences.RemBool, name)
        preferences.SetBool("ifcUseDaeOptions", True)
        for joined in (False, True):
            preferences.SetBool("ifcJoinCoplanarFacets", joined)
            exportIFC.export([ball], self.path("a.ifc"))
            shells = ifcopenshell.open(self.path("a.ifc")).by_type("IfcClosedShell")
            self.assertEqual(len(shells), 1, joined)
            self.assertGreater(len(shells[0].CfsFaces), 20, joined)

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
