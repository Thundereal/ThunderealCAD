"""After a change of theme, Alt still underlines the shortcuts in Classic on Windows.

Register 1067. In the styles of Windows the letter of a shortcut is underlined
once Alt is pressed. The style sees that by an event filter it puts on the
program. Each change of theme ended with the style let go of the program
(unpolish) and nothing putting it back, so the filter was gone: in Classic, Alt
underlined nothing any more after Light or Dark, or after Classic laid once
more with another ground, until the program was started again.

Claims, by the picture of a dialog's buttons and by what the style says:
  - Classic as it starts: no underline, and with Alt there is one (else this
    computer has underlines on always, a setting of Windows: the row is skipped);
  - Classic after Light, after Dark, and laid again under a new background: the
    same, to the pixel.

Run through scripts/gui-test.sh. Windows only: no other platform's style does this.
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
MAIN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(quiet=1.0, limit=60):
    """Until no turn has held the program for `quiet` seconds"""
    stop = time.monotonic() + limit
    end = time.monotonic() + quiet
    while time.monotonic() < min(end, stop):
        t = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if time.monotonic() - t > 0.05:
            end = time.monotonic() + quiet
        time.sleep(0.005)


def themed():
    """Whether a theme's own sheet is on: Classic has only what all share"""
    sheet = QtWidgets.QApplication.instance().styleSheet()
    return "QMenuBar" in sheet and len(sheet) > 20000


def dialog():
    """A new dialog: ((underlined, its picture) before Alt, the same with Alt)"""
    dlg = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    lay = QtWidgets.QVBoxLayout(dlg)
    button = QtWidgets.QPushButton("&Apply it")
    button.setAutoDefault(False)
    lay.addWidget(button)
    lay.addWidget(QtWidgets.QCheckBox("&Keep it"))
    dlg.show()
    settle(0.5)

    def now():
        hint = button.style().styleHint(QtWidgets.QStyle.SH_UnderlineShortcut, None, button)
        return bool(hint), dlg.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)

    before = now()
    QtTest.QTest.keyPress(dlg, Qt.Key_Alt, Qt.AltModifier)
    settle(0.3)
    during = now()
    QtTest.QTest.keyRelease(dlg, Qt.Key_Alt, Qt.NoModifier)
    dlg.close()
    dlg.deleteLater()
    settle(0.3)
    return before, during


def run():
    plain, lit = dialog()
    if plain[0]:
        note("SKIP Windows underlines shortcuts always here (Settings, Accessibility, Keyboard)")
        return
    if not check("precondition: Classic as it starts underlines on Alt",
                 not themed() and lit[0] and lit[1] != plain[1], (themed(), lit[0])):
        return

    def claim(how):
        settle()
        if not check("%s: precondition, Classic is on" % how, not themed()):
            return
        before, during = dialog()
        check("%s: nothing underlined before Alt, as at the start" % how,
              not before[0] and before[1] == plain[1])
        check("%s: Alt underlines the shortcuts, as at the start" % how,
              during[0] and during[1] == lit[1], during[0])

    for other in ("Light", "Dark"):
        FreeCADGui.applyTheme(other)
        settle()
        check("precondition: %s is on" % other, themed())
        FreeCADGui.applyTheme("Classic")
        claim("Classic after " + other)
    MAIN.SetBool("TiledBackground", not MAIN.GetBool("TiledBackground", False))
    claim("Classic laid again")


def main():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
