# SPDX-License-Identifier: LGPL-2.1-or-later

"""A result of several frames is in the document it is saved to, or the save says not.

Such a result is written by VTK as a folder of files, in the temporary
directory, and what the folder lists is put into the document. A folder that
could not be listed was taken for an empty one: the document was saved without
the result, and nothing said so (register 862).
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

FRAME = """<?xml version="1.0"?>
<VTKFile type="PolyData" version="0.1" byte_order="LittleEndian">
  <PolyData>
    <Piece NumberOfPoints="3" NumberOfVerts="0" NumberOfLines="0" NumberOfStrips="0" NumberOfPolys="1">
      <Points>
        <DataArray type="Float32" NumberOfComponents="3" format="ascii">0 0 0 1 0 0 0 {0} 0</DataArray>
      </Points>
      <Polys>
        <DataArray type="Int32" Name="connectivity" format="ascii">0 1 2</DataArray>
        <DataArray type="Int32" Name="offsets" format="ascii">3</DataArray>
      </Polys>
    </Piece>
  </PolyData>
</VTKFile>
"""


@unittest.skipUnless("BUILD_FEM_VTK" in FreeCAD.__cmake__, "needs the VTK post processing")
class TestPostSave(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-postsave-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "Result.FCStd")
        self.doc = FreeCAD.newDocument("PostSave")
        self.doc.BlobCompression = "Deflate"  # which zipfile here reads
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        files = []
        for i in (1, 2):
            files.append(os.path.join(self.dir, "frame%d.vtp" % i))
            with open(files[-1], "w", encoding="utf-8") as f:
                f.write(FRAME.format(i))
        self.pipeline = self.doc.addObject("Fem::FemPostPipeline", "Pipeline")
        self.pipeline.read(files, [1.0, 2.0], FreeCAD.Units.TimeSpan, "Time")

    def frames(self, path=None):
        """How many frames' files the saved document has"""
        count = 0
        with zipfile.ZipFile(path or self.path) as saved:
            for name in saved.namelist():
                data = saved.read(name)
                if data[:2] == b"PK":
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        count += len([n for n in inner.namelist() if n.endswith(".vtp")])
        return count

    def leftOvers(self):
        """The folders VTK's files went through that are still there"""
        return [n for n in os.listdir(FreeCAD.getTempPath()) if n.startswith("vtk_")]

    def removeUnlistable(self, folder):
        os.chmod(folder, 0o700)
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isdir(path):
                self.removeUnlistable(path)
        shutil.rmtree(folder)

    @contextlib.contextmanager
    def foldersMadeNowCannotBeListed(self):
        """A folder made meanwhile can be written in, not listed. The one the
        frames go through has a name of its own each time (register 955)."""
        if sys.platform != "win32":
            there = set(self.leftOvers())
            had = os.umask(0o400)
            try:
                yield
            finally:
                os.umask(had)
                # what could not be listed could not be removed either
                for name in set(self.leftOvers()) - there:
                    self.removeUnlistable(os.path.join(FreeCAD.getTempPath(), name))
            return
        # the right to list, denied to everyone (S-1-1-0), an owner may do so,
        # for the folders made in the temporary one: inherited, not its own
        temp = os.path.normpath(FreeCAD.getTempPath())
        # Windows hands such an entry to the folders already there as well: not
        # done to the account's own temporary folder, other programs' too
        own = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp")
        if os.path.normcase(os.path.realpath(temp)) == os.path.normcase(os.path.realpath(own)):
            self.skipTest("the temporary folder is the account's own: set TMP to one for the test")
        everyone = "*S-1-1-0"
        subprocess.run(["icacls", temp, "/deny", everyone + ":(CI)(IO)(RD)"],
                       check=True, capture_output=True)
        try:
            yield
        finally:
            subprocess.run(["icacls", temp, "/remove:d", everyone], check=True,
                           capture_output=True)

    def testTheFramesAreSaved(self):
        self.doc.saveAs(self.path)
        self.assertEqual(self.frames(), 2)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root may list every folder")
    def testAFolderThatCannotBeListedIsNotAnEmptyResult(self):
        self.doc.saveAs(self.path)
        self.pipeline.Label = "Renamed"
        with self.foldersMadeNowCannotBeListed():
            probe = os.path.join(FreeCAD.getTempPath(), "fc-postsave-probe")
            os.mkdir(probe)
            with self.assertRaises(PermissionError):
                os.listdir(probe)
            os.rmdir(probe)
            with self.assertRaisesRegex(Exception, "listed"):
                self.doc.save()
        self.assertEqual(self.frames(), 2, "the document saved before has the result no more")

    def testTwoProgramsAtOnceEachHaveTheirOwnFolder(self):
        """Another program's files, in the folder of one name for all, went into
        this one's document, and its folder was removed under it"""
        temp = FreeCAD.getTempPath()
        others = []
        for name in ("vtk_datadir", "vtk_extract_datadir"):
            folder = os.path.join(temp, name)
            os.makedirs(folder, exist_ok=True)
            self.addCleanup(shutil.rmtree, folder, True)
            others.append(os.path.join(folder, "another.vtp"))
            with open(others[-1], "w", encoding="utf-8") as f:
                f.write(FRAME.format(3))
        self.doc.saveAs(self.path)
        self.assertEqual(self.frames(), 2, "the other program's file is in the document")
        copy = os.path.join(self.dir, "Copy.FCStd")
        shutil.copyfile(self.path, copy)
        doc = FreeCAD.openDocument(copy)
        try:
            again = os.path.join(self.dir, "Again.FCStd")
            doc.saveCopy(again)
        finally:
            FreeCAD.closeDocument(doc.Name)
        self.assertEqual(self.frames(again), 2, "not what was saved was read")
        for path in others:
            self.assertTrue(os.path.exists(path), "the other program's file is gone: " + path)

    def testNothingIsLeftBehind(self):
        before = self.leftOvers()
        self.doc.saveAs(self.path)
        copy = os.path.join(self.dir, "Copy.FCStd")
        shutil.copyfile(self.path, copy)
        doc = FreeCAD.openDocument(copy)
        FreeCAD.closeDocument(doc.Name)
        self.assertEqual(self.leftOvers(), before)

    def testEntriesStayInTheirFolder(self):
        """An entry of the result's zip that leads out of the folder it is
        unpacked to is not written, and the result is kept as it is in the file
        (register 968)"""
        self.doc.saveAs(self.path)
        made = os.path.join(self.dir, "Made.FCStd")
        with zipfile.ZipFile(self.path) as saved, zipfile.ZipFile(made, "w") as out:
            for name in saved.namelist():
                data = saved.read(name)
                if name.endswith(".zip"):
                    packed = io.BytesIO(data)
                    with zipfile.ZipFile(packed, "a") as inner:
                        inner.writestr("/../fc-postsave-outside.txt", "outside")
                    data = packed.getvalue()
                out.writestr(name, data)
        outside = os.path.join(FreeCAD.getTempPath(), "fc-postsave-outside.txt")
        self.addCleanup(lambda: os.path.exists(outside) and os.remove(outside))
        doc = FreeCAD.openDocument(made)
        try:
            self.assertFalse(os.path.exists(outside), "written beside its folder")
            again = os.path.join(self.dir, "Again.FCStd")
            doc.saveCopy(again)
        finally:
            FreeCAD.closeDocument(doc.Name)
        self.assertEqual(self.frames(again), 2, "the result is not kept")
