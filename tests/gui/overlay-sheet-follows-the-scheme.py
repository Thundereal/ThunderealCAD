# SPDX-License-Identifier: LGPL-2.1-or-later
"""The overlay panels' own look follows the theme that names no sheet for them.

A theme with no "Overlay style" (Edit > Preferences > Display > Theme, None) has the
panels laid over the 3D view in the dark or the light sheet, by its colour scheme. The
scheme was asked of Qt as the setting was written, where Qt may still have the one
before: gone from Light to Dark, the panels kept Light's black text and going to Light
they flashed in Dark's once more.

Light is set and then Dark, each with the overlay's sheet left open, three times,
over a grey 3D view that both sheets read on. Every time the text of the panels is the
scheme's own. A sheet that is named stays the one named, whatever the scheme.

  scripts/gui-test.sh tests/gui/overlay-sheet-follows-the-scheme.py /tmp/overlay-sheet
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFS = "User parameter:BaseApp/Preferences/"
SETTLE = 3.0  # the panels are laid out anew 1.3 s after a theme's settings, here
GREY = 0x8C8C8CFF
TEXT = {"Dark": "#f0f0f0", "Light": "#202020"}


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


def overlays():
    """The overlay panels that hold something, by the first text colour of their sheets"""
    found = {}
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTabWidget):
        if w.metaObject().className() == "Gui::OverlayTabWidget" and w.count():
            colour = re.search(r"\n\s*color:\s*(#\w+)", w.styleSheet())
            found[w.objectName()] = colour.group(1) if colour else None
    return found


def grey():
    view = FreeCAD.ParamGet(PREFS + "View")
    view.SetBool("Simple", True)
    view.SetBool("Gradient", False)
    view.SetBool("RadialGradient", False)
    view.SetUnsigned("BackgroundColor", GREY)


def scheme(name, sheet=""):
    window = FreeCAD.ParamGet(PREFS + "MainWindow")
    window.SetString("OverlayActiveStyleSheet", sheet)
    window.SetString("Theme", name)
    window.SetString("ColorScheme", name)
    settle(SETTLE)
    return overlays()


def run():
    try:
        grey()
        FreeCADGui.applyTheme("Dark")
        doc = FreeCAD.newDocument("Overlay")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        grey()
        settle(2)
        found = overlays()
        check("precondition: panels are laid over the view", bool(found), found)
        for turn in ("first", "second", "third"):
            for name in ("Light", "Dark"):
                found = scheme(name)
                check("%s, the %s time: the panels' text is the scheme's" % (name, turn),
                      found and set(found.values()) == {TEXT[name]}, found)
        found = scheme("Light", "Dark-Outline.qss")
        check("a sheet that is named stays", found and set(found.values()) == {TEXT["Dark"]}, found)
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
