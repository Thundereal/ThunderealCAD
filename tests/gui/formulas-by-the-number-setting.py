# A formula is typed and shown by the number setting and stored with points
# (register 1730). With a comma set, values in brackets are parted by a semicolon.
#
# Claims, with a point set (English) and with a comma set (German):
#   - the formula dialog, the older field and a dimension's line in the sketch take
#     the formula as the setting writes it, and the document has it with a point;
#   - the dialog opened again, the older field, the property view and the tool tip in
#     the list of constraints show it by the setting;
#   - the sign that is not set is refused with what to write, and the dialog's OK is
#     off; so is a comma behind a number that has one;
#   - the editor of a generic pattern and the history of a field do the same; the
#     history gives the same formula each time it is opened;
#   - a formula a script set is the same to the byte after OK on what nobody changed;
#   - a field without a formula names the sign only where the text is read with it.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KEPT = []
STORED = "min(Other.Radius * 1.5, 7 mm)"
# language: typed, shown, and what is refused with the end of what is said
SETTINGS = {
    "English": (
        "min(Other.Radius * 1.5,7 mm)",
        "min(Other.Radius * 1.5, 7 mm)",
        [("Other.Radius * 1,5", ": 1.5")],
    ),
    "German": (
        "min(Other.Radius * 1,5;7 mm)",
        "min(Other.Radius * 1,5; 7 mm)",
        [("Other.Radius * 1.5", ": 1,5"), ("min(1,5,2)", ": min(1,5; 2)")],
    ),
}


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


def cls(widget):
    return widget.metaObject().className()


def visible(name):
    return [w for w in QtWidgets.QApplication.allWidgets() if cls(w) == name and w.isVisible()]


def formulas(obj):
    return [e for _, e in obj.ExpressionEngine]


def window_with(kind, obj):
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    field = FreeCADGui.UiLoader().createWidget(kind, dialog)
    other = QtWidgets.QLineEdit(dialog)
    layout.addWidget(field)
    layout.addWidget(other)
    FreeCADGui.ExpressionBinding(field).bind(obj, "Length")
    dialog.show()
    dialog.activateWindow()
    wait(150)
    return dialog, field, other


def open_formula(field):
    label = [w for w in field.findChildren(QtWidgets.QLabel) if cls(w) == "ExpressionLabel"][0]
    label.show()
    QTest.mouseClick(label, Qt.LeftButton)
    wait(300)
    dialog = visible("Gui::Dialog::DlgExpressionInput")[0]
    KEPT[:] = [dialog]  # the handles of what is in it go with its own
    return (
        dialog.findChild(QtWidgets.QPlainTextEdit, "expression"),
        dialog.findChild(QtWidgets.QPlainTextEdit, "msg"),
        dialog.findChild(QtWidgets.QPushButton, "okBtn"),
    )


def type_formula(edit, text):
    edit.selectAll()
    QTest.keyClicks(edit, text)
    for popup in visible("QListView"):
        popup.hide()
    wait(500)  # what it gives is told a moment later


def the_dialog(language, box):
    typed, shown, refused = SETTINGS[language]
    window, field, _ = window_with("Gui::QuantitySpinBox", box)
    edit, msg, ok = open_formula(field)
    for text, end in refused:
        type_formula(edit, text)
        check(
            "%s, the dialog, %s: what to write" % (language, text),
            msg.toPlainText().endswith(end),
            msg.toPlainText(),
        )
        check("%s, the dialog, %s: OK is off" % (language, text), not ok.isEnabled())
    type_formula(edit, typed)
    check("%s, the dialog: OK is on" % language, ok.isEnabled(), msg.toPlainText())
    QTest.mouseClick(ok, Qt.LeftButton)
    wait(200)
    check("%s, the dialog: stored" % language, formulas(box) == [STORED], formulas(box))
    box.Document.recompute()
    check("%s, the dialog: the value" % language, abs(box.Length.Value - 6) < 1e-9, box.Length)
    edit, msg, ok = open_formula(field)
    check("%s, the dialog again: shown" % language, edit.toPlainText() == shown, edit.toPlainText())
    QTest.mouseClick(ok, Qt.LeftButton)
    wait(200)
    check("%s, the dialog again: stored" % language, formulas(box) == [STORED], formulas(box))
    window.close()


def the_older_field(language, box):
    typed, shown, refused = SETTINGS[language]
    window, field, other = window_with("Gui::InputField", box)
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, typed)
    other.setFocus()
    wait(50)
    check("%s, the older field: stored" % language, formulas(box) == [STORED], formulas(box))
    window.close()
    window, field, other = window_with("Gui::InputField", box)
    check("%s, the older field: shown" % language, field.text() == shown, field.text())
    field.setFocus()
    other.setFocus()
    wait(50)
    check("%s, the older field left: stored" % language, formulas(box) == [STORED], formulas(box))
    window.close()


def texts(model, parent):
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        yield str(model.data(model.index(row, 1, parent)))
        yield from texts(model, index)


def the_property_view(language, box):
    shown = SETTINGS[language][1]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(box.Document.Name, box.Name)
    wait(500)
    found = []
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if cls(tree) == "Gui::PropertyEditor::PropertyEditor" and tree.model():
            found += [t for t in texts(tree.model(), QtCore.QModelIndex()) if "min(" in t]
    check(
        "%s, the property view: shown" % language,
        bool(found) and all("( %s )" % shown in t for t in found),
        found,
    )
    FreeCADGui.Selection.clearSelection()


def the_sketch(language, doc):
    import Part
    import Sketcher

    typed, shown, refused = SETTINGS[language]
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    line = Part.LineSegment(FreeCAD.Vector(-30, 10, 0), FreeCAD.Vector(30, 10, 0))
    sketch.addGeometry(line, False)
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(sketch)
    wait(500)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(sketch, "Edge1")
    wait(100)
    FreeCADGui.runCommand("Sketcher_ConstrainDistance")
    wait(300)
    lines = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit)
        if w.objectName() == "DatumValueEditorLine" and w.isVisible()
    ]
    check("%s, the sketch: the line is open" % language, len(lines) == 1, len(lines))
    line = lines[0]
    for text, good in [("=" + refused[0][0], False), ("=" + typed, True)]:
        line.selectAll()
        QTest.keyClicks(line, text)
        for popup in visible("QListView"):
            popup.hide()
        wait(200)
        QTest.keyClick(line, Qt.Key_Return)
        wait(300)
        check(
            "%s, the sketch, %s: stored" % (language, text),
            formulas(sketch) == ([STORED] if good else []),
            formulas(sketch),
        )
    tips = []
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QListWidget):
        tips += [view.item(i).toolTip() for i in range(view.count())]
    check("%s, the list of constraints: shown" % language, shown in tips, [t for t in tips if t])
    FreeCADGui.getDocument(doc.Name).resetEdit()
    wait(200)


def the_pattern(language, doc):
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "First")
    pattern = body.newObject("PartDesign::GenericPattern", "Pattern")
    pattern.OriginalSubs = [(box, [""])]
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(pattern)
    wait(500)
    edits = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPlainTextEdit)
        if w.objectName() == "editExpression" and w.isVisible()
    ]
    check("%s, the pattern: its editor is there" % language, len(edits) == 1, len(edits))
    comma = language == "German"
    typed = (
        "list(create(<<matrix>>); create(<<matrix>>; 1; 0; 0; 1,5; 0; 1))"
        if comma
        else "list(create(<<matrix>>), create(<<matrix>>, 1, 0, 0, 1.5, 0, 1))"
    )
    stored = "list(create(<<matrix>>), create(<<matrix>>, 1, 0, 0, 1.5, 0, 1))"
    type_formula(edits[0], typed)
    check("%s, the pattern: stored" % language, formulas(pattern) == [stored], formulas(pattern))
    FreeCADGui.getDocument(doc.Name).resetEdit()
    wait(200)
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    FreeCADGui.getDocument(doc.Name).setEdit(pattern)
    wait(500)
    shown = [
        w.toPlainText()
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPlainTextEdit)
        if w.objectName() == "editExpression" and w.isVisible()
    ]
    check("%s, the pattern again: shown" % language, shown == [typed], shown)
    FreeCADGui.getDocument(doc.Name).resetEdit()
    wait(200)


def the_history(language, box):
    shown = SETTINGS[language][1]
    window, field, _ = window_with("Gui::PrefQuantitySpinBox", box)
    field.setProperty("prefEntry", "Length")
    field.setProperty("prefPath", "Mod/Test/Formulas" + language)
    box.setExpression("Length", STORED)
    wait(100)

    def choose(text):
        """What the menu had, and the entry that reads so pressed"""
        seen = []

        def press():
            menu = QtWidgets.QApplication.activePopupWidget()
            if not menu:
                return
            for action in menu.actions():
                seen.append(action.text())
            for action in menu.actions():
                if action.text() == text:
                    menu.setActiveAction(action)
                    QTest.keyClick(menu, Qt.Key_Return)
                    return
            menu.close()

        QtCore.QTimer.singleShot(300, press)
        at = field.rect().center()
        event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, at, field.mapToGlobal(at))
        QtWidgets.QApplication.sendEvent(field, event)
        wait(100)
        return [t for t in seen if t.startswith("=")]

    save = QtCore.QCoreApplication.translate("Gui::PrefQuantitySpinBox", "Save value")
    choose(save)
    for turn in ("first", "second"):
        box.setExpression("Length", None)
        wait(100)
        seen = choose("=" + shown)
        check("%s, the history, the %s time: shown" % (language, turn), seen == ["=" + shown], seen)
        check(
            "%s, the history, the %s time: stored" % (language, turn),
            formulas(box) == [STORED],
            formulas(box),
        )
    window.close()


def untouched(language, box):
    for text in ("min(1.5, 2) * 1 mm", "min(Other.Radius * 1.5, 7 mm)"):
        box.setExpression("Length", text)
        box.Document.recompute()
        before = formulas(box)
        window, field, _ = window_with("Gui::QuantitySpinBox", box)
        box.Document.saveAs(os.path.join(OUT, "untouched.FCStd"))  # not marked changed now
        edit, msg, ok = open_formula(field)
        QTest.mouseClick(ok, Qt.LeftButton)
        wait(200)
        check(
            "%s, %s by a script, OK without a change: the same to the byte" % (language, text),
            formulas(box) == before and len(before) == 1,
            (before, formulas(box)),
        )
        note(
            "INFO %s, the document is marked changed after that: %s"
            % (language, FreeCADGui.getDocument(box.Document.Name).Modified)
        )
        window.close()


def without_formula(language, _):
    """A field bound to nothing takes sums, and a root, but no min(): what it says to
    write is taken when it is written, and no mended sign is offered where none helps"""
    comma = language == "German"
    example = "7,00 mm" if comma else "7.00 mm"
    for kind in ("Gui::QuantitySpinBox", "Gui::InputField"):
        dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        layout = QtWidgets.QVBoxLayout(dialog)
        field = FreeCADGui.UiLoader().createWidget(kind, dialog)
        other = QtWidgets.QLineEdit(dialog)
        layout.addWidget(field)
        layout.addWidget(other)
        field.setProperty("unit", "mm")
        dialog.show()
        dialog.activateWindow()
        wait(150)
        line = field if kind == "Gui::InputField" else field.findChild(QtWidgets.QLineEdit)

        def typed(text):
            line.setFocus()
            field.setProperty("rawValue", 7.0)
            wait(30)
            line.selectAll()
            QTest.keyClicks(line, text)
            QTest.keyClick(line, Qt.Key_Tab)
            wait(100)
            return line.property("refusal") or field.property("refusal") or ""

        where = "%s, %s without a formula" % (language, kind[5:])
        for text in ("min(1.5, 2)", "min(1,5; 2)", "=min(1.5, 2)", "=min(1,5; 2)", "2 * min(1,5; 2)"):
            says = typed(text)
            check("%s, %s: a value is asked for" % (where, text), says.endswith(" " + example), says)
        wrong, right = ("1.5", "1,5") if comma else ("1,5", "1.5")
        for text, value in (("(%s + 2) * 3", 10.5), ("sqrt(%s)", 1.5**0.5), ("%s * 2", 3.0)):
            says = typed(text % wrong)
            check("%s, %s: the sign is named" % (where, text % wrong), says.endswith(": " + right), says)
            says = typed(text % right)
            got = field.property("rawValue")
            check("%s, %s: taken" % (where, text % right), not says and abs(got - value) < 0.01, (says, got))
        dialog.close()


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    for language in SETTINGS:
        general.SetString("Language", language)
        general.SetInt("UseLocaleFormatting", 1)
        wait(400)  # the numbers follow a moment later
        for part in PARTS:
            doc = FreeCAD.newDocument("Formulas")
            doc.addObject("Part::Cylinder", "Other").Radius = 4.0
            box = doc.addObject("Part::Box", "Box")
            if part is the_property_view:
                box.setExpression("Length", STORED)
            doc.recompute()
            try:
                part(language, doc if part in (the_sketch, the_pattern) else box)
            except Exception:
                where = "%s, %s" % (language, part.__name__)
                note("FAIL %s | %s" % (where, traceback.format_exc().replace("\n", " / ")))
                for dialog in visible("Gui::Dialog::DlgExpressionInput"):
                    dialog.reject()
            # the panel of the sketch goes now, not when this script's loops have ended:
            # the next language is told to all there are
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            FreeCAD.closeDocument(doc.Name)


PARTS = (
    the_dialog,
    the_older_field,
    the_property_view,
    the_sketch,
    the_pattern,
    the_history,
    untouched,
    without_formula,
)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
