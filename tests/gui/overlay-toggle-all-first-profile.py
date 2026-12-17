"""F4 (Std_DockOverlayAll) overlays and docks every panel in turn, from a new
user's first profile (register 633).

The seed is g1pro's fresh home (register 480, task-panel-width-overlay.user.cfg):
the Combo View alone in the right overlay, its stored Width 150, the tree, the
properties and the Python console docked. There the right overlay held two
tabs for its one member, the Combo View: the first F4 docked the Combo View
and took one tab away, the other stayed with no panel behind it, and from then
on every F4 docked everything again -- OverlayManager's toggle docks all
whenever any overlay has a tab -- so F4 never overlaid anything.

Claims, at the start and after each of three F4s (dock all, overlay all, dock
all):
  - every overlay has one tab per panel in it, no more;
  - after the first: no panel is in an overlay;
  - after the second: every panel shown is in an overlay -- the tree, the
    properties, the Python console and the Combo View;
  - after the third: no panel is in an overlay.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PANELS = ("Tree view", "Property view", "Python console", "Combo View")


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


def cls(w):
    return w.metaObject().className()


def overlays():
    return [w for w in mw().findChildren(QtWidgets.QTabWidget)
            if cls(w) == "Gui::OverlayTabWidget"]


def where(dock):
    w = dock
    while w is not None and cls(w) != "Gui::OverlayTabWidget":
        w = w.parentWidget()
    return w.objectName() if w is not None else None


def panels():
    """the panels shown, by name: the overlay each is in, or None"""
    out = {}
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() in PANELS and d.toggleViewAction().isChecked():
            out[d.objectName()] = where(d)
    return out


def tabs_match(tag):
    counts = []
    for o in overlays():
        sp = o.findChild(QtWidgets.QSplitter)
        members = sp.count() if sp is not None else 0
        counts.append((o.objectName(), o.count(), members))
    check("%s: every overlay has one tab per panel in it" % tag,
          all(tabs == members for _, tabs, members in counts), counts)


def run():
    try:
        mw().showNormal()
        mw().resize(1600, 1000)
        settle(1500)
        doc = FreeCAD.newDocument("ToggleAll")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(1500)
        start = panels()
        note("INFO start: %s" % start)
        check("start: the Combo View is in the right overlay, the rest docked",
              start.get("Combo View") == "OverlayRight"
              and all(start.get(n, "missing") is None for n in PANELS[:3]), start)
        tabs_match("start")
        for i, overlaid in ((1, False), (2, True), (3, False)):
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(3000)
            now = panels()
            tag = "F4 %d" % i
            note("INFO %s: %s" % (tag, now))
            if overlaid:
                check("%s: every panel shown is in an overlay" % tag,
                      len(now) == len(PANELS) and all(now.values()), now)
            else:
                check("%s: no panel is in an overlay" % tag,
                      len(now) == len(PANELS) and not any(now.values()), now)
            tabs_match(tag)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
