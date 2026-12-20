# SPDX-License-Identifier: LGPL-2.1-or-later
"""The light and dark themes come with the overlay on, Classic with it off, and a theme
picked moves the panels at once; the desktop's own switch of the Auto theme does not.

Register 477. The user: "light and dark theme comes with overlay on. User can still toggle
overlay manually by dragging or using preset config. classic theme is with overlay off".
A theme's .cfg names the overlay layout it puts in place (OverlayLayout): the "Overlay"
preset's panels for every light and dark theme, none for Classic. A theme the user picks
writes those panels; the Auto theme, re-applied because the desktop switched between dark
and light, writes the look only, so a layout the user made stays.

Claims, from a fresh profile (no GT_MODE):
  - every light and dark theme names the "Overlay" layout, Classic names none;
  - the tree starts docked;
  - Light applied: the tree, the combo view and the report view are in overlays at
    once, no restart; the right panel 470 wide, room for the widest task panel;
  - Classic applied: all three docked again, at once;
  - Dark applied: in overlays again, the right panel 470 wide;
  - a pack saved with "Main window layout" ticked carries the four overlay panels,
    one saved without it carries none;
  - under Classic, the first applied puts the panels in overlays, the second leaves
    them docked;
  - a theme decides where a panel goes, not whether it is open (register 755): the
    report view, closed in a fresh profile, is opened by the user before Light, and the
    selection view, left closed, stays closed and in no overlay through Light.
GT_MODE=auto starts from tests/gui/theme-packs-carry-overlay-layout-auto.user.cfg: the Auto
theme last resolved to neither scheme, and a layout of the user's own (the property view
in the left panel, the tree docked). The start re-applies the theme the desktop asks for:
  - it did (ThemeAutoApplied is Light or Dark);
  - the user's layout is as it was: the tree docked, the property view in the left
    panel, the left panel's list unchanged.
"""
import os
import time
import traceback
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODE = os.environ.get("GT_MODE", "")
FAMILY = ("Light", "Dark", "Light modern", "Dark modern", "Darker", "Dark behave",
          "Dark contrast", "ProDark")
DOCKS = "User parameter:BaseApp/MainWindow/DockWindows/"
STEPS = []
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def in_overlay(title):
    """Whether the dock window of that name sits in an overlay"""
    for dock in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if dock.objectName() == title:
            w = dock.parentWidget()
            while w is not None:
                if w.metaObject().className() == "Gui::OverlayTabWidget":
                    return True
                w = w.parentWidget()
            return False
    return None


def where():
    return {t: in_overlay(t) for t in ("Tree view", "Combo View", "Report view")}


def pack_file(pack):
    """The pack's .cfg as installed, or for one not bundled (Light modern, Darker...)
    as the source tree holds it"""
    for base in (os.path.join(FreeCAD.getResourceDir(), "Gui", "PreferencePacks"),
                 os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "src",
                              "Gui", "PreferencePacks")):
        path = os.path.join(base, pack, pack + ".cfg")
        if os.path.exists(path):
            return path
    return None


def named_layout(pack):
    path = pack_file(pack)
    if path is None:
        return "(no file)"
    root = ET.parse(path).getroot().find("FCParamGroup")
    for text in root.findall("FCText"):
        if text.get("Name") == "OverlayLayout":
            return text.text or ""
    return None


def apply(theme):
    ok = FreeCADGui.applyTheme(theme)
    # the panels lay themselves out a tenth of a second after their group changed
    settle(1.5)
    return ok


def saved_panels(name):
    path = os.path.join(FreeCAD.getUserAppDataDir(), "SavedPreferencePacks", name, name + ".cfg")
    if not os.path.exists(path):
        return None
    panels = {}
    for group in ET.parse(path).getroot().iter("FCParamGroup"):
        if group.get("Name", "").startswith("Overlay"):
            panels[group.get("Name")] = {t.get("Name"): t.text or "" for t in group.findall("FCText")}
    return panels


def step(fn):
    STEPS.append(fn)
    return fn


def advance(delay=1500):
    if not STEPS:
        finish()
        return
    fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
            prefs = preferences()
            if prefs is not None:
                prefs.reject()
            finish()
            return
        if fn is not save_packs:
            advance()

    QtCore.QTimer.singleShot(delay, run)


def preferences():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def new_pack_dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if (w.metaObject().className() == "Gui::Dialog::DlgCreateNewPreferencePackImp"
                and w.isVisible()):
            return w
    return None


def save_one(name, with_layout):
    prefs = preferences()
    button = prefs.findChild(QtWidgets.QPushButton, "SaveNewPreferencePack")
    button.click()
    settle(1.0)
    dlg = new_pack_dialog()
    if not check("the save dialog opens for %s" % name, dlg is not None):
        raise RuntimeError("no save dialog")
    edit = dlg.findChild(QtWidgets.QLineEdit, "lineEdit")
    edit.setFocus()
    # typed, as OK is enabled by an edit of the name, not by a text set
    QTest.keyClicks(edit, name)
    tree = dlg.findChild(QtWidgets.QTreeWidget, "treeWidget")
    found = []
    it = QtWidgets.QTreeWidgetItemIterator(tree)
    while it.value():
        item = it.value()
        if item.text(0).replace("_", " ") == "Main window layout":
            item.setCheckState(0, QtCore.Qt.Checked if with_layout else QtCore.Qt.Unchecked)
            found.append(item)
        it += 1
    if not check("... it offers Main window layout", found, len(found)):
        raise RuntimeError("no Main window layout template")
    ok = dlg.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    if not check("... OK can be pressed", ok.isEnabled()):
        raise RuntimeError("OK disabled")
    ok.click()
    settle(1.0)


# The widest task panel (a TechDraw Section View's) needs 466 px, the right panel
# 470 to show it whole (register 480, measured at 1600x1000, Light and Dark alike):
# the preset's 300 cut it
RIGHT_WIDTH = 470


def right_width(theme):
    width = FreeCAD.ParamGet(DOCKS + "OverlayRight").GetInt("Width", -1)
    check("%s: the right panel is %d wide, room for the widest task panel"
          % (theme, RIGHT_WIDTH), width == RIGHT_WIDTH, width)


@step
def fresh():
    for pack in FAMILY:
        check("%s names the Overlay layout" % pack, named_layout(pack) == "Overlay",
              named_layout(pack))
    check("Classic names no overlay", named_layout("Classic") == "", named_layout("Classic"))
    check("the tree starts docked", in_overlay("Tree view") is False, where())
    # opened by the user first: a theme decides where a panel goes, never that it
    # opens (register 755), and a fresh profile starts with the report view closed
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget, "Report view"):
        if not d.isVisible():
            d.toggleViewAction().trigger()
    settle(1.0)
    closed = FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget, "Selection view")
    closed = closed[0] if closed else None
    if closed is not None and closed.isVisible():
        closed.toggleViewAction().trigger()
        settle(1.0)

    check("Light applies", apply("Light"))
    w = where()
    check("Light: tree, combo view and report view in overlays at once",
          all(v is True for v in w.values()), w)
    check("Light: the selection view, closed, stays closed and in no overlay (register 755)",
          closed is not None and not closed.isVisible() and in_overlay("Selection view") is False,
          (closed.isVisible() if closed else None, in_overlay("Selection view")))
    right_width("Light")
    check("Classic applies", apply("Classic"))
    w = where()
    check("Classic: all three docked again at once", all(v is False for v in w.values()), w)
    check("Dark applies", apply("Dark"))
    w = where()
    check("Dark: in overlays again", all(v is True for v in w.values()), w)
    right_width("Dark")


@step
def save_packs():
    # modal from here: the steps after this one run inside it
    QtCore.QTimer.singleShot(0, advance)
    FreeCADGui.showPreferences("General", 7)


@step
def in_preferences():
    if not check("the preferences are open", preferences() is not None):
        raise RuntimeError("no preferences")
    save_one("WithLayout477", True)
    save_one("NoLayout477", False)
    preferences().reject()


@step
def saved():
    with_layout, without = saved_panels("WithLayout477"), saved_panels("NoLayout477")
    check("the pack saved with Main window layout carries the four overlay panels",
          with_layout is not None
          and sorted(with_layout) == ["OverlayBottom", "OverlayLeft", "OverlayRight",
                                      "OverlayTop"]
          and "Tree view" in with_layout["OverlayLeft"].get("Widgets", ""), with_layout)
    check("the one saved without it carries none", without == {}, without)

    apply("Classic")
    check("under Classic the tree is docked", in_overlay("Tree view") is False, where())
    check("the pack with the layout applies", apply("WithLayout477"))
    w = where()
    check("... the panels are in overlays at once", all(v is True for v in w.values()), w)
    apply("Classic")
    check("the pack without it applies", apply("NoLayout477"))
    w = where()
    check("... the panels stay docked", all(v is False for v in w.values()), w)


def auto():
    main = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    applied = main.GetString("ThemeAutoApplied", "")
    check("the start re-applied the theme the desktop asks for", applied in ("Light", "Dark"),
          applied)
    left = FreeCAD.ParamGet(DOCKS + "OverlayLeft").GetString("Widgets", "?")
    check("the left panel's list is the user's", left == "Property view,", left)
    w = {t: in_overlay(t) for t in ("Tree view", "Property view")}
    check("the tree docked, the property view in the left panel",
          w == {"Tree view": False, "Property view": True}, w)


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


if MODE == "auto":
    STEPS[:] = [auto]
advance(3000)
