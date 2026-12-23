# SPDX-License-Identifier: LGPL-2.1-or-later

"""Results are saved whole, or the save says that they are not (register 940)."""

__title__ = "Saving results FEM unit tests"

import os
import shutil
import tempfile
import unittest

import FreeCAD

import Fem

try:
    import vtk
except ImportError:
    vtk = None

try:
    import resource
    import signal
except ImportError:
    resource = None

POINTS = 20000


def points():
    pts = vtk.vtkPoints()
    pts.SetDataTypeToDouble()
    for i in range(POINTS):
        # digits no compression makes much smaller
        pts.InsertNextPoint(i % 100 + (i * 7919 % 10007) / 10007.0, i // 100, i * 104729 % 9973)
    return pts


def grid():
    data = vtk.vtkUnstructuredGrid()
    data.SetPoints(points())
    for i in range(POINTS):
        data.InsertNextCell(vtk.VTK_VERTEX, 1, [i])
    return data


def poly():
    data = vtk.vtkPolyData()
    data.SetPoints(points())
    cells = vtk.vtkCellArray()
    for i in range(POINTS):
        cells.InsertNextCell(1, [i])
    data.SetVerts(cells)
    return data


def table():
    data = vtk.vtkTable()
    column = vtk.vtkDoubleArray()
    column.SetName("Value")
    for i in range(3 * POINTS):
        column.InsertNextValue((i * 7919 % 10007) / 10007.0)
    data.AddColumn(column)
    return data


def multi():
    data = vtk.vtkMultiBlockDataSet()
    data.SetBlock(0, grid())
    return data


def size(data):
    if data.IsA("vtkTable"):
        return data.GetNumberOfRows()
    return data.GetNumberOfPoints()


@unittest.skipIf(vtk is None, "no VTK for Python")
@unittest.skipIf(resource is None, "no limit on the size of a file here")
class TestPostSaveWhole(unittest.TestCase):
    """The results of an object go through VTK's writers, which say nothing of
    a disk that is full: a part was saved for the whole, and an unstructured
    grid or poly data ended the program. The room is taken away with a limit on
    the size of a file, between what the archive needs and what VTK writes."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fem-post-save-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "result.FCStd")
        # no log of the steps: it keeps the results too, in a file of its own,
        # and would meet the limit before VTK does
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        had = prefs.GetInt("TransactionLog", -1)
        prefs.SetInt("TransactionLog", 0)
        self.addCleanup(lambda: prefs.RemInt("TransactionLog") if had == -1
                        else prefs.SetInt("TransactionLog", had))
        self.doc = FreeCAD.newDocument("PostSave")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def check(self, data):
        try:
            holder = self.doc.addObject("App::FeaturePython", "Holder")
            holder.addProperty("Fem::PropertyPostDataObject", "Data")
            holder.Data = data
        except NotImplementedError:
            self.skipTest("built without VTK's Python classes")
        self.doc.saveCopy(self.path, False)
        whole = os.path.getsize(self.path)
        with open(self.path, "rb") as f:
            before = f.read()

        had = resource.getrlimit(resource.RLIMIT_FSIZE)
        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        said = None
        resource.setrlimit(resource.RLIMIT_FSIZE, (whole + 4096, had[1]))
        try:
            self.doc.saveCopy(self.path, False)
        except Exception as e:
            said = str(e)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, had)
            signal.signal(signal.SIGXFSZ, handler)

        if said is not None:
            with open(self.path, "rb") as f:
                self.assertEqual(f.read(), before, "the file is not as it was: " + said)
            self.doc.saveCopy(self.path, False)
        copy = os.path.join(self.dir, "copy.FCStd")
        shutil.copyfile(self.path, copy)
        doc = FreeCAD.openDocument(copy)
        try:
            read = doc.Holder.Data
            self.assertIsNotNone(read, "nothing of the results is in the file")
            self.assertEqual(size(read), size(data), "a part of the results is in the file")
        finally:
            FreeCAD.closeDocument(doc.Name)
        return said

    def test_a_grid_is_not_left_out(self):
        self.assertIsNone(self.check(grid()), "it needs no temporary file")

    def test_poly_data_does_not_end_the_program(self):
        self.assertIsNone(self.check(poly()), "it needs no temporary file")

    def test_a_table_is_not_saved_empty(self):
        self.assertIsNone(self.check(table()), "it needs no temporary file")

    def test_several_blocks_do_not_end_the_program(self):
        # written by VTK as files of their own first
        self.assertIsNotNone(self.check(multi()), "said to be saved")
