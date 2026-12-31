# SPDX-License-Identifier: LGPL-2.1-or-later
"""The file of an object that cannot be read stays as it is when the folder is saved.

Register 1607, the first part. A save of a folder keeps the files of the objects that did not
change, but where another build of the program saved it every file is written anew: that of an
object that could not be read with nothing in it, over the shape it had.

Claims, for a box and an imported shape, each with an end tag cut out of its file, in a folder
of this build and of another, with a history of the document and without:
  - another object edited and the document saved, twice, and again after a recompute: the
    object's file is the same, byte for byte, and its shape is in the folder still;
  - so it is where the object was hidden or got another name;
  - saved to another folder, the file and the shape go along;
  - with the end tag put back, it is read whole;
  - given a value, what the object has is saved, and is read again;
  - deleted, its file is gone.
"""

import os
import re
import shutil
import tempfile
import unittest

import FreeCAD
import Part

DOCUMENT = "User parameter:BaseApp/Preferences/Document"
VOLUMES = {"Box": 24.0, "Imported": 9 * 7 * 3.141592653589793}


def content(path):
    with open(path, "rb") as file:
        return file.read()


class UnreadFileKeptTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-unread-file-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.group = FreeCAD.ParamGet(DOCUMENT)
        had = self.group.GetInt("TransactionLog", -1)
        self.addCleanup(lambda: self.group.RemInt("TransactionLog") if had == -1
                        else self.group.SetInt("TransactionLog", had))
        self.count = 0

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def place(self):
        self.count += 1
        path = os.path.join(self.dir, "place%d" % self.count)
        os.makedirs(path)
        return path

    def broken(self, name, other):
        """A folder with the file of `name` damaged, that file, and what it was before"""
        doc = FreeCAD.newDocument("Whole")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 2, 3, 4
        doc.addObject("Part::Feature", "Imported").Shape = Part.makeCylinder(3, 7)
        for each in ("Box", "Imported"):
            doc.getObject(each).Label2 = "mine"
        doc.addObject("App::FeatureTest", "After").String = "after"
        doc.recompute()
        path = self.place()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        if other:
            index = os.path.join(path, "Document.xml")
            text, count = re.subn(rb'(FolderOptions="[^"]*R)\d+', rb"\g<1>1", content(index))
            # Without a history there are none, and nothing is kept either
            self.assertEqual(count, 1 if self.group.GetInt("TransactionLog") else 0)
            with open(index, "wb") as out:
                out.write(text)
        file = os.path.join(path, name + ".xml")
        whole = content(file)
        at = whole.index(b"</Property>", whole.index(b'<Property name="Label2"'))
        damaged = whole[:at] + whole[at + len(b"</Property>"):]
        with open(file, "wb") as out:
            out.write(damaged)
        return path, damaged, whole

    def cases(self):
        for log, other in ((0, True), (2, True), (2, False)):
            for name in ("Box", "Imported"):
                with self.subTest(log=log, other=other, name=name):
                    self.group.SetInt("TransactionLog", log)
                    yield (name,) + self.broken(name, other)
                    for each in list(FreeCAD.listDocuments()):
                        FreeCAD.closeDocument(each)

    def assertKept(self, path, name, damaged, whole):
        """The file is as it was, and put right it is read with all it had"""
        file = os.path.join(path, name + ".xml")
        self.assertEqual(content(file), damaged)
        look = self.place()
        shutil.rmtree(look)
        shutil.copytree(path, look)
        with open(os.path.join(look, name + ".xml"), "wb") as out:
            out.write(whole)
        doc = FreeCAD.openDocument(look)
        obj = doc.getObject(name)
        self.assertAlmostEqual(obj.Shape.Volume, VOLUMES[name], 5)
        self.assertEqual(obj.Label2, "mine")
        self.assertTrue(obj.isValid(), obj.getStatusString())
        FreeCAD.closeDocument(doc.Name)

    def testAnotherObjectIsEdited(self):
        for name, path, damaged, whole in self.cases():
            doc = FreeCAD.openDocument(path)
            for text in ("one", "two"):
                doc.After.String = text
                doc.save()
                self.assertEqual(content(os.path.join(path, name + ".xml")), damaged, text)
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            self.assertIn("cannot be read", doc.getObject(name).getStatusString())
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertKept(path, name, damaged, whole)
            doc = FreeCAD.openDocument(path)
            self.assertEqual(doc.After.String, "two")

    def testHiddenOrWithAnotherName(self):
        for name, path, damaged, whole in self.cases():
            doc = FreeCAD.openDocument(path)
            doc.getObject(name).Label = "Mine"
            doc.getObject(name).Visibility = False
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertKept(path, name, damaged, whole)

    def testSavedElsewhere(self):
        for name, path, damaged, whole in self.cases():
            doc = FreeCAD.openDocument(path)
            doc.After.String = "edited"
            to = self.place()
            doc.saveAs(to)
            doc.After.String = "again"
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertKept(to, name, damaged, whole)
            self.assertKept(path, name, damaged, whole)

    def testGivenAValue(self):
        for name, path, damaged, _whole in self.cases():
            doc = FreeCAD.openDocument(path)
            obj = doc.getObject(name)
            if name == "Box":
                obj.Length, obj.Width, obj.Height = 1, 1, 5
            else:
                obj.Shape = Part.makeBox(1, 1, 5)
            doc.recompute()
            self.assertTrue(obj.isValid(), obj.getStatusString())
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertNotEqual(content(os.path.join(path, name + ".xml")), damaged)
            doc = FreeCAD.openDocument(path)
            self.assertAlmostEqual(doc.getObject(name).Shape.Volume, 5)

    def testDeleted(self):
        for name, path, _damaged, _whole in self.cases():
            doc = FreeCAD.openDocument(path)
            doc.removeObject(name)
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            self.assertFalse(os.path.exists(os.path.join(path, name + ".xml")))
            doc = FreeCAD.openDocument(path)
            self.assertIsNone(doc.getObject(name))
            self.assertEqual(doc.After.String, "after")
