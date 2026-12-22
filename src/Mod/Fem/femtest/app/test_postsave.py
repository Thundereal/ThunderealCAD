# SPDX-License-Identifier: LGPL-2.1-or-later

"""A result of several frames is in the document it is saved to, or the save says not.

Such a result is written by VTK as a folder of files, in the temporary
directory, and what the folder lists is put into the document. A folder that
could not be listed was taken for an empty one: the document was saved without
the result, and nothing said so (register 862).
"""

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

    def frames(self):
        """How many frames' files the saved document has"""
        count = 0
        with zipfile.ZipFile(self.path) as saved:
            for name in saved.namelist():
                data = saved.read(name)
                if data[:2] == b"PK":
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        count += len([n for n in inner.namelist() if n.endswith(".vtp")])
        return count

    def setListable(self, folder, listable):
        """Lets the folder be listed, or only be written in"""
        if sys.platform != "win32":
            os.chmod(folder, 0o700 if listable else 0o300)
            return
        # the right to list it, denied to everyone (S-1-1-0): an owner may do so
        everyone = "*S-1-1-0"
        what = ["/remove:d", everyone] if listable else ["/deny", everyone + ":(RD)"]
        subprocess.run(["icacls", folder] + what, check=True, capture_output=True)

    def testTheFramesAreSaved(self):
        self.doc.saveAs(self.path)
        self.assertEqual(self.frames(), 2)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root may list every folder")
    def testAFolderThatCannotBeListedIsNotAnEmptyResult(self):
        self.doc.saveAs(self.path)
        # The folder VTK writes to, there already: written in, not listed
        folder = os.path.join(FreeCAD.getTempPath(), "vtk_datadir")
        self.assertFalse(os.path.exists(folder), "left by another run")
        os.makedirs(folder)

        def remove():
            self.setListable(folder, True)
            shutil.rmtree(folder)

        self.addCleanup(remove)
        self.setListable(folder, False)
        with self.assertRaises(PermissionError):
            os.listdir(folder)
        self.pipeline.Label = "Renamed"
        with self.assertRaises(Exception):
            self.doc.save()
        self.assertEqual(self.frames(), 2, "the document saved before has the result no more")
