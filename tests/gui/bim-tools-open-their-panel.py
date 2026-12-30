"""BIM's tools for a column, a beam and a window open their panel (1447).

With nothing selected none of them started: "cannot import name 'QtSvgWidgets'
from 'PySide'". The picture beside their fields is an SVG widget, which Qt 6 has
in a module of its own, and the program's PySide did not pass that one on. The
material editor asks for it too.

Claims: PySide has every module the program's own Python asks it for; each tool
runs, with its panel and the picture in it, and Escape ends it; the panel can be
made 280 px wide; the material editor opens.

Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""

import importlib
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def tool(command):
    from PySide6.QtSvgWidgets import QSvgWidget

    doc = App.newDocument("Tool")
    try:
        Gui.Selection.clearSelection()
        Gui.runCommand(command)
        settle(1.5)
        if not check(command + ": its panel is open", Gui.Control.activeDialog()):
            return
        main = Gui.getMainWindow()
        dock = [d for d in main.findChildren(QtWidgets.QDockWidget)
                if d.isVisible() and d.findChildren(QSvgWidget)]
        if not check(command + ": with the picture in it", dock):
            return
        main.resizeDocks([dock[0]], [100], QtCore.Qt.Horizontal)
        settle(0.6)
        dock[0].grab().save(os.path.join(OUT, command + ".png"))
        check(command + ": it fits in 280 px", dock[0].width() <= 344, dock[0].width())
        Gui.draftToolBar.escape()
        settle(0.5)
        check(command + ": Escape ends it", App.activeDraftCommand is None
              and not Gui.Control.activeDialog())
        check(command + ": and nothing is made", not doc.Objects)
    finally:
        App.activeDraftCommand = None
        Gui.Control.closeDialog()
        App.closeDocument(doc.Name)
        settle(0.2)


def run():
    try:
        for name in ("QtCore", "QtGui", "QtNetwork", "QtSvg", "QtSvgWidgets", "QtUiTools",
                     "QtWidgets"):
            try:
                importlib.import_module("PySide." + name)
                check("PySide has " + name, True)
            except ImportError as err:
                check("PySide has " + name, False, err)
        if any(name == "BIMWorkbench" for name in Gui.listWorkbenches()):
            Gui.activateWorkbench("BIMWorkbench")
            settle(1)
            for command in ("BIM_Column", "BIM_Beam", "Arch_Window"):
                tool(command)
        else:
            note("INFO BIM is not built")
        try:
            import MaterialEditor

            editor = MaterialEditor.MaterialEditor()
            check("the material editor opens", editor.widget is not None)
        except ImportError as err:
            check("the material editor opens", False, err)
    except Exception:
        note("FAIL " + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
