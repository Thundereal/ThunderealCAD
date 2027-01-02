# A number field that has no unit of its own takes the unit of the property it is
# bound to (register 1743). The Pad's Length shows 15.00 with no unit, and refused
# "10 mm"; before register 1727 it took "2 in" for 2 mm without a word.
#
# The panels of PartDesign, Part, FEM and TechDraw are opened one after the other.
# No bound field's own unit may be empty while its property has one; one that is found
# is listed, and typed into: 1 cm or 1 rad is that value in the property's unit. The
# fields that are bound to nothing and have no unit are listed by name only.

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
V = FreeCAD.Vector
TYPED = (
    (FreeCAD.Units.Length, ("1 cm", 10.0)),
    (FreeCAD.Units.Angle, ("1 rad", FreeCAD.Units.Quantity("1 rad").Value)),
)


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


def square(body, name, x, size):
    sketch = body.newObject("Sketcher::SketchObject", name)
    corners = [V(x, 0, 0), V(x + size, 0, 0), V(x + size, size, 0), V(x, size, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    return sketch


def partdesign(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Pad", "Pad")
    base.Profile = square(body, "Sketch", 20, 20)
    base.Length = 15
    doc.recompute()
    yield base
    axis = (body.Origin.OriginFeatures[1], [""])
    for kind in ("Pocket", "Hole", "Revolution", "Groove", "AdditiveHelix"):
        feature = body.newObject("PartDesign::" + kind, kind)
        feature.Profile = square(body, "Of" + kind, 25, 3)
        if hasattr(feature, "ReferenceAxis"):
            feature.ReferenceAxis = axis
        yield feature
    for kind, element in (
        ("Fillet", "Edge1"),
        ("Chamfer", "Edge1"),
        ("Draft", "Face1"),
        ("Thickness", "Face6"),
    ):
        feature = body.newObject("PartDesign::" + kind, kind)
        feature.Base = (base, [element])
        yield feature
    for kind in ("LinearPattern", "PolarPattern"):
        feature = body.newObject("PartDesign::" + kind, kind)
        feature.Originals = [base]
        if kind == "LinearPattern":
            feature.Direction = axis
        else:
            feature.Axis = axis
        yield feature
    for kind in ("Box", "Cylinder", "Sphere", "Cone", "Ellipsoid", "Torus", "Prism", "Wedge"):
        yield body.newObject("PartDesign::Additive" + kind, kind)
    for kind in ("Plane", "Line", "Point", "CoordinateSystem"):
        yield body.newObject("PartDesign::" + kind, "Datum" + kind)


def part(doc):
    for kind in ("Box", "Cylinder", "Sphere", "Cone", "Torus", "Ellipsoid", "Prism", "Wedge",
                 "Helix", "Spiral", "Plane", "RegularPolygon"):
        yield doc.addObject("Part::" + kind, kind)
    box = doc.getObject("Box")
    doc.recompute()
    for kind in ("Offset", "Thickness"):
        feature = doc.addObject("Part::" + kind, kind)
        if kind == "Offset":
            feature.Source = box
        else:
            feature.Faces = (box, ["Face6"])
        yield feature
    face = doc.addObject("Part::Feature", "Face")
    face.Shape = Part.Face(Part.Wire(Part.makeCircle(3, V(10, 0, 0))))
    for kind in ("Extrusion", "Revolution"):
        feature = doc.addObject("Part::" + kind, kind)
        setattr(feature, "Base" if kind == "Extrusion" else "Source", face)
        yield feature


def fem(doc):
    import ObjectsFem

    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    for kind in ("Force", "Pressure", "Displacement", "Contact", "Temperature", "Heatflux",
                 "Gear", "Pulley", "Bearing", "RigidBody", "Spring", "Transform",
                 "BodyHeatSource", "Centrif", "CurrentDensity", "ElectricChargeDensity",
                 "Electromagnetic", "FlowVelocity", "InitialFlowVelocity", "InitialPressure",
                 "InitialTemperature", "Magnetization", "Tie"):
        make = getattr(ObjectsFem, "makeConstraint" + kind)
        constraint = make(doc, kind)
        analysis.addObject(constraint)
        if hasattr(constraint, "References"):
            constraint.References = [(box, "Face1")] + [(box, "Face2")] * (kind == "Contact")
        yield constraint
    for kind in ("Fluid1D", "Geometry1D", "Geometry2D", "Rotation1D"):
        element = getattr(ObjectsFem, "makeElement" + kind)(doc)
        analysis.addObject(element)
        yield element
    mesh = ObjectsFem.makeMeshGmsh(doc, "Mesh")
    mesh.Shape = box
    analysis.addObject(mesh)
    yield mesh
    for kind in ("BoundaryLayer", "Region", "Distance", "Manipulate", "Advanced", "Shape",
                 "TransfiniteCurve", "TransfiniteSurface", "TransfiniteVolume"):
        yield getattr(ObjectsFem, "makeMesh" + kind)(doc, mesh)
    netgen = ObjectsFem.makeMeshNetgen(doc, "Netgen")
    netgen.Shape = box
    analysis.addObject(netgen)
    yield netgen


def techdraw(doc):
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    wait(500)
    for kind in ("Part", "Detail", "Balloon", "Annotation", "Symbol"):
        other = doc.addObject("TechDraw::DrawView" + kind, kind)
        page.addView(other)
        if kind == "Detail":
            other.BaseView = view
        if hasattr(other, "SourceView"):
            other.SourceView = view
        if kind == "Part":
            other.Source = [box]
        doc.recompute()
        yield other


def fields():
    return [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QAbstractSpinBox)
        if w.property("binding") is not None and not w.property("unit")
    ]


def one_panel(where, obj):
    """The bound fields of the panel without a unit of their own"""
    found = bare = 0
    for field in fields():
        name = field.objectName()
        binding = field.property("binding")
        if not binding:
            note("INFO %s: %s%s has no unit and is bound to nothing"
                 % (where, name or "?", "" if field.isVisible() else ", hidden,"))
            bare += 1
            continue
        value = obj.evalExpression(binding)
        unit = getattr(value, "Unit", FreeCAD.Units.Unit())
        if unit == FreeCAD.Units.Unit():
            continue
        found += 1
        can = field.isVisible() and field.isEnabled() and not field.isReadOnly()
        note("INFO %s: %s is bound to %s, %s%s"
             % (where, name, binding, unit, "" if can else ", not to be typed into now"))
        if not can:
            continue
        text, expected = next((t for u, t in TYPED if u == unit), (None, None))
        if text is None:
            text = FreeCAD.Units.Quantity(3, unit).UserString
            expected = FreeCAD.Units.Quantity(text).Value
        line = field.findChild(QtWidgets.QLineEdit)
        line.setFocus()
        line.selectAll()
        QTest.keyClicks(line, text)
        QTest.keyClick(line, Qt.Key_Tab)
        wait(50)
        got = field.property("rawValue")
        check("%s: %s takes %s" % (where, name, text), abs(got - expected) < 1e-6,
              (line.text(), got))
    return found, bare


def both_kinds():
    """Either field without a unit, bound to a length and to a plain number"""
    doc = FreeCAD.newDocument("Kinds")
    obj = doc.addObject("App::FeaturePython", "Kinds")
    obj.addProperty("App::PropertyLength", "Size")
    obj.addProperty("App::PropertyFloat", "Count")
    for kind, value in (("Gui::QuantitySpinBox", "rawValue"), ("Gui::InputField", "quantity")):
        for prop, rows in (
            ("Size", (("4", 4), ("2 in", 50.8), ("10 mm + 5 mm", 15), ("3 kg", None))),
            ("Count", (("4", 4), ("3 mm", None), ("3 kg", None))),
        ):
            dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
            layout = QtWidgets.QVBoxLayout(dialog)
            field = FreeCADGui.UiLoader().createWidget(kind, dialog)
            layout.addWidget(field)
            other = QtWidgets.QLineEdit(dialog)
            layout.addWidget(other)
            FreeCADGui.ExpressionBinding(field).bind(obj, prop)
            line = field if kind.endswith("InputField") else field.findChild(QtWidgets.QLineEdit)
            dialog.show()
            dialog.activateWindow()
            wait(100)
            got = None
            for text, expected in rows:
                before = got
                line.setFocus()
                line.selectAll()
                QTest.keyClicks(line, text)
                other.setFocus()  # a Tab may go to the list of completions
                wait(50)
                got = field.property(value)
                got = getattr(got, "Value", got)
                says = [h.text() for h in dialog.findChildren(QtWidgets.QLabel, "FieldHint")
                        if h.isVisible()]
                check("%s, %s: %s is %s" % (kind, prop, text, expected or "refused"),
                      abs(got - (before if expected is None else expected)) < 1e-9
                      and bool(says) == (expected is None), (got, says))
            dialog.close()
    FreeCAD.closeDocument(doc.Name)


def pad_and_pocket_show_it():
    """The lengths and offsets of their panel, with the unit of the unit system"""
    names = ("startOffsetEdit", "lengthEdit", "offsetEdit", "lengthEdit2", "offsetEdit2")
    props = ("StartOffset", "Length", "Offset", "Length2", "Offset2")
    units = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
    old = units.GetInt("UserSchema", 0)
    for schema in (0, 3):  # mm and decimal inches
        # a new document takes it from here
        units.SetInt("UserSchema", schema)
        FreeCAD.Units.setSchema(schema)
        doc = FreeCAD.newDocument("Shown")
        body = doc.addObject("PartDesign::Body", "Body")
        for kind in ("Pad", "Pocket"):
            feature = body.newObject("PartDesign::" + kind, kind)
            feature.Profile = square(body, "Of" + kind, 0, 30 if kind == "Pad" else 9)
            for i, prop in enumerate(props):
                setattr(feature, prop, (1 + i) * 25.4)
            doc.recompute()
            FreeCADGui.ActiveDocument.setEdit(kind)
            wait(300)
            for name, prop in zip(names, props):
                field = FreeCADGui.getMainWindow().findChild(QtWidgets.QAbstractSpinBox, name)
                text = field.findChild(QtWidgets.QLineEdit).text()
                expected = getattr(feature, prop).UserString
                check("%s, %s: the unit is shown, unit system %d" % (kind, prop, schema),
                      text == expected and not expected[-1].isdigit(), (text, expected))
            FreeCADGui.ActiveDocument.resetEdit()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        FreeCAD.closeDocument(doc.Name)
    units.SetInt("UserSchema", old)
    FreeCAD.Units.setSchema(old)


def no_questions():
    """A message box would hold the run: its text is told, and it is closed"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        note("INFO a box came: %s" % (getattr(box, "text", box.windowTitle)(),))
        box.close()


def run():
    timer = QtCore.QTimer(QtWidgets.QApplication.instance())
    timer.timeout.connect(no_questions)
    timer.start(500)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", "English")
    general.SetInt("UseLocaleFormatting", 1)
    wait(300)
    both_kinds()
    pad_and_pocket_show_it()
    opened = found = bare = 0
    for scene in (partdesign, part, fem, techdraw):
        doc = FreeCAD.newDocument(scene.__name__)
        try:
            for obj in scene(doc):
                where = "%s, %s" % (scene.__name__, obj.Name)
                try:
                    doc.recompute()
                    FreeCADGui.ActiveDocument.setEdit(obj.Name)
                    wait(200)
                    if not FreeCADGui.Control.activeDialog():
                        note("INFO %s: no panel" % where)
                        continue
                    opened += 1
                    more = one_panel(where, obj)
                    found += more[0]
                    bare += more[1]
                except Exception as e:
                    note("INFO %s: not looked at: %r" % (where, e))
                finally:
                    FreeCADGui.ActiveDocument.resetEdit()
                    FreeCADGui.Control.closeDialog()
                    # inside this script a closed panel would stay until its end
                    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                    wait(50)
        except Exception:
            where = scene.__name__
            note("FAIL %s | %s" % (where, traceback.format_exc().replace("\n", " / ")))
        FreeCAD.closeDocument(doc.Name)
    note("INFO %d panels, %d such fields, %d bound to nothing" % (opened, found, bare))
    check("the panels were opened", opened > 70, opened)
    check("no bound field is left without its unit", found == 0, found)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
