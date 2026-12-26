"""What a row of controls has no room for is readable in every theme.

A narrow panel puts the controls it has no room for under a button, which opens them
in a popup (Gui::ControlRow: the Transaction log, the Animation timeline). In the Dark
theme the popup kept the system's light ground under the theme's white text: the check
boxes at its end could not be read. In Light it was the same fault, unseen, the two
grounds being nearly alike.

Claims, for the Transaction log's branch row in Classic, Light and Dark, with the panel
docked, floating, and laid over the 3D view:
  - every check box and label in the popup is drawn at a contrast of 4.5 at least
    (WCAG's for text) on the ground that is there, read from the picture;
  - in Dark the ground is dark, in the others light.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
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
    return (0.2126 * part(colour.redF()) + 0.7152 * part(colour.greenF())
            + 0.0722 * part(colour.blueF()))


def contrast(a, b):
    a, b = light(a), light(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def popup():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "ControlRowPopup" and w.isVisible():
            return w
    return None


def panel():
    for dock in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if dock.objectName() == "Transaction log":
            return dock
    return None


def branch_row_button(dock):
    """The button of the row the branch's box is in"""
    for button in dock.findChildren(QtWidgets.QToolButton, "ControlRowMore"):
        if button.parentWidget().objectName() != "diffCompareRow" and button.isVisible():
            return button
    return None


def look(theme, where, dock):
    try:
        look_at(theme, where, dock)
    finally:
        FreeCADGui._setOverlayTestPointer()


def look_at(theme, where, dock):
    name = "%s, %s" % (theme, where)
    if not wait(lambda: branch_row_button(dock)):
        check(name + ": the row has a button for what does not fit", False, dock.size())
        return
    # With the pointer: a panel over the view gives way to it, and takes the click. Set
    # for the overlays, not the system's: on a hidden desktop, where the tests go on
    # Windows, that one cannot be moved, and is the user's
    button = branch_row_button(dock)
    aim = button.mapToGlobal(button.rect().center())
    # The pointer cannot get to one that is not, and a panel over the view then
    # lets go of its popup: not to be read as the popup's own fault
    if not check(name + ": the button is on the screen",
                 button.screen().availableGeometry().contains(aim),
                 (aim.toTuple(), button.screen().availableGeometry().getRect(),
                  FreeCADGui.getMainWindow().size().toTuple())):
        return
    FreeCADGui._setOverlayTestPointer(aim.x(), aim.y())
    pump(0.5)
    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    if not wait(popup):
        check(name + ": the button opens the popup", False)
        return
    pump(0.3)
    if not check(name + ": the popup stays open", popup() is not None):
        return
    box = popup()
    image = box.grab().toImage()
    image.save(os.path.join(OUT, name.replace(", ", "-").replace(" ", "-") + ".png"))
    scale = image.devicePixelRatio()
    # Inside the frame's line, in the margin the controls stand in
    ground = image.pixelColor(int(3 * scale), int((box.height() - 4) * scale))
    check(name + ": the ground is " + ("dark" if theme == "Dark" else "light"),
          (light(ground) < 0.2) == (theme == "Dark"), ground.name())
    said = [w for w in box.findChildren(QtWidgets.QCheckBox) + box.findChildren(QtWidgets.QLabel)
            if w.isVisible() and w.isEnabled() and w.text()]
    if not check(name + ": there is text on it", len(said) > 0):
        return
    bad = []

    def drawn(w, first):
        """The best contrast of a widget's own pixels, inside its frame"""
        at = w.mapTo(box, QtCore.QPoint(0, 0))
        return max(contrast(image.pixelColor(int(x * scale), int(y * scale)), ground)
                   for x in range(at.x() + first, at.x() + w.width() - first)
                   for y in range(at.y() + 8, at.y() + w.height() - 8))

    buttons = [b for b in box.findChildren(QtWidgets.QPushButton) if b.isVisible()]
    # not the one with the keyboard: its frame is of the highlight's colour
    on = [drawn(b, 12) for b in buttons if b.isEnabled() and not b.hasFocus()]
    off = [drawn(b, 12) for b in buttons if not b.isEnabled()]
    check(name + ": a button that is off looks it", on and off and max(off) < 0.7 * min(on),
          "on %s, off %s" % (["%.1f" % c for c in on], ["%.1f" % c for c in off]))
    for w in said:
        # As drawn: of the widget's own pixels the one farthest from the ground,
        # past a check box's own box
        at = w.mapTo(box, QtCore.QPoint(0, 0))
        first = 22 if isinstance(w, QtWidgets.QCheckBox) else 0
        best = max(contrast(image.pixelColor(int(x * scale), int(y * scale)), ground)
                   for x in range(at.x() + first, min(at.x() + w.width(), box.width()) - 2)
                   for y in range(at.y() + 1, at.y() + w.height() - 1))
        if best < 4.5:
            bad.append("%s %.1f" % (w.text(), best))
    check(name + ": every text on it can be read", not bad, bad or "%d texts" % len(said))
    box.close()
    wait(lambda: popup() is None)


def run():
    mw = FreeCADGui.getMainWindow()
    doc = FreeCAD.newDocument("Popup")
    doc.UndoMode = 1
    doc.openTransaction("one")
    doc.addObject("App::FeatureTest", "Obj")
    doc.commitTransaction()
    dock = panel()
    if not check("the Transaction log is there", dock is not None):
        return
    for theme in ("Classic", "Light", "Dark"):
        FreeCADGui.applyTheme(theme)
        pump(2)
        dock.toggleViewAction().setChecked(True)
        dock.show()
        dock.raise_()
        dock.setFloating(False)
        pump(1)
        check("%s: the panel can be docked" % theme, lay(dock, False))
        # At the side: along the bottom, where it begins, it is as wide as the
        # window, and on a wide one its row has room for everything
        mw.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)
        dock.show()
        pump(0.5)
        mw.resizeDocks([dock], [330], QtCore.Qt.Horizontal)
        pump(1)
        look(theme, "docked", dock)
        dock.setFloating(True)
        dock.resize(330, 500)
        pump(1)
        look(theme, "floating", dock)
        dock.setFloating(False)
        pump(1)
        if check("%s: the panel can be laid over the view" % theme, lay(dock, True)):
            dock.raise_()
            pump(1)
            look(theme, "over the view", dock)


def is_over(dock):
    w = dock.parentWidget()
    while w:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return True
        w = w.parentWidget()
    return False


def lay(dock, over):
    """The panels over the view, or docked: the light and dark themes lay them over it
    themselves, and the command is a switch"""
    for _ in range(3):
        if is_over(dock) == over:
            return True
        FreeCADGui.runCommand("Std_DockOverlayAll")
        wait(lambda: is_over(dock) == over, 3)
        pump(0.5)
    return False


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
