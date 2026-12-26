"""A popup of a panel laid over the 3D view stays open when the panel changes its look (1129).

The panel gives itself and all it holds another look when the pointer or the keyboard comes
to it and when they leave: its widgets are made windows without a frame and with a
see-through ground. An open popup was among them, and a window whose flags are set is hidden.
With the pointer elsewhere the keyboard came to the material picker, its list opened, the
panel took the look it has in use, and the list was gone a quarter of a second later.

Claims, for the list of a material picker, the list of a combo box opened by the keys and the
popup of a panel's row, each in a panel laid over the view, the pointer and the keyboard
elsewhere until then; and for windows of a panel that are no popups, a dialog that is not
modal and a tool window, where the pointer comes onto the panel while they are open:
  - it opens, and the panel changes its look while it is open (precondition);
  - two seconds later it is open;
  - it has the look it has in a docked panel: its own ground, not a see-through one;
  - Escape closes it, a tool window excepted.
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
Qt = QtCore.Qt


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


def wait(cond, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        pump(0.02)
    return False


def dock(name):
    return next(d for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget)
                if d.objectName() == name)


def overlay_of(w):
    while w:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def lay_over(panel):
    panel.toggleViewAction().setChecked(True)
    panel.show()
    pump(0.5)
    for _ in range(3):
        if overlay_of(panel):
            break
        FreeCADGui.runCommand("Std_DockOverlayAll")
        pump(1.5)
    panel.show()
    panel.raise_()
    pump(0.5)
    return overlay_of(panel)


class Looks(QtCore.QObject):
    """The changes of a panel's look: its overlay's own title bar comes and goes with it"""

    def __init__(self):
        super().__init__()
        self.seen = 0

    def eventFilter(self, o, ev):
        if ev.type() in (QtCore.QEvent.Show, QtCore.QEvent.Hide):
            self.seen += 1
        return False


def popups():
    return [w for w in QtWidgets.QApplication.topLevelWidgets()
            if w.isVisible() and w.windowType() == Qt.Popup]


def look_of(popup):
    return (bool(popup.windowFlags() & Qt.FramelessWindowHint),
            popup.testAttribute(Qt.WA_TranslucentBackground),
            popup.testAttribute(Qt.WA_NoSystemBackground))


def point_at(w):
    """The pointer on the middle of `w`. Set for the overlays, not the system's: on a hidden
    desktop, where the tests go on Windows, that one cannot be moved, and is the user's"""
    at = w.mapToGlobal(w.rect().center())
    FreeCADGui._setOverlayTestPointer(at.x(), at.y())


def stays(*args, **kwargs):
    try:
        stays_open(*args, **kwargs)
    finally:
        FreeCADGui._setOverlayTestPointer()


def stays_open(what, name, opener, docked, shown=popups, popup=True, escape=True):
    """The window that `opener` opens, a popup or what `shown` gives, in the panel `name`. The
    panel is asked for each time: its Python object does not outlive the changes it goes
    through here"""
    laid = overlay_of(dock(name))
    if not check("%s: precondition, the panel is laid over the view" % what, laid is not None):
        return
    bars = [w for w in laid.findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == "Gui::OverlayTitleBar"]
    looks = Looks()
    for bar in bars:
        bar.installEventFilter(looks)
    turns, changed, open_after, found = 3, 0, 0, []
    for turn in range(1, turns + 1):
        # nothing of it at the panel: it has the look it has at rest
        view = FreeCADGui.getMainWindow().centralWidget()
        point_at(view)
        FreeCADGui.getMainWindow().activateWindow()
        view.setFocus()
        pump(1.5)
        looks.seen = 0
        opener()
        if not wait(shown, 2):
            check("%s: precondition, it opens" % what, False, "turn %d" % turn)
            break
        opened = shown()[0]
        if not popup:
            point_at(dock(name))
        pump(2)
        still = opened.isVisible()
        changed += 1 if looks.seen else 0
        open_after += 1 if still else 0
        found.append((looks.seen, still))
        if still:
            check("%s, turn %d: it has the look it has docked" % (what, turn),
                  look_of(opened) == docked,
                  "frameless, see-through, no ground: %s, docked %s" % (look_of(opened), docked))
            if escape:
                to = QtWidgets.QApplication.focusWidget() if popup else opened
                QtTest.QTest.keyClick(to or opened, Qt.Key_Escape)
                check("%s, turn %d: Escape closes it" % (what, turn),
                      wait(lambda: not opened.isVisible(), 2))
            opened.close()
        pump(0.3)
    for bar in bars:
        bar.removeEventFilter(looks)
    note("INFO %s: (its panel's title bar came or went so often, open 2 s later) %s"
         % (what, found))
    check("%s: precondition, the panel changes its look while it is open" % what,
          changed == turns, found)
    check("%s: it is open two seconds later, every time" % what, open_after == turns, found)


def picker_in(name):
    panel = dock(name)
    host = QtWidgets.QWidget(panel.widget())
    layout = QtWidgets.QVBoxLayout(host)
    picker = FreeCADGui.UiLoader().createWidget("MatGui::MaterialTreeWidget", host)
    layout.addWidget(picker)
    host.resize(min(320, panel.widget().width()), 80)
    host.show()
    host.raise_()
    pump(0.5)
    button = [b for b in picker.findChildren(QtWidgets.QPushButton) if b.isVisible()][0]
    return host, button


def picker():
    name = "Property view"

    def opener_of(button):
        def opener():
            # its box may have opened the list by now, with the keyboard come to it
            if not popups():
                QtTest.QTest.mouseClick(button, Qt.LeftButton)
        return opener

    # docked first: how it looks there
    host, button = picker_in(name)
    opener_of(button)()
    if not check("the material picker: precondition, its list opens docked", wait(popups)):
        return
    docked = look_of(popups()[0])
    popups()[0].close()
    host.close()
    host.deleteLater()
    lay_over(dock(name))
    host, button = picker_in(name)
    stays("the material picker", name, opener_of(button), docked)
    host.close()
    host.deleteLater()
    pump(0.5)


def windows():
    """What is no popup, and a combo box's list: children of the panel all of them"""
    name = "Property view"
    if overlay_of(dock(name)) is None:
        lay_over(dock(name))
    for what in ("a dialog", "a tool window"):
        holder = dock(name).widget()
        w = (QtWidgets.QDialog(holder) if what == "a dialog"
             else QtWidgets.QWidget(holder, Qt.Tool))
        w.resize(200, 100)
        stays(what, name, w.show, look_of(w), lambda: [w] if w.isVisible() else [],
              popup=False, escape=what == "a dialog")
        w.close()
        w.deleteLater()
        pump(0.3)
    # one that is typed into: macOS shows the others' lists as a menu of its own
    box = QtWidgets.QComboBox(dock(name).widget())
    box.setEditable(True)
    box.addItems(["one", "two", "three"])
    box.resize(120, 26)
    box.show()
    box.raise_()
    pump(0.5)

    def opener():
        box.setFocus(Qt.TabFocusReason)
        QtTest.QTest.keyClick(box, Qt.Key_Down, Qt.AltModifier)

    # docked or not, its list has a frame of its own making: how it opens the first time
    opener()
    if check("a combo box: precondition, its list opens by the keys", wait(popups, 2)):
        before = look_of(popups()[0])
        box.hidePopup()
        pump(0.3)
        stays("a combo box's list", name, opener, before)
    box.close()
    box.deleteLater()


def row():
    name = "Transaction log"
    panel = dock(name)
    if overlay_of(panel) is None:
        lay_over(panel)
        panel = dock(name)
    panel.toggleViewAction().setChecked(True)
    panel.show()
    panel.raise_()
    pump(1)

    def more():
        return next((b for b in dock(name).findChildren(QtWidgets.QToolButton, "ControlRowMore")
                     if b.isVisible() and b.parentWidget().objectName() != "diffCompareRow"),
                    None)

    if not check("a panel's row: precondition, it has a button for what does not fit",
                 more() is not None):
        return

    def opener():
        more().setFocus(Qt.TabFocusReason)
        QtTest.QTest.keyClick(more(), Qt.Key_Space)

    stays("a panel's row", name, opener, (False, False, False))


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        doc = FreeCAD.newDocument("Popups")
        doc.addObject("App::FeatureTest", "Obj")
        pump(1)
        picker()
        windows()
        row()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
