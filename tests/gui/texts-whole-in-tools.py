"""A text goes into the commands of the tools whole: a formula, a file's name.

The other half of texts-whole-in-commands.py (register 1354), with the texts
that go into a command elsewhere than from a feature's panel:

  - a sketch's radius with a formula that names an object by a label with a
    quote or a backslash in it: its circle moved by the Move tool, the radius
    has the formula;
  - a bend's name, as the file has it: a K factor typed in Check Sheet;
  - a cell's style, as the file has it: another one chosen for the cell;
  - an object's label, which the new object's is made of: a shell made a
    solid, a shape reversed, a shape meshed;
  - a sketch in a part, put into edit by its label;
  - a file in whose name, or folder's name, a quote is: a curve network
    imported, a hatch's picture, an assembly exported.

  scripts/gui-test.sh tests/gui/texts-whole-in-tools.py /tmp/texts-tools
"""

import os
import shutil
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/Macro").SetBool("ScriptToPyConsole", True)
# the dialog boxes_away() answers: Windows and macOS have their own by default
App.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool("DontUseNativeDialog", True)
Qt = QtCore.Qt
V = App.Vector
reported = []
wanted = []    # the file name for the next file dialog
ours = []      # a widget of the dialog a case answers itself


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "SyntaxError" in msg:
        reported.append(msg.strip()[-160:])


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms or Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def boxes_away():
    """A message box a failed command puts up is closed, and told"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog) and wanted:
        box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(wanted.pop())
        box.accept()
    elif box is not None and not (ours and box.findChild(QtWidgets.QWidget, ours[0])):
        reported.append("a box: " + (box.text() if hasattr(box, "text") else box.windowTitle()))
        box.close()


def okay():
    """OK of the open panel; whether there was one"""
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        if box.isVisible() and ok is not None:
            # as an event of its own, as a user's: what it raises ends there
            QtCore.QMetaObject.invokeMethod(ok, "click", Qt.QueuedConnection)
            settle()
            return True
    return False


def shut():
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    if Gui.ActiveDocument:
        Gui.ActiveDocument.resetEdit()
    settle()


def viewport():
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget):
        name = w.metaObject().className()
        if ("Quarter" in name or "View3DInventorViewer" in name) and w.isVisible():
            return w
    return None


def mouse(kind, at, button, buttons):
    w = viewport()
    p = Gui.ActiveDocument.ActiveView.getPointOnViewport(V(at[0], at[1], 0))
    ratio = w.devicePixelRatioF()  # it counts the screen's pixels, two a point on some
    p = QtCore.QPointF(p[0] / ratio, w.height() - 1 - p[1] / ratio)
    QtWidgets.QApplication.sendEvent(w, QtGui.QMouseEvent(
        kind, p, w.mapToGlobal(p), button, buttons, Qt.NoModifier))
    settle(150)


def click(at):
    mouse(QtCore.QEvent.MouseMove, at, Qt.NoButton, Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, at, Qt.LeftButton, Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, at, Qt.LeftButton, Qt.NoButton)


def formulas():
    for why, label in (("a formula of an ordinary label", "Plate one"),
                       ("a formula of a label with a quote", "Bob's plate"),
                       ("a formula of a label with a backslash", "plate\\")):
        doc = App.newDocument("Formulas")
        box = doc.addObject("Part::Box", "Plate")
        box.Label = label
        box.Visibility = False
        s = doc.addObject("Sketcher::SketchObject", "Sketch")
        s.addGeometry(Part.Circle(V(5, 5), V(0, 0, 1), 10))
        s.addConstraint(Sketcher.Constraint("Radius", 0, 10.0))
        s.setExpression("Constraints[0]", "<<%s>>.Length" % label.replace("\\", "\\\\"))
        doc.recompute()
        formula = s.ExpressionEngine[0][1]
        settle()
        Gui.ActiveDocument.setEdit(s.Name)
        settle(600)
        view = Gui.ActiveDocument.ActiveView
        view.viewTop()
        view.setCameraType("Orthographic")
        view.getCameraNode().height.setValue(80)
        settle(400)
        reported.clear()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, s.Name, "Edge1")
        Gui.runCommand("Sketcher_Translate")
        settle()
        click((0, -10))
        click((0, 12))
        settle()
        note("INFO %s | %s" % ([(c.Type, c.First, c.Value) for c in s.Constraints],
                               s.ExpressionEngine))
        check("moved, %s: the circle is moved, with its constraint" % why,
              s.GeometryCount == 1 and abs(s.Geometry[0].Center.y - 27) < 1.5
              and any(c.Type == "Radius" for c in s.Constraints),
              [str(g) for g in s.Geometry])
        check("moved, %s: the constraint has the formula" % why,
              [e[1] for e in s.ExpressionEngine] == [formula], (s.ExpressionEngine, formula))
        check("moved, %s: nothing is reported" % why, not reported, reported[:2])
        shut()
        App.closeDocument(doc.Name)
        settle()


def bends():
    doc = App.newDocument("Bends")
    b = doc.addObject("PartDesign::Body", "Body")
    s = b.newObject("Sketcher::SketchObject", "Sketch")
    p = [V(0, 0), V(40, 0), V(40, 20), V(0, 20)]
    for i in range(4):
        s.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))
    plate = b.newObject("PartDesign::SheetMetalBaseWall", "Plate")
    plate.Profile = s
    doc.recompute()
    edge = next("Edge%d" % (i + 1) for i, e in enumerate(plate.Shape.Edges)
                if all(abs(v.Y - 20) < 1e-7 and abs(v.Z - 1) < 1e-7 for v in e.Vertexes))
    flange = b.newObject("PartDesign::SheetMetalFlange", "Flange")
    flange.Edges = (plate, [edge])
    doc.recompute()
    path = os.path.join(OUT, "bends.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    altered = os.path.join(OUT, "altered.FCStd")
    count = 0
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(altered, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            count += data.count(b'<Bend name="Bend1"')
            new.writestr(name, data.replace(b'<Bend name="Bend1"', b'<Bend name="Bob&apos;s"'))
    doc = App.openDocument(altered)
    settle(600)
    names = [e["Name"] for e in doc.Flange.SheetModel["Elements"]]
    if not check("a bend: the file's name is the one shown", "Bob's" in names, (count, names)):
        return
    Gui.activateWorkbench("PartDesignWorkbench")
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, "Flange")
    settle()
    reported.clear()
    Gui.runCommand("PartDesign_SheetMetalCheck")
    settle()
    tables = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QTableWidget)
              if w.isVisible() and w.columnCount() > 3 and w.rowCount()
              and any(w.item(0, c) and "Bob's" in w.item(0, c).text()
                      for c in range(w.columnCount()))]
    if check("a bend: Check Sheet lists it", len(tables) == 1):
        t = tables[0]
        k = next(c for c in range(t.columnCount()) if t.horizontalHeaderItem(c).text() == "K")
        t.editItem(t.item(0, k))
        settle(100)
        line = t.viewport().findChild(QtWidgets.QLineEdit) or t.findChild(QtWidgets.QLineEdit)
        line.selectAll()
        QtTest.QTest.keyClicks(line, "0.3")
        QtTest.QTest.keyClick(line, Qt.Key_Return)
        settle()
        said = [w.text() for w in Gui.getMainWindow().findChildren(QtWidgets.QLabel, "labelSummary")
                if w.isVisible()]
        check("a bend: the command is understood", not any("literal" in x or "syntax" in x
                                                           for x in said + reported),
              (said, reported[:2]))
    shut()
    App.closeDocument(doc.Name)


def styles():
    doc = App.newDocument("Styles")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "12")
    sheet.setStyle("A1", {"Bob's"})
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle(600)
    table = next(w for w in Gui.getMainWindow().findChildren(QtWidgets.QTableView)
                 if w.isVisible() and "SheetTableView" in w.metaObject().className())
    index = table.model().index(0, 0)
    table.setCurrentIndex(index)
    table.selectionModel().select(index, QtCore.QItemSelectionModel.ClearAndSelect)
    settle()
    reported.clear()
    done = []

    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if w is None:
            QtCore.QTimer.singleShot(100, look)
            return
        bold = w.findChild(QtWidgets.QCheckBox, "styleBold")
        done.append(bold is not None)
        if bold is not None:
            bold.click()   # as a user does: the panel hears no other change
        w.accept()
    ours.append("styleBold")
    QtCore.QTimer.singleShot(100, look)
    QtCore.QMetaObject.invokeMethod(table, "cellProperties")
    settle()
    ours.clear()
    check("a cell: its properties are shown", done == [True], done)
    check("a cell: bold beside the style it had", sheet.getStyle("A1") == {"Bob's", "bold"},
          sheet.getStyle("A1"))
    check("a cell: nothing is reported", not reported, reported[:2])
    App.closeDocument(doc.Name)
    settle()


def labels():
    for label in ("Plate one", "Bob's shell", 'a 3" shell', "shell\\", "two\nlines"):
        doc = App.newDocument("Labels")
        shell = doc.addObject("Part::Feature", "Shell")
        shell.Shape = Part.makeBox(10, 10, 10).Shells[0]
        shell.Label = label
        doc.recompute()
        for workbench, command, panel, suffix in (
                ("PartWorkbench", "Part_MakeSolid", False, " (Solid)"),
                ("PartWorkbench", "Part_ReverseShape", False, " (Rev)"),
                ("MeshWorkbench", "MeshPart_Mesher", True, " (Meshed)")):
            Gui.activateWorkbench(workbench)
            settle()
            before = set(doc.Objects)
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, shell.Name)
            settle()
            reported.clear()
            Gui.runCommand(command)
            settle()
            if panel:
                okay()
            made = [o.Label for o in doc.Objects if o not in before]
            check("%s of %r: named after it" % (command, label), made == [label + suffix], made)
            check("%s of %r: nothing is reported" % (command, label), not reported, reported[:2])
            shut()
        App.closeDocument(doc.Name)
        settle()


def edits():
    for label in ("Sketch one", "Bob's sketch"):
        doc = App.newDocument("Edits")
        part = doc.addObject("App::Part", "Part")
        sketch = part.newObject("Sketcher::SketchObject", "Sketch")
        sketch.Label = label
        doc.recompute()
        settle()
        reported.clear()
        Gui.ActiveDocument.setEdit(part, 0, "$%s." % label)
        settle(600)
        edited = Gui.ActiveDocument.getInEdit()
        check("a sketch by its label %r: it is in edit" % label,
              edited is not None and edited.Object == sketch, edited)
        check("a sketch by its label %r: nothing is reported" % label, not reported, reported[:2])
        shut()
        App.closeDocument(doc.Name)
        settle()


def same_file(name, path):
    """The name has '/' on Windows too"""
    return name == path.replace(os.sep, "/")


def files():
    # neither a double quote nor a backslash is in a file's name on Windows,
    # and Qt's file dialog takes a double quote for the end of a name
    folder = os.path.join(OUT, "Bob's" if os.name == "nt" else 'Bob\'s 3"')
    os.makedirs(folder, exist_ok=True)
    doc = App.newDocument("Files")
    net = os.path.join(OUT, "Bob's net.brep" if os.name == "nt" else "Bob's net\\.brep")
    Part.makeBox(1, 2, 3).exportBrep(net)
    Gui.activateWorkbench("PartWorkbench")
    settle()
    reported.clear()
    wanted.append(net)
    Gui.runCommand("Part_ImportCurveNet")
    settle()
    made = [o for o in doc.Objects if o.isDerivedFrom("Part::CurveNet")]
    check("a curve network: it is imported from the file named",
          len(made) == 1 and same_file(made[0].FileName, net), [o.FileName for o in made])
    check("a curve network: nothing is reported", not reported, reported[:2])
    wanted.clear()

    Gui.activateWorkbench("AssemblyWorkbench")
    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    asm.newObject("Assembly::JointGroup", "Joints")
    asm.newObject("Part::Box", "Part")
    doc.recompute()
    settle()
    Gui.ActiveDocument.setEdit(asm.Name)
    settle()
    import CommandExportASMT
    out = os.path.join(folder, "Bob's plate.asmt")
    dialog = CommandExportASMT.QFileDialog

    class Chosen:
        @staticmethod
        def getSaveFileName(*_args, **_kwargs):
            return out, ""
    reported.clear()
    CommandExportASMT.QFileDialog = Chosen
    try:
        Gui.runCommand("Assembly_ExportASMT")
    finally:
        CommandExportASMT.QFileDialog = dialog
    settle()
    check("an assembly: it is exported to the file named", os.path.isfile(out),
          os.listdir(folder))
    check("an assembly: nothing is reported", not reported, reported[:2])
    shut()

    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = os.path.join(App.getResourceDir(), "Mod/TechDraw/Templates",
                                          "A4_LandscapeTD.svg")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0, 0, 1)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2500)
    picture = os.path.join(folder, "Bob's hatch.svg")
    shutil.copy(os.path.join(App.getResourceDir(), "Mod/TechDraw/Patterns/simple.svg"), picture)
    Gui.activateWorkbench("TechDrawWorkbench")
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, view.Name, "Face0")
    settle()
    reported.clear()
    Gui.runCommand("TechDraw_Hatch")
    settle(1000)
    chooser = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "fcFile")
               if w.isVisible()]
    if check("a hatch: its panel is open", len(chooser) == 1, len(chooser)):
        line = chooser[0].findChild(QtWidgets.QLineEdit)
        line.selectAll()
        line.setText(picture)
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.postEvent(
                line, QtGui.QKeyEvent(kind, Qt.Key_Return, Qt.NoModifier, "\r"))
        settle()
        okay()
    made = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawHatch")]
    check("a hatch: it has the picture named",
          len(made) == 1 and same_file(made[0].HatchPattern, picture),
          [o.HatchPattern for o in made])
    check("a hatch: nothing is reported", not reported, reported[:2])
    shut()
    App.closeDocument(doc.Name)


def run():
    App.Console.AttachObserver(observe)
    watch = QtCore.QTimer()
    watch.timeout.connect(boxes_away)
    watch.start(300)
    Gui.activateWorkbench("PartDesignWorkbench")
    settle()
    for case in (formulas, bends, styles, labels, edits, files):
        try:
            case()
        except Exception:
            check("%s: the case ran" % case.__name__, False, traceback.format_exc()[-600:])
            shut()
    watch.stop()


def finish():
    note("DONE")
    App.Console.DetachObserver(observe)
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    Gui.getMainWindow().close()
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


def start():
    try:
        run()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc())
    finish()


QtCore.QTimer.singleShot(2500, start)
