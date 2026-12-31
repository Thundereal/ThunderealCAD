# SPDX-License-Identifier: LGPL-2.1-or-later
"""Results are the same after a save, in a file and in a folder.

Register 1606. A folder has them as text in the file of their object. The element was closed
before its text, so that this file was no XML and nothing of the object could be read again; and
a result of several frames, which is a zip, stood there as it is.

A grid, a surface, one of two frames, and a pipeline without any: saved, opened, edited and saved
again, each has its data, its object and what follows it are read, and nothing is said.
"""

__title__ = "Results in a folder FEM unit tests"

import io
import os
import re
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD

HEAD = """<?xml version="1.0"?>
<VTKFile type="{0}" version="0.1" byte_order="LittleEndian">
"""
SURFACE = HEAD.format("PolyData") + """<PolyData>
<Piece NumberOfPoints="3" NumberOfVerts="0" NumberOfLines="0" NumberOfStrips="0" NumberOfPolys="1">
<Points>
<DataArray type="Float32" NumberOfComponents="3" format="ascii">0 0 0 1 0 0 0 {0} 0</DataArray>
</Points>
<Polys><DataArray type="Int32" Name="connectivity" format="ascii">0 1 2</DataArray>
<DataArray type="Int32" Name="offsets" format="ascii">3</DataArray></Polys>
</Piece></PolyData></VTKFile>
"""
GRID = HEAD.format("UnstructuredGrid") + """<UnstructuredGrid>
<Piece NumberOfPoints="4" NumberOfCells="1"><Points>
<DataArray type="Float64" NumberOfComponents="3" format="ascii">
0 0 0 1 0 0 0 1 0 0 0 1.25</DataArray></Points>
<Cells><DataArray type="Int64" Name="connectivity" format="ascii">0 1 2 3</DataArray>
<DataArray type="Int64" Name="offsets" format="ascii">4</DataArray>
<DataArray type="UInt8" Name="types" format="ascii">10</DataArray></Cells>
</Piece></UnstructuredGrid></VTKFile>
"""


@unittest.skipUnless("BUILD_FEM_VTK" in FreeCAD.__cmake__, "needs the VTK post processing")
class TestResultsInAFolder(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-results-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.said = []
        FreeCAD.Console.AttachObserver(self.told)
        self.addCleanup(FreeCAD.Console.DetachObserver, self.told)

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def told(self, _who, text, level):
        if level == "Error":
            self.said.append(text)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="ascii") as out:
            out.write(text)
        return path

    def made(self):
        doc = FreeCAD.newDocument("Results")
        doc.addObject("Fem::FemPostPipeline", "Grid").read(self.write("grid.vtu", GRID))
        doc.addObject("Fem::FemPostPipeline", "Surface").read(
            self.write("surface.vtp", SURFACE.format(2)))
        frames = [self.write("frame%d.vtp" % i, SURFACE.format(i)) for i in (1, 2)]
        doc.addObject("Fem::FemPostPipeline", "Frames").read(
            frames, [1.0, 2.0], FreeCAD.Units.TimeSpan, "Time")
        doc.addObject("Fem::FemPostPipeline", "Nothing")
        doc.addObject("App::FeatureTest", "After").String = "after"
        for obj in doc.Objects:
            obj.Label2 = "of " + obj.Name
        doc.recompute()
        return doc

    def data(self, doc):
        """By object the points of each data set it has, out of a file saved for that"""
        path = os.path.join(self.dir, "look.FCStd")
        had = doc.BlobCompression
        doc.BlobCompression = "Deflate"  # which zipfile here reads
        doc.saveCopy(path)
        doc.BlobCompression = had
        found = {}
        with zipfile.ZipFile(path) as saved:
            xml = saved.read("Document.xml").decode("utf-8")
            for name in ("Grid", "Surface", "Frames", "Nothing"):
                part = xml[xml.index('<Object name="%s"' % name):]
                part = part[:part.index("</Object>")]
                entry = re.search(r'<Data file="([^"]+)"', part)
                texts = []
                if entry and entry.group(1).endswith(".zip"):
                    with zipfile.ZipFile(io.BytesIO(saved.read(entry.group(1)))) as inner:
                        texts = [inner.read(each) for each in sorted(inner.namelist())
                                 if each.endswith(".vtp")]
                elif entry:
                    texts = [saved.read(entry.group(1))]
                found[name] = [re.findall(rb'NumberOfPoints="(\d+)"', text) for text in texts]
        return found

    def testAFolderOfBeforeKeepsItsFile(self):
        """The element closed before its text, as it was written: nothing of the object can be
        read, and a save after another one was edited leaves the file as it is, also where
        another build of the program saved the folder"""
        for other in (True, False):
            with self.subTest(other=other):
                doc = self.made()
                path = os.path.join(self.dir, "before%d" % other)
                os.makedirs(path)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)

                def change(name, pattern, by):
                    file = os.path.join(path, name)
                    with open(file, "rb") as had:
                        text, count = re.subn(pattern, by, had.read())
                    self.assertEqual(count, 1, name)
                    with open(file, "wb") as out:
                        out.write(text)
                    return text

                had = change("Grid.xml", rb'<Data cdata="vtu">', rb'<Data cdata="vtu"/>')
                if other:
                    change("Document.xml", rb'(FolderOptions="[^"]*R)\d+', rb"\g<1>1")
                doc = FreeCAD.openDocument(path)
                for text in ("one", "two"):
                    doc.After.String = text
                    doc.save()
                    with open(os.path.join(path, "Grid.xml"), "rb") as file:
                        self.assertEqual(file.read(), had, text)
                FreeCAD.closeDocument(doc.Name)

    def testWhatCannotBeReadGoesThroughAFolderToo(self):
        """Frames whose zip leads out of its folder are not unpacked and kept as they are in
        the file (register 968); through a folder they come back byte for byte"""
        doc = self.made()
        doc.BlobCompression = "Deflate"
        path = os.path.join(self.dir, "whole.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        damaged = os.path.join(self.dir, "damaged.FCStd")
        with zipfile.ZipFile(path) as saved, zipfile.ZipFile(damaged, "w") as out:
            for name in saved.namelist():
                data = saved.read(name)
                if name.endswith(".zip"):
                    packed = io.BytesIO(data)
                    with zipfile.ZipFile(packed, "a") as inner:
                        inner.writestr("/../fc-results-outside.txt", "outside")
                    data = had = packed.getvalue()
                out.writestr(name, data)
        doc = FreeCAD.openDocument(damaged)
        folder = os.path.join(self.dir, "through")
        os.makedirs(folder)
        doc.saveAs(folder)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        self.assertEqual(doc.Frames.Label2, "of Frames")
        self.assertEqual(doc.After.String, "after")
        doc.BlobCompression = "Deflate"
        again = os.path.join(self.dir, "again.FCStd")
        doc.saveCopy(again)
        with zipfile.ZipFile(again) as saved:
            now = [saved.read(name) for name in saved.namelist() if name.endswith(".zip")]
        self.assertEqual(now, [had])

    def testTheyAreTheSame(self):
        for form in ("file", "folder"):
            with self.subTest(form=form):
                doc = self.made()
                had = self.data(doc)
                self.assertEqual([len(had[name]) for name in ("Grid", "Surface", "Frames")],
                                 [1, 1, 2])
                path = os.path.join(self.dir, "results" + (".TStd" if form == "file" else ""))
                if form == "folder":
                    os.makedirs(path)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                for step in ("opened", "edited and saved"):
                    del self.said[:]
                    doc = FreeCAD.openDocument(path)
                    self.assertEqual(self.said, [], step)
                    self.assertEqual(doc.After.String, "after", step)
                    for obj in doc.Objects:
                        self.assertEqual(obj.Label2[:3], "of ", (step, obj.Name))
                        self.assertNotIn("cannot be read", obj.getStatusString(), step)
                    self.assertEqual(self.data(doc), had, step)
                    for obj in doc.Objects:
                        obj.Label2 = "of " + obj.Name + ", edited"
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)
