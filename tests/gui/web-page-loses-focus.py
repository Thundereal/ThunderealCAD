# A page of Qt WebEngine shown by the program -- an add-on's description, the
# web module, a page of our own -- has the keyboard, and something of the
# program opens over it, or it is closed: the program lives (register 1719).
# What has the keyboard inside such a page is an item compiled without C++
# type information, and a dynamic_cast on it ends the program. Also there: the
# number pad's decimal key, which an event filter of the whole program turns
# into the locale's sign.
#
# The page is a data: page, nothing is fetched. Without the component: SKIP.

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def until(what, ms=15000):
    for _ in range(ms // 50):
        if what():
            return True
        wait(50)
    return False


class NoPage(Exception):
    """There is no page to ask; the text says why"""


def ask(page, text):
    """The page's answer. One that gives none in 5 s is given up, not asked again: a
    page without its process would take the whole time of the run"""
    got = []
    page.runJavaScript(text, 0, got.append)
    if not until(lambda: got, 5000):
        raise NoPage("no answer from the page in 5 s")
    return got[0]


def web_view(parent, where):
    from PySide6.QtWebEngineWidgets import QWebEngineView
    view = QWebEngineView(parent)
    if where == "a window of its own":
        view.setWindowFlag(Qt.Window, True)
        view.resize(600, 400)
    loaded = []
    ended = []
    view.loadFinished.connect(loaded.append)
    view.renderProcessTerminated.connect(lambda status, code: ended.append((status.name, code)))
    view.setHtml("<title>plain</title><input id='field' autofocus>")
    if where == "a tab":
        FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea).addSubWindow(view).showMaximized()
    else:
        view.show()
    until(lambda: loaded or ended)
    if not loaded or not loaded[0]:
        # -1073741515 is Windows' 0xC0000135: a library of that process is not found
        raise NoPage("not loaded; its process: %s" % (ended or "no word of it"))
    return view


def give_keyboard(view):
    """The page has it: its own word for that, and the field's"""
    view.window().activateWindow()
    # a click, as a person gives it: with the focus set alone a page in a tab of the main
    # window said on Windows that it had none
    QTest.mouseClick(view.focusProxy() or view, Qt.LeftButton, pos=QtCore.QPoint(300, 200))
    (view.focusProxy() or view).setFocus()
    ask(view.page(), "document.getElementById('field').focus()")
    return until(lambda: ask(view.page(), "document.hasFocus() && "
                                          "document.activeElement.id == 'field'"))


def box(parent):
    asked = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, "Program", "A question",
                                  QtWidgets.QMessageBox.Ok, parent)
    QtCore.QTimer.singleShot(400, asked.accept)
    asked.exec()


def number_format(language):
    """As the preferences' page sets it: numbers of no language, which are as the English
    ones, or the language's own. The sign follows a moment later."""
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", language)
    general.SetInt("UseLocaleFormatting", 2 if language == "English" else 1)
    sign = {"English": ".", "German": ","}[language]
    return until(lambda: QtCore.QLocale().decimalPoint() == sign)


def number_pad(window):
    for key in (Qt.Key_1, Qt.Key_Period, Qt.Key_5):
        QTest.keyClick(window.windowHandle(), key, Qt.KeypadModifier)
        wait(50)


def own_field():
    """What the keys give in a field of the program itself"""
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    field = QtWidgets.QLineEdit(dialog)
    dialog.show()
    dialog.activateWindow()
    field.setFocus()
    until(field.hasFocus)
    number_pad(dialog)
    text = field.text()
    dialog.close()
    return text


def run():
    try:
        from PySide6 import QtWebEngineWidgets  # noqa: F401
    except ImportError as e:
        note("SKIP no Qt WebEngine here: %s" % e)
        return
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetBool("SubstituteDecimalSeparator", True)
    for language, typed in (("English", "1.5"), ("German", "1,5")):
        check("the program's numbers are %s" % language, number_format(language))
        text = own_field()
        check("a field of the program, number pad, %s" % language, text == typed, text)
    number_format("English")
    mw = FreeCADGui.getMainWindow()
    for where in ("a window of its own", "a tab"):
        view = web_view(mw, where)
        for turn in range(1, 4):
            check("%s: the page has the keyboard, %d" % (where, turn), give_keyboard(view))
            # written before, so that an end of the program here is told from others
            note("INFO a message box opens over it")
            box(mw)
            check("%s: a message box of the program came and went, %d" % (where, turn), True)

        for language, typed in (("English", "1.5"), ("German", "1,5")):
            number_format(language)
            give_keyboard(view)
            ask(view.page(), "document.getElementById('field').value = ''")
            note("INFO the number pad's keys, %s" % language)
            number_pad(view.window())
            value = ask(view.page(), "document.getElementById('field').value")
            check("%s: 1, the decimal key and 5 of the number pad, %s" % (where, language),
                  value == typed, value)
        number_format("English")

        check("%s: the page has the keyboard as it is closed" % where, give_keyboard(view))
        note("INFO it closes")
        (view.parentWidget() if where == "a tab" else view).close()
        wait(300)
        view.deleteLater()
        wait(500)
        check("%s: closed with the keyboard in it" % where, True)
        del view


def main():
    try:
        run()
    except NoPage as e:
        note("FAIL the page is there | %s" % e)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
