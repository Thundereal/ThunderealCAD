"""The outline around the texts of overlaid panels is a setting (register 923).

The style sheet of the overlay said whether it is drawn, and nothing else did.
View/DockOverlayTextOutline, "Outline text in overlaid panels" on the User
Interface page: 0 as the style sheet says, 1 always, 2 never. The themes' own
sheets say no, the user's choice of 2026-12-23. Read is the first row of the
overlaid model tree over a middle grey, light text with no icon: a pixel
clearly darker than that grey is the outline's. Claims:
  - 0: no outline with the Dark theme, and none asked for by any sheet a theme
    of the source tree names; one with a sheet of the user's own that has
    enableEffect 1;
  - 1: one with the Dark theme, 2: none with that sheet;
  - each takes effect at once, the panels open;
  - the setting is on the User Interface page, by its name and with its three
    items, written there it is stored, and the search finds it.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
WINDOW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className() if shiboken6.isValid(w) else ""


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def of_class(name):
    return next((w for w in mw().findChildren(QtWidgets.QWidget)
                 if cls(w) == name and w.isVisible()), None)


def overlaid():
    """Every panel overlaid and see-through. A theme overlays some and leaves
    the rest docked, and the command turns all of them over together"""
    for _ in range(5):
        docks = mw().findChildren(QtWidgets.QDockWidget)
        if all(overlay_of(d.widget()) for d in docks):
            return True
        for d in docks:
            d.show()
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2)
    return False


def darker():
    """How many pixels of the tree's first row are clearly darker than #8c8c8c"""
    tree = of_class("Gui::TreeWidget")
    r = tree.visualRect(tree.model().index(0, 0))
    r.setWidth(tree.fontMetrics().horizontalAdvance(str(tree.model().index(0, 0).data())) + 4)
    r.moveTopLeft(tree.viewport().mapTo(mw(), r.topLeft()))
    image = mw().grab(r).toImage()
    image.save(os.path.join(OUT, "row-%d.png" % len(os.listdir(OUT))))
    return sum(max((p >> 16) & 255, (p >> 8) & 255, p & 255) < 0x78
               for p in (image.pixel(x, y) for x in range(image.width())
                         for y in range(image.height())))


def outlined(name, want):
    settle(1.5)
    end = time.monotonic() + 15
    while (darker() > 20) != want and time.monotonic() < end:
        settle(0.5)
    n = darker()
    check("%s: %s" % (name, "outlined" if want else "no outline"), (n > 20) == want,
          "%d pixels" % n)


def page():
    """The setting on its page of the preferences, set to Never there"""
    seen = {}

    def look():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is None:
            seen["error"] = "no dialog"
            return
        try:
            for box in dialog.findChildren(QtWidgets.QComboBox):
                entry = box.property("prefEntry")
                entry = entry if isinstance(entry, str) else bytes(entry or b"").decode()
                if entry != "DockOverlayTextOutline":
                    continue
                seen["items"] = [box.itemText(i) for i in range(box.count())]
                seen["at"] = box.currentIndex()
                box.setCurrentIndex(2)
                break
            labels = dialog.findChildren(QtWidgets.QLabel)
            seen["name"] = [t for t in (w.text() for w in labels if shiboken6.isValid(w))
                            if t.startswith("Outline text")]
        except Exception:
            seen["error"] = traceback.format_exc().replace("\n", " | ")
        finally:
            dialog.findChild(QtWidgets.QDialogButtonBox).button(
                QtWidgets.QDialogButtonBox.Ok).click()

    QtCore.QTimer.singleShot(3000, look)
    FreeCADGui.showPreferences("Display", 1)
    settle(1)
    return seen


def found(query):
    """What the search offers for a setting"""
    FreeCADGui.runCommand("Std_OmniSearch")
    settle(0.8)
    edit = next((w for w in QtWidgets.QApplication.allWidgets()
                 if w.objectName() == "OmniSearchEdit" and w.isVisible()), None)
    if edit is None:
        return []
    text = "/param " + query
    edit.setText(text)
    edit.setCursorPosition(len(text))
    edit.textEdited.emit(text)
    settle(1)
    rows = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QAbstractItemView) and w.model() is not None:
            rows += [str(w.model().index(i, 0).data()) for i in range(w.model().rowCount())]
    QtWidgets.QApplication.sendEvent(edit, QtGui.QKeyEvent(
        QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.5)
    return rows


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().resize(1400, 1000)
        FreeCADGui.activateWorkbench("PartWorkbench")
        FreeCAD.newDocument("Outline")
        settle(1)
        check("the Dark look is applied", FreeCADGui.applyTheme("Dark"))
        settle(2)
        check("the panels are overlaid", overlaid())
        for key in ("Gradient", "RadialGradient"):
            VIEW.SetBool(key, False)
        VIEW.SetBool("Simple", True)
        VIEW.SetUnsigned("BackgroundColor", 0x8c8c8cff)
        mw().centralWidget().setFocus()
        named = WINDOW.GetString("OverlayActiveStyleSheet")
        with open(os.path.join(FreeCAD.getResourceDir(), "Gui", "Stylesheets", "overlay", named),
                  encoding="utf-8") as f:
            sheet = f.read()
        own = os.path.join(OUT, "mine.qss")
        with open(own, "w", encoding="utf-8") as f:
            f.write(sheet.replace("qproperty-enableEffect: 0", "qproperty-enableEffect: 1"))
        check("the setting is at 'as the style sheet says'",
              VIEW.GetInt("DockOverlayTextOutline", 0) == 0)
        outlined("as the sheet says, the theme's", False)
        VIEW.SetInt("DockOverlayTextOutline", 1)
        outlined("always, the theme's sheet", True)
        VIEW.SetInt("DockOverlayTextOutline", 0)
        outlined("as the sheet says again", False)
        WINDOW.SetString("OverlayActiveStyleSheet", own)
        outlined("as the sheet says, one of the user's own with it", True)
        VIEW.SetInt("DockOverlayTextOutline", 2)
        outlined("never, that sheet", False)
        VIEW.SetInt("DockOverlayTextOutline", 0)
        outlined("that sheet again", True)
        seen = page()
        check("the setting is on its page, with three items", len(seen.get("items", ())) == 3
              and seen.get("name") == ["Outline text in overlaid panels"] and seen["at"] == 0, seen)
        check("set there it is stored", VIEW.GetInt("DockOverlayTextOutline", 0) == 2)
        outlined("never, set on the page", False)
        for name in ("Dark-Outline", "Light-Outline", "Darker_overlay", "Dark-Modern_overlay",
                     "Light-Modern_overlay"):
            path = os.path.join(FreeCAD.getResourceDir(), "Gui", "Stylesheets", "overlay",
                                name + ".qss")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            check("%s, which a theme names, draws none" % name,
                  "qproperty-enableEffect: 0" in text and "enableEffect: 1" not in text)
        rows = found("outline text")
        check("the search finds it", any(r.endswith("View/DockOverlayTextOutline") for r in rows),
              rows[:6])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
