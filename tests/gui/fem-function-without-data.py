# SPDX-License-Identifier: LGPL-2.1-or-later
"""A filter function is made for a result that has no data yet (1532).

FEM_PostCreateFunctions fits a new plane, sphere, cylinder or box to what the first
pipeline shows. With nothing in the pipeline the size of that is no number, and the
command ended in "name 'inf' is not defined", with a function half set up.

Claims, for a pipeline that was never given data, for one with an empty grid, and for
one with a tetrahedron, and for each of the four functions:
  - it is made, without an error, and its panel opens;
  - without data it is as such a function is by itself;
  - with data it is fitted to that;
  - the size of the data that it is told is none, or that of the data.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)

SIZES = {
    "Plane": ("PlaneOrigin", "PlaneNormal"),
    "Sphere": ("SphereCenter", "SphereRadius"),
    "Cylinder": ("CylinderCenter", "CylinderAxis", "CylinderRadius"),
    "Box": ("BoxCenter", "BoxLength", "BoxWidth", "BoxHeight"),
}
# the tetrahedron's corners are the origin and 10 along each axis
CENTER = {"Plane": (5, 5, 5), "Sphere": (5, 10, 10), "Cylinder": (5, 10, 5), "Box": (10, 10, 5)}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def errors(clear=False):
    """What the report view has of errors"""
    # a line of its own: one that comes again is only counted, and shown later
    FreeCAD.Console.PrintMessage("--- %f\n" % time.monotonic())
    settle(0.1)
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if view.metaObject().className() == "Gui::DockWnd::ReportOutput":
            if clear:
                view.clear()
            return " / ".join(x for x in view.toPlainText().splitlines() if "Error" in x)
    raise RuntimeError("no report view")


def grid_file(name, corners):
    import vtk

    grid = vtk.vtkUnstructuredGrid()
    points = vtk.vtkPoints()
    for p in corners:
        points.InsertNextPoint(*p)
    grid.SetPoints(points)
    if corners:
        tet = vtk.vtkTetra()
        for i in range(4):
            tet.GetPointIds().SetId(i, i)
        grid.InsertNextCell(tet.GetCellType(), tet.GetPointIds())
    path = os.path.join(OUT, name + ".vtu")
    writer = vtk.vtkXMLUnstructuredGridWriter()
    writer.SetFileName(path)
    writer.SetInputData(grid)
    writer.Write()
    return path


def values(obj, kind):
    out = []
    for prop in SIZES[kind]:
        value = getattr(obj, prop)
        out += list(value) if isinstance(value, FreeCAD.Vector) else [getattr(value, "Value", value)]
    return [round(v, 6) for v in out]


def functions(data, path):
    doc = FreeCAD.newDocument("Post")
    pipeline = doc.addObject("Fem::FemPostPipeline", "Pipeline")
    if path:
        pipeline.read(path)
    doc.recompute()
    settle()
    for i, kind in enumerate(SIZES):
        name = "%s, a %s: " % (data, kind.lower())
        before = [o.Name for o in doc.Objects]
        errors(clear=True)
        FreeCADGui.runCommand("FEM_PostCreateFunctions", i)
        settle()
        made = [o for o in doc.Objects
                if o.Name not in before and o.TypeId == "Fem::FemPost%sFunction" % kind]
        check(name + "it is made", len(made) == 1, [o.Name for o in made])
        check(name + "without an error", errors() == "", errors())
        check(name + "its panel opens", bool(FreeCADGui.Control.activeDialog())
              and FreeCADGui.ActiveDocument.getInEdit() is not None)
        FreeCADGui.ActiveDocument.resetEdit()
        settle()
        if len(made) != 1:
            continue
        view = made[0].ViewObject
        size = [getattr(view, "AutoScaleFactor" + a) for a in "XYZ"]
        check(name + "the size it is told is one",
              all(0 <= v < 1e6 for v in size) and (data != "with data" or size == [12] * 3), size)
        got = values(made[0], kind)
        if data == "with data":
            check(name + "it is fitted to the data", tuple(got[:3]) == CENTER[kind], got)
        else:
            plain = doc.addObject(made[0].TypeId, "Plain")
            check(name + "it is as one is by itself", got == values(plain, kind),
                  (got, values(plain, kind)))
            doc.removeObject(plain.Name)
    FreeCAD.closeDocument(doc.Name)
    settle()


def run():
    try:
        FreeCADGui.activateWorkbench("FemWorkbench")
        settle(1.0)
        corners = ((0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10))
        functions("never given data", None)
        functions("an empty grid", grid_file("empty", ()))
        functions("with data", grid_file("full", corners))
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
