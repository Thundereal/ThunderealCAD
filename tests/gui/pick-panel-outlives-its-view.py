"""A panel that picks in the 3D view goes on when that view is closed (register 1442).

Two 3D windows show the document. The panel picks in one of them; this one is closed, and then
the panel; or the panel is closed while the other window is the active one, and then the one
picked in is clicked. The panels kept the view, or were kept by it, and what was followed then was
freed memory. Asked of a FEM result's value at a point and its values along a line, and of the
panels with the mesh selection: removing components, the segmentation's parameters, and Reverse
Engineering's manual segmentation.

  scripts/gui-test.sh tests/gui/pick-panel-outlives-its-view.py /tmp/pick-panel
"""

import os
import tempfile
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def views(doc):
    return Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")


def button(name):
    # the mesh panel's need not be shown: its page may be behind the tree's
    found = Gui.getMainWindow().findChildren(QtWidgets.QAbstractButton, name)
    if found:
        QtCore.QTimer.singleShot(0, found[0].click)
    return bool(found)


def shut():
    """the panel closed by the button it has for it"""
    kind = QtWidgets.QDialogButtonBox
    for box in Gui.getMainWindow().findChildren(kind):
        window = box.window()
        if window != Gui.getMainWindow() and not window.isVisible():
            continue  # a dialog closed before; the panel's own box may be scrolled out of sight
        for role in (kind.Cancel, kind.Close):
            if box.button(role):
                QtCore.QTimer.singleShot(0, box.button(role).click)
                return True
    return False


def draw(viewer):
    """a loop drawn with the mouse, as the mesh panel's region is, and a click"""
    port = viewer.viewport()
    c = port.rect().center()
    loop = [c + QtCore.QPoint(x, y) for x, y in ((-60, -60), (60, -60), (60, 60), (-60, 60))]
    QtTest.QTest.mousePress(port, Qt.LeftButton, Qt.NoModifier, loop[0])
    for at in loop[1:]:
        move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(at),
                                 QtCore.QPointF(port.mapToGlobal(at)), Qt.NoButton, Qt.LeftButton,
                                 Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, move)
    QtTest.QTest.mouseRelease(port, Qt.LeftButton, Qt.NoModifier, loop[-1])
    QtTest.QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, c)


def shown():
    """the 3D widgets on the screen"""
    return [w for w in Gui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
            if w.isVisible() and w.metaObject().className() == "Gui::View3DInventorViewer"]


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


def fem_result():
    doc = App.newDocument("Picked")
    pipeline = doc.addObject("Fem::FemPostPipeline", "Result")
    pipeline.read(result_file(tempfile.mkdtemp(prefix="fc-1442-")))
    doc.recompute()
    return doc, pipeline


def mesh():
    import Mesh
    doc = App.newDocument("Picked")
    part = doc.addObject("Mesh::Feature", "Part")
    part.Mesh = Mesh.createBox(10, 10, 10)
    doc.recompute()
    return doc, part


def one(command, pick, make, what, first=None):
    label = "%s, its view %s" % (command, what)
    doc, obj = make()
    yield 500
    Gui.SendMsgToActiveView("ViewFit")
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    Gui.runCommand(command)
    yield 900
    check(label + ": the panel is open", bool(Gui.Control.activeDialog()))
    # a panel goes with the view it was opened in: the second one is made after it
    Gui.runCommand("Std_ViewCreate")
    yield 900
    if not check(label + ": two 3D views", len(views(doc)) == 2 and len(shown()) == 2,
                 (len(views(doc)), len(shown()))):
        return
    Gui.SendMsgToActiveView("ViewFit")
    picked = Gui.getDocument(doc.Name).ActiveView
    if first:
        check(label + ": what picks is opened", button(first))
        yield 700
    check(label + ": it picks", button(pick))
    yield 600
    if what.startswith("closed"):
        Gui.runCommand("Std_ViewSplitClose")
        yield 1200
        check(label + ": one 3D view is left", len(views(doc)) == 1 and len(shown()) == 1,
              (len(views(doc)), len(shown())))
        check(label + ": the panel is still open", bool(Gui.Control.activeDialog()))
        if what != "closed":
            check(label + ": it picks in the view that is left", button(pick))
            yield 600
        if first:
            check(label + ": what picks is closed by its button", shut())
            yield 600
        check(label + ": the panel's button to close it", shut())
        yield 1200
    else:
        for view in views(doc):
            if view != picked:
                Gui.getMainWindow().setActiveWindow(view)
        yield 600
        check(label + ": the other view is the active one",
              Gui.getDocument(doc.Name).ActiveView != picked)
        if first:
            check(label + ": what picks is closed by its button", shut())
            yield 600
        check(label + ": the panel's button to close it", shut())
        yield 1200
        for viewer in shown():
            draw(viewer)
            yield 400
    check(label + ": the panel is closed, and the program goes on",
          not Gui.Control.activeDialog())
    App.closeDocument(doc.Name)
    yield 600


def steps():
    Gui.activateWorkbench("PartWorkbench")
    yield 300
    cases = [("Mesh_RemoveComponents", "selectRegion", mesh),
             ("Mesh_SegmentationBestFit", "region", mesh, "planeParameters")]
    try:
        import ReverseEngineeringGui  # noqa: F401
        cases.append(("Reen_SegmentationManual", "selectRegion", mesh))
    except ImportError as e:
        note("INFO no Reverse Engineering in this build: %s" % e)
    try:
        import Fem  # noqa: F401
        import vtk  # noqa: F401
        cases += [("FEM_PostFilterDataAtPoint", "SelectPoint", fem_result),
                  ("FEM_PostFilterDataAlongLine", "SelectPoints", fem_result)]
    except ImportError as e:
        note("INFO no FEM results in this build: %s" % e)
    import MeshGui  # noqa: F401
    only = os.environ.get("ONLY", "")
    for what in ("closed", "closed, picking anew", "left, and clicked"):
        for command, pick, make, *first in cases:
            if only in "%s %s" % (command, what):
                yield from one(command, pick, make, what, *first)


running = steps()


def end():
    note("DONE")
    QtCore.QTimer.singleShot(200, lambda: os._exit(0))


def step():
    try:
        wait = next(running)
    except StopIteration:
        return end()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
        return end()
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
