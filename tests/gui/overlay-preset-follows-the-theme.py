"""The overlay preset is the layout alone, its colours are the theme's, and no
theme leaves a piece of another behind.

docs/HandsOnQueue.md entry 30. "switching in combinations got some setting
stuck at a bad combination, such as the python editor colors": the presets
"Overlay dark theme" and "Overlay light theme" were a layout WITH colours
and style sheets of their own, written over whatever theme was there -- a
light grey console under the Dark theme's light text was one result. They
were made two themes first (2026-10-10 midday), and then, the same day: "I
have second thought. Can you make one overlay preset that can auto change
its color to match the main theme, so the overlay preset only change the
overlay pattern and their colors, like before".

So there is ONE preset, "Overlay" (Tools > Preset configurations): where the
panels are, and nothing else. What an overlay looks like is the theme's:
Dark and Light name the overlay sheet made for see-through panels ("color
shall follow the Dark/Light theme"), carry the backing behind a tree item,
and give the console the page their sheet draws an editor on ("need to
modify python editor part to make it more suitable to the theme"). Classic
names the dark overlay sheet: its window is light but its 3D view, which an
overlay lies over, is dark, and left to the colour scheme in effect the
overlay took the light sheet, dark text on dark blue.

And a theme writes the keys it lists and no others, so a key only one theme
listed stayed that theme's under the next: the editor's current line stayed
the Dark theme's dark blue under Light.

Claims:
  - the presets menu has "Overlay" and neither of the two old presets; its
    Themes menu has Classic, Dark and Light;
  - the preset's file lists the layout and nothing else: no colour, no
    style sheet;
  - every key Light or Dark lists is listed by all three themes;
  - under Dark, the preset applied through its menu: the tree is in an
    overlay; the theme is still Dark, not marked as changed by it, and the
    application styled exactly as before; the overlay's sheet is Dark's
    choice;
  - Light applied after it: the panels stay where they are, and the
    application, the overlay's sheet, the console's background and the
    editor's current line are Light's -- the overlay has followed;
  - Classic after that: the overlay's sheet is the dark one, and the panels are
    docked (register 477: the light and dark themes come with the overlay on,
    Classic with it off);
  - a theme decides where a panel goes, not whether it is open (register 755):
    the report view, the console and the selection view are opened by the user
    before the preset lays them out; the selection view closed by hand under
    Classic stays closed, in no overlay, when Dark is applied;
  - with the old preset's console background and a foreign tree backing in
    place, each theme puts its own there, and the console's is the page the
    theme's sheet draws an editor on.
"""
import os
import time
import traceback
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFS = "User parameter:BaseApp/Preferences/"
THEMES = ("Light", "Dark", "Classic")
PRESET = "Overlay"
CONSOLE_BACKGROUND = 3368601600  # what the old dark overlay preset wrote, 0xC8C8C800
ITEM_BACKGROUND = 0x12345678  # no theme's


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def keys_of(path):
    """The keys a parameter file lists, group/key from under BaseApp, with their values"""
    found = {}

    def walk(node, trail):
        for child in node:
            if child.tag == "FCParamGroup":
                walk(child, trail + [child.get("Name")])
            elif child.get("Name") is not None and len(trail) >= 2:
                value = child.get("Value")
                found["/".join(trail[2:] + [child.get("Name")])] = (
                    child.text or "" if value is None else value)

    walk(ET.parse(path).getroot(), [])
    return found


def listed(theme):
    return keys_of(os.path.join(FreeCAD.getResourceDir(), "Gui", "PreferencePacks", theme,
                                theme + ".cfg"))


def layout(key):
    return (key.startswith("MainWindow/DockWindows/") or key.startswith("Preferences/DockWindows/")
            or key == "Preferences/TreeView/HideColumn"
            or key.startswith("Preferences/View/DockOverlay"))


def console():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::PythonConsole":
            return w
    return None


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


def panel_of(title):
    """The overlay panel a dock window sits in, and the dock"""
    for dock in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if dock.objectName() == title:
            w = dock.parentWidget()
            while w is not None:
                if w.metaObject().className() == "Gui::OverlayTabWidget":
                    return w, dock
                w = w.parentWidget()
            return None, dock
    return None, None


def bottom_panel():
    """Entry 183 (the reporter 2026-10-19 13:46): the bottom panel see-through
    and never auto hidden, the report view moved there from the top, on the
    left half, the Python console on the right half, the selection view
    right-most and collapsed"""
    group = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/OverlayBottom")
    check("the bottom panel: see-through, no auto hide",
          group.GetBool("Transparent", False) and not group.GetBool("AutoHide", True),
          (group.GetBool("Transparent", False), group.GetBool("AutoHide", True)))
    check("the top panel lists nothing",
          FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/OverlayTop")
          .GetString("Widgets", "?") == "")
    names = ("Report view", "Python console", "Selection view")
    panels = [panel_of(n) for n in names]
    homes = [p.objectName() if p is not None else None for p, _ in panels]
    check("report view, Python console and selection view in the bottom panel",
          homes == ["OverlayBottom"] * 3, homes)
    panel = panels[0][0]
    splitter = panel.findChild(QtWidgets.QSplitter) if panel is not None else None
    if splitter is None:
        check("... the bottom panel has its splitter", False)
        return
    order = []
    for i in range(splitter.count()):
        w = splitter.widget(i)
        dock = w if isinstance(w, QtWidgets.QDockWidget) else w.findChild(QtWidgets.QDockWidget)
        order.append(dock.objectName() if dock is not None else None)
    check("... left to right: report view, Python console, selection view",
          order[:3] == list(names), order)
    # The panels show over a 3D view only (DockOverlayAutoView): with none
    # open the panel is hidden and its sizes mean nothing. A throwaway
    # document gives it one.
    doc = FreeCAD.newDocument("OverlayProbe")
    settle(3.0)
    sizes = splitter.sizes()
    note("INFO bottom panel over a 3D view: sizes %s; panel %dx%d visible %s"
         % (sizes, panel.width(), panel.height(), panel.isVisible()))
    check("... shown over a 3D view, with no auto hide", panel.isVisible(), panel.isVisible())
    if len(sizes) >= 3:
        check("... the selection view collapsed", sizes[2] == 0, sizes)
        check("... the report view and the console half each of a real width",
              sizes[0] > 100 and abs(sizes[0] - sizes[1]) <= max(4, sizes[0] // 10), sizes)
    task_list_see_through(doc)
    FreeCAD.closeDocument(doc.Name)
    settle(1.0)


def task_list_see_through(doc):
    """Entry 184 (the reporter 2026-10-19 15:14, 15:19): in overlay mode the
    lists of a task panel are see-through as the property view's rows. A
    fillet in edit: its edge list, rendered through its parent onto a clear
    image, lets the clear show in its empty part (an opaque list would
    cover it)."""
    import Part

    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 1
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    gdoc.setEdit(fillet, 0)
    settle(3.0)
    tree = None
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        p = w.parentWidget()
        while p is not None and p.metaObject().className() != "Gui::TaskView::TaskView":
            p = p.parentWidget()
        if p is not None and w.isVisible():
            tree = w
            break
    if check("a fillet's edge list in its task panel", tree is not None):
        vp = tree.viewport()
        parent = tree.parentWidget()
        img = QtGui.QImage(parent.size(), QtGui.QImage.Format_ARGB32)
        img.fill(QtCore.Qt.transparent)
        parent.render(img, QtCore.QPoint(), QtGui.QRegion(),
                      QtWidgets.QWidget.RenderFlag.DrawChildren)
        # a point in the list's empty lower part, in the parent's coordinates
        at = vp.mapTo(parent, QtCore.QPoint(vp.width() // 2, vp.height() - 4))
        alpha = QtGui.QColor.fromRgba(img.pixel(at.x(), at.y())).alpha()
        note("INFO the task list's empty part, alpha %d (of 255)" % alpha)
        check("... see-through in overlay mode, as the property view", alpha < 64, alpha)
    gdoc.resetEdit()
    settle(1.0)


def menus():
    """The presets menu as it would open: its own entries (text -> action), and Themes'"""
    action = FreeCADGui.Command.get("Std_CmdPresets").getAction()[0]
    menu = action.menu()
    menu.aboutToShow.emit()
    own, themes = {}, []
    for a in menu.actions():
        if a.menu() is not None and a.text().replace("&", "") == "Themes":
            themes = [b.text().replace("&", "") for b in a.menu().actions()]
        elif not a.isSeparator() and a.menu() is None:
            own[a.text().replace("&", "")] = a
    return own, themes


def sheet():
    return QtWidgets.QApplication.instance().styleSheet()


def apply(theme):
    ok = FreeCADGui.applyTheme(theme)
    settle(3.5)
    return ok


def files():
    preset = keys_of(os.path.join(FreeCAD.getResourceDir(), "settings", "Overlay.FCParam"))
    other = sorted(k for k in preset if not layout(k))
    check("the preset's file lists the layout and nothing else",
          len(preset) >= 30 and not other, "%d keys; not layout: %s" % (len(preset), other))
    themes = dict((t, listed(t)) for t in THEMES)
    owned = set(themes["Light"]) | set(themes["Dark"])
    for name in THEMES:
        missing = sorted(owned - set(themes[name]))
        check("%s lists every key another theme sets" % name, not missing,
              "%d of %d missing: %s" % (len(missing), len(owned), missing[:8]))
        check("%s lists nothing of the layout" % name,
              not [k for k in themes[name] if layout(k)], [k for k in themes[name] if layout(k)])


def run():
    try:
        own, themes = menus()
        check("the presets menu has the one overlay preset", PRESET in own, sorted(own))
        check("and neither of the two old ones",
              not [t for t in own if "verlay" in t and t != PRESET], sorted(own))
        check("its Themes menu has Classic, Dark and Light",
              themes == ["Classic", "Dark", "Light"], themes)
        files()

        main = FreeCAD.ParamGet(PREFS + "MainWindow")
        editor = FreeCAD.ParamGet(PREFS + "Editor")
        tree = FreeCAD.ParamGet(PREFS + "TreeView")
        look = {}
        for theme in ("Light", "Dark"):
            if not check("%s applies" % theme, apply(theme)):
                return
            look[theme] = sheet()
            check("under %s the application has a style sheet" % theme, len(look[theme]) > 1000,
                  len(look[theme]))
        # The light and dark themes come with the overlay on (register 477):
        # docked again here, as a user does by hand, so the preset has
        # something to do
        check("under Dark the tree is in an overlay", in_overlay("Tree view") is True,
              in_overlay("Tree view"))
        for panel in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
            FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + panel).SetString(
                "Widgets", "")
        settle(1.5)
        check("the tree starts outside any overlay", in_overlay("Tree view") is False,
              in_overlay("Tree view"))
        dark, light = listed("Dark"), listed("Light")

        # The panels the preset lays out at the bottom, opened by the user
        # first: a theme or the preset decides where a panel goes, never that
        # it opens (register 755), and in a fresh profile the report view and
        # the selection view start closed.
        for name in ("Report view", "Python console", "Selection view"):
            for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget, name):
                if not d.isVisible():
                    d.toggleViewAction().trigger()
        settle(1.0)
        # The preset, under Dark, as its menu applies it.
        own[PRESET].trigger()
        settle(4.0)
        check("the preset applied: the tree is in an overlay", in_overlay("Tree view") is True,
              in_overlay("Tree view"))
        bottom_panel()
        check("the theme is still Dark", main.GetString("Theme", "") == "Dark",
              main.GetString("Theme", ""))
        check("and the application is styled exactly as before", sheet() == look["Dark"],
              "%d characters against %d" % (len(sheet()), len(look["Dark"])))
        check("the overlay's sheet is Dark's choice",
              main.GetString("OverlayActiveStyleSheet", "?")
              == dark["Preferences/MainWindow/OverlayActiveStyleSheet"] == "Dark-Outline.qss",
              main.GetString("OverlayActiveStyleSheet", "?"))
        check("the console's background is Dark's",
              editor.GetUnsigned("Background", 1) == int(dark["Preferences/Editor/Background"]),
              "0x%08X" % editor.GetUnsigned("Background", 1))

        # Light after it: the overlay follows.
        if not check("Light applies with the panels in their overlays", apply("Light")):
            return
        check("the panels stay where they are", in_overlay("Tree view") is True,
              in_overlay("Tree view"))
        check("the application is styled exactly as under Light before", sheet() == look["Light"],
              "%d characters against %d" % (len(sheet()), len(look["Light"])))
        check("the overlay's sheet is Light's",
              main.GetString("OverlayActiveStyleSheet", "?") == "Light-Outline.qss",
              main.GetString("OverlayActiveStyleSheet", "?"))
        check("the console's background is Light's",
              editor.GetUnsigned("Background", 1) == int(light["Preferences/Editor/Background"]),
              "0x%08X" % editor.GetUnsigned("Background", 1))
        line = editor.GetUnsigned("Current line highlight", 1)
        check("the editor's current line is Light's",
              line == int(light["Preferences/Editor/Current line highlight"]), "0x%08X" % line)

        if check("Classic applies after that", apply("Classic")):
            check("the overlay's sheet is the dark one, for Classic's dark 3D view",
                  main.GetString("OverlayActiveStyleSheet", "") == "Dark-Outline.qss",
                  main.GetString("OverlayActiveStyleSheet", ""))
            check("and the panels are docked: Classic comes with the overlay off (register 477)",
                  in_overlay("Tree view") is False, in_overlay("Tree view"))
            # closed by hand, it stays closed through a theme that names it
            sel = FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget, "Selection view")
            sel = sel[0] if sel else None
            if sel is not None and sel.isVisible():
                sel.toggleViewAction().trigger()
                settle(1.0)
            if check("Dark applies with the selection view closed by hand", apply("Dark")):
                check("the selection view closed by hand stays closed, in no overlay "
                      "(register 755)",
                      sel is not None and not sel.isVisible()
                      and in_overlay("Selection view") is False,
                      (sel.isVisible() if sel else None, in_overlay("Selection view")))

        py = console()
        if not check("the Python console is there", py is not None):
            return
        for theme in THEMES:
            editor.SetUnsigned("Background", CONSOLE_BACKGROUND)
            tree.SetUnsigned("ItemBackground", ITEM_BACKGROUND)
            settle(1.0)
            check("%s: before it, the console has the old preset's background" % theme,
                  "#c8c8c8" in py.styleSheet(), py.styleSheet())
            if not check("%s: the theme applies" % theme, apply(theme)):
                continue
            want = listed(theme)
            ground = int(want["Preferences/Editor/Background"])
            item = int(want["Preferences/TreeView/ItemBackground"])
            styled = "Gui--PythonConsole {background: #%06x}" % (ground >> 8) if ground else ""
            check("%s: the console's background is the theme's" % theme,
                  editor.GetUnsigned("Background", 99) == ground and py.styleSheet() == styled,
                  (editor.GetUnsigned("Background", 99), py.styleSheet()))
            check("%s: the tree's item background is the theme's" % theme,
                  tree.GetUnsigned("ItemBackground", 99) == item,
                  tree.GetUnsigned("ItemBackground", 99))
            if ground:
                # the colour is written out in the theme: hold it to what the sheet draws
                fresh = QtWidgets.QPlainTextEdit(FreeCADGui.getMainWindow())
                fresh.ensurePolished()
                page = fresh.palette().color(QtGui.QPalette.Base).name()
                fresh.deleteLater()
                check("%s: and it is the page the theme's sheet draws an editor on" % theme,
                      page == "#%06x" % (ground >> 8), "%s, the key #%06x" % (page, ground >> 8))
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
