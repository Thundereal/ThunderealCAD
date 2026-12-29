# SPDX-License-Identifier: LGPL-2.1-or-later

"""The IFC file written because its document is saved, without the interface (register 1351)"""

import os
import shutil
import tempfile
import unittest

import FreeCAD

from nativeifc import has_ifcopenshell


@unittest.skipIf(FreeCAD.GuiUp, "the interface asks: tests/gui/bim-ifc-save-names-the-file.py")
@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestNativeIFCSave(unittest.TestCase):

    def setUp(self):
        from nativeifc import ifc_observer, ifc_tools

        self.dir = tempfile.mkdtemp(prefix="ifc-save-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(self.close)
        for name in ("documents", "elsewhere"):
            os.mkdir(os.path.join(self.dir, name))
        self.tools = ifc_tools
        self.observer = ifc_observer.ifc_observer()
        FreeCAD.addDocumentObserver(self.observer)
        self.addCleanup(FreeCAD.removeDocumentObserver, self.observer)

    def close(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def opened(self, folder):
        """The path of an IFC file in the folder, and its project in a document saved and
        opened again, changed since"""
        path = os.path.join(self.dir, folder, "house.ifc")
        self.tools.create_ifcfile().write(path)
        doc = FreeCAD.newDocument("House")
        project = self.tools.create_document_object(doc, filename=path, strategy=3, silent=True)
        name = project.Name
        doc.saveAs(os.path.join(self.dir, "documents", "house.TStd"))
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(os.path.join(self.dir, "documents", "house.TStd"))
        project = doc.getObject(name)
        self.assertTrue(self.tools.get_ifcfile(project))
        entity = self.tools.get_ifc_element(project)
        self.tools.set_attribute(self.tools.get_ifcfile(project), entity, "Description", "new")
        project.Modified = True
        return path, project

    def written(self, path):
        with open(path) as f:
            return "'new'" in f.read()

    def save(self, project):
        """The document saved, and what follows 0.1 s later in a running event loop"""
        project.Document.save()
        self.observer.docname = project.Document.Name
        self.observer.save()

    def testAPathElsewhere(self):
        path, project = self.opened("elsewhere")
        self.save(project)
        self.assertFalse(self.written(path))
        self.assertTrue(project.Modified)
        # what is asked for by name is done
        self.tools.save(project)
        self.assertTrue(self.written(path))

    def testAPathElsewhereSetByTheScript(self):
        path, project = self.opened("elsewhere")
        chosen = os.path.join(self.dir, "elsewhere", "chosen.ifc")
        project.IfcFilePath = chosen
        self.save(project)
        self.assertTrue(self.written(chosen))
        self.assertFalse(self.written(path))

    def testAPathAnUndoBringsBack(self):
        """One that was not chosen is still not chosen, one that was stays so"""
        path, project = self.opened("elsewhere")
        chosen = os.path.join(self.dir, "elsewhere", "chosen.ifc")
        project.Document.UndoMode = 1
        project.Document.openTransaction("path")
        project.IfcFilePath = chosen
        project.Document.commitTransaction()
        project.Document.undo()
        self.assertEqual(project.IfcFilePath, path)
        self.save(project)
        self.assertFalse(self.written(path))
        project.Document.redo()
        self.assertEqual(project.IfcFilePath, chosen)
        self.save(project)
        self.assertTrue(self.written(chosen))

    def testAPathOfAnEarlierVersion(self):
        """The document goes back to a version of its history. A path chosen after that
        is chosen"""
        path, project = self.opened("elsewhere")
        chosen = os.path.join(self.dir, "elsewhere", "chosen.ifc")
        document = project.Document
        document.UndoMode = 1
        document.openTransaction("label")
        project.Label = "Site"
        document.commitTransaction()
        version = document.snapshotTransactionLog()
        document.openTransaction("path")
        project.IfcFilePath = os.path.join(self.dir, "elsewhere", "other.ifc")
        document.commitTransaction()
        self.assertTrue(document.restoreTransactionVersion(version))
        # ifc_observer knows this step by its name alone
        self.assertTrue(document.UndoNames[0].startswith("Restore version "), document.UndoNames)
        self.assertEqual(project.IfcFilePath, path)
        self.save(project)
        self.assertFalse(self.written(path))
        project.IfcFilePath = chosen
        self.save(project)
        self.assertTrue(self.written(chosen))
        # and once more to the version
        self.assertTrue(document.restoreTransactionVersion(version))
        self.assertEqual(project.IfcFilePath, path)
        self.save(project)
        self.assertFalse(self.written(path))

    def testAPathAnExpressionGives(self):
        """It is no choice: nothing is written there, whether the document may name the file
        by a formula or not"""
        path, project = self.opened("elsewhere")
        given = os.path.join(self.dir, "elsewhere", "given.ifc")
        project.setExpression("IfcFilePath", "<<%s>>" % given.replace("\\", "/"))
        project.Document.recompute()
        self.save(project)
        self.assertFalse(os.path.exists(given))
        self.assertFalse(self.written(path))

    def testAPathBesideTheDocument(self):
        path, project = self.opened("documents")
        self.save(project)
        self.assertTrue(self.written(path))
