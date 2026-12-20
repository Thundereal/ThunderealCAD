"""A theme never opens a panel the user closed (register 755).

A theme's overlay layout -- the Overlay preset the light and dark themes name
(register 477) -- lists the panels each overlay holds, the Report view and the
Selection view among them. Applying it put every panel it named in its overlay
and showed it, closed or not; held in an overlay it was then saved shown (733),
and Classic, taking the panels out again, left it docked and open. The ruling:
the overlay layout says where a panel goes, not whether it is open.

A document open, saves made by a workbench switch (DockWindowManager::setup).
Claims:
  1. the Report view and the Selection view, closed by hand in Classic, stay
     closed through Dark and through Classic after it, and are saved closed;
  2. control: the tree, open in Classic, goes into its overlay in Dark;
  3. after Dark, the bottom overlay's saved members no longer name the closed
     panels, so they stay closed at the next start too;
  4. the Report view opened after Dark (View > Panels) goes into the bottom
     overlay, where the layout puts it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

CLOSE = [("Report view", "Std_ReportView"), ("Selection view", "Std_SelectionView")]
OPEN = ("Tree view", "Std_TreeView")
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


def members(panel):
    return FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + panel).GetString(
        "Widgets")


def overlay_of(d):
    """the overlay panel holding the dock, by name, or None"""
    w = d.parentWidget() if d else None
    while w is not None:
        if w.objectName() in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
            return w.objectName()
        w = w.parentWidget()
    return None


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


def stay_closed(tag):
    for name, key in CLOSE:
        d = dock(name)
        check("%s: the %s closed by hand stays closed, saved closed" % (tag, name),
              d is not None and not d.isVisible() and not saved(key),
              "visible %s in %s, saved %s" % (d.isVisible() if d else None,
                                              overlay_of(d) or "the main window", saved(key)))


def toggle(d):
    d.toggleViewAction().trigger()   # the user ticks or unticks it in View > Panels
    settle(1.0)


def run():
    try:
        theme("Classic")
        FreeCAD.newDocument("ClosedPanels")
        settle(2.0)
        for name, _key in CLOSE:
            d = dock(name)
            if d is not None and not d.isVisible():
                toggle(d)   # open first, so that the close is the user's
            if d is not None and d.isVisible():
                toggle(d)
        save()
        stay_closed("1. Classic")
        tree = dock(OPEN[0])
        note("INFO Classic: the tree visible %s in %s" % (
            tree.isVisible() if tree else None, overlay_of(tree) or "the main window"))

        theme("Dark")
        check("2. control: the tree, open, goes into its overlay in Dark",
              tree is not None and tree.isVisible() and overlay_of(tree) is not None,
              "visible %s in %s" % (tree.isVisible() if tree else None, overlay_of(tree)))
        save()
        stay_closed("1. Dark")
        bottom = members("OverlayBottom")
        check("3. Dark: the bottom overlay's saved members name neither closed panel",
              not any(name in bottom.split(",") for name, _k in CLOSE), repr(bottom))

        report = dock(CLOSE[0][0])
        if report is not None:
            toggle(report)
        check("4. Dark: the Report view opened goes into the bottom overlay",
              report is not None and report.isVisible() and overlay_of(report) == "OverlayBottom",
              "visible %s in %s" % (report.isVisible() if report else None, overlay_of(report)))
        if report is not None and report.isVisible():
            toggle(report)   # closed again by hand
        save()

        theme("Classic")
        save()
        stay_closed("1. Classic after Dark")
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
