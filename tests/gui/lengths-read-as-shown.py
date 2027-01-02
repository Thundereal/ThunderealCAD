# What the program shows for a length or an angle is read back as the same
# value, whatever the numbers are set to follow and whatever the operating
# system's format is (register 1726). The fields read by the program's setting;
# what they showed was written in the operating system's format, so that a
# field showing 2.25 mm took the same text, typed, as 225 mm.
#
# Claims, for the numbers set as the system's, as the chosen language's
# (English, German, French, Swedish, Persian) and as no language's:
#   - the text a length field shows, typed into it, gives the value it had; the
#     same in the older input field and in a field that was open before the
#     setting changed;
#   - Quantity(UserString), a spreadsheet cell and a formula given that text
#     have the same value;
#   - with a language, the sign shown is that language's;
#   - a panel opened and closed by OK with nothing typed leaves every length
#     and angle what it was. It did not: the field read the text it had
#     written itself, and a pad of 2.25 mm was 2250 m long.
#   - a field open as the setting changes is written anew and no more: a length
#     with more digits than are shown keeps them, a field with a formula its
#     formula, and nobody is told of a change.
# The operating system's language is the run's environment (LC_ALL): see
# CMakeLists.txt, which runs this once for each of several.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VALUES = ((2.25, "mm"), (1234.5, "mm"), (0.001, "mm"), (-3.5, "mm"), (2.25, "deg"))
KINDS = ("Gui::QuantitySpinBox", "Gui::InputField")
SYSTEM, SELECTED, NONE = 0, 1, 2
EXACT = 12.3456789
SETTINGS = [("the system's", SYSTEM, "English")]
SETTINGS += [("the language's", SELECTED, language)
             for language in ("English", "German", "French", "Swedish", "Persian", "German")]
SETTINGS += [("no language's", NONE, "German"), ("the system's", SYSTEM, "German")]
SIGNS = {"English": ".", "German": ",", "French": ",", "Swedish": ","}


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


def follow(setting, language):
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", language)
    general.SetInt("UseLocaleFormatting", setting)
    wait(400)  # the numbers follow a moment later


class Field:
    """A field of one of the two kinds, and its line to type in"""

    def __init__(self, kind, parent, unit):
        self.field = FreeCADGui.UiLoader().createWidget(kind, parent)
        self.line = (self.field if isinstance(self.field, QtWidgets.QLineEdit)
                     else self.field.findChild(QtWidgets.QLineEdit))
        self.field.setProperty("unit", unit)
        self.name = "rawValue" if kind.endswith("SpinBox") else "quantity"

    def put(self, value, unit):
        if self.name == "rawValue":
            self.field.setProperty("rawValue", value)
        else:
            self.field.setProperty("quantity", FreeCAD.Units.Quantity("%r %s" % (value, unit)))

    def value(self):
        value = self.field.property(self.name)
        return getattr(value, "Value", value)

    def type_again(self):
        """Clears the line and types what it showed; the text"""
        text = self.line.text()
        self.line.setFocus()
        self.line.selectAll()
        QTest.keyClicks(self.line, text)
        return text


def same(a, b):
    return isinstance(a, float) and abs(a - b) < 1e-9


def through_readers(doc, text, value, unit):
    """What others make of the text: {reader: value}, those that differ"""
    wrong = {}
    got = FreeCAD.Units.Quantity(text).Value
    if not same(got, value):
        wrong["Quantity"] = got
    doc.Sheet.set("A1", "=" + text)
    doc.Holder.setExpression("Length" if unit == "mm" else "Angle", text)
    doc.recompute()
    for name, got in (("cell", doc.Sheet.get("A1")),
                      ("formula", doc.Holder.Length if unit == "mm" else doc.Holder.Angle)):
        got = getattr(got, "Value", got)
        if not same(got, value):
            wrong[name] = got
    return wrong


def part(doc):
    """A pad with a length, an offset, an angle and a length along another side"""
    import Part

    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 5))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Type = "TwoLengths"
    pad.Length = 12.25
    pad.Length2 = 1234.5
    pad.TaperAngle = -3.5
    pad.TaperAngle2 = 0.25
    doc.recompute()
    return pad


def sizes(pad):
    """Every length and angle of it, by name"""
    found = {name: getattr(pad, name) for name in pad.PropertiesList}
    return {name: value.Value for name, value in found.items()
            if isinstance(value, FreeCAD.Units.Quantity)}


def box_closer():
    """Closes a message box that comes up, as the run would wait at it for ever"""
    def close():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            note("INFO a message box: " + box.text())
            box.reject()

    timer = QtCore.QTimer()
    timer.timeout.connect(close)
    timer.start(200)
    return timer


def panel_ok(pad):
    """Opens its panel and presses OK, nothing typed; whether both came about"""
    if FreeCADGui.ActiveDocument.getInEdit() is None:
        FreeCADGui.ActiveDocument.setEdit(pad.Name)
        wait(300)
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(QtWidgets.QDialogButtonBox.Ok)
        if box.isVisible() and button:
            button.click()
            wait(300)
            break
    done = FreeCADGui.ActiveDocument.getInEdit() is None
    if not done:
        FreeCADGui.ActiveDocument.resetEdit()
    return done


def open_field(doc, kind, formula):
    """A field bound to a length, open as the setting changes"""
    box = doc.addObject("Part::Box", "Bound")
    box.Length = EXACT
    if formula:
        box.setExpression("Length", formula)
    doc.recompute()
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    field = Field(kind, dialog, "mm")
    FreeCADGui.ExpressionBinding(field.field).bind(box, "Length")
    QtWidgets.QVBoxLayout(dialog).addWidget(field.field)
    dialog.show()
    field.put(box.Length.Value, "mm")
    wait(100)
    before = (field.value(), dict(box.ExpressionEngine).get("Length"))
    heard = []
    field.field.valueChanged.connect(lambda *args: heard.append(args))
    text = field.line.text()
    follow(SELECTED, "German")
    what = "%s, %s, the setting changed" % (kind, formula or "a length")
    after = (field.value(), dict(box.ExpressionEngine).get("Length"))
    check("%s: its value and formula stay" % what, after == before, "%s, %s" % (before, after))
    check("%s: nobody is told of a change" % what, not heard, heard)
    if not formula:
        check("%s: written anew" % what, "," in field.line.text(),
              "%s, %s" % (text, field.line.text()))
    dialog.close()
    follow(SELECTED, "English")


def open_panel(doc, pad):
    """More digits than are shown, in a pad's panel open as the setting changes"""
    length = pad.Length
    pad.Length = EXACT
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(pad.Name)
    wait(300)
    follow(SELECTED, "German")
    panel_ok(pad)
    # the panel writes six decimals, whatever the setting
    check("a pad's panel open as the setting changes: its length after OK",
          abs(pad.Length.Value - EXACT) < 1e-6, pad.Length.Value)
    follow(SELECTED, "English")
    pad.Length = length
    doc.recompute()


def run():
    units = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units")
    units.SetInt("Decimals", 4)
    FreeCAD.Units.setSchema(0)
    doc = FreeCAD.newDocument("Numbers")
    doc.addObject("Spreadsheet::Sheet", "Sheet")
    holder = doc.addObject("App::FeaturePython", "Holder")
    holder.addProperty("App::PropertyDistance", "Length")
    holder.addProperty("App::PropertyAngle", "Angle")
    note("INFO the system's format: %s, %s" % (QtCore.QLocale.system().name(),
                                                QtCore.QLocale.system().decimalPoint()))

    closer = box_closer()
    doc.addObject("Part::Box", "Box")
    pad = part(doc)
    before = sizes(pad)
    volume = pad.Shape.Volume
    note("INFO the pad: %s" % before)

    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    open_ones = [(kind, Field(kind, dialog, "mm")) for kind in KINDS]
    for _, field in open_ones:
        layout.addWidget(field.field)
        field.put(2.25, "mm")
    dialog.show()
    dialog.activateWindow()

    follow(SELECTED, "English")
    for kind in KINDS:
        for formula in (None, "1.5 mm + 2.25 mm", "Box.Height / 3"):
            open_field(doc, kind, formula)
    open_panel(doc, pad)

    for title, setting, language in SETTINGS:
        follow(setting, language)
        where = "%s (%s)" % (title, language)
        for kind, field in open_ones:
            text = field.type_again()
            check("%s, open before in %s: %s" % (where, kind, text),
                  same(field.value(), 2.25), field.value())
        # with nothing typed
        check("%s: a pad's panel opened and closed by OK" % where, panel_ok(pad))
        doc.recompute()
        after = sizes(pad)
        check("%s: nothing typed in it, every size what it was" % where,
              all(same(after[name], value) for name, value in before.items())
              and abs(pad.Shape.Volume - volume) < 1e-6 * volume,
              {name: after[name] for name in before if not same(after[name], before[name])})
        for name, value in before.items():
            setattr(pad, name, value)
        doc.recompute()
        # as in a panel opened after the setting changed
        later = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        box = QtWidgets.QVBoxLayout(later)
        fields = {}
        for kind in KINDS:
            for unit in ("mm", "deg"):
                fields[kind, unit] = Field(kind, later, unit)
                box.addWidget(fields[kind, unit].field)
        later.show()
        later.activateWindow()
        for value, unit in VALUES:
            for kind in KINDS:
                field = fields[kind, unit]
                field.put(value, unit)
                text = field.type_again()
                check("%s, %s: %s" % (where, kind, text), same(field.value(), value),
                      "%r, read %r" % (value, field.value()))
            text = FreeCAD.Units.Quantity("%r %s" % (value, unit)).UserString
            wrong = through_readers(doc, text, value, unit)
            check("%s, UserString %s by the other readers" % (where, text), not wrong, wrong)
            if setting == SELECTED and language in SIGNS:
                check("%s: the sign is the language's" % where, SIGNS[language] in text, text)
        later.close()
    dialog.close()
    closer.stop()


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
