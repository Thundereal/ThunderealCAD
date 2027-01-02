# A formula is typed and shown by the number setting and stored with points
# (register 1730). With a comma set, values in brackets are parted by a semicolon.
#
# Claims, with a point set (English) and with a comma set (German):
#   - the formula dialog, the older field and a dimension's line in the sketch take
#     the formula as the setting writes it, and the document has it with a point;
#   - the dialog opened again, the older field, the property view and the tool tip in
#     the list of constraints show it by the setting;
#   - the sign that is not set is refused with what to write, and the dialog's OK is
#     off; so is a comma behind a number that has one.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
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


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    for language in SETTINGS:
        general.SetString("Language", language)
        general.SetInt("UseLocaleFormatting", 1)
        wait(400)  # the numbers follow a moment later
        for part in (the_dialog, the_older_field, the_property_view, the_sketch):
            doc = FreeCAD.newDocument("Formulas")
            doc.addObject("Part::Cylinder", "Other").Radius = 4.0
            box = doc.addObject("Part::Box", "Box")
            if part is the_property_view:
                box.setExpression("Length", STORED)
            doc.recompute()
            try:
                part(language, doc if part is the_sketch else box)
            except Exception:
                where = "%s, %s" % (language, part.__name__)
                note("FAIL %s | %s" % (where, traceback.format_exc().replace("\n", " / ")))
                for dialog in visible("Gui::Dialog::DlgExpressionInput"):
                    dialog.reject()
            # the panel of the sketch goes now, not when this script's loops have ended:
            # the next language is told to all there are
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            FreeCAD.closeDocument(doc.Name)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
