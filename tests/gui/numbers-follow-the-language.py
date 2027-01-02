# Who has the numbers written as the chosen language writes them, and chooses
# another language, gets its decimal sign at once, not at the next start
# (register 1724): in the preferences and on the first start's page. Two
# handlers were registered for the language, and the second replaced the first.
#
# Claims: with the numbers set to the selected language, English, German,
# French and English again each give their sign and the program's language;
# the same by the language box of the first start's page. With the numbers set to the
# operating system's, the default, a change of the language leaves them alone.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets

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


def followed(language, expected, how):
    """After the language was chosen: the program's and the numbers'"""
    wait(500)  # the numbers follow a moment after the language
    check("%s, %s: the program speaks it" % (how, language),
          FreeCADGui.getLocale() == language, FreeCADGui.getLocale())
    check("%s, %s: its decimal sign" % (how, language), sign() == expected, sign())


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

    before = sign()
    general.SetString("Language", "German" if before == "." else "English")
    wait(500)
    check("numbers as the system's: the language leaves them alone", sign() == before, sign())

    general.SetInt("UseLocaleFormatting", SELECTED)
    general.SetString("Language", "English")
    wait(500)
    for language, expected in SIGNS:
        general.SetString("Language", language)
        followed(language, expected, "the preferences")

    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool(
        "FirstStart2024", True)
    FreeCADGui.runCommand("Start_Start")
    wait(1000)
    if check("the first start's page has the language box", language_box() is not None):
        for language, expected in SIGNS:
            choose(language)
            followed(language, expected, "the first start's page")


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
