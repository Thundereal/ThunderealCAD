"""An overlay panel dragged narrower than its task panel stops there (register 1239; the user:
"when I drag mouse to shrink the panel beyond its minimum size, the panel is jumpy as if it's
trying hard to keep the size limit but couldn't quite catch up").

A dimension's panel is up in the overlay at the right. Its grip is dragged inwards by 5 to 30 px
every few ms, far past the least width, held there, dragged back out, and to and fro over the
limit by a few px at a time. Every width the panel is
given is written down. Claims, Classic and Dark:
  - it never is below the width it stops at, and never grows while the pointer goes on inwards;
  - it stops, and stays as it is with the pointer still;
  - dragged out again it follows the pointer from where that passes the least width.
"""
import os
import random
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.003)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def width_of_a_part():
    """A box with a hole, and the box' length as a dimension; its panel is up"""
    doc = App.newDocument("Panel")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "ThroughHoleOfTheBracket")
    hole.Radius, hole.Height = 3, 10
    hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    settle(0.5)
    Gui.Selection.clearSelection()
    for p in (V(0, 5, 5), V(40, 5, 5)):
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (hole.Name, face_at(hole.Shape, p)))
    Gui.runCommand("PMI_Dimension")
    settle(0.5)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
        settle(0.3)
    made = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"]
    Gui.Selection.clearSelection()
    made[-1].ViewObject.doubleClicked()
    settle(1.0)
    return shown("PMITaskCallout")


def name_of(widget):
    return widget.metaObject().className()


def holder(widget, of):
    while widget is not None and name_of(widget) != of:
        widget = widget.parentWidget()
    return widget


def lay(over):
    """The docks laid over the view, or docked"""
    for _ in range(4):
        tab = holder(shown("PMITaskCallout"), "Gui::OverlayTabWidget")
        if (tab is not None) == over:
            return True
        Gui.runCommand("Std_DockOverlayAll")
        settle(2.0)
    return False


class Widths(QtCore.QObject):
    def __init__(self, tab):
        super().__init__(tab)
        self.seen = []
        tab.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Resize:
            self.seen.append(event.size().width())
        return False


def point(at, wait):
    """The pointer goes there, by the window, as a hand has it"""
    main = Gui.getMainWindow()
    Gui._setOverlayTestPointer(at.x(), at.y())
    QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(at))
    settle(wait)


def grip_of(tab):
    """The panel's size grip, which comes up with the pointer on the title"""
    corner = tab.mapToGlobal(QtCore.QPoint(0, 0))
    for step in range(12):
        point(corner + QtCore.QPoint(tab.width() // 2 + step % 3, 6 + 4 * (step // 3 % 3)), 0.3)
        for w in tab.findChildren(QtWidgets.QWidget):
            if name_of(w) == "Gui::OverlaySizeGrip" and w.isVisible():
                return w
    return None


def run():
    try:
        main = Gui.getMainWindow()
        main.showNormal()
        # On the screen whole: nothing is under the pointer beyond it (xvfb's is 1280 wide)
        room = main.screen().availableGeometry()
        main.resize(min(1200, room.width()), min(900, room.height()))
        settle(0.5)
        for theme in ("Classic", "Dark"):
            Gui.applyTheme(theme)
            settle(1.0)
            panel = width_of_a_part()
            if not check("%s: the panel is up" % theme, panel is not None):
                continue
            check("%s: laid over the view" % theme, lay(True))
            tab = holder(shown("PMITaskCallout"), "Gui::OverlayTabWidget")
            grip = grip_of(tab)
            if not check("%s: with a grip" % theme, grip is not None):
                continue
            right = tab.geometry().center().x() > main.width() / 2
            inwards = 1 if right else -1
            at = grip.mapToGlobal(grip.rect().center())
            step = QtCore.QPoint(-inwards * 200, 0)
            window = main.windowHandle()
            point(at, 0.2)
            QtTest.QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, main.mapFromGlobal(at))
            at += step
            point(at, 0.5)
            wide = tab.width()
            widths = Widths(tab)
            random.seed(1239)
            for _ in range(60):
                at += QtCore.QPoint(inwards * random.randint(5, 30), 0)
                point(at, random.choice((0.0, 0.004, 0.008, 0.012, 0.016)))
                if abs(at.x() - main.mapToGlobal(QtCore.QPoint(0, 0)).x()
                       - (main.width() if right else 0)) < 40:
                    at -= QtCore.QPoint(inwards * 30, 0)
            going = list(widths.seen)
            settle(0.6)
            stop = tab.width()
            note("INFO %s: %s, from %d to %d by %s" % (theme, "right" if right else "left",
                                                       wide, stop, going))
            check("%s: the drag went past the least width" % theme, 100 < stop < wide,
                  (wide, stop))
            check("%s: never narrower than where it stops" % theme,
                  bool(going) and min(going) >= stop, (stop, min(going or [0])))
            grew = [(a, b) for a, b in zip(going, going[1:]) if b > a]
            check("%s: never wider again while the pointer goes on" % theme, not grew,
                  "%d times, %s" % (len(grew), grew[:6]))
            del widths.seen[:]
            settle(0.5)
            check("%s: still with the pointer still" % theme, not widths.seen, widths.seen[:6])
            for _ in range(60):
                at -= QtCore.QPoint(inwards * 20, 0)
                point(at, 0.006)
                if tab.width() >= wide:
                    break
            back = list(widths.seen)
            check("%s: dragged out it follows, and does not go back" % theme,
                  tab.width() >= wide and not [1 for a, b in zip(back, back[1:]) if b < a],
                  back)
            # by a slow hand, a few px at a time, to and fro over the limit
            del widths.seen[:]
            asked = []
            while tab.width() > stop + 40:
                at += QtCore.QPoint(inwards * 20, 0)
                point(at, 0.02)
            for turn in range(6):
                way = inwards if turn % 2 == 0 else -inwards
                for _ in range(24):
                    at += QtCore.QPoint(way * random.randint(1, 5), 0)
                    edge = tab.mapToGlobal(QtCore.QPoint(tab.width() if right else 0, 0)).x()
                    asked.append(abs(edge - at.x()))
                    point(at, random.choice((0.0, 0.004, 0.008, 0.012, 0.016)))
            slow = list(widths.seen)
            settle(0.3)
            below = [w for w in slow if w < stop]
            check("%s: nor by a slow hand, to and fro over the limit" % theme,
                  min(asked) < stop - 20 and not below,
                  "%d of %d, %s; asked down to %d" % (len(below), len(slow), below[:8], min(asked)))
            QtTest.QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier,
                                      main.mapFromGlobal(at))
            Gui._setOverlayTestPointer()
            tab.removeEventFilter(widths)
            Gui.Control.closeDialog()
            settle(0.3)
            App.closeDocument(App.ActiveDocument.Name)
            settle(0.3)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
