# SPDX-License-Identifier: LGPL-2.1-or-later
"""An object whose own file in a folder cannot be read is not written over.

Register 1607. The file of one object was no XML, damaged, or was not there. The report had a
line of it, the object was valid with nothing in it, and a save of the document after an edit of
another object wrote an empty shape over the one it had.

Claims, with the file damaged and with it gone, with a history of the document and without:
  - the object is in error, by its name and its file, and is not made anew; what is made of it is
    refused, what follows it is read;
  - a save into the folder, and one into another, leaves its file and its shape as they are, and
    makes no file for one that is gone; it does not say that it saved without its values; put
    right, it is read whole;
  - a save into a file and a copy of the object are refused, by name;
  - deleted, it goes, and an undo brings it back as it was found;
  - the file of its view that is no XML stays as it is too (in the GUI program).
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import Part

DOCUMENT = "User parameter:BaseApp/Preferences/Document"


def content(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as file:
        return file.read()


class Heard:
    """What the report view is told, warnings and errors"""

    def __enter__(self):
        self.lines = []
        FreeCAD.Console.AttachObserver(self.hear)
        return self

    def __exit__(self, *_):
        FreeCAD.Console.DetachObserver(self.hear)

    def hear(self, _who, text, level):
        if level in ("Warning", "Error"):
            self.lines.append(text)


class UnreadObjectTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-unread-object-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.group = FreeCAD.ParamGet(DOCUMENT)
        had = self.group.GetInt("TransactionLog", -1)
        self.addCleanup(lambda: self.group.RemInt("TransactionLog") if had == -1
                        else self.group.SetInt("TransactionLog", had))
        self.count = 0

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def place(self, ending=""):
        self.count += 1
        path = os.path.join(self.dir, "place%d%s" % (self.count, ending))
        if not ending:
            os.makedirs(path)
        return path

    def cases(self):
        for log in (1, 2):
            for how in ("damaged", "gone"):
                for name in ("Box", "Imported"):
                    with self.subTest(log=log, how=how, name=name):
                        self.group.SetInt("TransactionLog", log)
                        yield how, name
                        for doc in list(FreeCAD.listDocuments()):
                            FreeCAD.closeDocument(doc)

    def made(self):
        doc = FreeCAD.newDocument("Whole")
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 2, 3, 4
        doc.addObject("Part::Feature", "Imported").Shape = Part.makeCylinder(3, 7)
        for name in ("Box", "Imported"):
            doc.getObject(name).Label2 = "mine"
            doc.addObject("Part::Compound", "Of" + name).Links = [doc.getObject(name)]
        doc.addObject("App::FeatureTest", "After").String = "after"
        doc.recompute()
        path = self.place()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def broken(self, how, name):
        """The folder, and what the file has to have to be right again"""
        path = self.made()
        file = os.path.join(path, name + ".xml")
        whole = content(file)
        if how == "gone":
            os.remove(file)
            return path, whole
        at = whole.index(b"</Property>", whole.index(b'<Property name="Label2"'))
        with open(file, "wb") as out:
            out.write(whole[:at] + whole[at + len(b"</Property>"):])
        return path, whole

    def state(self, path, name):
        """The bytes of the object's file and of those of the store that are its own"""
        blobs = os.path.join(path, "blobs")
        own = {each: content(os.path.join(blobs, each)) for each in os.listdir(blobs)
               if each.startswith(name + ".")}
        return content(os.path.join(path, name + ".xml")), own

    def assertWhole(self, path, name, whole):
        with open(os.path.join(path, name + ".xml"), "wb") as out:
            out.write(whole)
        doc = FreeCAD.openDocument(path)
        obj = doc.getObject(name)
        self.assertTrue(obj.isValid(), obj.getStatusString())
        self.assertEqual(obj.Label2, "mine")
        volume = {"Box": 24, "Imported": Part.makeCylinder(3, 7).Volume}[name]
        self.assertAlmostEqual(obj.Shape.Volume, volume)
        self.assertAlmostEqual(doc.getObject("Of" + name).Shape.Volume, volume)
        FreeCAD.closeDocument(doc.Name)

    def assertUnread(self, doc, how, name):
        obj = doc.getObject(name)
        self.assertFalse(obj.isValid())
        said = "is not there" if how == "gone" else "cannot be read"
        self.assertIn("its file '%s.xml' %s" % (name, said), obj.getStatusString())

    def testItIsSaidAndNothingIsMadeOfIt(self):
        for how, name in self.cases():
            path, _whole = self.broken(how, name)
            doc = FreeCAD.openDocument(path)
            self.assertUnread(doc, how, name)
            self.assertEqual(doc.After.String, "after")
            reader = doc.getObject("Of" + name)
            volume = reader.Shape.Volume
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            self.assertUnread(doc, how, name)
            self.assertFalse(reader.isValid())
            self.assertAlmostEqual(reader.Shape.Volume, volume)
            other = "Imported" if name == "Box" else "Box"
            self.assertTrue(doc.getObject(other).isValid())

    def testASaveLeavesAllThatIsThere(self):
        for how, name in self.cases():
            path, whole = self.broken(how, name)
            had = self.state(path, name)
            self.assertTrue(had[1])
            doc = FreeCAD.openDocument(path)
            elsewhere = self.place()
            with Heard() as heard:
                for text in ("edited", "and again"):
                    doc.After.String = text
                    doc.recompute()
                    doc.save()
                    self.assertEqual(self.state(path, name), had, text)
                doc.saveCopy(elsewhere)
            self.assertEqual(self.state(elsewhere, name), had, "a copy")
            self.assertEqual([line for line in heard.lines if "saved without" in line], [])
            FreeCAD.closeDocument(doc.Name)
            doc = FreeCAD.openDocument(path)
            self.assertUnread(doc, how, name)
            self.assertEqual(doc.After.String, "and again")
            FreeCAD.closeDocument(doc.Name)
            for place in (path, elsewhere):
                self.assertWhole(place, name, whole)

    def testIntoAFileItIsRefused(self):
        for how, name in self.cases():
            path, _whole = self.broken(how, name)
            doc = FreeCAD.openDocument(path)
            for form in (".TStd", ".FCStd"):
                file = self.place(form)
                with self.assertRaisesRegex(Exception, r"'%s' \(%s\.xml\)" % (name, name)):
                    doc.saveCopy(file)
                self.assertFalse(os.path.exists(file))
            with self.assertRaisesRegex(Exception, name + r"\.xml"):
                doc.copyObject([doc.getObject(name)])
            other = "Imported" if name == "Box" else "Box"
            copied = doc.copyObject([doc.getObject(other)])
            self.assertEqual(len(copied), 1)

    def testDeletedAndBack(self):
        for how, name in self.cases():
            path, _whole = self.broken(how, name)
            had = self.state(path, name)
            doc = FreeCAD.openDocument(path)
            doc.UndoMode = 1
            doc.openTransaction("Delete")
            doc.removeObject("Of" + name)
            doc.removeObject(name)
            doc.commitTransaction()
            doc.saveCopy(self.place(".TStd"))
            doc.undo()
            self.assertIsNotNone(doc.getObject(name))
            self.assertUnread(doc, how, name)
            with self.assertRaises(Exception):
                doc.saveCopy(self.place(".TStd"))
            doc.save()
            self.assertEqual(self.state(path, name), had)
            doc.openTransaction("Delete")
            doc.removeObject("Of" + name)
            doc.removeObject(name)
            doc.commitTransaction()
            doc.save()
            self.assertEqual(self.state(path, name), (None, {}))

    def testNoLogIsBegunWithoutIt(self):
        """The next start after a crash would offer it for the document, and what that has were
        steps of nothing"""
        for how, name in self.cases():
            path, _whole = self.broken(how, name)
            doc = FreeCAD.openDocument(path)
            log = os.path.join(doc.TransientDir, "history", "log.db")
            self.assertFalse(os.path.exists(log), "opened")
            doc.UndoMode = 1
            for text in ("one", "two"):
                doc.openTransaction(text)
                doc.After.String = text
                doc.commitTransaction()
            doc.undo()
            self.assertEqual(doc.After.String, "one")
            doc.redo()
            self.assertEqual(doc.After.String, "two")
            doc.save()
            self.assertFalse(os.path.exists(log), "edited and saved")

    def settle(self, doc):
        """The views of a document may be made after its open, in slices"""
        import time
        from PySide import QtWidgets

        end = time.time() + 30
        while doc.Loading and time.time() < end:
            QtWidgets.QApplication.processEvents()
            time.sleep(0.01)

    @unittest.skipUnless(FreeCAD.GuiUp, "the views' files are written with the GUI")
    def testTheListOfTheViewsFiles(self):
        """It is no XML, or gone: the files of the views are read all the same, and a save
        does not write new ones over them (register 1612)"""
        for how in ("damaged", "gone"):
            with self.subTest(how=how):
                path = self.made()
                doc = FreeCAD.openDocument(path)
                self.settle(doc)
                doc.Imported.ViewObject.LineWidth = 7
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                file = os.path.join(path, "GuiDocument.xml")
                text = content(file)
                if how == "gone":
                    os.remove(file)
                else:
                    with open(file, "wb") as out:
                        out.write(text[:len(text) // 3])
                for step in ("opened", "saved and opened"):
                    doc = FreeCAD.openDocument(path)
                    self.settle(doc)
                    self.assertEqual(doc.Imported.ViewObject.LineWidth, 7, step)
                    doc.After.String = "edited"
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)

    @unittest.skipUnless(FreeCAD.GuiUp, "the views' files are read with the GUI")
    def testAFolderSavedWithoutTheWindow(self):
        """It has no files of views at all, and nothing is wrong with it: nothing is said"""
        path = self.made()
        for name in os.listdir(path):
            if name == "GuiDocument.xml" or name.endswith(".Gui.xml"):
                os.remove(os.path.join(path, name))
        shutil.rmtree(os.path.join(path, "thumbnails"), True)
        said = []

        def told(_who, text, level):
            if level in ("Warning", "Error"):
                said.append(text)

        FreeCAD.Console.AttachObserver(told)
        try:
            doc = FreeCAD.openDocument(path)
            self.settle(doc)
        finally:
            FreeCAD.Console.DetachObserver(told)
        self.assertEqual([text for text in said if "camera" in text or "colours" in text
                          or "Thumbnail" in text or "GuiDocument" in text], [])
        self.assertAlmostEqual(doc.Imported.Shape.Volume, Part.makeCylinder(3, 7).Volume)

    @unittest.skipUnless(FreeCAD.GuiUp, "the views' files are written with the GUI")
    def testTheFileOfItsView(self):
        path = self.made()
        file = os.path.join(path, "Imported.Gui.xml")
        whole = content(file)
        at = whole.rindex(b"</Property>")
        broken = whole[:at] + whole[at + len(b"</Property>"):]
        with open(file, "wb") as out:
            out.write(broken)
        doc = FreeCAD.openDocument(path)
        self.settle(doc)
        doc.After.String = "edited"
        doc.save()
        self.assertEqual(content(file), broken)
        elsewhere = self.place()
        doc.saveCopy(elsewhere)
        self.assertEqual(content(os.path.join(elsewhere, "Imported.Gui.xml")), broken)
        doc.Imported.ViewObject.LineWidth = 7
        doc.save()
        self.assertNotEqual(content(file), broken)
