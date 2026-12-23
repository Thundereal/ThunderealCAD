"""The corner handles of a view cell and the borders between cells explain themselves.

Register 963: "also add some tooltip to the handle when mouse over for instructions".

Claims, for a view split in two side by side:
  - both corner handles of a cell answer the cursor's rest on them with a tool tip
    that tells of the split, of the view added beside, of the closes, and of Esc;
  - the border between the cells answers with one that tells of the resize, of the
    close by dragging and by right-click, and of Esc;
  - a press, which starts a drag, takes the tool tip away.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec_()


def tip_of(widget):
    """What the widget shows when the cursor rests on it"""
    QtWidgets.QToolTip.hideText()
    settle(500)
    pos = widget.rect().center()
    QtWidgets.QApplication.sendEvent(widget, QtGui.QHelpEvent(
        QtCore.QEvent.ToolTip, pos, widget.mapToGlobal(pos)))
    settle(100)
    return QtWidgets.QToolTip.text().replace("\n", " ") if QtWidgets.QToolTip.isVisible() else ""


def mouse(widget, what, button, held):
    pos = widget.rect().center()
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
        what, QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)),
        button, held, Qt.NoModifier))


def scenario():
    doc = FreeCAD.newDocument("HandleTips")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle()
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(600)
    mw = FreeCADGui.getMainWindow()
    zones = [w for w in mw.findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::ViewAreaZone" and w.isVisible()]
    borders = [w for w in mw.findChildren(QtWidgets.QSplitterHandle)
               if w.isVisible() and w.parentWidget().metaObject().className()
               == "Gui::ViewAreaSplitter"]
    if not check("two cells: four corner handles and a border",
                 len(zones) == 4 and len(borders) == 1, (len(zones), len(borders))):
        return
    for i, zone in enumerate(zones):
        tip = tip_of(zone)
        for part in ("Drag into this view to split it, or all the way across to close it.",
                     "Drag into the view beside it to add a view there, or all the way across "
                     "to close that view, or the whole row or column there.",
                     "Esc cancels while dragging."):
            check(f"corner {i}: says \"{part}\"", part in tip, tip)
    tip = tip_of(borders[0])
    for part in ("Drag to resize the views. Drag all the way across a view, or across a whole "
                 "row or column, to close it.",
                 "Right-click to close the view, row or column on either side.",
                 "Esc cancels while dragging."):
        check(f"border: says \"{part}\"", part in tip, tip)
    for name, widget in (("corner", zones[0]), ("border", borders[0])):
        shown = bool(tip_of(widget))
        mouse(widget, QtCore.QEvent.MouseButtonPress, Qt.LeftButton, Qt.LeftButton)
        settle(600)
        check(f"{name}: the press that starts a drag takes the tip away",
              shown and not QtWidgets.QToolTip.isVisible(), shown)
        # any other button gives the drag up
        mouse(widget, QtCore.QEvent.MouseButtonPress, Qt.RightButton,
              Qt.LeftButton | Qt.RightButton)
        mouse(widget, QtCore.QEvent.MouseButtonRelease, Qt.LeftButton, Qt.NoButton)
        settle(100)


def run():
    try:
        OPEN_VIEW.SetInt("MinimumCellSize", 200)
        scenario()
    except Exception:
        note("FAIL ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        OPEN_VIEW.RemInt("MinimumCellSize")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
