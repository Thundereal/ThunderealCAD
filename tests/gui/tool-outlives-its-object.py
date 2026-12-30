"""A tool or panel goes on when an object it works with is deleted (register 1521).

The object is no longer in the document and, with the undo history cleared, no longer in memory
either: what a tool kept of it was followed at the next click, hover or OK. Asked of six places:
  - "draft": PartDesign's Draft picks its plane, and the feature it is built on is deleted;
  - "sketch": Pad and Revolution ask for a sketch, and the body they are for is deleted, another
    one active;
  - "dimension": TechDraw's dimension tool has a preview, and the view is deleted;
  - "by_hand": the same, the view deleted with Delete: that is one step, the preview is in none;
  - "by_hand_another": another view deleted so: the preview goes and the tool goes on;
  - "triangle": a triangle is added to a mesh by hand, and the mesh is deleted;
  - "hole": holes are filled by hand, and the mesh is deleted: this tool goes on, for other meshes;
  - "robot": a trajectory is simulated, and the robot is deleted.

ONLY names one of them.

  scripts/gui-test.sh tests/gui/tool-outlives-its-object.py /tmp/tool-outlives
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = os.environ.get("ONLY", "")
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Qt = QtCore.Qt
V = App.Vector
PLACE = []
TOPS = []
DIMENSION = "TechDraw::DrawViewDimension"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def later(what, *args):
    QtCore.QTimer.singleShot(0, lambda: what(*args))


def child(kind, name):
    found = Gui.getMainWindow().findChildren(kind, name)
    return found[0] if found else None


def press(role):
    kind = QtWidgets.QDialogButtonBox
    for box in Gui.getMainWindow().findChildren(kind):
        if box.button(getattr(kind, role)):
            later(box.button(getattr(kind, role)).click)
            return True
    return False


def forget(doc, name):
    """deleted, and out of the undo history too"""
    doc.removeObject(name)
    doc.clearUndos()
    return doc.getObject(name) is None


def panel():
    return Gui.Control.activeDialog()


# the 3D view's mouse


def spot(point):
    view = Gui.ActiveDocument.ActiveView
    x, y = view.getPointOnViewport(point)
    port = view.graphicsView().viewport()
    r = port.devicePixelRatioF()
    return port, QtCore.QPoint(round(x / r), round((view.getSize()[1] - 1 - y) / r))


def hover(point):
    # to the window's handle: the desktop's own pointer never moves
    port, p = spot(point)
    top = port.window()
    for k in (6, 3, 0):
        place = top.mapFromGlobal(port.mapToGlobal(p + QtCore.QPoint(k, k)))
        QtTest.QTest.mouseMove(top.windowHandle(), place)


def click(point):
    port, p = spot(point)
    QtTest.QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, p)


def draft():
    doc = App.newDocument("Tool")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Block")
    doc.recompute()
    made = body.newObject("PartDesign::Draft", "Draft")
    made.Base = (box, ["Face1"])
    made.NeutralPlane = (box, ["Face5"])
    made.Angle = 3
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base = V(30, 0, 0)
    doc.recompute()
    yield 500
    Gui.ActiveDocument.setEdit(made)
    yield 700
    check("draft: its panel is open", bool(panel()))
    pick = child(QtWidgets.QAbstractButton, "buttonPlane")
    if not check("draft: it picks a plane", pick is not None):
        return
    later(pick.click)
    yield 400
    check("draft: the feature it is built on is deleted", forget(doc, "Block"))
    yield 300
    Gui.Selection.setPreselection(other, "Face1", 0, 0, 0)
    yield 300
    Gui.Selection.addSelection(doc.Name, "Other", "Face1")
    yield 300
    check("draft: a face pointed at and picked, the program goes on", True)
    press("Cancel")
    yield 500


def outline(body, name, x):
    made = body.newObject("Sketcher::SketchObject", name)
    made.addGeometry(Part.Circle(V(x, 0, 0), V(0, 0, 1), 4))
    return made


def picks(label, doc, row, gone):
    """the panel that asks for a sketch, OK once the body its tool is for is deleted"""
    rows = child(QtWidgets.QListWidget, "listWidget")
    if not check(label + "it asks which one", bool(panel()) and rows is not None):
        return
    check(label + "%s is deleted" % gone, forget(doc, gone))
    yield 300
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", doc.Second)
    yield 200
    had = len(doc.Objects)
    if panel():
        rows = child(QtWidgets.QListWidget, "listWidget")
        texts = [rows.item(i).text() for i in range(rows.count())]
        at = next((i for i, t in enumerate(texts) if t.startswith(row)), None)
        if check(label + "it is in the list", at is not None, texts):
            rows.setCurrentRow(at)
            yield 200
            press("Ok")
    yield 900
    check(label + "after OK the program goes on, and nothing is made", len(doc.Objects) == had,
          [o.Name for o in doc.Objects])


def sketch():
    Gui.activateWorkbench("PartDesignWorkbench")
    yield 500
    for command in ("PartDesign_Pad", "PartDesign_Revolution"):
        doc = App.newDocument("Tool")
        first = doc.addObject("PartDesign::Body", "First")
        doc.addObject("PartDesign::Body", "Second")
        outline(first, "Round", 10)
        outline(first, "Wide", 30)
        doc.recompute()
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", first)
        yield 500
        Gui.Selection.clearSelection()
        later(Gui.runCommand, command)
        yield 800
        yield from picks("sketch, %s: " % command, doc, "Round", "First")
        Gui.Control.closeDialog()
        yield 300
        App.closeDocument(doc.Name)
        yield 300


def page_view():
    # also in a window of its own, which is no child of the main one
    for top in QtWidgets.QApplication.topLevelWidgets():
        for v in top.findChildren(QtWidgets.QGraphicsView):
            if v.metaObject().className() == "TechDrawGui::QGVPage":
                TOPS[:] = [top]  # PySide takes the page's widget with its window's wrapper
                return v


def on_page(kind, p, button=Qt.NoButton, buttons=Qt.NoButton):
    port = page_view().viewport()
    QtWidgets.QApplication.sendEvent(port, QtGui.QMouseEvent(
        kind, QtCore.QPointF(p), QtCore.QPointF(port.mapToGlobal(p)), button, buttons,
        Qt.NoModifier))


def page_click(p):
    on_page(QtCore.QEvent.MouseMove, p)
    on_page(QtCore.QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton)
    on_page(QtCore.QEvent.MouseButtonRelease, p, Qt.LeftButton)


def page_with_view():
    import TechDrawGui  # noqa: F401

    doc = App.newDocument("Tool")
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width = 40, 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        App.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [block]
    view.Direction = V(0, 0, 1)
    view.XDirection = V(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 2
    view.X, view.Y = 120, 110
    doc.recompute()
    Gui.activateWorkbench("TechDrawWorkbench")
    page.ViewObject.show()
    return doc


def previewed(doc, label):
    """the dimension tool with a preview; its place goes to PLACE"""
    PLACE.clear()
    yield 4000
    sheet = page_view()
    if not check(label + "the page is shown", sheet is not None):
        return
    sheet.scale(3.0, 3.0)
    sheet.centerOn(QtCore.QPointF(1200, -1100))
    yield 500
    edges = [it for it in sheet.scene().items() if it.type() == 65536 + 103 and it.isVisible()]
    rects = [(it, it.sceneBoundingRect()) for it in edges]
    # of the view on the left: another may stand beside it
    long = [it for it, r in rects if r.width() > 2 * r.height() and r.center().x() < 1800]
    if not check(label + "the view's edges are drawn", len(long) == 2, len(edges)):
        return
    middle = sheet.mapFromScene(long[0].sceneBoundingRect().center())
    del edges, long, rects
    later(Gui.runCommand, "TechDraw_Dimension")
    yield 700
    page_click(middle)
    yield 700
    dims = doc.findObjects(DIMENSION)
    if check(label + "a preview follows the mouse", len(dims) == 1, len(dims)):
        PLACE.append(middle)


def answer():
    """yes to the question Delete may ask"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        note("INFO asked: " + box.text()[:200].replace("\n", " "))
        (box.button(QtWidgets.QMessageBox.Yes) or box.buttons()[0]).click()


def by_hand():
    """the view deleted as in the tree, a preview open: the preview goes, the deletion stays"""
    doc = page_with_view()
    doc.UndoMode = 1
    doc.clearUndos()
    yield from previewed(doc, "by hand: ")
    if not PLACE:
        return
    note("INFO steps with the preview: %s" % doc.UndoNames)
    # the tool takes a pick on its page; one made with the page not active is the tree's
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.View)
    yield 300
    QtCore.QTimer.singleShot(500, answer)
    later(Gui.runCommand, "Std_Delete")
    yield 1500
    check("by hand: the view is gone and stays gone", doc.getObject("View") is None)
    check("by hand: no preview is left", not doc.findObjects(DIMENSION),
          [o.Name for o in doc.Objects])
    check("by hand: one step, the deletion", len(doc.UndoNames) == 1, doc.UndoNames)
    check("by hand: no step is open", not doc.HasPendingTransaction)
    doc.undo()
    yield 700
    check("by hand: one Undo brings the view back", doc.getObject("View") is not None)
    check("by hand: and no preview with it", not doc.findObjects(DIMENSION),
          [o.Name for o in doc.Objects])


def by_hand_another():
    """a view the tool has nothing to do with is deleted: the preview goes, the tool goes on"""
    label = "by hand, another view: "
    # In a window of its own: in front in the main one, the page's tool takes any other view out
    # of the selection
    where = App.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
    where.SetString("DocViewTarget", "Floating")
    try:
        doc = page_with_view()
    finally:
        where.RemString("DocViewTarget")
    other = doc.addObject("TechDraw::DrawViewPart", "Other")
    doc.Page.addView(other)
    other.Source = [doc.Block]
    other.Direction = V(1, 0, 0)
    other.X, other.Y = 240, 180
    doc.recompute()
    doc.UndoMode = 1
    doc.clearUndos()
    yield from previewed(doc, label)
    if not PLACE:
        return
    # as a click in the tree does
    Gui.getMainWindow().activateWindow()
    yield 700
    note("INFO in front: %s" % Gui.getMainWindow().getActiveWindow())
    check(label + "the preview is still there", len(doc.findObjects(DIMENSION)) == 1)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(other)
    yield 300
    check(label + "the other one is selected", Gui.Selection.isSelected(other))
    QtCore.QTimer.singleShot(500, answer)
    later(Gui.runCommand, "Std_Delete")
    yield 1500
    check(label + "it is gone, the tool's own is not",
          doc.getObject("Other") is None and doc.getObject("View") is not None)
    check(label + "the preview is gone", not doc.findObjects(DIMENSION),
          [o.Name for o in doc.Objects])
    check(label + "one step, the deletion", len(doc.UndoNames) == 1, doc.UndoNames)
    # a click on the page brings its window to the front first
    TOPS[0].activateWindow()
    yield 500
    page_click(PLACE[0])
    yield 700
    dims = doc.findObjects(DIMENSION)
    check(label + "the tool is on: a new pick makes a preview", len(dims) == 1, len(dims))


def dimension():
    doc = page_with_view()
    yield from previewed(doc, "dimension: ")
    if not PLACE:
        return
    middle = PLACE[0]
    check("dimension: the view is deleted", forget(doc, "View"))
    yield 700
    for d in (40, 60, 80):
        on_page(QtCore.QEvent.MouseMove, middle + QtCore.QPoint(d, d))
        yield 100
    page_click(middle + QtCore.QPoint(90, 90))
    yield 700
    page_click(middle + QtCore.QPoint(120, 60))
    yield 500
    check("dimension: moved and clicked, the program goes on", True)
    dims = doc.findObjects(DIMENSION)
    check("dimension: no dimension is left of it", not dims, [d.Name for d in dims])
    check("dimension: no step is open", not doc.HasPendingTransaction, doc.UndoNames)


def close_popups():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()


def of_mesh(name, command, facets, first, then, ends):
    import Mesh

    doc = App.newDocument("Tool")
    part = doc.addObject("Mesh::Feature", "Part")
    part.Mesh = Mesh.Mesh(facets)
    other = doc.addObject("Mesh::Feature", "Other")
    other.Mesh = Mesh.createBox(5, 5, 5)
    other.Placement.Base = V(45, 5, 0)
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    yield 1000
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(part)
    yield 300
    later(Gui.runCommand, command)
    yield 800
    hover(first)
    yield 200
    later(click, first)
    yield 900
    # this one starts wherever no tool or edit has the view
    check(name + ": the tool is on", not Gui.isCommandActive("Mesh_FillInteractiveHole"))
    check(name + ": the mesh is deleted", forget(doc, "Part"))
    yield 500
    for point in then:
        hover(point)
        yield 200
        later(click, point)
        yield 900
        close_popups()
    check(name + ": pointed at and clicked, the program goes on", True)
    if ends:
        check(name + ": the tool has ended", Gui.isCommandActive("Mesh_FillInteractiveHole"))


def triangle():
    facets = [V(0, 0, 0), V(10, 0, 0), V(0, 10, 0), V(20, 0, 0), V(30, 0, 0), V(20, 10, 0)]
    yield from of_mesh("triangle", "Mesh_AddFacet", facets, V(8.5, 0.8, 0),
                       [V(21, 0.8, 0), V(20.8, 8.5, 0)], True)


def hole():
    # a plate of 3 by 3 squares, the middle one missing
    facets = []
    for i in range(3):
        for j in range(3):
            if (i, j) != (1, 1):
                a, b, c, d = (V(10 * (i + x), 10 * (j + y), 0)
                              for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)))
                facets += [a, b, c, a, c, d]
    yield from of_mesh("hole", "Mesh_FillInteractiveHole", facets, V(5, 28, 0),
                       [V(12, 8, 0), V(5, 5, 0)], False)


def robot():
    import Robot

    doc = App.newDocument("Tool")
    arm = doc.addObject("Robot::RobotObject", "Arm")
    way = doc.addObject("Robot::TrajectoryObject", "Way")
    points = [Robot.Waypoint(App.Placement(V(500, 0, 100 * i + 500), V(1, 0, 0), 0), "LIN", "Pt")
              for i in range(4)]
    way.Trajectory = Robot.Trajectory(points)
    doc.recompute()
    Gui.activateWorkbench("RobotWorkbench")
    yield 700
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(arm)
    Gui.Selection.addSelection(way)
    later(Gui.runCommand, "Robot_Simulate")
    yield 900
    end = child(QtWidgets.QAbstractButton, "ButtonStepEnd")
    if not check("robot: the simulation's panel is open", end is not None):
        return
    later(end.click)
    yield 300
    check("robot: the robot is deleted", forget(doc, "Arm"))
    yield 700
    for name in ("ButtonStepStart", "ButtonStepEnd"):
        found = child(QtWidgets.QAbstractButton, name)
        if found is not None:
            later(found.click)
        yield 300
    check("robot: started and ended again, the program goes on", True)
    Gui.Control.closeDialog()
    yield 300


def steps():
    for one in (draft, sketch, dimension, by_hand, by_hand_another, triangle, hole, robot):
        if ONLY and one.__name__ != ONLY:
            continue
        note("INFO now " + one.__name__)
        try:
            yield from one()
        except Exception:
            check(one.__name__ + ": ran to its end", False, traceback.format_exc())
        Gui.Control.closeDialog()
        yield 400
        for name in list(App.listDocuments()):
            Gui.getDocument(name).resetEdit()
            App.closeDocument(name)
        yield 400


RUN = steps()


def turn():
    try:
        wait = next(RUN)
    except StopIteration:
        note("DONE")
        Gui.getMainWindow().close()
        return
    except Exception:
        check("ran", False, traceback.format_exc())
        note("DONE")
        Gui.getMainWindow().close()
        return
    QtCore.QTimer.singleShot(wait, turn)


QtCore.QTimer.singleShot(1500, turn)
