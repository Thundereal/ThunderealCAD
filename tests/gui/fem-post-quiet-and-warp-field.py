"""A post-processing object's empty data saves quietly, and a new Warp filter shows what its
input shows (registers 766, 767).

767: PropertyPostDataObject::SaveDocFile skips an empty vtkUnstructuredGrid, and said so on
std::cerr, which the GUI turns into a red error in the report view -- during ordinary editing
too, since an edit's undo step writes the property (a warp factor changed, a re-solve). Nothing
is wrong: the empty grid is skipped as before, and the line is a log line now.

766: a new Warp filter came up with Field "None", grey, while the colour bar the view shares
stayed up with a range belonging to nothing on screen. setupFilter() had the parent's field
written to the new filter, commented out ("TODO: FIX"): before the filter's first recompute its
field list holds only "None". It is set after the recompute now, where the field is there.

Claims:
  767. saving a document whose pipeline holds an empty unstructured grid writes no error;
  766. FEM_PostFilterWarp on a pipeline showing "Displacement" makes a filter showing
       "Displacement" too.
"""
import os
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def grids(folder):
    """A tetrahedron with a vector and a scalar field at its points, and an empty grid"""
    import vtk

    points = vtk.vtkPoints()
    for p in ((0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)):
        points.InsertNextPoint(*p)
    grid = vtk.vtkUnstructuredGrid()
    grid.SetPoints(points)
    tet = vtk.vtkTetra()
    for i in range(4):
        tet.GetPointIds().SetId(i, i)
    grid.InsertNextCell(tet.GetCellType(), tet.GetPointIds())
    disp = vtk.vtkDoubleArray()
    disp.SetName("Displacement")
    disp.SetNumberOfComponents(3)
    temp = vtk.vtkDoubleArray()
    temp.SetName("Temperature")
    for i in range(4):
        disp.InsertNextTuple3(0.1 * i, 0.0, 0.2 * i)
        temp.InsertNextValue(20.0 + i)
    grid.GetPointData().AddArray(disp)
    grid.GetPointData().AddArray(temp)
    full = os.path.join(folder, "tet.vtu")
    empty = os.path.join(folder, "empty.vtu")
    for path, data in ((full, grid), (empty, vtk.vtkUnstructuredGrid())):
        writer = vtk.vtkXMLUnstructuredGridWriter()
        writer.SetFileName(path)
        writer.SetInputData(data)
        writer.Write()
    return full, empty


def run():
    doc = None
    heard = []

    def observer(notifier, message, level):
        heard.append((str(level), str(message).strip()))

    try:
        FreeCADGui.activateWorkbench("FemWorkbench")
        folder = tempfile.mkdtemp(prefix="fc-fem-766-")
        full, empty = grids(folder)
        doc = FreeCAD.newDocument("FemPost766")

        # 767: an empty grid saved
        hollow = doc.addObject("Fem::FemPostPipeline", "Empty")
        hollow.read(empty)
        doc.recompute()
        settle(0.5)
        FreeCAD.Console.AttachObserver(observer)
        try:
            doc.saveAs(os.path.join(folder, "fem-post-766.FCStd"))
            settle(0.5)
        finally:
            FreeCAD.Console.DetachObserver(observer)
        # the observer's level is "Log", "Message", "Warning", "Error", ... (Console.cpp)
        loud = [(lv, m) for lv, m in heard if "vtkUnstructuredGrid" in m and lv != "Log"]
        note("INFO heard while saving: %r" % heard[:6])
        check("767. saving an empty unstructured grid writes no error", not loud, loud)

        # 766: a Warp filter on a pipeline showing a field
        pipeline = doc.addObject("Fem::FemPostPipeline", "Result")
        pipeline.read(full)
        doc.recompute()
        # drawn as a surface, as a user shows a field: the outline carries no field
        pipeline.ViewObject.DisplayMode = "Surface"
        settle(0.5)
        fields = pipeline.ViewObject.getEnumerationsOfProperty("Field")
        if not check("the pipeline offers Displacement", "Displacement" in fields, fields):
            return
        pipeline.ViewObject.Field = "Displacement"
        settle(0.3)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(pipeline)
        FreeCADGui.runCommand("FEM_PostFilterWarp")
        settle(1.0)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(0.5)
        warps = [o for o in doc.Objects if o.TypeId == "Fem::FemPostWarpVectorFilter"]
        if not check("a Warp filter is made", len(warps) == 1, [o.TypeId for o in doc.Objects]):
            return
        check("766. the new Warp filter shows the field its input shows",
              warps[0].ViewObject.Field == "Displacement",
              (warps[0].ViewObject.Field, warps[0].ViewObject.getEnumerationsOfProperty("Field")))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
