# A value a field saved is the same one in another language (register 1730).
#
# A field's menu keeps the last values. They were kept as the field showed them,
# 1234.50 mm, and read as the language of the moment reads: 123450 mm under a comma
# setting, with no word of it. And whichever was chosen, the last one saved was taken.
#
# Claims, for a field of each of the two kinds, saved in English and read in German and
# the other way round:
#   1. the menu shows the values with the decimal sign that is set;
#   2. each one chosen is the value that was saved, not the last one saved, and nothing
#      is refused;
#   3. a field that begins with the last value, a refraction's ratio, has that value;
#   4. values kept before this, with the sign of their language, are read as meant.

import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
# shown in the order the menu has them, the last one saved first
SHOWN = {
    "English": ["1234.50 mm", "15.25 mm"],
    "German": ["1234,50 mm", "15,25 mm"],
}
KINDS = ("Gui::PrefQuantitySpinBox", "Gui::InputField")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def wait(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def speak(language):
    GENERAL.SetString("Language", language)
    wait(300)


def field_of(kind, group):
    """A dialog with one field, its values kept under `group`"""
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    field = FreeCADGui.UiLoader().createWidget(kind, dialog)
    layout.addWidget(field)
    field.setProperty("unit", "mm")
    if kind == "Gui::InputField":
        field.setProperty("prefPath", "User parameter:BaseApp/Preferences/Mod/Test/" + group)
    else:
        field.setProperty("prefEntry", group)  # the name its values are kept under
    dialog.show()
    dialog.activateWindow()
    wait(200)
    return dialog, field


def choose(field, pick):
    """The values of the field's menu, and the entry `pick` pressed"""
    seen = []

    def press():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not menu:
            return
        for action in menu.actions():
            seen.append(action.text())
        for action in menu.actions():
            if action.text() == pick:
                menu.setActiveAction(action)
                QTest.keyClick(menu, Qt.Key_Return)
                return
        menu.close()

    QtCore.QTimer.singleShot(300, press)
    at = field.rect().center()
    event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, at, field.mapToGlobal(at))
    QtWidgets.QApplication.sendEvent(field, event)
    wait(100)
    return [text for text in seen if text[:1].isdigit()]


def value_of(field):
    value = field.property("rawValue")
    return round(float(value), 4) if value is not None else None


def saved_and_read(kind, writes, reads):
    where = "%s, saved in %s, read in %s" % (kind[5:], writes, reads)
    speak(writes)
    dialog, field = field_of(kind, "Values%s%s" % (kind[5:], writes))
    context = kind
    save = QtCore.QCoreApplication.translate(context, "Save value")
    for value in (15.25, 1234.5):
        field.setProperty("rawValue", value)
        wait(50)
        choose(field, save)
    speak(reads)
    field.setProperty("rawValue", 7.0)
    wait(50)
    for text, value in zip(SHOWN[reads], (1234.5, 15.25)):
        seen = choose(field, text)
        check("%s: the menu" % where, sorted(set(seen)) == sorted(SHOWN[reads]), seen)
        check("%s: %s chosen" % (where, text), value_of(field) == value, value_of(field))
        check("%s: nothing is refused" % where, not field.property("refusal"))
    dialog.close()


def kept_before(language):
    """What an older build wrote: the texts as the language of then showed them"""
    kept = FreeCAD.ParamGet("User parameter:BaseApp/WidgetEntries")
    for place, text in enumerate(("1234,50 mm", "15.25 mm", "1.234,75 mm")):
        kept.SetString("Older_Hist%d" % place, text)
    speak(language)
    dialog, field = field_of("Gui::PrefQuantitySpinBox", "Older")
    shown = SHOWN[language] + [SHOWN[language][0].replace("50", "75")]
    for text, value in zip(shown, (1234.5, 15.25, 1234.75)):
        seen = choose(field, text)
        check("kept before, %s: the menu" % language, seen == shown, seen)
        check(
            "kept before, %s: %s chosen" % (language, text),
            value_of(field) == value,
            value_of(field),
        )
    dialog.close()


def the_ratio():
    """A new refraction in a sketch begins with the last ratio that was given"""
    for language in ("English", "German"):
        speak(language)
        FreeCAD.ParamGet("User parameter:BaseApp/WidgetEntries").SetString(
            "DatumValue_Hist0", "1.33"
        )
        doc = FreeCAD.newDocument("Ratio" + language)
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        for start, end in (((-20, 15), (0, 0)), ((0, 0), (15, -20)), ((-30, 0), (30, 0))):
            sketch.addGeometry(
                Part.LineSegment(FreeCAD.Vector(*start, 0), FreeCAD.Vector(*end, 0)), False
            )
        doc.recompute()
        FreeCADGui.getDocument(doc.Name).setEdit(sketch)
        wait(500)
        FreeCADGui.Selection.clearSelection()
        for sub in ("Vertex2", "Vertex3", "Edge3"):
            FreeCADGui.Selection.addSelection(sketch, sub)
        wait(100)
        FreeCADGui.runCommand("Sketcher_ConstrainSnellsLaw")
        wait(500)
        ratios = [c.Value for c in sketch.Constraints if c.Type == "SnellsLaw"]
        check("a new refraction, %s: begins with the last ratio" % language, ratios == [1.33], ratios)
        FreeCADGui.getDocument(doc.Name).resetEdit()
        wait(200)


def run():
    GENERAL.SetInt("UseLocaleFormatting", 1)
    for kind in KINDS:
        saved_and_read(kind, "English", "German")
        saved_and_read(kind, "German", "English")
    for language in ("English", "German"):
        kept_before(language)
    the_ratio()


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
