# SPDX-License-Identifier: LGPL-2.1-or-later
"""The XML of our own files declares no document type (register 1412)

A document, settings, an addon's description and a 3MF file are read as ever; with
one plain declaration in front each is refused as one that cannot be read. A text
that has such a line in it, as the SVG of a symbol does, is a value and stays.
"""

import os
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD

SVG = (
    '<?xml version="1.0"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
    '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n<svg><g/></svg>\n'
)

# One plain declaration
TYPE = "<!DOCTYPE {0} [<!ELEMENT {0} ANY>]>\n"


class DocumentTypes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-types-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(self.closeAll, set(FreeCAD.listDocuments()))

    @staticmethod
    def closeAll(before):
        for name in set(FreeCAD.listDocuments()) - before:
            FreeCAD.closeDocument(name)

    def write(self, name, root, content, declared):
        """A file of `content`; with a document type for `root` in front if `declared`"""
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as file:
            file.write('<?xml version="1.0" encoding="utf-8"?>\n')
            file.write(TYPE.format(root) if declared else "")
            file.write(content)
        return path

    def document(self, declared):
        doc = FreeCAD.newDocument("Typed")
        obj = doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyString", "Symbol")
        obj.Symbol = SVG
        whole = os.path.join(self.dir, "whole.FCStd")
        doc.saveAs(whole)
        FreeCAD.closeDocument(doc.Name)
        path = os.path.join(self.dir, "typed.FCStd")
        with zipfile.ZipFile(whole) as old, zipfile.ZipFile(path, "w") as new:
            for name in old.namelist():
                data = old.read(name)
                if name == "Document.xml" and declared:
                    data = data.replace(b"?>", b"?>\n" + TYPE.format("Document").encode(), 1)
                new.writestr(name, data)
        return path

    def testADocument(self):
        doc = FreeCAD.openDocument(self.document(False))
        self.assertEqual(doc.Obj.Symbol, SVG)
        FreeCAD.closeDocument(doc.Name)
        with self.assertRaisesRegex(Exception, r"cannot be read \(.*document type"):
            FreeCAD.openDocument(self.document(True))
        self.assertFalse([d for d in FreeCAD.listDocuments().values() if "typed" in d.FileName])

    def testSettings(self):
        group = FreeCAD.ParamGet("User parameter:Tests/DocumentTypes")
        self.addCleanup(FreeCAD.ParamGet("User parameter:Tests").RemGroup, "DocumentTypes")
        content = (
            '<FCParameters><FCParamGroup Name="Root"><FCInt Name="Number" Value="7"/>'
            "</FCParamGroup></FCParameters>"
        )
        group.SetInt("Number", 1)
        declared = self.write("typed.FCParam", "FCParameters", content, True)
        with open(declared, "rb") as file:
            was = file.read()
        with self.assertRaises(Exception):
            group.Import(declared)
        self.assertEqual(group.GetInt("Number"), 1)
        with open(declared, "rb") as file:
            self.assertEqual(file.read(), was)
        group.Import(self.write("plain.FCParam", "", content, False))
        self.assertEqual(group.GetInt("Number"), 7)

    def testAnAddonsDescription(self):
        content = '<package format="1"><name>Some</name><version>1.0.0</version></package>'
        self.assertEqual(FreeCAD.Metadata(self.write("a.xml", "", content, False)).Name, "Some")
        with self.assertRaisesRegex(Exception, "document type"):
            FreeCAD.Metadata(self.write("b.xml", "package", content, True))

    def testAMesh(self):
        try:
            import Mesh
        except ImportError:
            self.skipTest("built without Mesh")
        content = (
            '<model unit="millimeter"><resources><object id="1" type="model"><mesh><vertices>'
            '<vertex x="0" y="0" z="0"/><vertex x="7" y="0" z="0"/><vertex x="0" y="5" z="0"/>'
            '</vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object>'
            '</resources><build><item objectid="1"/></build></model>'
        )

        def packed(declared):
            path = os.path.join(self.dir, "typed%d.3mf" % declared)
            with zipfile.ZipFile(path, "w") as file:
                file.write(self.write("m.xml", "model", content, declared), "3D/3dmodel.model")
            return path

        self.assertEqual(Mesh.read(packed(False)).CountFacets, 1)
        # (one that cannot be read is an empty mesh here)
        self.assertEqual(Mesh.read(packed(True)).CountFacets, 0)
