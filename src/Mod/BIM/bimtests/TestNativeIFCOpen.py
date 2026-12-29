# SPDX-License-Identifier: LGPL-2.1-or-later

"""A saved document with an IFC project opens again, and the looks of its objects are no data
of the IFC file (register 1370)"""

import os
import shutil
import sys
import tempfile
import unittest

import FreeCAD
import Arch

from nativeifc import has_ifcopenshell


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestNativeIFCOpen(unittest.TestCase):

    def setUp(self):
        from nativeifc import ifc_tools

        self.tools = ifc_tools
        self.dir = tempfile.mkdtemp(prefix="ifc-open-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(self.close)
        self.path = os.path.join(self.dir, "house.ifc")
        ifc_tools.create_ifcfile().write(self.path)
        self.load(strategy=2)

    def close(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def load(self, **args):
        """A new document with the IFC file in it"""
        self.doc = FreeCAD.newDocument("House")
        self.project = self.tools.create_document_object(
            self.doc, filename=self.path, silent=True, **args
        )
        self.doc.recompute()

    def add(self, obj, parent=None):
        """The name of the object once it is part of the project"""
        self.doc.recompute()
        obj = self.tools.aggregate(obj, parent or self.project)
        self.doc.recompute()
        return obj.Name

    def reopen(self, ending=".TStd"):
        name = self.project.Name
        path = os.path.join(self.dir, "house" + ending)
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.project = self.doc.getObject(name)

    def ifc(self):
        """The text of the IFC file as it would be saved now"""
        return self.tools.get_ifcfile(self.project).to_string()

    def checkNoLooks(self):
        """In memory, and in the file once it is saved"""
        self.tools.save(self.project)
        with open(self.path) as f:
            for text in (self.ifc(), f.read()):
                for name in ("Appearance", "ShapeColor", "Transparency", "MapFaceColor"):
                    self.assertNotIn(name, text)

    def checkOpens(self, *names):
        self.tools.save(self.project)
        for ending in (".TStd", ".FCStd"):
            with self.subTest(ending):
                self.reopen(ending)
                for name in names:
                    self.assertTrue(self.tools.get_ifc_element(self.doc.getObject(name)))
                self.checkNoLooks()

    def testAnEmptyProject(self):
        self.checkOpens()

    def testAProjectWithAWall(self):
        wall = self.add(Arch.makeWall(None, 1000, 200, 3000))
        self.checkOpens(wall)

    def testAProjectWithSeveralStoreys(self):
        names = []
        for level in range(3):
            storey = Arch.makeFloor(name="Level%d" % level)
            storey.Placement.Base.z = level * 3000
            names.append(self.add(storey))
            wall = Arch.makeWall(None, 1000, 200, 3000)
            names.append(self.add(wall, self.doc.getObject(names[-1])))
        self.checkOpens(*names)

    def testAColorUndoneAndDoneAgain(self):
        wall = self.doc.getObject(self.add(Arch.makeWall(None, 1000, 200, 3000)))
        self.doc.UndoMode = 1
        before = wall.ShapeColor
        self.doc.openTransaction("color")
        wall.ShapeColor = (1.0, 0.0, 0.0)
        wall.Transparency = 40
        self.doc.commitTransaction()
        red = wall.ShapeColor
        self.assertNotEqual(before, red)
        self.checkNoLooks()
        self.doc.undo()
        self.assertEqual(wall.ShapeColor, before)
        self.checkNoLooks()
        self.doc.redo()
        self.assertEqual(wall.ShapeColor, red)
        self.checkNoLooks()

    def testAnIfcFileThatHasSuchASet(self):
        """Written by an earlier version: no property of the objects is taken from it, and it
        is gone after the next save. A set of another name stays"""
        ifcfile = self.tools.get_ifcfile(self.project)
        entity = self.tools.get_ifc_element(self.project)
        run = self.tools.api_run
        run("pset.add_pset", ifcfile, product=entity, name="Appearances#1")
        looks = run("pset.add_pset", ifcfile, product=entity, name="Appearances#1")
        run(
            "pset.edit_pset",
            ifcfile,
            pset=looks,
            properties={"Transparency": 40, "MapFaceColor": False},
        )
        other = run("pset.add_pset", ifcfile, product=entity, name="Counted")
        run("pset.edit_pset", ifcfile, pset=other, properties={"Rooms": 7})
        ifcfile.write(self.path)
        FreeCAD.closeDocument(self.doc.Name)

        from nativeifc import ifc_psets

        self.load(strategy=2)
        ifc_psets.show_psets(self.project)
        self.assertEqual(self.project.Transparency, 0)
        self.assertTrue(self.project.MapFaceColor)
        self.assertEqual(self.project.Rooms, 7)
        self.reopen()
        self.tools.save(self.project)
        with open(self.path) as f:
            text = f.read()
        self.assertNotIn("Appearances#1", text)
        self.assertNotIn("Transparency", text)
        self.assertIn("'Counted'", text)
        self.assertIn("IFCINTEGER(7)", text)

    def testAPropertyOfASetIsWritten(self):
        self.project.addProperty("App::PropertyInteger", "Rooms", "Counted")
        self.project.Rooms = 7
        self.assertIn("'Counted'", self.ifc())
        self.assertIn("IFCINTEGER(7)", self.ifc())

    def testAnAngleIsWritten(self):
        self.project.addProperty("App::PropertyAngle", "Slope", "Measured")
        self.project.Slope = 30
        self.assertIn("'Measured'", self.ifc())
        self.assertIn("IFCREAL(30.)", self.ifc())

    def testAValueThatIsNoIfcValueIsRefused(self):
        """And leaves nothing in the IFC file"""
        for kind, value in (
            ("App::PropertyVector", FreeCAD.Vector(1, 2, 3)),
            ("App::PropertyMaterial", FreeCAD.Material(DiffuseColor=(1.0, 0.0, 0.0))),
            ("App::PropertyColor", (1.0, 0.0, 0.0)),
            ("App::PropertyLink", self.project),
        ):
            with self.subTest(kind):
                obj = self.doc.getObject(self.add(Arch.makeWall(None, 1000, 200, 3000)))
                obj.addProperty(kind, "Odd", "Other")
                obj.Odd = value
                self.assertNotIn("'Other'", self.ifc())

    def testADocumentThatIsTheProject(self):
        """It is opened with its file, and nobody tries to write the open IFC file down as the
        value of a property (1371)"""
        self.close()
        self.doc = FreeCAD.newDocument("House")
        self.doc.UndoMode = 1
        with tempfile.TemporaryFile() as said:
            kept = [os.dup(1), os.dup(2)]
            try:
                sys.stdout.flush()
                os.dup2(said.fileno(), 1)
                os.dup2(said.fileno(), 2)
                self.tools.convert_document(self.doc, self.path, strategy=2, silent=True)
                self.project = self.doc
                wall = self.add(Arch.makeWall(None, 1000, 200, 3000))
                self.tools.save(self.doc)
                saved = os.path.join(self.dir, "house.FCStd")
                self.doc.saveAs(saved)
            finally:
                sys.stdout.flush()
                for i, fd in enumerate(kept):
                    os.dup2(fd, i + 1)
                    os.close(fd)
            said.seek(0)
            self.assertNotIn(b"TypeError", said.read())
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(saved)
        self.assertAlmostEqual(self.doc.getObject(wall).Shape.Volume, 1000 * 200 * 3000, 0)
        self.assertEqual(len(self.tools.get_ifcfile(self.doc).by_type("IfcWall")), 1)
