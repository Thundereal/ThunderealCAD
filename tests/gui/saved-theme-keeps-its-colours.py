# SPDX-License-Identifier: LGPL-2.1-or-later
"""A theme saved by the user has the colours of the one it was saved from.

Dark and Light have one style sheet, which takes its colours by name from a file of
the theme's name. A theme saved from them has a name of its own and no such file:
its sheet was drawn with those colours gone, at once since register 1535, after a
restart before it.

This starts with the settings of a theme saved from Dark (from Light with
GT_SAVED=Light): what is drawn is what Dark draws. Then themes are saved on the
Theme page of the preferences, from Dark, from the saved one, from Dark with another
accent colour, and from Light. Saving changes nothing on the screen, and each,
applied after another theme, is drawn as when it was saved. Classic, which has
neither sheet nor file, is Classic after them.

  scripts/gui-test.sh tests/gui/saved-theme-keeps-its-colours.py /tmp/saved-theme
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STARTED = os.environ.get("GT_SAVED", "Dark")
RED = 0xC01010FF


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def wait_for(find, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = find()
        if found is not None:
            return found
        settle(0.05)
    raise RuntimeError("nothing found by " + find.__name__)


def drawn():
    """The commonest colour and the text's of a button, a text field and a group
    box, and the ground of a selected row of a list"""
    box = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(box)
    parts = [QtWidgets.QPushButton("Button"), QtWidgets.QLineEdit("Text"),
             QtWidgets.QGroupBox("Group")]
    rows = QtWidgets.QListView()
    for part in parts + [rows]:
        part.setMinimumSize(160, 40)
        layout.addWidget(part)
    box.resize(240, 260)
    colours = []
    for part in parts:
        part.ensurePolished()
        image = part.grab().toImage()
        counts = {}
        for x in range(0, image.width(), 2):
            for y in range(0, image.height(), 2):
                name = image.pixelColor(x, y).name()
                counts[name] = counts.get(name, 0) + 1
        colours.append(max(sorted(counts), key=counts.get))
        colours.append(part.palette().windowText().color().name())
    rows.ensurePolished()
    colours.append(rows.palette().highlight().color().name())
    box.deleteLater()
    return colours


def apply(name):
    ok = FreeCADGui.applyTheme(name)
    settle(1.5)
    return ok and drawn()


def visible(kind, name=""):
    def find():
        for w in QtWidgets.QApplication.allWidgets():
            if isinstance(w, kind) and w.isVisible() and w.objectName() == (name or w.objectName()):
                return w
        return None

    find.__name__ = name or kind.__name__
    return find


def save_as(name):
    """Save as theme... on the Theme page, its two boxes answered"""
    failed = []

    def answer_name():
        try:
            box = wait_for(visible(QtWidgets.QInputDialog))
            box.setTextValue(name)
            QtCore.QTimer.singleShot(0, answer_help)
            box.accept()
        except Exception as e:
            failed.append(e)

    def answer_help():
        try:
            wait_for(visible(QtWidgets.QMessageBox)).reject()
        except Exception as e:
            failed.append(e)

    before = drawn()
    QtCore.QTimer.singleShot(0, answer_name)
    visible(QtWidgets.QPushButton, "saveAsThemeButton")().click()
    if failed:
        raise failed[0]
    settle(1.5)
    now = drawn()
    check("saving %s changes nothing on the screen" % name, now == before,
          "%s, before: %s" % (now, before))
    return before


def in_preferences(seen, saved):
    wait_for(visible(QtWidgets.QPushButton, "saveAsThemeButton"))
    saved["MyDark"] = save_as("MyDark")
    saved["MyDarkAgain"] = save_as("MyDarkAgain")
    themes = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Themes")
    accent = themes.GetUnsigned("ThemeAccentColor1", 0)
    themes.SetUnsigned("ThemeAccentColor1", RED)
    settle(1.5)
    saved["MyRed"] = save_as("MyRed")
    check("the case: another accent colour is drawn", saved["MyRed"] != saved["MyDarkAgain"],
          saved["MyRed"])
    themes.SetUnsigned("ThemeAccentColor1", accent)
    seen["Light"] = apply("Light")
    saved["MyLight"] = save_as("MyLight")


def run():
    try:
        started = drawn()
        seen = {STARTED: apply(STARTED)}
        check("started with a theme saved from %s, it is drawn as that is" % STARTED,
              started == seen[STARTED], "%s, %s: %s" % (started, STARTED, seen[STARTED]))
        if STARTED == "Dark":
            seen["Classic"] = apply("Classic")
            seen["Dark"] = apply("Dark")
            saved, failed = {}, []

            def inside():
                try:
                    in_preferences(seen, saved)
                except Exception:
                    failed.append(traceback.format_exc())
                for w in QtWidgets.QApplication.topLevelWidgets():
                    if (w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp"
                            and w.isVisible()):
                        w.close()  # keeps what was changed; Cancel would ask

            QtCore.QTimer.singleShot(0, inside)
            FreeCADGui.showPreferences("Display", 4)
            if failed:
                raise RuntimeError(failed[0])
            check("the case: Dark, Light and Classic are not drawn alike",
                  len({tuple(v) for v in seen.values()}) == 3, seen)
            for name in ("MyDarkAgain", "MyLight", "MyRed"):
                now = apply(name)
                check("%s is drawn as when it was saved" % name, now == saved[name],
                      "%s, then: %s" % (now, saved[name]))
            FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Themes").RemUnsigned(
                "ThemeAccentColor1")
            now = apply("Classic")
            check("Classic is as before", now == seen["Classic"],
                  "%s, before: %s" % (now, seen["Classic"]))
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
