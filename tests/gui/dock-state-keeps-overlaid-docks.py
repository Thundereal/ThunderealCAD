"""A panel held in an overlay is a panel the user has: its saved state says shown (register 733).

The light and dark themes put every panel in an overlay (register 477). The dock
windows' saved state (BaseApp/MainWindow/DockWindows/Std_<panel>) was each
QDockWidget's own visibility, and a dock in an overlay is not visible whenever its
overlay is not -- with no document open, for one. A save then (a workbench switch,
a dock moved, the program's end) wrote every panel closed, and the next preference
pack applied, which reloads that state, hid them all: the tree, the property view
and the Combo View gone, back only through View > Panels. On the Mac a pack whose
overlay reload takes the panels out of their overlays (Classic) shows them again
and saves them shown, which hides that there; the saved state is claimed itself.
(Light after such a save hides them on the Mac for a reason of its own too, the
overlay's reload: register 754.)

The save is the one a workbench switch makes (DockWindowManager::setup). Claims:
  1. after the save in Dark with no document open, the saved state says the tree,
     the property view and the Combo View are shown;
  2. then, a document open, Classic applied twice: the tree, the property view and
     the Combo View are visible after each;
  3. control: the Python console, closed by hand in Dark's overlay with a document
     open and saved, is saved closed and is still closed after each Classic.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

PANELS = [("Tree view", "Std_TreeView"), ("Property view", "Std_PropertyView"),
          ("Combo View", "Std_ComboView")]
CLOSED = ("Python console", "Std_PythonView")
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def dock(name):
    for d in mw().findChildren(QtWidgets.QDockWidget, name):
        return d
    return None


def saved(key):
    return FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows").GetBool(key, False)


def where(d):
    p = d.parentWidget() if d else None
    return p.metaObject().className() if p else None


def theme(name):
    ok = FreeCADGui.applyTheme(name)
    settle(2.5)
    note("INFO %s applied: %s" % (name, ok))
    return ok


def save():
    """DockWindowManager::setup() saves the state first: a workbench switch"""
    here = FreeCADGui.activeWorkbench().name()
    other = "PartWorkbench" if here != "PartWorkbench" else "PartDesignWorkbench"
    FreeCADGui.activateWorkbench(other)
    settle(1.0)
    FreeCADGui.activateWorkbench(here)
    settle(1.0)
    note("INFO saved by switching %s -> %s -> %s" % (here, other, here))


def panels_shown(tag):
    seen = []
    for name, _key in PANELS:
        d = dock(name)
        seen.append("%s %s in %s" % (name, d.isVisible() if d else None, where(d)))
    check("%s: the tree, the property view and the Combo View are visible" % tag,
          all(dock(n) is not None and dock(n).isVisible() for n, _k in PANELS), ", ".join(seen))


def console_closed(tag):
    d = dock(CLOSED[0])
    check("%s: the Python console closed by hand stays closed" % tag,
          d is not None and not d.isVisible(),
          "visible %s in %s, saved %s" % (d.isVisible() if d else None, where(d), saved(CLOSED[1])))


def run():
    try:
        theme("Classic")
        theme("Dark")
        held = dock(PANELS[0][0])
        note("INFO Dark, no document: the tree visible %s in %s" % (
            held.isVisible() if held else None, where(held)))
        save()
        check("1. saved in Dark with no document: the tree, the property view and the "
              "Combo View are saved shown", all(saved(k) for _n, k in PANELS),
              ", ".join("%s=%s" % (k, saved(k)) for _n, k in PANELS))
        FreeCAD.newDocument("DockState")
        settle(2.0)
        d = dock(CLOSED[0])
        note("INFO Dark, a document open: the console visible %s in %s" % (
            d.isVisible() if d else None, where(d)))
        if d is not None and d.isVisible():
            d.toggleViewAction().trigger()   # the user unticks it in View > Panels
            settle(1.0)
        check("3. control: the console is closed by hand in Dark's overlay",
              d is not None and not d.isVisible(), "visible %s in %s" % (
                  d.isVisible() if d else None, where(d)))
        save()
        check("3. control: the console closed by hand is saved closed",
              not saved(CLOSED[1]), "%s=%s" % (CLOSED[1], saved(CLOSED[1])))
        theme("Classic")
        panels_shown("2. Classic")
        console_closed("3. Classic")
        theme("Classic")
        panels_shown("2. Classic again")
        console_closed("3. Classic again")
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCADGui.applyTheme("Classic")
        except Exception:
            pass
        settle(0.5)
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
