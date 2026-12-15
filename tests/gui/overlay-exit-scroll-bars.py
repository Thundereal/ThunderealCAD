"""The program exits cleanly with text in overlaid views (register 500).

At exit with the overlay panels on, the program crashed in its teardown
(dell, dark look; light exited cleanly that time): Qt deleting an overlay
deletes the docks in its splitter, a report view or console going sets its
scroll bars' range as its document goes, and the overlay scroll bars placed
again then asked every overlay for its rectangles -- QTabBar::count() of a
tab bar already deleted, SIGSEGV.

The fix: the overlays say they are going as the first of them is destroyed,
and nothing asks them for rectangles after that. An overlay is destroyed
only with the main window -- a theme laying the panels out again, the
Overlay preset, a dock moved in or out move docks between the same four --
so GT_KIND=Relay checks that a theme applied and applied again leaves the
scroll bars placed as before.

The overlays as dell's runs had them: one Std_DockOverlayAll from the
default profile. A use after free crashes only when the memory freed has been
used again: dell's TechDraw page script crashed 9 runs in 10 on main (here 5
of 5), while these rows exited cleanly on main here (3 of 3). They guard the
clean exit and a theme laid out again; the red is that script's. GT_KIND names the theme applied, Dark or Light; Relay applies Light,
Classic and Light again. Then more text than either view shows, so each has
a scroll range that its document's going changes. Claims:
  - both views are in an overlay, and each has a scroll range past its
    height;
  - Relay: after the three themes, a spreadsheet's laid-over scroll bars
    show on a scroll and neither stands under a shown overlay;
  - the program exits with status 0: the driver fails a run whose process
    died after DONE (scripts/gui-test.sh).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEME = os.environ.get("GT_KIND", "Dark")


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=600):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def overlay_of(w):
    while w is not None:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def find(class_name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className() == class_name:
            return w
    return None


def global_rect(w):
    return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())


def bars_placed():
    """A sheet's laid-over scroll bars, after a scroll: shown, and clear of
    every shown overlay"""
    doc = FreeCAD.newDocument("OverlayRelay")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "1")
    sheet.set("Z300", "2")
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle(2000)
    view = None
    for w in mw().findChildren(QtWidgets.QTableView):
        if w.isVisible() and w.metaObject().className() == "SpreadsheetGui::SheetTableView":
            view = w
    if not check("Relay: the sheet's view is open", view is not None):
        return
    bars = [b for b in view.findChildren(QtWidgets.QScrollBar)
            if b.objectName() in ("OverlayScrollBarV", "OverlayScrollBarH")]
    view.verticalScrollBar().setValue(view.verticalScrollBar().maximum() // 2)
    settle(500)
    shown = [b for b in bars if b.isVisible()]
    check("Relay: a scroll shows the laid-over bars", len(shown) == 2,
          [(b.objectName(), b.isVisible()) for b in bars])
    docks = [w for w in mw().findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::OverlayTabWidget"
             and w.isVisible() and w.count()]
    under = [(b.objectName(), global_rect(b).getRect(), global_rect(d).getRect())
             for b in shown for d in docks if global_rect(b).intersects(global_rect(d))]
    note("INFO Relay: overlays shown %s, bars %s" % (
        [global_rect(d).getRect() for d in docks], [global_rect(b).getRect() for b in shown]))
    check("Relay: there are overlays over the sheet", bool(docks), len(docks))
    check("Relay: neither bar stands under one", not under, under)


def run():
    try:
        themes = ["Light", "Classic", "Light"] if THEME == "Relay" else [THEME]
        for theme in themes:
            check("the %s theme applies" % theme, FreeCADGui.applyTheme(theme))
            settle(3500)
        mw().showNormal()
        mw().resize(1600, 1000)
        settle(500)
        # every dock overlaid, as one Std_DockOverlayAll from the default
        # profile lays them out (dell's runs)
        if find("Gui::PythonConsole") is None or overlay_of(find("Gui::PythonConsole")) is None:
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(2500)
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d.objectName() in ("Python console", "Report view"):
                d.toggleViewAction().setChecked(True)
                d.show()
        settle(1000)
        FreeCAD.newDocument("OverlayExit")
        for i in range(300):
            FreeCAD.Console.PrintMessage("A line of the report view, number %d\n" % i)
        for i in range(120):
            FreeCADGui.doCommand("Line%d = 'a line for the console, number %d'" % (i, i))
        settle(1500)
        for name, cls in (("the report view", "Gui::DockWnd::ReportOutput"),
                          ("the Python console", "Gui::PythonConsole")):
            w = find(cls)
            tab = overlay_of(w) if w is not None else None
            if not check("%s is in an overlay" % name, tab is not None,
                         tab.objectName() if tab is not None else None):
                continue
            bar = w.verticalScrollBar()
            check("%s has a scroll range past its height" % name, bar.maximum() > 0,
                  (bar.minimum(), bar.maximum()))
        if THEME == "Relay":
            bars_placed()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
