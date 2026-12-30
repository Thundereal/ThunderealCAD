"""The button that chooses a file shows its "..." in every theme.

Register 1338. Gui::FileChooser gives its button the width of its height. The themes'
sheets give every push button 12 pixels or more on each side of its text: in Light and
Dark the TechDraw hatch panel's button was empty, and so was every other one like it.

The button takes that width whenever its panel changes size, as a panel does when it is
laid out; before that it has the width the sheet asks for, and shows its dots.

A file chooser, one of the preferences' and TechDraw's hatch panel, in a dialog that is
made wider once it is shown. Claims, in each theme, applied to the program as it runs, and with each of the other
sheets that may be chosen beside them:
  - the button's picture differs from what it is without its text by as much as the dots
    take where they have all the room they want, to a pixel.

GT_POINTS sets the size of the program's font, GT_SHEETS the sheets to go through, and
QT_SCALE_FACTOR the screen's scale; GT_RATIO is the scale expected.

Run through scripts/gui-test.sh.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

HERE = os.path.dirname(os.path.abspath(__file__))
HATCH = os.path.join(HERE, "..", "..", "src", "Mod", "TechDraw", "Gui", "TaskHatch.ui")
OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEMES = ("Classic", "Light", "Dark")
SHEETS = ("Light", "Dark", "Darker", "ProDark", "Light-modern", "Dark-modern", "Dark-contrast",
          "Behave-dark")
MAIN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(quiet=0.5, limit=60):
    """Until no turn has held the program for `quiet` seconds"""
    stop = time.monotonic() + limit
    end = time.monotonic() + quiet
    while time.monotonic() < min(end, stop):
        t = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if time.monotonic() - t > 0.05:
            end = time.monotonic() + quiet
        time.sleep(0.005)


def span(numbers):
    """From the first of them to the last, 0 for none"""
    return max(numbers) - min(numbers) + 1 if numbers else 0


def changed(one, two):
    """The size of the part in which two pictures differ, in the screen's pixels"""
    at = [(x, y) for x in range(one.width()) for y in range(one.height())
          if one.pixel(x, y) != two.pixel(x, y)]
    return span([x for x, _ in at]), span([y for _, y in at])


def dots(button):
    """The size of what the button draws of its text"""
    text = button.text()
    drawn = button.grab().toImage()
    button.setText("")
    bare = button.grab().toImage()
    button.setText(text)
    return changed(drawn, bare)


def whole(button):
    """... and of the text with all the room it wants"""
    bare = button.grab().toImage()
    bare = QtGui.QImage(8 * bare.width(), 4 * bare.height(), QtGui.QImage.Format_RGB32)
    bare.setDevicePixelRatio(button.devicePixelRatioF())
    bare.fill(QtCore.Qt.white)
    drawn = bare.copy()
    painter = QtGui.QPainter(drawn)
    painter.setFont(button.font())
    painter.drawText(QtCore.QRect(0, 0, 4 * button.width(), 2 * button.height()),
                     int(QtCore.Qt.AlignCenter), button.text())
    painter.end()
    return changed(drawn, bare)


def look(theme, loader):
    dlg = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    lay = QtWidgets.QVBoxLayout(dlg)
    choosers = [loader.createWidget(kind) for kind in ("Gui::FileChooser", "Gui::PrefFileChooser")]
    for c in choosers:
        lay.addWidget(c)
    panel = loader.load(HATCH)
    lay.addWidget(panel)
    choosers.append(panel.findChild(QtWidgets.QWidget, "fcFile"))
    lay.addStretch()
    dlg.show()
    settle()
    dlg.resize(dlg.width() + 60, dlg.height())
    settle()
    for c, kind in zip(choosers, ("a chooser", "a preference's chooser", "the hatch panel")):
        button = c.findChild(QtWidgets.QPushButton)
        width, height = dots(button)
        text = whole(button)
        button.grab().save(os.path.join(OUT, "%s-%s.png" % (theme.replace(" ", "-"),
                                                             kind.replace(" ", "-").replace("'", ""))))
        check("%s: %s shows its three dots" % (theme, kind),
              0 < text[0] <= width + 1 and 0 < text[1] <= height + 1,
              "%dx%d at %g, %dx%d of the text's %dx%d drawn"
              % (button.width(), button.height(), button.devicePixelRatioF(), width, height, *text))
    dlg.close()
    dlg.deleteLater()


def run():
    ratio = float(os.environ.get("GT_RATIO", "0"))
    now = FreeCADGui.getMainWindow().devicePixelRatioF()
    own = now / float(os.environ.get("QT_SCALE_FACTOR", "1"))
    if ratio and own != 1 and now != ratio:
        note("SKIP the screen has a scale of %g of its own, which QT_SCALE_FACTOR multiplies: "
             "%g here, not %g" % (own, now, ratio))
        return
    if ratio and not check("precondition: the screen's scale is %g" % ratio, now == ratio, now):
        return
    points = int(os.environ.get("GT_POINTS", "0"))
    if points:
        font = QtWidgets.QApplication.font()
        font.setPointSize(points)
        QtWidgets.QApplication.setFont(font)
        button = QtWidgets.QPushButton("...")
        check("precondition: a button's font is of %d points" % points,
              button.font().pointSize() == points, button.font().pointSize())
    loader = FreeCADGui.UiLoader()
    look("as started", loader)
    if points and sys.platform == "darwin":
        # (Classic is a theme too)
        note("SKIP once a theme is laid Qt gives a button on macOS its own size of text again, "
             "whatever the program's font is (register 1496)")
        return
    for theme in THEMES:
        if check("precondition: %s is laid" % theme, FreeCADGui.applyTheme(theme)):
            settle()
            look(theme, loader)
    for sheet in os.environ["GT_SHEETS"].split() if "GT_SHEETS" in os.environ else SHEETS:
        MAIN.SetString("StyleSheet", sheet + ".qss")
        settle()
        now = str(FreeCADGui.getMainWindow().property("fc_currentStyleSheet"))
        if check("precondition: the sheet %s is laid" % sheet, sheet + ".qss" in now, now):
            look("the sheet " + sheet, loader)


def main():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
