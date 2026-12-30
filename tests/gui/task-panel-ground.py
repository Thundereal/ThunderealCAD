"""Between its boxes a task panel shows the look's ground, not the desktop's (1446).

In Dark, docked, there was a light frame round every box and below the last:
the scroll area had its page paint a ground of the palette, which is the
desktop's. And the table of BIM's Grid panel was white in every look.

Claims, in Classic, Light and Dark, docked: beside the first box and below the
last the panel has the colour it has round the OK button; the table has the
colour of the lists of this look.

Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""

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


def cls(w):
    return w.metaObject().className()


def dock():
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget):
        if cls(w) == "Gui::TaskView::TaskView":
            view = w
            while w is not None and not isinstance(w, QtWidgets.QDockWidget):
                w = w.parentWidget()
            return w, view
    return None, None


def near(a, b):
    return all(abs(p - q) <= 12 for p, q in zip(a.getRgb()[:3], b.getRgb()[:3]))


class Panel:
    """A panel with one box of text and one table, none with a colour of its own"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Ground")
        layout = QtWidgets.QVBoxLayout(self.form)
        layout.addWidget(QtWidgets.QLabel("A text"))
        self.table = QtWidgets.QTableWidget(self.form)
        layout.addWidget(self.table)


def pixel(widget, x, y):
    """What the window shows at a place of the widget"""
    window = widget.window()
    at = widget.mapTo(window, QtCore.QPoint(x, y))
    return window.grab(QtCore.QRect(at, QtCore.QSize(1, 1))).toImage().pixelColor(0, 0)


def grounds(look):
    """Beside the first box and below the last, against the ground of the OK button"""
    panel, view = dock()
    page = [w for w in view.findChildren(QtWidgets.QScrollArea) if w.isVisible()][0]
    box = page.widget()
    ground = pixel(view, view.width() // 2, 4)
    beside = pixel(page.viewport(), 3, 30)
    below = pixel(page.viewport(), page.viewport().width() // 2, page.viewport().height() - 4)
    said = (ground.name(), beside.name(), below.name(), cls(box))
    check(look + ": beside a box the panel has the look's ground", near(beside, ground), said)
    check(look + ": below the last box too", near(below, ground), said)


def table_ground(table):
    view = table.viewport()
    return pixel(view, view.width() - 5, view.height() - 5)


def run():
    try:
        for look in ("Classic", "Light", "Dark"):
            Gui.applyTheme(look)
            settle(1.5)
            for _ in range(4):
                panel, view = dock()
                if panel.parent() is Gui.getMainWindow():
                    break
                Gui.runCommand("Std_DockOverlayAll")
                settle(1.0)
            doc = App.newDocument("Ground")
            settle(0.3)
            plain = Panel()
            Gui.Control.showDialog(plain)
            settle(0.8)
            grounds(look)
            list_ground = table_ground(plain.table)
            Gui.getMainWindow().grab().save(os.path.join(OUT, look + ".png"))
            Gui.Control.closeDialog()
            settle(0.3)
            try:
                import Arch
            except ImportError:
                note("INFO BIM is not built")
            else:
                grid = Arch.makeGrid()
                doc.recompute()
                Gui.ActiveDocument.setEdit(grid)
                settle(0.8)
                tables = [
                    t
                    for t in dock()[1].findChildren(QtWidgets.QTableWidget)
                    if t.isVisible() and t.viewport().height() > 20
                ]
                if check(look + ": the grid's panel is open", len(tables) == 1, len(tables)):
                    has = table_ground(tables[0])
                    check(
                        look + ": its table has the ground of a table",
                        near(has, list_ground),
                        (has.name(), list_ground.name()),
                    )
                    tables[0].grab().save(os.path.join(OUT, look + "-grid.png"))
                Gui.ActiveDocument.resetEdit()
                settle(0.3)
            App.closeDocument(doc.Name)
            settle(0.2)
    except Exception:
        note("FAIL " + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
