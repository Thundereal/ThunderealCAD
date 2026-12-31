# SPDX-License-Identifier: LGPL-2.1-or-later
"""Laid over the 3D view a list or a text is clear between its lines in every style (1533).

Qt's windows11 style fills the frame of a scroll area with the ground of a list. In
the overlay look the Python console, the Report view and lists of the Transaction log
stood on it, white, over the 3D view. Here each of them is given a style that fills its
frame, so that this is claimed on every system.

Claims, for every list, tree and text seen in the overlaid docks, the console and the
Report view among them:
  - with that style it is as clear as with one that fills no frame;
  - the console, the Report view and the tree draw no frame, and a field inside a panel
    (the Transaction log's) has a line that shows where it ends;
  - so it is after Light and Dark are chosen, and the first one again;
  - docked again, the frame of the console and of the Report view is drawn.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
NAMED = ("Gui::PythonConsole", "Gui::DockWnd::ReportOutput")
FILL_THEIR_DOCK = NAMED + ("Gui::TreeWidget",)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def cls(w):
    return w.metaObject().className()


def above(widget, *names):
    while widget is not None and cls(widget) not in names:
        widget = widget.parentWidget()
    return widget


class Fills(QtWidgets.QProxyStyle):
    """Fills a frame with the ground of a list, as Qt's windows11 style does"""

    asked = 0

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QtWidgets.QStyle.PE_Frame:
            self.asked += 1
            painter.fillRect(option.rect, option.palette.brush(QtGui.QPalette.Base))
        super().drawPrimitive(element, option, painter, widget)


def areas(in_overlay=True):
    """The lists, trees and texts seen in the docks, with what each is called"""
    out = []
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QAbstractScrollArea):
        # what is in a box of a panel or in a dialog keeps its own look
        if (not w.isVisible() or min(w.viewport().width(), w.viewport().height()) < 20
                or isinstance(w, QtWidgets.QHeaderView)
                or above(w, "QMdiArea", "Gui::ViewArea", "Gui::TaskView::TaskBox")):
            continue
        dock = w
        while dock is not None and not isinstance(dock, QtWidgets.QDockWidget):
            dock = dock.parentWidget()
        if dock is not None and (above(w, "Gui::OverlayTabWidget") is not None) == in_overlay:
            out.append((w, "%s in %s" % (w.objectName() or cls(w), dock.objectName())))
    return out


def least_alpha(w):
    """How opaque the clearest place of its viewport is"""
    top = above(w, "Gui::OverlayTabWidget")
    port = w.viewport()
    image = top.grab(QtCore.QRect(port.mapTo(top, QtCore.QPoint(0, 0)), port.size())).toImage()
    return min((image.pixelColor(x, y).alpha()
                for x in range(2, image.width() - 2, 9)
                for y in range(2, image.height() - 2, 3)), default=None)


def has_an_edge(w):
    """Whether a line is drawn along its upper edge"""
    image = w.grab().toImage()
    y = [max(image.pixelColor(x, y).alpha() for x in range(8, image.width() - 8, 5))
         for y in range(3)]
    return max(y) > 0


def overlaid(on):
    """Lays the docks over the view or takes them back"""
    for dock in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if dock.objectName() in ("Python console", "Report view", "Transaction log"):
            dock.show()
        elif dock.objectName() == "Animation":
            dock.hide()  # the others need its room
    settle(0.5)
    for _ in range(3):
        one = [w for w in QtWidgets.QApplication.allWidgets() if cls(w) == NAMED[0]][0]
        if (above(one, "Gui::OverlayTabWidget") is not None) == on:
            return
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1.5)
    raise RuntimeError("the docks do not change")


def clear(when):
    seen = areas()
    names = [cls(w) for w, _ in seen]
    check(when + "setup: the console and the Report view are seen", set(NAMED) <= set(names), names)
    found = []
    for style in (PLAIN, FILLS):
        for w, _ in seen:
            w.setStyle(style)
        settle(0.5)
        found.append([least_alpha(w) for w, _ in seen])
    for (w, name), plain, filled in zip(seen, *found):
        if cls(w) in FILL_THEIR_DOCK:
            FILLS.asked = 0
            w.grab()
            check(when + name + " draws no frame", not FILLS.asked, FILLS.asked)
        elif "Transaction" in name and w.frameWidth():
            check(when + name + " shows where it ends", has_an_edge(w))
        check(when + name + " is as clear with a filled frame", plain == filled, (plain, filled))
    # the program's own again, whichever that is: one kept from before a change of
    # theme is deleted by now
    for w, _ in seen:
        w.setStyle(None)
    check(when + "setup: some are clear", found[0].count(0) >= 2, found[0])


def run():
    global FILLS, PLAIN
    try:
        FILLS, PLAIN = Fills("Fusion"), QtWidgets.QProxyStyle("Fusion")
        doc = FreeCAD.newDocument("Clear")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.applyTheme("Classic")
        settle(1.0)
        overlaid(True)
        FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, "overlaid.png"))
        clear("")
        for theme in ("Light", "Dark", "Classic"):
            FreeCADGui.applyTheme(theme)
            settle(1.5)
            overlaid(True)  # a theme may bring a layout, with the docks not overlaid
            FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, "after-%s.png" % theme))
            clear("after a change to %s: " % theme)
        overlaid(False)
        for w, name in areas(False):
            if cls(w) in NAMED:
                w.setStyle(FILLS)
                FILLS.asked = 0
                w.repaint()
                settle(0.2)
                check("docked again, the frame is drawn: " + name, FILLS.asked > 0, FILLS.asked)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    for name in FreeCAD.listDocuments():
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
