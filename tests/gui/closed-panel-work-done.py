"""A closed task panel has ended its work before it is deleted (register 1236 b).

A closed panel is deleted a turn of the event loop later. Three panels put back what they
had changed, ran commands and recomputed only then, half taken apart, and beside whatever
the user had gone on to: the page for a point's value of a FEM result, Part's Projection
on Surface, and the attachment page of the datums, the primitives and a new sketch.
Claims, each asked as soon as Cancel has been pressed, and again once the panel is deleted:
  - the result the point's value is taken from is recomputed, and not once more later;
  - a face projected on is as it was, selectable and not transparent;
  - what depends on a datum plane, hidden in the edit's view, is given back;
  - what is selected after that stays selected as the panel is deleted.

  scripts/gui-test.sh tests/gui/closed-panel-work-done.py /tmp/closed-panel-work-done
"""

import os
import tempfile
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return True
    return False


def cancel():
    return press(QtWidgets.QDialogButtonBox.Cancel)


def field(kind, name):
    for w in Gui.getMainWindow().findChildren(kind, name):
        if w.isVisible():
            return w
    return None


def selected():
    return [s.ObjectName for s in Gui.Selection.getSelectionEx()]


def hiding():
    """What the datum's panel keeps while it hides something, by its name in the console"""
    import __main__

    return [name for name in vars(__main__) if name.startswith("_tv_Plane")]


class Recomputes:
    """Counts the recomputes of documents"""

    def __init__(self):
        self.count = 0

    def slotRecomputedDocument(self, _doc):
        self.count += 1


def result_file(folder):
    """A tetrahedron with a scalar at its points"""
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
    values = vtk.vtkDoubleArray()
    values.SetName("Temperature")
    for i in range(4):
        values.InsertNextValue(20.0 + i)
    grid.GetPointData().AddArray(values)
    path = os.path.join(folder, "tet.vtu")
    writer = vtk.vtkXMLUnstructuredGridWriter()
    writer.SetFileName(path)
    writer.SetInputData(grid)
    writer.Write()
    return path


def point_value():
    try:
        import Fem  # noqa: F401
        import vtk  # noqa: F401
    except ImportError as e:
        note("INFO no FEM results in this build, the point's value is left out: %s" % e)
        return
    doc = App.newDocument("PointValue")
    pipeline = doc.addObject("Fem::FemPostPipeline", "Result")
    pipeline.read(result_file(tempfile.mkdtemp(prefix="fc-1236b-")))
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    yield 400
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(pipeline)
    Gui.runCommand("FEM_PostFilterDataAtPoint")
    yield 800
    made = [o for o in doc.Objects if o.TypeId == "Fem::FemPostDataAtPointFilter"]
    if not check("a point's value: precondition, its panel is up",
                 len(made) == 1 and Gui.Control.activeDialog(), [o.Name for o in doc.Objects]):
        return
    if not check("a point's value: precondition, OK is there to press",
                 press(QtWidgets.QDialogButtonBox.Ok)):
        return
    yield 500
    Gui.ActiveDocument.setEdit(made[0])
    yield 500
    seen = Recomputes()
    App.addDocumentObserver(seen)
    box.Length = 20  # touched: the recompute has something to do
    before = seen.count
    cancel()
    done = seen.count
    check("a point's value: recomputed as the panel closes", done > before, (before, done))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(box)
    yield 500
    check("a point's value: and not as it is deleted", seen.count == done, (done, seen.count))
    check("a point's value: what is selected since stays so", selected() == ["Box"], selected())
    App.removeDocumentObserver(seen)
    App.closeDocument(doc.Name)
    yield 300


def projection():
    doc = App.newDocument("Projection")
    box = doc.addObject("Part::Box", "Box")
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base = V(30, 0, 0)
    doc.recompute()
    yield 400
    view = box.ViewObject
    Gui.runCommand("Part_ProjectionOnSurface")
    yield 400
    button = field(QtWidgets.QPushButton, "pushButtonAddProjFace")
    if not check("a projection: precondition, the panel is up", button is not None):
        return
    button.click()
    Gui.Selection.addSelection(doc.Name, box.Name, "Face6")
    yield 300
    view.Transparency = 40
    view.Selectable = False
    if not check("a projection: precondition, Cancel is there to press", cancel()):
        return
    at = (view.Transparency, view.Selectable)
    check("a projection: the face's part is as it was as the panel closes", at == (0, True), at)
    view.Transparency = 60
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(other)
    yield 500
    check("a projection: and is left alone as it is deleted",
          (view.Transparency, view.Selectable) == (60, True), (view.Transparency, view.Selectable))
    check("a projection: what is selected since stays so", selected() == ["Other"], selected())
    App.closeDocument(doc.Name)
    yield 300


def datum():
    doc = App.newDocument("Datum")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    plane = body.newObjectAt("PartDesign::Plane", "Plane")
    plane.AttachmentSupport = [(box, "Face6")]
    plane.MapMode = "FlatFace"
    sketch = body.newObjectAt("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base = V(30, 0, 0)
    doc.recompute()
    yield 400
    Gui.ActiveDocument.setEdit(plane)
    yield 500
    if not check("a datum plane: precondition, its panel is up and has hidden what depends on it",
                 Gui.Control.activeDialog() and len(hiding()) == 1, hiding()):
        return
    if not check("a datum plane: precondition, Cancel is there to press", cancel()):
        return
    check("a datum plane: that is given back as the panel closes", not hiding(), hiding())
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(other)
    yield 500
    check("a datum plane: what is selected since stays so", selected() == ["Other"], selected())
    # ended from elsewhere, the panel closes in the middle of it
    Gui.ActiveDocument.setEdit(plane)
    yield 500
    check("a datum plane: opened again, hidden again", len(hiding()) == 1, hiding())
    Gui.ActiveDocument.resetEdit()
    check("a datum plane: the edit ended by a script, given back", not hiding(), hiding())
    yield 500
    check("a datum plane: no panel is left", not Gui.Control.activeDialog())
    App.closeDocument(doc.Name)
    yield 300


def finish():
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def steps():
    for part in (point_value, projection, datum):
        yield from part()
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
            yield 300


running = steps()


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(1500, step)
