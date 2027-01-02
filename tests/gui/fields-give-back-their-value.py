# A field nobody typed in gives back the value it was given (register 1732). It was
# read back from the digits shown, two by default: a fillet of 1.2345678 mm was
# 1.23 mm after its panel was opened and OK pressed.
#
# Claims:
#   - a length field and the older one have the value they are given, tell no
#     other one, and keep it through being shown, entered, left, and written with
#     other decimals or in another unit;
#   - typed, they have the number typed, also where it reads as the one shown;
#   - an arrow key goes on from the number shown, as before;
#   - bound to a property, OK writes the whole value;
#   - eight panels, opened and OK pressed: no value is changed, nor while open;
#   - the preferences, opened and OK pressed: the stored values stay.

import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LENGTH, OLDER = "Gui::QuantitySpinBox", "Gui::InputField"
EXACT = 1.2345678


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def fields():
    for kind in (LENGTH, OLDER):
        dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        layout = QtWidgets.QVBoxLayout(dialog)
        other = QtWidgets.QLineEdit(dialog)
        layout.addWidget(other)
        field = FreeCADGui.UiLoader().createWidget(kind, dialog)
        layout.addWidget(field)
        line = field if kind == OLDER else field.findChild(QtWidgets.QLineEdit)
        name = "quantity" if kind == OLDER else "value"
        heard = []
        field.setProperty("unit", "mm")
        field.valueChanged.connect(lambda v: heard.append(getattr(v, "Value", v)))

        def value():
            return field.property(name).Value

        def has(what, expected=EXACT):
            check("%s: %s" % (kind, what), value() == expected, value())

        field.setProperty(name, FreeCAD.Units.Quantity(EXACT, FreeCAD.Units.Length))
        has("the value it was given")
        check("%s: it tells no other" % kind, set(heard) <= {EXACT}, heard)
        check("%s: it shows two decimals" % kind, line.text().startswith("1.23 "), line.text())
        dialog.show()
        dialog.activateWindow()
        wait(100)
        has("shown")
        line.setFocus()
        wait(20)
        other.setFocus()
        wait(20)
        has("entered and left")
        line.setFocus()
        QTest.keyClick(field, Qt.Key_Return)
        has("Enter")
        if kind == LENGTH:
            field.setProperty("decimals", 4)
            has("four decimals shown")
            field.setProperty("decimals", 2)
            has("and two again")
            field.setProperty("displayUnit", "in")
            has("shown in inches")
            field.setProperty("displayUnit", "mm")
            has("and in millimetres")
        check("%s: nobody was told another value" % kind, set(heard) <= {EXACT}, heard)
        line.setFocus()
        QTest.keyClick(field, Qt.Key_Up)
        has("an arrow key goes on from the number shown", 2.23)
        field.setProperty(name, FreeCAD.Units.Quantity(EXACT, FreeCAD.Units.Length))
        line.selectAll()
        QTest.keyClicks(line, "1.23")
        other.setFocus()
        has("typed as it was shown, it is the number typed", 1.23)
        dialog.close()


def bound():
    doc = FreeCAD.newDocument("Bound")
    for kind in (LENGTH, OLDER):
        box = doc.addObject("Part::Box", "Box")
        box.Length = EXACT
        field = FreeCADGui.UiLoader().createWidget(kind)
        binding = FreeCADGui.ExpressionBinding(field)
        binding.bind(box, "Length")
        name = "quantity" if kind == OLDER else "value"
        field.setProperty(name, FreeCAD.Units.Quantity(EXACT, FreeCAD.Units.Length))
        binding.apply("App.getDocument('%s').getObject('%s').Length" % (doc.Name, box.Name))
        doc.recompute()
        check("%s, bound: the whole value is written" % kind, box.Length.Value == EXACT,
              box.Length.Value)
        field.deleteLater()
    FreeCAD.closeDocument(doc.Name)


def things(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    for a, b in (((0, 0), (30, 0)), ((30, 0), (30, 30)), ((30, 30), (0, 30)), ((0, 30), (0, 0))):
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(*a, 0), FreeCAD.Vector(*b, 0)))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10 + EXACT
    doc.recompute()
    yield pad, "Length"
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (pad, ["Edge3"])
    fillet.Radius = EXACT
    doc.recompute()
    yield fillet, "Radius"
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length = 10 + EXACT
    yield block, "Length"
    box = doc.addObject("Part::Box", "Box")
    box.Length = 10 + EXACT
    yield box, "Length"
    offset = doc.addObject("Part::Offset", "Offset")
    offset.Source = box
    offset.Value = EXACT
    yield offset, "Value"
    face = doc.addObject("Part::Feature", "Face")
    face.Shape = Part.Face(Part.Wire(Part.makeCircle(3)))
    extrusion = doc.addObject("Part::Extrusion", "Extrusion")
    extrusion.Base = face
    extrusion.DirMode = "Custom"
    extrusion.Dir = FreeCAD.Vector(0, 0, 1)
    extrusion.LengthFwd = 10 + EXACT
    yield extrusion, "LengthFwd"
    chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
    chamfer.Base = (pad, ["Edge6"])
    chamfer.Size = EXACT
    yield chamfer, "Size"
    try:
        import ObjectsFem
    except ImportError:
        note("INFO no FEM here")
        return
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    force = ObjectsFem.makeConstraintForce(doc, "Force")
    analysis.addObject(force)
    force.References = [(box, "Face1")]
    force.Force = "%r N" % EXACT
    yield force, "Force"


def number(obj, name):
    value = getattr(obj, name)
    return getattr(value, "Value", value)


def panels():
    doc = FreeCAD.newDocument("Panels")
    for obj, name in things(doc):
        doc.recompute()
        was = number(obj, name)
        FreeCADGui.ActiveDocument.setEdit(obj.Name)
        wait(500)
        where = "the panel of %s" % obj.Name
        check("%s: open, the value is as it was" % where, number(obj, name) == was,
              (was, number(obj, name)))
        pressed = False
        for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
            ok = box.button(QtWidgets.QDialogButtonBox.Ok)
            if box.isVisible() and ok:
                ok.click()
                pressed = True
                break
        wait(400)
        if FreeCADGui.ActiveDocument.getInEdit():
            FreeCADGui.ActiveDocument.resetEdit()
        check("%s: OK, the value is as it was" % where,
              pressed and number(obj, name) == was, (pressed, was, number(obj, name)))
    FreeCAD.closeDocument(doc.Name)


def preferences():
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    view.SetFloat("PickRadius", 5.4321)
    steps = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Gui/Gizmos")
    steps.SetFloat("LinearDragStep", EXACT)
    pressed = []

    def press():
        for dialog in QtWidgets.QApplication.topLevelWidgets():
            if dialog.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" \
                    and dialog.isVisible():
                pressed.append(dialog)
                dialog.findChild(QtWidgets.QDialogButtonBox).button(
                    QtWidgets.QDialogButtonBox.Ok).click()
                return
        QtCore.QTimer.singleShot(200, press)

    QtCore.QTimer.singleShot(1000, press)
    FreeCADGui.showPreferences("Display", 0)
    wait(200)
    check("the preferences: a stored length stays as it is",
          pressed and steps.GetFloat("LinearDragStep") == EXACT, steps.GetFloat("LinearDragStep"))
    check("the preferences: a stored number stays as it is",
          pressed and view.GetFloat("PickRadius") == 5.4321, view.GetFloat("PickRadius"))


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", "English")
    general.SetInt("UseLocaleFormatting", 1)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units").SetInt("Decimals", 2)
    wait(400)
    for part in (fields, bound, panels, preferences):
        try:
            part()
        except Exception:
            note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))


def main():
    run()
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
