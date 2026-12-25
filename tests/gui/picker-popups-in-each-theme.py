"""The popups of the material picker and of the sheet's colour picker are readable in every theme.

Both open in a frame of their own window, which takes no ground from the panel it belongs to:
in the Dark theme they stood on the system's light ground, and the names of the materials, and
the "..." on the button for another colour, were drawn on it in the theme's white. The same
fault as in the popup of a panel's row (control-row-popup-in-each-theme.py).

Claims, in Classic, Light and Dark:
  - the material picker's names are drawn at a contrast of 4.5 at least (WCAG's for text) on
    the ground that is there, read from the picture;
  - so is the "..." of the sheet's colour picker;
  - in Dark the ground of both is dark, in the others light.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def wait(cond, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        pump(0.05)
    return False


def light(colour):
    """The relative luminance of a colour (WCAG 2)"""

    def part(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * part(colour.redF())
        + 0.7152 * part(colour.greenF())
        + 0.0722 * part(colour.blueF())
    )


def contrast(a, b):
    a, b = light(a), light(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def popups():
    return [
        w
        for w in QtWidgets.QApplication.topLevelWidgets()
        if w.isVisible() and w.windowType() == QtCore.Qt.Popup
    ]


def best_contrast(image, rect):
    """The ground of a part of a picture -- its most frequent colour -- and the contrast of the
    pixel farthest from it"""
    scale = image.devicePixelRatio()
    colours = {}
    for x in range(int(rect.left() * scale), int(rect.right() * scale)):
        for y in range(int(rect.top() * scale), int(rect.bottom() * scale)):
            if image.valid(x, y):
                name = image.pixelColor(x, y).rgb()
                colours[name] = colours.get(name, 0) + 1
    ground = QtGui.QColor(max(colours, key=colours.get))
    return ground, max(contrast(QtGui.QColor(c), ground) for c in colours)


def judge(theme, what, image, rect):
    ground, best = best_contrast(image, rect)
    check("%s: %s can be read" % (theme, what), best >= 4.5, "%.1f on %s" % (best, ground.name()))
    return ground


def overlay_of(w):
    while w:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def over_the_view(theme):
    """The material picker in a panel laid over the 3D view, at its left: a panel there takes
    its text from a sheet of its own, for what lies behind it"""
    mw = FreeCADGui.getMainWindow()
    dock = [d for d in mw.findChildren(QtWidgets.QDockWidget)
            if d.objectName() == "Property view"][0]
    laid = overlay_of(dock)
    for _ in range(3):
        if overlay_of(dock):
            break
        FreeCADGui.runCommand("Std_DockOverlayAll")
        wait(lambda: overlay_of(dock), 3)
        pump(0.5)
    if check(theme + ": a panel is laid over the view", overlay_of(dock)):
        dock.show()
        dock.raise_()
        material(theme + ", over the view", dock.widget())
    if not laid:
        FreeCADGui.runCommand("Std_DockOverlayAll")
        pump(1)


def material(theme, panel=None):
    mw = FreeCADGui.getMainWindow()
    # in a panel: as a child of what it holds, over its top
    host = QtWidgets.QWidget(panel) if panel else QtWidgets.QDialog(mw)
    layout = QtWidgets.QVBoxLayout(host)
    picker = FreeCADGui.UiLoader().createWidget("MatGui::MaterialTreeWidget", host)
    layout.addWidget(picker)
    host.resize(min(320, panel.width()) if panel else 320, 80)
    host.show()
    host.raise_()
    pump(0.5)
    button = [b for b in picker.findChildren(QtWidgets.QPushButton) if b.isVisible()][0]
    # The box opens its list when it gets the keyboard, and in a dialog it may have got it by
    # now: a click on the button would close it again
    if panel:
        # Over the view the pointer has to be on the panel, as a user's is: with it elsewhere
        # the list is mostly gone again after a fifth of a second
        QtGui.QCursor.setPos(button.mapToGlobal(button.rect().center()))
        pump(0.5)
    if not popups():
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    if not check(theme + ": the material picker opens", wait(popups)):
        return
    pump(0.5)
    box = popups()[0]
    tree = box.findChild(QtWidgets.QTreeView)
    image = box.grab().toImage()
    image.save(os.path.join(OUT, theme + "-material.png"))
    # The first row: a heading, text alone
    rect = tree.visualRect(tree.model().index(0, 0))
    rect.moveTopLeft(tree.viewport().mapTo(box, rect.topLeft()))
    judge(theme, "a material picker's row", image, rect)
    # Beside the filter's box, below the tree: the frame's own ground
    ground = image.pixelColor(int(4 * image.devicePixelRatio()), image.height() - 4)
    check(
        theme + ": the material picker's ground is "
        + ("dark" if theme.startswith("Dark") else "light"),
        (light(ground) < 0.2) == theme.startswith("Dark"),
        ground.name(),
    )
    box.close()
    host.close()
    host.deleteLater()
    wait(lambda: not popups())


def sheet(theme, view):
    mw = FreeCADGui.getMainWindow()
    FreeCADGui.activateWorkbench("SpreadsheetWorkbench")
    view.doubleClicked()

    def pickers():
        return [
            b
            for b in mw.findChildren(QtWidgets.QPushButton)
            if b.isVisible() and "ColorPicker" in b.metaObject().className()
        ]

    if not check(theme + ": the sheet has its colour pickers", wait(pickers)):
        return
    seen = []

    # The picker waits in a loop of its own while its popup is open
    def look():
        for box in popups():
            image = box.grab().toImage()
            image.save(os.path.join(OUT, theme + "-sheet.png"))
            more = [
                w
                for w in box.findChildren(QtWidgets.QWidget)
                if "ColorPickerButton" in w.metaObject().className()
            ]
            seen.append((image, more[0].geometry().adjusted(4, 4, -4, -4) if more else None))
            box.close()

    QtCore.QTimer.singleShot(800, look)
    QtTest.QTest.mouseClick(pickers()[0], QtCore.Qt.LeftButton)
    wait(lambda: seen, 5)
    if not check(theme + ": the colour picker opens", bool(seen) and seen[0][1] is not None):
        return
    image, rect = seen[0]
    ground = judge(theme, "the colour picker's button for another colour", image, rect)
    check(
        theme + ": the colour picker's ground is " + ("dark" if theme == "Dark" else "light"),
        (light(ground) < 0.2) == (theme == "Dark"),
        ground.name(),
    )


def run():
    doc = FreeCAD.newDocument("Pickers")
    cells = doc.addObject("Spreadsheet::Sheet", "Cells")
    doc.recompute()
    # a 3D view, for a panel to lie over
    FreeCAD.setActiveDocument(FreeCAD.newDocument("View").Name)
    pump(1)
    for theme in ("Classic", "Light", "Dark"):
        FreeCADGui.applyTheme(theme)
        pump(2)
        FreeCADGui.activateView("Gui::View3DInventor", True)
        pump(0.5)
        material(theme)
        over_the_view(theme)
        sheet(theme, cells.ViewObject)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(1500, main)
