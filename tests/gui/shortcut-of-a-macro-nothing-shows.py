"""A macro that is on no toolbar answers its key.

Register 1247. Any key a macro has is the user's own, given in Customize >
Macros: kept in the macro's entry or among the shortcuts. Claims, with the
page's own buttons:
  - after a start, a macro of an earlier session answers its key, whichever of
    the two places has it (this row's user.cfg);
  - one added with a key answers it at once;
  - replaced with another key, it answers that one and the old one no more; so
    does one whose key was in its entry;
  - what is kept is the new key;
  - removed, its key does nothing, and the program goes on.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
STORE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Shortcut")
FreeCAD.MacrosRun = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def press(sequence):
    """What the key runs"""
    del FreeCAD.MacrosRun[:]
    viewport = FreeCADGui.activeDocument().activeView().graphicsView()
    viewport.window().activateWindow()
    viewport.setFocus()
    QTest.qWait(300)
    combined = QtGui.QKeySequence(sequence)[0]
    QTest.keyClick(viewport, combined.key(), combined.keyboardModifiers())
    QTest.qWait(800)
    return list(FreeCAD.MacrosRun)


class Page:
    """Customize > Macros, opened for one change and closed again"""

    def __enter__(self):
        FreeCADGui.runCommand("Std_DlgCustomize")
        QTest.qWait(1000)
        self.page = next(w for w in QtWidgets.QApplication.allWidgets()
                         if w.metaObject().className() == "Gui::Dialog::DlgCustomActionsImp")
        next(w for w in QtWidgets.QApplication.allWidgets()
             if w.objectName() == "Gui__Dialog__TabWidget").setCurrentWidget(self.page)
        QTest.qWait(300)
        self.part = {w.objectName(): w for w in self.page.findChildren(QtWidgets.QWidget)
                     if w.objectName()}
        return self

    def __exit__(self, *_error):
        self.page.window().close()
        QTest.qWait(700)

    def pick(self, title):
        tree = self.part["actionListWidget"]
        for i in range(tree.topLevelItemCount()):
            if tree.topLevelItem(i).text(1) == title:
                tree.setCurrentItem(tree.topLevelItem(i))
                tree.itemActivated.emit(tree.topLevelItem(i), 1)
                QTest.qWait(300)
                return
        raise RuntimeError("no macro %s in the list" % title)

    def click(self, button):
        QTest.mouseClick(self.part[button], Qt.LeftButton)
        QTest.qWait(400)

    def add(self, script, title, keys):
        self.part["actionMacros"].setCurrentText(script)
        self.part["actionMenu"].setText(title)
        self.part["actionAccel"].setText(keys)
        self.click("buttonAddAction")

    def replace(self, title, keys):
        self.pick(title)
        self.part["actionAccel"].setText(keys)
        self.click("buttonReplaceAction")

    def remove(self, title):
        self.pick(title)
        self.click("buttonRemoveAction")


def run():
    try:
        folder = FreeCAD.getUserMacroDir(True)
        os.makedirs(folder, exist_ok=True)
        for name in ("own", "stored", "added"):
            with open(os.path.join(folder, name + ".FCMacro"), "w") as f:
                f.write("import FreeCAD\nFreeCAD.MacrosRun.append('%s')\n" % name)
        FreeCAD.newDocument("Macros")
        QTest.qWait(800)

        got = press("Alt+Shift+F5")
        check("after a start, the key in the macro's own entry runs it", got == ["own"], got)
        got = press("Alt+Shift+F6")
        check("and one among the shortcuts", got == ["stored"], got)

        with Page() as page:
            page.add("added.FCMacro", "Added now", "Alt+Shift+F7")
        got = press("Alt+Shift+F7")
        check("a macro just added answers its key", got == ["added"], got)

        with Page() as page:
            page.replace("Added now", "Alt+Shift+F8")
        got = press("Alt+Shift+F8")
        check("replaced with another key, it answers that", got == ["added"], got)
        got = press("Alt+Shift+F7")
        check("and the old one no more", got == [], got)

        with Page() as page:
            page.replace("Own key", "Alt+Shift+F9")
        got = press("Alt+Shift+F9")
        check("so does one whose key was in its own entry", got == ["own"], got)
        got = press("Alt+Shift+F5")
        check("whose old key does nothing", got == [], got)
        kept = [STORE.GetString(n, "none") for n in ("Std_Macro_0", "Std_Macro_2")]
        check("the new keys are kept", [QtGui.QKeySequence(k).toString(
            QtGui.QKeySequence.PortableText) for k in kept] == ["Alt+Shift+F9", "Alt+Shift+F8"], kept)

        with Page() as page:
            page.remove("Added now")
            page.remove("Own key")
        got = press("Alt+Shift+F8") + press("Alt+Shift+F9") + press("Alt+Shift+F5")
        check("removed, their keys do nothing", got == [], got)
        got = press("Alt+Shift+F6")
        check("and the other macro still answers", got == ["stored"], got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
