# SPDX-License-Identifier: LGPL-2.1-or-later
"""Results whose file is damaged are not taken for results, and are kept.

Register 1341, after parttests.LostListsTest. The results were gone, or were what VTK made
of the file, and the next save wrote that in their place.
"""

__title__ = "Damaged results FEM unit tests"

import os
import unittest

import FreeCAD
import Fem

from parttests.LostListsTest import FORMATS, WAYS, LostListsTest as _Base
from parttests.UnreadFileTest import stored

POINTS = 60

GRID = """<?xml version="1.0"?>
<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian">
<UnstructuredGrid><Piece NumberOfPoints="{n}" NumberOfCells="{n}">
<Points><DataArray type="Float64" NumberOfComponents="3" format="ascii">{xyz}</DataArray></Points>
<Cells><DataArray type="Int64" Name="connectivity" format="ascii">{ids}</DataArray>
<DataArray type="Int64" Name="offsets" format="ascii">{ends}</DataArray>
<DataArray type="UInt8" Name="types" format="ascii">{kinds}</DataArray></Cells>
</Piece></UnstructuredGrid></VTKFile>
"""


@unittest.skipUnless(hasattr(Fem, "frdToVTK"), "no VTK in this build")
class TestLostResult(_Base):
    def grid(self):
        path = self.path("grid.vtu")
        with open(path, "w", encoding="ascii") as out:
            out.write(
                GRID.format(
                    n=POINTS,
                    xyz=" ".join("%d %d %.2f" % (i, i % 7, i / 3) for i in range(POINTS)),
                    ids=" ".join(str(i) for i in range(POINTS)),
                    ends=" ".join(str(i + 1) for i in range(POINTS)),
                    kinds=" ".join(["1"] * POINTS),
                )
            )
        return path

    def fill(self, held):
        held.Document.addObject("Fem::FemPostPipeline", "Results").read(self.grid())

    def testResultsAreLostAndKept(self):
        for ext in FORMATS:
            for how in WAYS:
                with self.subTest(ext=ext, how=how):
                    path, entry = self.lost(ext, "Results", "Data", how)
                    doc = FreeCAD.openDocument(path)
                    self.assertLost(doc.Results, "Data")
                    again = self.path("again" + ext)
                    # Made of nothing again, they are still those that cannot be read
                    doc.recompute(None, True)
                    self.assertLost(doc.Results, "Data")
                    doc.saveAs(again)
                    self.close(doc)
                    if how == "content":
                        now = self.entry(again, "Results", "Data")
                        self.assertEqual(stored(again, now), stored(path, entry))
                    doc = FreeCAD.openDocument(again)
                    if how == "content":
                        self.assertLost(doc.Results, "Data")
                    else:
                        # Its data were whole, and have a sound header now
                        self.assertTrue(doc.Results.isValid(), doc.Results.getStatusString())
                    doc.Results.read(self.grid())
                    doc.recompute(None, True)
                    self.assertTrue(doc.Results.isValid(), doc.Results.getStatusString())
                    doc.save()
                    self.close(doc)
                    doc = FreeCAD.openDocument(again)
                    self.assertTrue(doc.Results.isValid())
                    self.assertGreater(os.path.getsize(again), 0)
                    self.close(doc)

    def testWholeResultsAreNotLost(self):
        for ext in FORMATS:
            with self.subTest(ext=ext):
                doc = FreeCAD.openDocument(self.made(ext))
                self.assertTrue(doc.Results.isValid(), doc.Results.getStatusString())
                self.close(doc)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in TestLostResult.__dict__:
        setattr(TestLostResult, _name, None)
del _Base
