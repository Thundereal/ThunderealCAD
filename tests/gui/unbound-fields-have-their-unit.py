# A number field that is bound to no property must have a unit of its own, or it
# refuses a length typed with its unit: the radius of TechDraw's cosmetic circle
# refused "10 mm" (register 1743).
#
# The panels of TechDraw that have such fields, as their commands open them, with a new
# line and with one that is there; the panel of an assembly's simulation; and the
# sketcher's settings. Every quantity field of a panel has a unit, except those named
# here that are plain numbers, and takes a text with a unit for its value.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src")
V = FreeCAD.Vector

LENGTH = (("10 mm", 10.0), ("2 in", 50.8))
ANGLE = (("30 deg", 30.0),)
TIME = (("0.5 s", 0.5),)
PLAIN = ("sbScale", "qsbScale", "GlobalErrorToleranceSpinBox")

CIRCLE = {"qsbCenterX": LENGTH, "qsbCenterY": LENGTH, "qsbCenterZ": LENGTH, "qsbRadius": LENGTH,
          "qsbStartAngle": ANGLE, "qsbEndAngle": ANGLE}
LINE = {name: LENGTH for name in ("qsbx1", "qsby1", "qsbz1", "qsbx2", "qsby2", "qsbz2")}
CENTRE = {"dsbWeight": LENGTH, "qsbHorizShift": LENGTH, "qsbVertShift": LENGTH,
          "qsbExtend": LENGTH, "qsbRotate": ANGLE}
TIMES = {name: TIME for name in ("TimeStartSpinBox", "TimeEndSpinBox", "TimeStepOutputSpinBox")}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def wait(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def no_questions():
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        note("INFO a box came: %s" % (getattr(box, "text", box.windowTitle)(),))
        box.close()


def type_into(where, form, rows):
    """Every quantity field of the form, by the name of its class, has a unit; each of the
    rows typed into the field of its name"""
    fields = [w for w in form.findChildren(QtWidgets.QAbstractSpinBox)
              if "QuantitySpinBox" in w.metaObject().className()]
    bare = [w.objectName() for w in fields
            if not w.property("unit") and not w.property("binding")
            and w.objectName() not in PLAIN and w.isVisibleTo(form)]
    check("%s: every field has a unit" % where, fields and not bare, bare)
    for name, texts in rows.items():
        field = form.findChild(QtWidgets.QAbstractSpinBox, name)
        if field is None:
            check("%s: %s is there" % (where, name), False)
            continue
        line = field.findChild(QtWidgets.QLineEdit)
        for text, value in texts:
            field.setEnabled(True)
            line.setFocus()
            line.selectAll()
            QTest.keyClicks(line, text)
            QTest.keyClick(line, QtCore.Qt.Key_Tab)
            got = field.property("rawValue")
            check("%s: %s takes %s" % (where, name, text), abs(got - value) < 1e-9,
                  (got, line.text()))


def task_area():
    return [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == "Gui::TaskView::TaskView"][0]


def close_panel():
    FreeCADGui.Control.closeDialog()
    # inside this script a closed panel would stay until its end
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    wait(200)


def techdraw():
    doc = FreeCAD.newDocument("Page")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    wait(1000)
    page.ViewObject.doubleClicked()
    wait(1000)

    def opened(where, command, subs, rows):
        FreeCADGui.Selection.clearSelection()
        for sub in subs:
            FreeCADGui.Selection.addSelection(doc.Name, "View", sub)
        wait(200)
        FreeCADGui.runCommand(command, 0)
        wait(500)
        FreeCADGui.Selection.clearSelection()
        if not FreeCADGui.Control.activeDialog():
            check("%s: its panel is open" % where, False)
            return
        type_into(where, task_area(), rows)
        close_panel()

    opened("a new line", "TechDraw_2PointCosmeticLine", ("Vertex0", "Vertex1"), LINE)
    opened("a new circle", "TechDraw_CosmeticCircle", ("Vertex0",), CIRCLE)
    opened("a new centre line", "TechDraw_FaceCenterLine", ("Face0",), CENTRE)
    opened("a geometric hatch", "TechDraw_GeometricHatch", ("Face0",), {"sbWeight": LENGTH})
    opened("a rich text", "TechDraw_RichTextAnnotation", ("",), {"dsbMaxWidth": LENGTH})
    line = view.makeCosmeticLine(V(-3, -2, 0), V(3, 1, 0))
    circle = view.makeCosmeticCircleArc(V(0, 0, 0), 2.0, 0.0, 90.0)
    view.makeCenterLine(["Face0"], 0)
    centre = view.CenterLines[-1].Tag
    doc.recompute()
    wait(1000)

    def edge(tag, getter):
        for i in range(len(view.getVisibleEdges())):
            try:
                found = getattr(view, getter)("Edge%d" % i)
            except Exception:  # an edge of the part, no line of its own
                continue
            if found and found.Tag == tag:
                return ("Edge%d" % i,)
        return ()

    cosmetic = "getCosmeticEdgeBySelection"
    opened("a line that is there", "TechDraw_2PointCosmeticLine", edge(line, cosmetic), LINE)
    opened("a circle that is there", "TechDraw_CosmeticCircle", edge(circle, cosmetic), CIRCLE)
    opened("a centre line that is there", "TechDraw_FaceCenterLine",
           edge(centre, "getCenterLineBySelection"), CENTRE)
    FreeCAD.closeDocument(doc.Name)


def simulation():
    import CommandCreateSimulation

    doc = FreeCAD.newDocument("Moves")
    made = doc.addObject("Assembly::AssemblyObject", "Assembly")
    made.addObject(doc.addObject("Part::Box", "Box"))
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(made)
    wait(500)
    panel = CommandCreateSimulation.TaskAssemblyCreateSimulation()
    FreeCADGui.Control.showDialog(panel)
    wait(500)
    type_into("a simulation", panel.form, TIMES)
    close_panel()
    FreeCADGui.ActiveDocument.resetEdit()
    FreeCAD.closeDocument(doc.Name)


def settings():
    path = os.path.join(SRC, "Mod", "Sketcher", "Gui", "SketcherSettingsDisplay.ui")
    form = FreeCADGui.PySideUic.loadUi(path)
    form.show()
    wait(200)
    type_into("the sketcher's settings", form, {"ZHeight": (("2 mm", 2.0), ("5 nm", 5e-6))})
    form.close()


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", "English")
    general.SetInt("UseLocaleFormatting", 1)
    wait(300)
    timer = QtCore.QTimer(QtWidgets.QApplication.instance())
    timer.timeout.connect(no_questions)
    timer.start(500)
    for scene in (techdraw, simulation, settings):
        try:
            scene()
        except Exception:
            note("FAIL %s | %s" % (scene.__name__, traceback.format_exc().replace("\n", " / ")))


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
