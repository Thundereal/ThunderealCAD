# A field takes the one decimal sign that is set and refuses what it cannot
# read, instead of taking another number for it (register 1727). With English
# numbers 1,5 was 15, 1,500 was 1500 and "1 500" was 1, each without a word;
# with German ones 1.5 was 15.
#
# Claims, for a length field, the older field, a plain number field and a whole
# number field, with the numbers as English and as German:
#   - nothing is refused while it is typed; on Enter and on leaving a text that
#     is not read stays as it was typed, the field has its old value, and a
#     sentence under it says what to write, with the number that was meant;
#   - typing on takes the sentence away, a right text is taken;
#   - a message of a change never brings a number nobody meant, but for units on
#     the way ("m" before "mm") and digits as they come;
#   - "1 500", "min(1, 5)", "abc", a wrong unit and a number out of range the same
#     in a length field;
#   - the arrow keys write no thousands sign;
#   - OK of a dialog and of a task panel does nothing with such a field, and the
#     keyboard goes there; Cancel works, and what was typed is gone;
#   - a row of the property view the same, with Escape and another row chosen;
#   - a text set by a script is read as before.

import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LENGTH, OLDER, PLAIN, WHOLE = KINDS = (
    "Gui::QuantitySpinBox", "Gui::InputField", "Gui::DoubleSpinBox", "QSpinBox")
OLD = 7.0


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


def follow(language):
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", language)
    general.SetInt("UseLocaleFormatting", 1)
    wait(400)  # the numbers follow a moment later


class Field:
    def __init__(self, kind, parent):
        self.kind = kind
        self.field = FreeCADGui.UiLoader().createWidget(kind, parent)
        self.line = (self.field if isinstance(self.field, QtWidgets.QLineEdit)
                     else self.field.findChild(QtWidgets.QLineEdit))
        if kind in (LENGTH, OLDER):
            self.field.setProperty("unit", "mm")
        self.field.setProperty("maximum", 100000)
        self.heard = []
        self.field.valueChanged.connect(lambda v: self.heard.append(getattr(v, "Value", v)))

    def put(self, value):
        if self.kind == OLDER:
            self.field.setProperty("quantity", FreeCAD.Units.Quantity("%r mm" % value))
        elif self.kind == WHOLE:
            self.field.setValue(int(value))
        else:
            self.field.setProperty("rawValue" if self.kind == LENGTH else "value", value)
        self.heard.clear()

    def value(self):
        name = {OLDER: "quantity", LENGTH: "rawValue"}.get(self.kind, "value")
        value = self.field.property(name)
        return float(getattr(value, "Value", value))

    def type(self, text):
        self.line.setFocus()
        self.line.selectAll()
        QTest.keyClicks(self.line, text)

    def enter(self):
        QTest.keyClick(self.field, Qt.Key_Return)


def hints(window):
    return [label for label in window.findChildren(QtWidgets.QLabel, "FieldHint")
            if label.isVisible()]


def refused(window, field, text, meant, where):
    """After Enter or leaving: the text stands, the value is the old one, the hint"""
    said = [h.text() for h in hints(window)]
    check("%s: the text stays" % where, field.line.text() == text, field.line.text())
    check("%s: the value is the old one" % where, field.value() == OLD, field.value())
    check("%s: one sentence says what to write" % where,
          len(said) == 1 and meant in said[0], said)


def one_field(language, kind, rows):
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    other = QtWidgets.QLineEdit(dialog)
    layout.addWidget(other)
    field = Field(kind, dialog)
    layout.addWidget(field.field)
    layout.addStretch()
    dialog.resize(400, 200)
    dialog.show()
    dialog.activateWindow()
    wait(100)
    for text, meant, way in rows:
        where = "%s, %s, %s" % (language, kind, text)
        for leave in (False, True):
            how = where + (", left" if leave else ", Enter")
            field.put(OLD)
            field.type(text)
            check("%s: nothing said while typed" % how, not hints(dialog), hints(dialog))
            check("%s: it stands as it is typed" % how, field.line.text() == text,
                  field.line.text())
            if leave:
                other.setFocus()
            else:
                field.enter()
            wait(20)
            refused(dialog, field, text, meant, how)
            check("%s: no number nobody meant" % how,
                  all(v in way or v == OLD for v in field.heard), field.heard)
            field.line.setFocus()
            QTest.keyClick(field.line, Qt.Key_Backspace)
            check("%s: typed on, nothing said" % how, not hints(dialog))
            field.type("12")
            field.enter()
            check("%s: a right one is taken" % how, field.value() == 12.0 and not hints(dialog),
                  field.value())
            other.setFocus()
    dialog.close()


def rows(kind, own, other):
    both = [("1%s5" % other, "1%s5" % own, {1.0}),
            ("0%s5" % other, "0%s5" % own, {0.0}),
            ("1%s500" % other, "1500", {1.0})]
    if kind == WHOLE:
        return [("1%s5" % other, "whole", {1.0}), ("1%s5" % own, "whole", {1.0}),
                ("1%s500" % other, "1500", {1.0}), ("abc", "whole", set()),
                ("500000", "100000", {5.0, 50.0, 500.0, 5000.0, 50000.0})]
    both.append(("1%s234%s5" % (other, own), "1234%s5" % own, {1.0}))
    # units on the way: "m" and "mi" are a metre and a mile before they are "min("
    both += [("min(1, 5)", "7%s00" % own, {1000.0, 1609344.0}),
             ("abc", "7%s00" % own, set()),
             ("500000", "At most 100", {5.0, 50.0, 500.0, 5000.0, 50000.0})]
    if kind != PLAIN:  # Qt's own field takes no space at all
        both.append(("1 500", "1500", {1.0}))
        both.append(("1%s5 kg" % own, "7%s00 mm" % own, {1.0, 1.5}))
    return both


def steps(language, own):
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    for kind in (LENGTH, OLDER, PLAIN):
        field = Field(kind, dialog)
        layout.addWidget(field.field)
        dialog.show()
        field.put(2345.5)
        field.line.setFocus()
        QTest.keyClick(field.field, Qt.Key_Up)
        check("%s, %s: an arrow key writes no thousands sign" % (language, kind),
              field.line.text().startswith("2346%s5" % own) and field.value() == 2346.5,
              field.line.text())
    for kind, name in ((LENGTH, "value"), (OLDER, "quantity")):
        field = FreeCADGui.UiLoader().createWidget(kind, dialog)
        layout.addWidget(field)
        field.show()
        line = field if kind == OLDER else field.findChild(QtWidgets.QLineEdit)
        field.setProperty(name, FreeCAD.Units.Quantity(45, FreeCAD.Units.Angle))
        shown = line.text()
        line.setFocus()
        QTest.keyClick(field, Qt.Key_Up)
        check("%s, %s: an arrow key writes an angle as the field does" % (language, kind),
              line.text() == shown.replace("45", "46"), (shown, line.text()))
    dialog.close()


def one_sentence_at_a_time():
    """Two refused fields: the one with the keyboard speaks, and covers no field"""
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(QtWidgets.QLabel("Above", dialog))
    fields = []
    for kind in KINDS:
        fields.append(Field(kind, dialog))
        layout.addWidget(fields[-1].field)
    dialog.resize(400, 200)
    dialog.show()
    dialog.activateWindow()
    wait(100)
    for field, after in zip(fields, fields[1:]):
        field.type("1,5")
        after.line.setFocus()
        wait(20)
        said = hints(dialog)
        check("%s left: one sentence" % field.kind, len(said) == 1, [h.text() for h in said])
        check("%s left: the next field is not covered" % field.kind,
              said and not said[0].geometry().intersects(after.field.geometry()),
              said and (said[0].geometry(), after.field.geometry()))
    fields[0].line.setFocus()
    wait(20)
    check("back in the first: its sentence", [h.y() > fields[0].field.y() for h in hints(dialog)]
          == [True], [h.geometry() for h in hints(dialog)])
    dialog.close()


def a_dialog(kind, other):
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    field = Field(kind, dialog)
    layout.addWidget(field.field)
    second = QtWidgets.QLineEdit(dialog)
    layout.addWidget(second)
    box = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel, dialog)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout.addWidget(box)
    for how in ("OK", "Enter in another field"):
        dialog.show()
        dialog.activateWindow()
        wait(100)
        field.put(OLD)
        field.type("1%s5" % other)
        if how == "OK":
            QTest.mouseClick(box.button(QtWidgets.QDialogButtonBox.Ok), Qt.LeftButton)
        else:
            second.setFocus()
            QTest.keyClick(second, Qt.Key_Return)
        wait(50)
        check("a dialog, %s, %s: it stays" % (kind, how), dialog.isVisible())
        check("a dialog, %s, %s: the keyboard is in the field" % (kind, how),
              field.field.hasFocus() or field.line.hasFocus())
        check("a dialog, %s, %s: the sentence is there" % (kind, how), len(hints(dialog)) == 1)
        said = hints(dialog)
        QTest.mouseClick(box.button(QtWidgets.QDialogButtonBox.Cancel), Qt.LeftButton)
        # it is among those the dialog hides, one after the other
        check("a dialog, %s: the sentence outlives the closing" % kind,
              all(shiboken6.isValid(label) for label in said))
        wait(50)
        check("a dialog, %s: Cancel closes it" % kind, not dialog.isVisible())
        check("a dialog, %s: its value is the old one" % kind, field.value() == OLD, field.value())
        dialog.reject()


def plain_buttons():
    """A dialog whose OK stands in no button box, and a wizard"""
    for how in ("default", "close, default", "marked", "neither"):
        dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        layout = QtWidgets.QVBoxLayout(dialog)
        field = Field(LENGTH, dialog)
        field.field.setAccessibleDescription("The width")
        layout.addWidget(field.field)
        ok = QtWidgets.QPushButton("Close" if "close" in how else "Go on", dialog)
        ok.setAutoDefault(False)
        ok.setDefault("default" in how)
        ok.setProperty("keepsFields", how == "marked")
        ok.clicked.connect(dialog.accept)
        layout.addWidget(ok)
        dialog.show()
        dialog.activateWindow()
        wait(100)
        field.put(OLD)
        field.type("1,5")
        QTest.mouseClick(ok, Qt.LeftButton)
        wait(50)
        stays = how in ("default", "marked")
        check("a plain button, %s: the dialog %s" % (how, "stays" if stays else "closes"),
              dialog.isVisible() == stays)
        if stays:
            check("%s: the sentence is the field's description" % how,
                  "1.5" in field.field.accessibleDescription(),
                  field.field.accessibleDescription())
            field.type("2")
        check("%s: the field has its own description again" % how,
              field.field.accessibleDescription() == "The width",
              field.field.accessibleDescription())
        dialog.close()
    wizard = QtWidgets.QWizard(FreeCADGui.getMainWindow())
    fields = []
    for title in ("One", "Two"):
        page = QtWidgets.QWizardPage(wizard)
        page.setTitle(title)
        layout = QtWidgets.QVBoxLayout(page)
        fields.append(Field(LENGTH, page))
        layout.addWidget(fields[-1].field)
        wizard.addPage(page)
    wizard.show()
    wizard.activateWindow()
    wait(200)
    for number, which in ((0, QtWidgets.QWizard.NextButton), (1, QtWidgets.QWizard.FinishButton)):
        fields[number].type("1,5")
        QTest.mouseClick(wizard.button(which), Qt.LeftButton)
        wait(50)
        check("a wizard's page %d: it stays" % (number + 1),
              wizard.isVisible() and wizard.currentPage() is not None
              and fields[number].field.isVisible())
        fields[number].type("2")
        QTest.mouseClick(wizard.button(which), Qt.LeftButton)
        wait(50)
        check("a wizard's page %d: mended, it goes on" % (number + 1),
              not fields[number].field.isVisible())
    wizard.close()


def other_buttons():
    """Of a dialog's plain buttons only its default one holds, not the one that
    became it by taking the keyboard"""
    for name, holds in (("OK", True), ("Browse", False), ("Abbrechen", False)):
        for how in ("the mouse", "Space"):
            dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
            layout = QtWidgets.QVBoxLayout(dialog)
            field = Field(LENGTH, dialog)
            layout.addWidget(field.field)
            buttons = {}
            pressed = []
            for text in ("OK", "Browse", "Abbrechen"):
                buttons[text] = QtWidgets.QPushButton(text, dialog)
                buttons[text].clicked.connect(lambda on=False, text=text: pressed.append(text))
                layout.addWidget(buttons[text])
            buttons["OK"].setDefault(True)
            dialog.show()
            dialog.activateWindow()
            wait(100)
            field.put(OLD)
            field.type("1,5")
            if how == "the mouse":
                QTest.mouseClick(buttons[name], Qt.LeftButton)
            else:
                buttons[name].setFocus(Qt.TabFocusReason)
                QTest.keyClick(buttons[name], Qt.Key_Space)
            wait(50)
            check("a red field, %s by %s: %s" % (name, how, "held" if holds else "works"),
                  pressed == ([] if holds else [name]), pressed)
            dialog.close()


def without_a_unit():
    """The length of a pad's panel has no unit of its own, and takes the property's"""
    import Part

    doc = FreeCAD.newDocument("Unit")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    corners = [FreeCAD.Vector(*c, 0) for c in ((0, 0), (9, 0), (9, 9), (0, 9))]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 7
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit("Pad")
    wait(500)
    window = FreeCADGui.getMainWindow()
    field = window.findChild(QtWidgets.QAbstractSpinBox, "lengthEdit")
    line = field.findChild(QtWidgets.QLineEdit)
    for text, value in (("10 mm", 10), ("2 in", 50.8), ("1/2 in", 12.7), ("10 mm + 5 mm", 15),
                        ("1 cm", 10), ("12", 12), ("3 kg", None), ("30 deg", None)):
        before = pad.Length.Value
        line.setFocus()
        line.selectAll()
        QTest.keyClicks(line, text)
        QTest.keyClick(line, Qt.Key_Tab)
        wait(150)
        expected = before if value is None else value
        check("a pad's length, %s: %s" % (text, "refused" if value is None else value),
              abs(pad.Length.Value - expected) < 1e-9 and bool(hints(window)) == (value is None),
              (pad.Length.Value, line.text(), [h.text() for h in hints(window)]))
    FreeCADGui.ActiveDocument.resetEdit()
    FreeCAD.closeDocument(doc.Name)


def older_reads_a_sum():
    """The older field bound to nothing: a sum was cut to its first number, then refused"""
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    field = FreeCADGui.UiLoader().createWidget("Gui::InputField", dialog)
    field.setProperty("unit", "mm")
    other = QtWidgets.QLineEdit(dialog)
    rows = QtWidgets.QVBoxLayout(dialog)
    rows.addWidget(field)
    rows.addWidget(other)
    dialog.show()
    dialog.activateWindow()
    wait(300)
    for text, value in (("10 mm + 5 mm", 15), ("1 in - 5.4 mm", 20), ("2 * 3 mm", 6), ("1 + 2", 3),
                        ("7", 7), ("10 mm + 5 kg", None), ("10 mm +", None), ("Pad.Length", None)):
        before = field.property("quantity").Value
        field.setFocus()
        field.selectAll()
        QTest.keyClicks(field, text)
        other.setFocus()
        wait(150)
        now = field.property("quantity").Value
        check("the older field bound to nothing, %s: %s" % (
              text, "refused" if value is None else value),
              abs(now - (before if value is None else value)) < 1e-9
              and bool(hints(dialog)) == (value is None),
              (now, field.text(), [h.text() for h in hints(dialog)]))
    dialog.close()
    dialog.deleteLater()


def panel_button(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(which)
        if box.isVisible() and button:
            return button
    return None


def a_panel(own, other):
    import Part

    doc = FreeCAD.newDocument("Panel")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 5))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 12.0
    doc.recompute()
    mw = FreeCADGui.getMainWindow()
    for button, length in ((QtWidgets.QDialogButtonBox.Cancel, 12.0),
                           (QtWidgets.QDialogButtonBox.Ok, 2.5)):
        FreeCADGui.ActiveDocument.setEdit(pad.Name)
        wait(400)
        line = mw.findChild(QtWidgets.QWidget, "lengthEdit").findChild(QtWidgets.QLineEdit)
        line.setFocus()
        line.selectAll()
        QTest.keyClicks(line, "min(1, 5)")
        QTest.keyClick(line, Qt.Key_Return)
        said = [h.text() for h in hints(mw)]
        check("a panel: a formula begins with an equals sign",
              len(said) == 1 and "=min(1, 5)" in said[0], said)
        line.selectAll()
        QTest.keyClicks(line, "2%s5" % other)
        ok = panel_button(QtWidgets.QDialogButtonBox.Ok)
        QTest.mouseClick(ok, Qt.LeftButton)
        wait(200)
        check("a panel: OK does not close it", FreeCADGui.ActiveDocument.getInEdit() is not None)
        ok.click()
        wait(200)
        check("a panel: nor does a script's OK",
              FreeCADGui.ActiveDocument.getInEdit() is not None)
        check("a panel: the sentence is there", len(hints(mw)) == 1, [h.text() for h in hints(mw)])
        picture = os.path.join(OUT, "panel.png")
        mw.grab().save(picture)
        if length == 2.5:
            line.setFocus()
            line.selectAll()
            QTest.keyClicks(line, "2%s5" % own)
        QTest.mouseClick(panel_button(button), Qt.LeftButton)
        wait(300)
        check("a panel: then it closes", FreeCADGui.ActiveDocument.getInEdit() is None)
        check("a panel: the length is %s" % length, pad.Length.Value == length, pad.Length.Value)
        check("a panel: no sentence is left", not hints(mw))
    FreeCAD.closeDocument(doc.Name)
    # the closed panels go now and not after the run, which changes the language
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def row_of(model, parent, text):
    for i in range(model.rowCount(parent)):
        index = model.index(i, 0, parent)
        if str(model.data(index)) == text:
            return index
        inner = row_of(model, index, text)
        if inner is not None:
            return inner
    return None


def property_view():
    """A row of the property view: a length and a plain number"""
    doc = FreeCAD.newDocument("Properties")
    box = doc.addObject("Part::Box", "Box")
    box.addProperty("App::PropertyFloat", "Ratio", "Box")
    box.Ratio = 7.0
    box.Length = 7.0
    doc.recompute()
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    wait(500)
    view = None
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if (tree.metaObject().className() == "Gui::PropertyEditor::PropertyEditor" and tree.model()
                and row_of(tree.model(), QtCore.QModelIndex(), "Ratio") is not None):
            view = tree
    for name in ("Length", "Ratio"):
        for how in ("Enter", "Escape", "another row"):
            where = "the property view, %s, %s" % (name, how)
            row = row_of(view.model(), QtCore.QModelIndex(), name)
            index = view.model().index(row.row(), 1, row.parent())
            view.scrollTo(index)
            view.setCurrentIndex(index)
            view.clicked.emit(index)
            wait(100)
            editor = view.indexWidget(index)
            line = editor.findChild(QtWidgets.QLineEdit) or editor
            line.setFocus()
            line.selectAll()
            QTest.keyClicks(line, "1,5")
            QTest.keyClick(line, Qt.Key_Return)
            wait(100)
            check("%s: the sentence, the text stays" % where,
                  len(hints(view)) == 1 and line.text() == "1,5",
                  [h.text() for h in hints(view)])
            if how == "Escape":
                QTest.keyClick(line, Qt.Key_Escape)
            elif how == "Enter":
                line.selectAll()
                QTest.keyClicks(line, "8.5")
                QTest.keyClick(line, Qt.Key_Return)
            else:
                label = row_of(view.model(), QtCore.QModelIndex(), "Label")
                view.clicked.emit(view.model().index(label.row(), 1, label.parent()))
            wait(200)
            value = float(getattr(getattr(box, name), "Value", getattr(box, name)))
            check("%s: the value" % where, value == (8.5 if how == "Enter" else 7.0), value)
            check("%s: nothing said any more" % where, not hints(view))
            setattr(box, name, 7.0)
            wait(100)
    FreeCAD.closeDocument(doc.Name)


def scripts():
    """What a script sets is no typing: it is read as it always was"""
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    for kind in (LENGTH, OLDER):
        field = Field(kind, dialog)
        for text, value in (("1,500 mm", 1500.0), ("2.5 mm", 2.5), ("1,234.5 mm", 1234.5)):
            field.put(OLD)
            field.line.setText(text)
            check("%s: a script's %s" % (kind, text), field.value() == value, field.value())
    dialog.close()


def run():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units").SetInt("Decimals", 2)
    for language, own, other in (("English", ".", ","), ("German", ",", ".")):
        follow(language)
        for kind in KINDS:
            one_field(language, kind, rows(kind, own, other))
        steps(language, own)
        a_panel(own, other)
    follow("English")
    for kind in KINDS:
        a_dialog(kind, ",")
    one_sentence_at_a_time()
    plain_buttons()
    other_buttons()
    without_a_unit()
    older_reads_a_sum()
    property_view()
    scripts()


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
