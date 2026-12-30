# SPDX-License-Identifier: LGPL-2.1-or-later
"""Laid over the 3D view a task panel is clear between its boxes in every style (1520).

Qt's windows11 style fills the frame of a scroll area with the ground of a list. The
page of a task panel scrolls: over the 3D view its boxes stood on that opaque ground,
seen as a light line round each. Here the scroll area is given a style that fills its
frame, so that this is claimed on every system.

Claims, clear of the panel's box, for a panel in its view and for one in the overlaid
dock, opened before the dock was overlaid and after:
  - nothing is drawn there, and so it is after another theme is chosen with the
    panel open and the first one again;
  - docked again, the page and its viewport paint no ground of their own (1446), and
    the frame is drawn.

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
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)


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


def above(widget, name):
    """The nearest widget of this class that holds the given one"""
    while widget is not None and cls(widget) != name:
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


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("One box")
        layout = QtWidgets.QVBoxLayout(self.form)
        layout.addWidget(QtWidgets.QLabel("A text"))


def opened():
    """A panel, and the scroll area of its page, which fills its frame"""
    panel = Panel()
    FreeCADGui.Control.showDialog(panel)
    settle()
    area = above(panel.form, "QScrollArea")
    area.setStyle(FILLS)
    settle(0.2)
    return panel, area


def alpha_below(panel, area, top):
    """How opaque `top` is half way between the panel's box and the end of its page"""
    box = above(panel.form, "Gui::TaskView::TaskBox") or panel.form
    port = area.viewport()
    under = box.mapTo(top, QtCore.QPoint(box.width() // 2, box.height()))
    end = port.mapTo(top, QtCore.QPoint(0, port.height())).y()
    if end - under.y() < 20:
        return "no room below the box: %d" % (end - under.y())
    image = top.grab().toImage()
    ratio = image.devicePixelRatio()
    return image.pixelColor(int(under.x() * ratio), int((under.y() + end) / 2 * ratio)).alpha()


def no_ground(area):
    return not area.viewport().autoFillBackground() and not area.widget().autoFillBackground()


def dock_overlaid(overlaid):
    """Lays the docks over the view or takes them back; the task view's dock is told"""
    for _ in range(3):
        view = [w for w in QtWidgets.QApplication.allWidgets()
                if cls(w) == "Gui::TaskView::TaskView"][0]
        holder = above(view, "Gui::OverlayTabWidget")
        if (holder is not None) == overlaid:
            return holder
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1.0)
    raise RuntimeError("the docks do not change")


def clear(name, panel, area, top, in_dock):
    """The claims for a panel laid over the view, its picture in `top`"""
    found = alpha_below(panel, area, top)
    check(name + "nothing is drawn below its box", found == 0, found)
    for theme in ("Dark", "Classic"):
        FreeCADGui.applyTheme(theme)
        settle(1.5)
        # the area's own again: on Windows Classic's style fills by itself
        area.setStyle(FILLS)
        settle(0.2)
        if in_dock:
            # a theme may bring a layout, with the docks not overlaid
            top = dock_overlaid(True)
            settle()
        found = alpha_below(panel, area, top)
        check(name + "nor after a change to " + theme, found == 0, found)


def in_the_view():
    VIEW.SetBool("TaskPanelInView", True)
    panel, area = opened()
    host = above(panel.form, "Gui::TaskView::TaskPanelHost")
    if check("in its view: setup, the panel is over it", host is not None):
        clear("in its view: ", panel, area, host, False)
    FreeCADGui.Control.closeDialog()
    VIEW.SetBool("TaskPanelInView", False)
    settle()


def in_the_dock(first):
    name = "opened %s the dock was overlaid: " % first
    if first == "after":
        dock_overlaid(True)
    panel, area = opened()
    if first == "before":
        check(name + "docked, the page has no ground of its own", no_ground(area))
    holder = dock_overlaid(True)
    if check(name + "setup, the panel is seen", panel.form.isVisible()):
        clear(name, panel, area, holder, True)
        panel.form.window().grab().save(os.path.join(OUT, "overlaid-%s.png" % first))
    dock_overlaid(False)
    FILLS.asked = 0
    area.update()
    settle()
    check(name + "docked again, the page has no ground of its own", no_ground(area))
    check(name + "docked again, its frame is drawn", FILLS.asked > 0, FILLS.asked)
    FreeCADGui.Control.closeDialog()
    settle()


def run():
    global FILLS
    try:
        FILLS = Fills("Fusion")
        doc = FreeCAD.newDocument("Clear")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle()
        dock_overlaid(False)
        FreeCADGui.applyTheme("Classic")
        settle(1.0)
        in_the_view()
        in_the_dock("before")
        in_the_dock("after")
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    VIEW.SetBool("TaskPanelInView", False)
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1500, run)
