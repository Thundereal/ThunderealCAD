# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value that stands in the XML and could not be read is not written over by an empty one.

Register 1587. A property whose reading threw showed its type's own value, the object was valid,
and the next save of it wrote that: what the file had was gone for good, and nothing but a line in
the report had said so.

Claims, for a number, a number that has its default again, a list and, in a folder, a mesh, each
damaged in the file so that its reader throws:
  - the object is in error, with the value's name in the reason, and what follows is read;
  - saved, also where the object itself was changed, in a file and in a folder, from the one form
    into the other, what the file had stands there byte for byte; repaired there, it is read;
  - given a value, it is lost no more, and that one is saved; that undone, it is as it was found.
"""

import os
import re
import zipfile

import ArchiveMembers
import FreeCAD
import Mesh
import Part

from .LostFileSaveTest import LostFileSaveTest as _Base

# By property of the object Held: the value, and in its text the damage
VALUES = {
    "Count": (5, '<Integer value="5"/>', '<Integer valeu="5"/>'),
    "Same": (0, '<Integer value="0"/>', '<Integer valeu="0"/>'),
    "Numbers": ([1.5, 2.5], '<FloatList count="2"', '<FloatList cuont="2"'),
    "Net": (None, '<Points Count="8">', '<Points Cuont="8">'),
}


class UnreadPieceTest(_Base):
    def filled(self):
        doc = FreeCAD.newDocument("Pieces")
        doc.UndoMode = 1
        held = doc.addObject("App::FeaturePython", "Held")
        held.addProperty("App::PropertyInteger", "Count")
        held.addProperty("App::PropertyInteger", "Same")
        held.addProperty("App::PropertyFloatList", "Numbers")
        held.addProperty("Mesh::PropertyMeshKernel", "Net")
        held.addProperty("App::PropertyString", "Zlast")
        held.Count, held.Same, held.Numbers = 5, 0, [1.5, 2.5]
        held.Net = Mesh.createBox(1, 2, 3)
        held.Zlast = "last"
        doc.addObject("App::FeatureTest", "After").String = "after"
        doc.recompute()
        return doc

    def saved(self, form):
        """The document as a file or a folder, and where the text of Held is"""
        doc = self.filled()
        # Each its own: one test saves many
        self.saves = getattr(self, "saves", 0) + 1
        path = self.path("made%d" % self.saves + (".TStd" if form == "file" else ""))
        if form == "folder":
            os.makedirs(path)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def text(self, path):
        if os.path.isdir(path):
            with open(os.path.join(path, "Held.xml"), encoding="utf-8", newline="") as file:
                return file.read()
        with zipfile.ZipFile(path) as archive:
            return ArchiveMembers.read(archive, "Document.xml").decode("utf-8")

    def write(self, path, text):
        if os.path.isdir(path):
            with open(os.path.join(path, "Held.xml"), "w", encoding="utf-8", newline="") as file:
                file.write(text)
            return
        entries = list(ArchiveMembers.members(path))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for info, data in entries:
                archive.writestr(info.filename,
                                 text.encode("utf-8") if info.filename == "Document.xml" else data)

    def piece(self, path, name):
        found = re.search(r'<Property name="%s"[^>]*>(.*?)</Property>' % name, self.text(path),
                          re.S)
        return found.group(1).strip()

    def names(self, form):
        """The mesh stands in the XML of a folder only"""
        return [name for name in VALUES if name != "Net" or form == "folder"]

    def damaged(self, form, name):
        path = self.saved(form)
        _value, right, wrong = VALUES[name]
        text = self.text(path)
        self.assertEqual(self.piece(path, name).count(right), 1, name)
        at = text.index(right, text.index('<Property name="%s"' % name))
        self.write(path, text[:at] + wrong + text[at + len(right):])
        return path

    def value(self, doc, name):
        return doc.Held.Net.CountFacets if name == "Net" else getattr(doc.Held, name)

    def whole(self, name):
        return 12 if name == "Net" else VALUES[name][0]

    def cases(self):
        for form in ("file", "folder"):
            for name in self.names(form):
                yield form, name

    def assertRepaired(self, path, name):
        """What the save left is what was there: with the damage mended it is read"""
        _value, right, wrong = VALUES[name]
        text = self.text(path)
        self.assertEqual(text.count(wrong), 1)
        self.write(path, text.replace(wrong, right))
        doc = FreeCAD.openDocument(path)
        self.assertEqual(self.value(doc, name), self.whole(name))
        self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
        FreeCAD.closeDocument(doc.Name)

    def testItIsSaidAndWhatFollowsIsRead(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                doc = FreeCAD.openDocument(self.damaged(form, name))
                self.assertFalse(doc.Held.isValid())
                self.assertIn("cannot be read", doc.Held.getStatusString())
                self.assertEqual((doc.Held.Zlast, doc.After.String), ("last", "after"))
                self.assertTrue(doc.After.isValid())
                FreeCAD.closeDocument(doc.Name)

    def testASaveWritesWhatWasThere(self):
        for form, name in self.cases():
            for edit in ("nothing", "another object", "its object"):
                with self.subTest(form=form, name=name, edit=edit):
                    path = self.damaged(form, name)
                    had = self.piece(path, name)
                    doc = FreeCAD.openDocument(path)
                    if edit == "another object":
                        doc.After.String = "edited"
                    elif edit == "its object":
                        doc.Held.Zlast = "edited"
                        doc.recompute()
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)
                    self.assertEqual(self.piece(path, name), had)
                    self.assertRepaired(path, name)

    def testFromTheOneFormIntoTheOther(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                path = self.damaged(form, name)
                had = self.piece(path, name)
                doc = FreeCAD.openDocument(path)
                to = self.path("other" + (".TStd" if form == "folder" else ""))
                if form == "file":
                    os.makedirs(to)
                doc.saveCopy(to)
                FreeCAD.closeDocument(doc.Name)
                self.assertEqual(self.piece(to, name), had)
                self.assertRepaired(to, name)
                if form == "file":
                    self.removeTree(to)

    def removeTree(self, path):
        import shutil

        shutil.rmtree(path)

    def testGivenAValueItIsLostNoMore(self):
        for form, name in self.cases():
            with self.subTest(form=form, name=name):
                path = self.damaged(form, name)
                had = self.piece(path, name)
                doc = FreeCAD.openDocument(path)
                doc.UndoMode = 1
                doc.openTransaction("Set")
                setattr(doc.Held, name, {"Count": 9, "Same": 9, "Numbers": [9.5],
                                         "Net": Mesh.createBox(2, 2, 2)}[name])
                doc.recompute()
                doc.commitTransaction()
                self.assertTrue(doc.Held.isValid(), doc.Held.getStatusString())
                doc.save()
                self.assertNotIn(VALUES[name][2], self.text(path))
                doc.undo()
                doc.save()
                self.assertEqual(self.piece(path, name), had, "undone")
                FreeCAD.closeDocument(doc.Name)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in UnreadPieceTest.__dict__:
        setattr(UnreadPieceTest, _name, None)
del _Base
