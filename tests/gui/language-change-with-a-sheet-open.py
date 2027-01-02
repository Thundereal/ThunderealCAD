# The language changed while windows of each kind are open: the program goes on
# (register 1749).
#
# A sheet makes its context menu anew when the language changes. The old one was still
# among the windows to be told, and was told after it had gone: the program ended.
#
# Claims: with a sheet open in each of two documents, the program goes on and the sheets
# are there
#   1. after the language is changed there and back twice, the menus in it each time;
#   2. after the number format and the font size are changed;
#   3. after the language is changed with a sheet's menu open;
# and after one change each with a 3D view, a drawing page, a sketch in edit, the macro
# editor and the preferences open.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def tables():
    return [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTableView)
        if w.metaObject().className().endswith("SheetTableView")
    ]


def menu_texts():
    return sorted(
        action.text()
        for table in tables()
        for menu in table.findChildren(QtWidgets.QMenu)
        for action in menu.actions()
        if action.text()
    )


def speak(language):
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").SetString(
        "Language", language
    )
    wait(300)


def goes_on(what, sheets=2):
    check(what + ": the program goes on, with its sheets", len(tables()) == sheets, len(tables()))


def the_sheets():
    for name in ("One", "Two"):
        doc = FreeCAD.newDocument(name)
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        wait(200)
    check("two sheets are open", len(tables()) == 2, len(tables()))
    english = menu_texts()
    check("their menus have entries", len(english) > 3, len(english))
    for language in ("German", "English", "Russian", "English"):
        speak(language)
        goes_on(language)
        check(
            language + ": the menus are in it",
            (menu_texts() == english) == (language == "English"),
            menu_texts()[:3],
        )


def the_settings():
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    for way in (2, 1, 0):
        general.SetInt("UseLocaleFormatting", way)
        wait(200)
        goes_on("the number format %d" % way)
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    before = QtWidgets.QApplication.font().pointSize()
    view.SetInt("DefaultFontSize", before + 3)
    wait(300)
    check(
        "the font size is changed", QtWidgets.QApplication.font().pointSize() == before + 3
    )
    goes_on("the font size")
    view.RemInt("DefaultFontSize")
    wait(300)


def the_open_menu():
    table = [t for t in tables() if t.isVisible()][0]
    seen = []

    def change():
        seen.append(QtWidgets.QApplication.activePopupWidget() is not None)
        speak("German")
        popup = QtWidgets.QApplication.activePopupWidget()
        seen.append(popup is not None)
        if popup:
            popup.close()

    QtCore.QTimer.singleShot(600, change)
    at = table.viewport().rect().center()
    event = QtGui.QContextMenuEvent(
        QtGui.QContextMenuEvent.Mouse, at, table.viewport().mapToGlobal(at)
    )
    QtWidgets.QApplication.sendEvent(table.viewport(), event)
    wait(300)
    check("a sheet's menu was open as the language changed", seen[:1] == [True], seen)
    goes_on("changed with the menu open")
    speak("English")


def each_kind():
    doc = FreeCAD.newDocument("Three")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()

    def turn(kind, opened):
        note("INFO now with %s" % kind)
        check("%s is open" % kind, opened)
        speak("German")
        speak("English")
        goes_on("with " + kind)

    turn("a 3D view", FreeCADGui.activeView() is not None)

    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    page.ViewObject.doubleClicked()
    wait(800)
    drawn = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
        if "QGVPage" in w.metaObject().className()
    ]
    turn("a drawing page", len(drawn) > 0)

    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    FreeCADGui.activeDocument().setEdit(sketch)
    wait(800)
    turn("a sketch in edit", FreeCADGui.activeDocument().getInEdit() is not None)
    FreeCADGui.activeDocument().resetEdit()
    wait(300)

    macro = os.path.join(OUT, "one.FCMacro")
    with open(macro, "w", encoding="utf-8") as f:
        f.write("a = 1\n")
    FreeCADGui.open(macro)
    wait(500)
    texts = [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPlainTextEdit)
        if w.toPlainText() == "a = 1\n"
    ]
    turn("the macro editor", len(texts) > 0)

    def with_preferences():
        dialog = QtWidgets.QApplication.activeModalWidget()
        try:
            turn("the preferences", dialog is not None)
        finally:
            if dialog:
                dialog.reject()

    QtCore.QTimer.singleShot(1500, with_preferences)
    FreeCADGui.runCommand("Std_DlgPreferences")
    wait(500)
    goes_on("the preferences closed")


def run():
    speak("English")
    the_sheets()
    the_settings()
    the_open_menu()
    each_kind()


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
