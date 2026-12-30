"""The key the system deletes with takes a line out of a panel's list (register 1536).

On macOS that is Backspace, the key a Mac's keyboard calls delete: the program's Delete
goes by it there. A list that takes Delete alone lets it through, and the program deletes
the selected object in place of the line. Asked of each such list, a part selected in the
document meanwhile:
  - "bom", "view", "simulation": the columns of Assembly's bill of materials, the steps of
    an exploded view and the motions of a simulation;
  - "library": CAM's list of tool libraries, which asks first, and the tools of one;
  - "filling", "curves", "loft", "network": the edges of Surface's Filling, Fill Boundary
    Curves, Sections and curve network;
  - "binder", "thicken", "flange": the faces of a shape binder and of Thicken, the edges of
    a sheet metal flange;
  - "sketch": an edge of a 2D sketch in edit, the keyboard the 3D view's.
In each the line goes and the part stays, and so with nothing selected. With the keyboard in
the tree or the 3D view meanwhile the key is the program's Delete, which takes the part or is
refused, and no line goes. In a text field, in a list's line that is renamed and in a field
that stands in one, the key is the text's.

ONLY names one of them.
"""

import os
import pathlib
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = os.environ.get("ONLY", "")
Qt = QtCore.Qt
V = App.Vector
DELETE = Qt.Key_Backspace if sys.platform == "darwin" else Qt.Key_Delete
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def settle(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def press(widget, key=DELETE):
    QtTest.QTest.keyClick(widget, key)
    settle()


def child(kind, name):
    found = [w for w in Gui.getMainWindow().findChildren(kind, name) if w.isVisible()]
    return found[0] if found else None


def part(doc):
    """the part to lose, where it is there still"""
    return next((o for o in doc.Objects if o.Label == "Kept"), None)


def another(doc):
    made = doc.addObject("Part::Box", "Kept")
    made.Label = "Kept"
    made.Placement.Base = V(50, 0, 0)
    doc.recompute()


def document():
    """with a part to lose"""
    doc = App.newDocument("DeleteKey")
    doc.UndoMode = 1
    another(doc)
    return doc


def select(doc, on=True):
    if part(doc) is None:
        another(doc)
    Gui.Selection.clearSelection()
    if on:
        Gui.Selection.addSelection(part(doc))
    settle(0.2)


def texts(box):
    return [box.item(i).text() for i in range(box.count())]


def boxes_away():
    """a question or a refusal of the program's Delete"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        SAID.append(box.text()[:120].replace("\n", " "))
        box.close()


def listed(label, doc, box, names=None):
    """The key with the keyboard in a list of three lines or more, a part selected and then
    nothing; and in the tree and the 3D view, where the program's Delete has it. `names`
    gives what the lines stand for, their texts otherwise"""
    names = names or (lambda: texts(box))
    if not check(label + ": its list is there, with lines", box is not None and box.count() > 2,
                 box and box.count()):
        return
    for on, what in ((True, "a part selected"), (False, "nothing selected")):
        select(doc, on)
        box.setFocus()
        box.setCurrentRow(0)
        settle(0.2)
        focus = QtWidgets.QApplication.focusWidget()
        check("%s, %s: the list has the keyboard" % (label, what), focus is box,
              focus and (focus.metaObject().className(), focus.objectName()))
        had = names()
        press(box)
        check("%s, %s: the line is gone, the others are not" % (label, what),
              names() == had[1:], (had, names()))
        check("%s, %s: the part is not deleted" % (label, what),
              part(doc) is not None)
    window = Gui.getMainWindow()
    tree = next(w for w in window.findChildren(QtWidgets.QTreeWidget)
                if w.metaObject().className() == "Gui::TreeWidget")
    scene = Gui.ActiveDocument.ActiveView.graphicsView()
    for where, widget in (("tree", tree), ("3D view", scene)):
        select(doc)
        widget.setFocus()
        settle(0.2)
        had = names()
        SAID.clear()
        press(QtWidgets.QApplication.focusWidget() or widget)
        gone = part(doc) is None
        note("INFO %s, %s: the part is %s %s" % (label, where, "deleted" if gone else "kept", SAID))
        check("%s, the keyboard in the %s: no line goes" % (label, where), names() == had,
              (had, names()))
        want = DELETED.get(label, False)
        check("%s, the keyboard in the %s: the program's Delete %s the part"
              % (label, where, "deletes" if want else "is refused for"), gone == want, SAID)


def assembly():
    import UtilsAssembly

    Gui.activateWorkbench("AssemblyWorkbench")
    doc = document()
    Gui.runCommand("Assembly_CreateAssembly")
    settle()
    made = UtilsAssembly.activeAssembly()
    for i in range(3):
        made.newObject("Part::Box", "Part%d" % i).Placement.Base = V(0, 20 * i, 0)
    doc.recompute()
    return doc, made


def bom():
    doc, _made = assembly()
    Gui.runCommand("Assembly_CreateBom")
    settle()
    box = child(QtWidgets.QListWidget, "columnList")
    listed("bom", doc, box)
    if box is None:
        return
    had = box.count()
    # a column of the user's own, renamed in its place
    item = QtWidgets.QListWidgetItem("Mine")
    item.setFlags(item.flags() | Qt.ItemIsEditable)
    box.addItem(item)
    box.setCurrentItem(item)
    box.editItem(item)
    settle(0.2)
    field = box.findChild(QtWidgets.QLineEdit)
    if check("bom: a column is being renamed", field is not None):
        field.setText("Mine")
        press(field, Qt.Key_Backspace)
        check("bom: Backspace takes a letter of it, no column goes",
              field.text() == "Min" and box.count() == had + 1, (field.text(), box.count(), had))
        press(field, Qt.Key_Escape)


def view():
    doc, made = assembly()
    Gui.runCommand("Assembly_CreateView")
    settle()
    import CommandCreateView

    box = child(QtWidgets.QListWidget, "stepList")
    panel = PANELS.get("TaskAssemblyCreateView")
    if not check("view: its panel is open", box is not None and panel is not None):
        return
    for i in range(4):
        step = made.newObject("App::FeaturePython", "Move%d" % i)
        CommandCreateView.ExplodedViewStep(step, 0)
        CommandCreateView.ViewProviderExplodedViewStep(step.ViewObject)
        panel.viewObj.Group = panel.viewObj.Group + [step]
    settle()
    if not box.count():
        panel.onMovesChanged()
        settle()
    listed("view", doc, box, lambda: [s.Name for s in panel.viewObj.Group])
    # of the lines there now: those of the lists before are deleted later
    value = next(iter(panel.moveSpinboxes.values()), None)
    if check("view: a step has a field of its own in its line", value is not None):
        had = len(panel.viewObj.Group)
        value.setFocus()
        value.selectAll()
        settle(0.2)
        press(value, Qt.Key_Backspace)
        check("view: Backspace in it is the field's, no step goes",
              len(panel.viewObj.Group) == had, (had, len(panel.viewObj.Group)))


def simulation():
    import CommandCreateSimulation
    import JointObject
    import UtilsAssembly

    doc, made = assembly()
    joint = UtilsAssembly.getJointGroup(made).newObject("App::FeaturePython", "Joint")
    JointObject.Joint(joint, JointObject.JointTypes.index("Revolute"))
    JointObject.ViewProviderJoint(joint.ViewObject)
    settle()
    panel = CommandCreateSimulation.TaskAssemblyCreateSimulation()
    Gui.Control.showDialog(panel)
    settle()
    for i in range(4):
        panel.createMotionObject("Angular", joint, "time")
    settle()
    panel.onMotionsChanged()
    listed("simulation", doc, panel.form.motionList,
           lambda: [m.Name for m in panel.simFeaturePy.Group])


def library():
    Gui.activateWorkbench("CAMWorkbench")
    from Path.Tool.camassets import cam_assets, ensure_assets_initialized, user_asset_store
    from Path.Tool.library.models import Library
    from Path.Tool.library.ui.editor import LibraryEditor

    tools = pathlib.Path(OUT) / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    user_asset_store.set_dir(tools)
    ensure_assets_initialized(cam_assets)
    mine = Library("Library for the test")
    for bit in list(cam_assets.fetch(asset_type="toolbit", depth=0))[:3]:
        mine.add_bit(bit)
    cam_assets.add(mine)
    doc = document()
    editor = LibraryEditor()
    editor.form.show()
    settle()
    asked, answers = [], [QtWidgets.QMessageBox.No]
    real = QtWidgets.QMessageBox.question
    QtWidgets.QMessageBox.question = lambda *a, **k: (asked.append(a[2]), answers[0])[1]
    try:
        table = editor.form.TableList
        names = [editor.listModel.item(i).text() for i in range(editor.listModel.rowCount())]
        at = next((i for i, n in enumerate(names) if n == "Library for the test"), None)
        if not check("library: it is in the list", at is not None, names):
            return
        table.setCurrentIndex(editor.listModel.index(at, 0))
        table.clicked.emit(editor.listModel.index(at, 0))
        settle()
        for on, what in ((True, "a part selected"), (False, "nothing selected")):
            select(doc, on)
            editor.form.activateWindow()
            table.setFocus()
            settle(0.3)
            asked.clear()
            press(table)
            check("library, %s: asked whether to remove it, and nothing else" % what,
                  len(asked) == 1 and "Library for the test" in asked[0], asked)
            check("library, %s: the part is not deleted" % what,
                  part(doc) is not None)
        browser = editor.browser
        box = browser._tool_list_widget
        had = box.count()
        check("library: its three tools are listed", had == 3, had)
        answers[0] = QtWidgets.QMessageBox.Yes
        for on, what in ((True, "a part selected"), (False, "nothing selected")):
            select(doc, on)
            editor.form.activateWindow()
            box.setFocus()
            box.setCurrentRow(0)
            settle(0.3)
            asked.clear()
            had = box.count()
            press(box)
            check("library, %s: a tool is taken out of it, once asked" % what,
                  box.count() == had - 1 and len(asked) == 1, (had, box.count(), asked))
            check("library, %s: the part is still there" % what,
                  part(doc) is not None)
        had, field = box.count(), browser._search_edit
        field.setFocus()
        field.setText("ab")
        settle()
        press(field, Qt.Key_Backspace)
        field_text = field.text()
        field.clear()
        settle()
        check("library: Backspace in the search takes a letter, no tool goes",
              field_text == "a" and box.count() == had, (field_text, box.count(), had))
    finally:
        QtWidgets.QMessageBox.question = real
        editor.form.close()


def surface(label, kind, prop, name):
    doc = document()
    block = doc.addObject("Part::Box", "Block")
    doc.recompute()
    made = doc.addObject(kind, "Made")
    setattr(made, prop, [(block, tuple("Edge%d" % (i + 1) for i in range(5)))])
    doc.recompute()
    Gui.ActiveDocument.setEdit(made)
    settle()
    listed(label, doc, child(QtWidgets.QListWidget, name))


def filling():
    surface("filling", "Surface::Filling", "BoundaryEdges", "listBoundary")


def curves():
    surface("curves", "Surface::GeomFillSurface", "BoundaryList", "listWidget")


def loft():
    surface("loft", "Surface::Sections", "NSections", "listSections")


def network():
    surface("network", "Surface::Network", "Profiles", "listProfiles")


def binder():
    doc = document()
    body = doc.addObject("PartDesign::Body", "Body")
    block = doc.addObject("Part::Box", "Block")
    made = body.newObject("PartDesign::ShapeBinder", "Binder")
    doc.recompute()
    made.Support = [(block, ("Face1", "Face2", "Face3"))]
    doc.recompute()
    Gui.ActiveDocument.setEdit(made)
    settle()
    listed("binder", doc, child(QtWidgets.QListWidget, "listWidgetReferences"))


def thicken():
    doc = document()
    body = doc.addObject("PartDesign::Body", "Body")
    block = doc.addObject("Part::Box", "Block")
    held = body.newObject("PartDesign::SubShapeBinder", "Held")
    held.Support = [(block, ("Face1", "Face2", "Face3", "Face4"))]
    doc.recompute()
    made = body.newObject("PartDesign::Thicken", "Thicken")
    made.Faces = [(held, ("Face1", "Face2", "Face3", "Face4"))]
    doc.recompute()
    Gui.ActiveDocument.setEdit(made)
    settle()
    listed("thicken", doc, child(QtWidgets.QListWidget, "listFaces"))


def flange():
    doc = document()
    body = doc.addObject("PartDesign::Body", "Body")
    plan = body.newObject("Sketcher::SketchObject", "Plan")
    corners = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for i in range(4):
        plan.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    wall = body.newObject("PartDesign::SheetMetalBaseWall", "Wall")
    wall.Profile = plan
    doc.recompute()
    top = max(v.Point.z for v in wall.Shape.Vertexes)
    edges = ["Edge%d" % (i + 1) for i, e in enumerate(wall.Shape.Edges)
             if len(e.Vertexes) == 2 and all(abs(v.Point.z - top) < 1e-7 for v in e.Vertexes)]
    made = body.newObject("PartDesign::SheetMetalFlange", "Flange")
    made.Edges = (wall, edges[:4])
    made.Length = 8
    doc.recompute()
    Gui.ActiveDocument.setEdit(made)
    settle()
    listed("flange", doc, child(QtWidgets.QListWidget, "listEdges"))


def sketch():
    doc = document()
    made = doc.addObject("Sketcher::SketchObject", "Outline")
    for y in (0, 10):
        made.addGeometry(Part.LineSegment(V(0, y, 0), V(20, y, 0)))
    doc.recompute()
    Gui.ActiveDocument.setEdit(made)
    settle(1)
    port = Gui.ActiveDocument.ActiveView.graphicsView().viewport()

    def pick():
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, "Outline", "Edge1")
        settle(0.2)

    # a text field in the window, and one whose Backspace has no letter left to take
    bar = QtWidgets.QToolBar("Field")
    field = QtWidgets.QLineEdit(bar)
    bar.addWidget(field)
    Gui.getMainWindow().addToolBar(bar)
    pick()
    field.setFocus()
    field.setText("ab")
    press(field, Qt.Key_Backspace)
    one = field.text()
    press(field, Qt.Key_Backspace)
    press(field, Qt.Key_Backspace)
    check("sketch: Backspace in a text field takes its letters, no edge goes",
          one == "a" and field.text() == "" and made.GeometryCount == 2,
          (one, field.text(), made.GeometryCount))
    Gui.getMainWindow().removeToolBar(bar)
    bar.deleteLater()
    settle()
    pick()
    port.parentWidget().setFocus()
    settle(0.2)
    press(QtWidgets.QApplication.focusWidget() or port)
    check("sketch: the edge is deleted, the other is not", made.GeometryCount == 1,
          made.GeometryCount)
    check("sketch: the sketch is still in edit, and the part there",
          part(doc) is not None and doc.getObject("Outline") is not None
          and Gui.ActiveDocument.getInEdit() is not None)
    check("sketch: that is one undo step", doc.UndoNames[:1] == ["Delete sketch geometry"],
          doc.UndoNames)


PANELS = {}
SAID = []
# whether the program's Delete takes the part while the panel is open: an edit refuses it
DELETED = {"bom": True, "simulation": True}


def remember():
    """the exploded view's panel, which its command keeps to itself"""
    import CommandCreateView

    init = CommandCreateView.TaskAssemblyCreateView.__init__

    def made(self, *args, **kwargs):
        PANELS["TaskAssemblyCreateView"] = self
        init(self, *args, **kwargs)

    CommandCreateView.TaskAssemblyCreateView.__init__ = made


def run():
    away = QtCore.QTimer()
    away.timeout.connect(boxes_away)
    away.start(300)
    for one in (bom, view, simulation, library, filling, curves, loft, network, binder,
                thicken, flange, sketch):
        if ONLY and one.__name__ != ONLY:
            continue
        note("INFO now " + one.__name__)
        try:
            if one is view:
                Gui.activateWorkbench("AssemblyWorkbench")
                remember()
            one()
        except Exception:
            check(one.__name__ + ": ran to its end", False,
                  traceback.format_exc().replace("\n", " | "))
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        settle()
        for name in list(App.listDocuments()):
            Gui.getDocument(name).resetEdit()
            App.closeDocument(name)
        settle()
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
