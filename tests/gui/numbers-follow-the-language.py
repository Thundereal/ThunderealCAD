# Who has the numbers written as the chosen language writes them, and chooses
# another language, gets its decimal sign at once, not at the next start
# (register 1724): in the preferences and on the first start's page. Two
# handlers were registered for the language, and the second replaced the first.
#
# Claims: with the numbers set to the selected language, English, German,
# French and English again each give their sign and the program's language;
# a field for a length shows it and takes a number typed so; the same by the
# language box of the first start's page. With the numbers set to the
# operating system's, the default, a change of the language leaves them alone.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SIGNS = (("German", ","), ("English", "."), ("French", ","), ("English", "."))
SYSTEM, SELECTED = 0, 1


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def sign():
    return QtCore.QLocale().decimalPoint()


def length_field(parent):
    field = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox", parent)
    field.setProperty("unit", "mm")
    return field


def followed(field, language, expected, how):
    """After the language was chosen: the program's, the numbers', the field's"""
    wait(500)  # the numbers follow a moment after the language
    check("%s, %s: the program speaks it" % (how, language),
          FreeCADGui.getLocale() == language, FreeCADGui.getLocale())
    check("%s, %s: its decimal sign" % (how, language), sign() == expected, sign())
    field.setProperty("rawValue", 2.25)
    shown = field.property("text") or field.findChild(QtWidgets.QLineEdit).text()
    check("%s, %s: a length is shown with it" % (how, language),
          "2%s25" % expected in shown, shown)
    line = field.findChild(QtWidgets.QLineEdit)
    line.selectAll()
    QTest.keyClicks(line, "1%s5" % expected)
    value = field.property("rawValue")
    check("%s, %s: a length is typed with it" % (how, language), abs(value - 1.5) < 1e-9, value)


def language_box():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QComboBox):
        names = [bytes(box.itemData(i) or b"") for i in range(box.count())
                 if isinstance(box.itemData(i), (bytes, QtCore.QByteArray))]
        if b"German" in names and b"French" in names:
            return box
    return None


def choose(language):
    box = language_box()  # asked for each time: a change of the language fills it again
    for i in range(box.count()):
        if bytes(box.itemData(i)) == language.encode():
            box.setCurrentIndex(i)
            return


def run():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    mw = FreeCADGui.getMainWindow()
    dialog = QtWidgets.QDialog(mw)
    field = length_field(dialog)
    QtWidgets.QVBoxLayout(dialog).addWidget(field)
    dialog.show()

    before = sign()
    general.SetString("Language", "German" if before == "." else "English")
    wait(500)
    check("numbers as the system's: the language leaves them alone", sign() == before, sign())

    general.SetInt("UseLocaleFormatting", SELECTED)
    general.SetString("Language", "English")
    wait(500)
    for language, expected in SIGNS:
        general.SetString("Language", language)
        followed(field, language, expected, "the preferences")

    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool(
        "FirstStart2024", True)
    FreeCADGui.runCommand("Start_Start")
    wait(1000)
    if check("the first start's page has the language box", language_box() is not None):
        for language, expected in SIGNS:
            choose(language)
            followed(field, language, expected, "the first start's page")
    dialog.close()


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
