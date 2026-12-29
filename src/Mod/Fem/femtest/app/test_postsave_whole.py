# SPDX-License-Identifier: LGPL-2.1-or-later

"""Results and meshes are saved whole, or the save says that they are not
(registers 940 and 1222)."""

__title__ = "Saving results FEM unit tests"

import contextlib
import os
import shutil
import tempfile
import unittest

import FreeCAD

import Fem

try:
    # the two parts of VTK this needs: all of it takes some 600 MB of address
    # space, and the suite runs under a limit (scripts/pytest-split.sh)
    from vtkmodules import vtkCommonCore, vtkCommonDataModel

    class vtk:
        VTK_VERTEX = vtkCommonDataModel.VTK_VERTEX
        vtkPoints = vtkCommonCore.vtkPoints
        vtkDoubleArray = vtkCommonCore.vtkDoubleArray
        vtkCellArray = vtkCommonDataModel.vtkCellArray
        vtkUnstructuredGrid = vtkCommonDataModel.vtkUnstructuredGrid
        vtkPolyData = vtkCommonDataModel.vtkPolyData
        vtkTable = vtkCommonDataModel.vtkTable
        vtkMultiBlockDataSet = vtkCommonDataModel.vtkMultiBlockDataSet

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


def mesh(edges=0):
    data = Fem.FemMesh()
    for i in range(1, POINTS + 1):
        data.addNode(i % 20 + 0.123, i // 20 % 20, i // 400, i)
    for i in range(1, edges + 1):
        data.addEdge([i, i + 1], i)
    return data


def nodes(data):
    return data.NodeCount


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
        self.path = os.path.join(self.dir, "result.TStd")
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

    @contextlib.contextmanager
    def room(self, bytes):
        """No file grows past `bytes`: a write stops there, as on a full disk"""
        had = resource.getrlimit(resource.RLIMIT_FSIZE)
        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (bytes, had[1]))
        try:
            yield
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, had)
            signal.signal(signal.SIGXFSZ, handler)

    def check(self, data, kind="Fem::PropertyPostDataObject", count=size, room=None):
        """Saved with room for the archive and 4 KB more, or for `room` bytes a
        file: whole, or refused with the file as it was. What was said, or None"""
        try:
            holder = self.doc.addObject("App::FeaturePython", "Holder")
            holder.addProperty(kind, "Data")
            holder.Data = data
        except NotImplementedError:
            self.skipTest("built without VTK's Python classes")
        self.doc.saveCopy(self.path, False)
        whole = os.path.getsize(self.path)
        with open(self.path, "rb") as f:
            before = f.read()

        said = None
        try:
            with self.room(room or whole + 4096):
                self.doc.saveCopy(self.path, False)
        except Exception as e:
            said = str(e)

        if said is not None:
            with open(self.path, "rb") as f:
                self.assertEqual(f.read(), before, "the file is not as it was: " + said)
            self.doc.saveCopy(self.path, False)
        copy = os.path.join(self.dir, "copy.TStd")
        shutil.copyfile(self.path, copy)
        doc = FreeCAD.openDocument(copy)
        try:
            read = doc.Holder.Data
            self.assertIsNotNone(read, "nothing of it is in the file")
            self.assertEqual(count(read), count(data), "a part of it is in the file")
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

    def test_a_mesh_is_not_cut_off(self):
        # written by SMESH to a file of its own first (register 1222)
        said = self.check(mesh(), "Fem::PropertyFemMesh", nodes)
        self.assertIn("not written whole", said or "said to be saved")

    def test_a_mesh_is_not_cut_off_between_two_sections(self):
        """Full just where the last section begins, here the elements, the
        export returned as if all was written"""
        data = mesh(edges=2000)
        path = os.path.join(self.dir, "whole.unv")
        data.write(path)
        with open(path, "rb") as f:
            text = f.read()
        elements = text.index(b"  2412\n")
        room = text.rindex(b"-1\n", 0, text.rindex(b"-1\n", 0, elements)) + 3
        said = self.check(
            data, "Fem::PropertyFemMesh", lambda m: (m.NodeCount, m.EdgeCount), room
        )
        self.assertIn("not written whole", said or "said to be saved")

    def test_a_mesh_exported_is_whole(self):
        path = os.path.join(self.dir, "mesh.unv")
        with self.room(100000):
            with self.assertRaisesRegex(Exception, "not written whole"):
                mesh().write(path)
        mesh().write(path)
        read = Fem.FemMesh()
        read.read(path)
        self.assertEqual(read.NodeCount, POINTS)


@unittest.skipIf(vtk is None, "no VTK for Python")
@unittest.skipIf(resource is None, "no limit on the size of a file here")
class TestPostOpenWhole(TestPostSaveWhole):
    """Opened where the disk of the temporary files has no room, results and a
    mesh were read in part or not at all, and the next save wrote that into the
    file (register 959)."""

    test_a_grid_is_not_left_out = None
    test_poly_data_does_not_end_the_program = None
    test_a_table_is_not_saved_empty = None
    test_several_blocks_do_not_end_the_program = None
    test_a_mesh_is_not_cut_off = None
    test_a_mesh_is_not_cut_off_between_two_sections = None
    test_a_mesh_exported_is_whole = None

    def checkOpened(self, kind, data, count, unread):
        """Opened without room, saved with it, and opened again it is whole.
        `unread`: it could not be read the first time, and is none then rather
        than a part."""
        try:
            holder = self.doc.addObject("App::FeaturePython", "Holder")
            holder.addProperty(kind, "Data")
            holder.Data = data
        except NotImplementedError:
            self.skipTest("built without VTK's Python classes")
        whole = count(holder.Data)
        self.doc.saveCopy(self.path, False)
        with self.room(100000):
            doc = FreeCAD.openDocument(self.path)
        try:
            read = count(doc.Holder.Data) if doc.Holder.Data else 0
            self.assertEqual(read, 0 if unread else whole, "a part was read")
            doc.save()
            other = os.path.join(self.dir, "other.TStd")
            doc.saveCopy(other, False)
        finally:
            FreeCAD.closeDocument(doc.Name)
        for path in (self.path, other):
            doc = FreeCAD.openDocument(path)
            try:
                self.assertIsNotNone(doc.Holder.Data, "nothing of it is in the file")
                self.assertEqual(count(doc.Holder.Data), whole, "a part of it is in the file")
            finally:
                FreeCAD.closeDocument(doc.Name)

    def test_a_grid_opened(self):
        self.checkOpened("Fem::PropertyPostDataObject", grid(), size, False)

    def test_poly_data_opened(self):
        self.checkOpened("Fem::PropertyPostDataObject", poly(), size, False)

    def test_a_table_opened(self):
        self.checkOpened("Fem::PropertyPostDataObject", table(), size, False)

    def test_several_blocks_opened(self):
        # read by VTK from files of their own
        self.checkOpened("Fem::PropertyPostDataObject", multi(), size, True)

    def test_a_mesh_opened(self):
        # read by SMESH from a file
        self.checkOpened("Fem::PropertyFemMesh", mesh(), nodes, True)

    def test_one_set_since_is_what_is_saved(self):
        """Results and a mesh given to the property after the opening are not
        replaced by what could not be read"""
        holder = self.doc.addObject("App::FeaturePython", "Holder")
        holder.addProperty("Fem::PropertyFemMesh", "Data")
        holder.Data = mesh()
        self.doc.saveCopy(self.path, False)
        with self.room(100000):
            doc = FreeCAD.openDocument(self.path)
        try:
            other = doc.Holder.Data.copy()
            other.addNode(1, 2, 3, 7)
            doc.Holder.Data = other
            doc.save()
        finally:
            FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(self.path)
        try:
            self.assertEqual(doc.Holder.Data.NodeCount, 1)
        finally:
            FreeCAD.closeDocument(doc.Name)
