"""A theme applied keeps the document's view the active one, and its overlays
shown (register 754).

Classic, then Dark with no document open, a settings save (the status bar
toggled, which saves the window), a document opened, the focus in a panel
of an overlay, then Light. The pack's change of the overlays' settings
reloads them, and the reload took each panel out of its overlay with the
overlay hidden first: the panel holding the focus went with it, and Qt
gave the focus to the next widget in the window's chain -- after that
save, the Start page -- whose sub window the MDI area then made the active
one. Over the Start page the overlays hide themselves (DockOverlayAutoView:
a view that takes no overlay), and so the tree, the property view and the
Combo View were gone, through a later Dark too.

  - after Light the document's view is the active one, not the Start page;
  - the Left, Right and Bottom overlays are shown, and still are after
    Dark again;
  - the same with a document open from the start: any panel holding the
    focus when its overlay is reloaded gave the focus away by the chain.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SIDES = ("OverlayLeft", "OverlayRight", "OverlayBottom")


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
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def overlays():
    """Each side's overlay: shown or not"""
    out = {}
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.metaObject().className() == "Gui::OverlayTabWidget" and w.objectName() in SIDES:
                out[w.objectName()] = w.isVisible()
        except RuntimeError:
            pass
    return out


def current_view():
    """The MDI area's current sub window: the view the main window holds as
    the active one and shows. Not activeSubWindow(), which is none while the
    main window is not the active window (a hidden desktop), nor
    FreeCADGui.activeView(), which answers the active document's own view
    whichever view the window holds"""
    mdi = mw().findChild(QtWidgets.QMdiArea)
    sub = mdi.currentSubWindow() if mdi else None
    return sub.windowTitle() if sub else None


def theme(name):
    ok = FreeCADGui.applyTheme(name)
    settle(1.5)
    return ok


def focus_panel():
    """The focus into a panel of an overlay, as a click in it leaves it"""
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == "Python console" and d.widget() is not None:
            d.widget().setFocus()
            settle(0.3)
            return QtWidgets.QApplication.focusWidget() is not None
    return False


def sequence(doc_first):
    tag = "a document open from the start" if doc_first else "no document at first"
    if doc_first:
        FreeCAD.newDocument("First")
        settle(0.8)
    if not (theme("Classic") and theme("Dark")):
        check("%s: the themes apply" % tag, False)
        return
    # a settings save: the status bar toggled saves the window
    for _ in range(2):
        FreeCADGui.runCommand("Std_ViewStatusBar", 0)
        settle(0.3)
    settle(0.5)
    if not doc_first:
        FreeCAD.newDocument("Opened")
        settle(1.0)
    doc = FreeCAD.ActiveDocument
    focus_panel()
    theme("Light")
    settle(1.5)
    shown = overlays()
    title = current_view()
    check("%s, Light: the document's view is the active one" % tag,
          title is not None and title.startswith(doc.Label), title)
    check("%s, Light: the Left, Right and Bottom overlays are shown" % tag,
          len(shown) == 3 and all(shown.values()), shown)
    theme("Dark")
    shown = overlays()
    check("%s, Dark again: the overlays are shown" % tag,
          len(shown) == 3 and all(shown.values()), shown)
    theme("Classic")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.5)


def run():
    try:
        settle(1.0)
        sequence(doc_first=False)
        sequence(doc_first=True)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
