# A formula shown in the older field (Gui::InputField) is read as it is written
# (register 1733). With German numbers the field took points for thousands signs:
# "1.5 mm + 2 mm" became "15 mm + 2 mm" by being shown. It shows and takes the sign
# that is set, and the formula is stored with points (register 1730).
#
# Claims, with English and with German numbers:
#   - a formula stays as it is when the field is bound, shown, gone through with
#     the keyboard and left, and the field has its value;
#   - one typed into the field stands when the field is left.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def formula(obj):
    return dict((p.lstrip("."), e) for p, e in obj.ExpressionEngine).get("Length")


def one(language, doc, text, value, typed):
    shown = text.replace(".5", ",5") if language == "German" else text
    box = doc.addObject("Part::Box", "Box")
    if not typed:
        box.setExpression("Length", text)
    doc.recompute()
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    field = FreeCADGui.UiLoader().createWidget("Gui::InputField", dialog)
    other = QtWidgets.QLineEdit(dialog)
    layout.addWidget(field)
    layout.addWidget(other)
    FreeCADGui.ExpressionBinding(field).bind(box, "Length")
    dialog.show()
    dialog.activateWindow()
    wait(100)
    where = "%s, %s, %s" % (language, text, "typed" if typed else "shown")
    field.setFocus()
    if typed:
        field.selectAll()
        QTest.keyClicks(field, shown)
    wait(20)
    check("%s: the formula" % where, formula(box) == text, formula(box))
    other.setFocus()
    wait(20)
    check("%s: the formula, the field left" % where, formula(box) == text, formula(box))
    check("%s: the field shows it" % where, field.text() == shown, field.text())
    doc.recompute()
    check("%s: the value" % where, abs(box.Length.Value - value) < 1e-9, box.Length.Value)
    dialog.close()
    check("%s: the formula, all closed" % where, formula(box) == text, formula(box))


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    doc = FreeCAD.newDocument("Formulas")
    doc.addObject("Part::Cylinder", "Other").Radius = 4.0
    for language in ("English", "German"):
        general.SetString("Language", language)
        general.SetInt("UseLocaleFormatting", 1)
        wait(400)  # the numbers follow a moment later
        for typed in (False, True):
            one(language, doc, "1.5 mm + 2 mm", 3.5, typed)
            one(language, doc, "Other.Radius * 1.5", 6.0, typed)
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
