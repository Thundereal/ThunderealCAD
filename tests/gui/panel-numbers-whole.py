"""A PartDesign panel never shows the end of a number alone (register 953).

Since a panel's texts are whole while there is room and shorten below that
(854), the panel opened as wide as its names need, and the number fields took
what was left: the Hole's Depth, 44.04 mm, read ".04 mm" docked in the Dark
look and "4 mm" in Classic, its Diameter, 3.50 mm, ".50 mm" and "0 mm". A line
edit narrower than its text shows the end the cursor is at.

The look GT_KIND, a fresh profile, a window of 1400 x 1000. For every panel of
PartDesign made here, claims:
  - docked, as it opens, and laid over the view, as it opens: each number is in
    sight from its first figure to its unit, and each box shows its whole text
    where that does not take more than a third of the window;
  - the overlay dragged to 292 before: each number whole still, the panel wider
    than 292 if its least width is. The names give way, not the values.
And for the Pad, docked:
  - a longer value written by the program is whole at once;
  - one typed does not move the panel while it is typed, and is whole when it
    is finished;
  - a field held narrower than its value shows the first figures while nobody
    types in it.
And, since the dock and the overlay follow what a panel asks for while it is
open:
  - a pick waited for, whose button or box blinks between two texts: the Pad's
    face to go up to, its direction and a Linear pattern's, docked and overlaid:
    the width read each second for ten seconds is one width;
  - a Linear pattern's panel in an overlay dragged to 200 before goes at least
    80 px below the width it opens at.
Pictures of each, numbers-<panel>-<phase>.png.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LOOK = os.environ.get("GT_KIND", "Classic")
DOC = "PanelNumbers"
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    import shiboken6
    return w.metaObject().className() if shiboken6.isValid(w) else ""


def combo_dock():
    return next((d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Combo View"), None)


def show_tasks():
    d = combo_dock()
    d.show()
    tabs = d.widget().findChild(QtWidgets.QTabWidget)
    for i in range(tabs.count() if tabs else 0):
        if tabs.tabText(i).replace("&", "") == "Tasks":
            tabs.setCurrentIndex(i)
    settle(0.6)


def holder():
    """The overlay the Combo View is in, or its dock"""
    w = combo_dock()
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return combo_dock()


def overlaid():
    return cls(holder()) == "Gui::OverlayTabWidget"


def lay(over):
    """The docks laid over the view, or docked"""
    for _ in range(4):
        if overlaid() == over:
            break
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2.5)
    return overlaid() == over


def page():
    for a in combo_dock().findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return w
    return None


def drag_overlay(width):
    """The overlay's size grip dragged until it is width px wide: brought up by
    the pointer on the title, pressed, and moved with the button held. A move
    with no button held is passed on through a clear part of the panel to the
    view (register 949), so the grip never saw one that ended over the panel"""
    win = mw().windowHandle()

    def point(p, wait):
        FreeCADGui._setOverlayTestPointer(p.x(), p.y())
        QtTest.QTest.mouseMove(win, mw().mapFromGlobal(p))
        settle(wait)

    try:
        for _ in range(3):
            hold = holder()
            if abs(hold.width() - width) <= 1:
                break
            g = hold.mapToGlobal(QtCore.QPoint(0, 0))
            grip = None
            for step in range(12):
                point(g + QtCore.QPoint(hold.width() // 2 + step % 3, 6 + 4 * (step // 3 % 3)), 0.3)
                grip = next((w for w in hold.findChildren(QtWidgets.QWidget)
                             if cls(w) == "Gui::OverlaySizeGrip" and w.isVisible()), None)
                if grip is not None:
                    break
            if grip is None:
                note("INFO the overlay's size grip did not come up")
                return
            middle = mw().mapToGlobal(QtCore.QPoint(0, 0)).x() + mw().width() // 2
            at_left = g.x() + hold.width() // 2 < middle
            start = grip.mapToGlobal(grip.rect().center())
            # to where the edge is to be, not by as much as it has to move
            end = QtCore.QPoint(g.x() + (width if at_left else hold.width() - width), start.y())
            point(start, 0.2)
            QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, mw().mapFromGlobal(start))
            for i in range(1, 6):
                point(start + (end - start) * i / 5, 0.05)
            QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, mw().mapFromGlobal(end))
            settle(0.4)
    finally:
        FreeCADGui._setOverlayTestPointer()
        settle(0.4)


def in_sight(box):
    """What of the field's value is in its line edit's window, by where the
    cursor stands"""
    e = box.findChild(QtWidgets.QLineEdit)
    text, fm = e.text(), e.fontMetrics()
    first = e.cursorRect().center().x() - fm.horizontalAdvance(text[:e.cursorPosition()])
    return "".join(c for i, c in enumerate(text)
                   if first + fm.horizontalAdvance(text[:i]) >= -1
                   and first + fm.horizontalAdvance(text[:i + 1]) <= e.width() + 1)


def numbers():
    """(name, value, what is in sight) of every number field shown"""
    return [(b.objectName(), b.findChild(QtWidgets.QLineEdit).text(), in_sight(b))
            for b in page().findChildren(QtWidgets.QAbstractSpinBox)
            if b.isVisible() and b.findChild(QtWidgets.QLineEdit) is not None]


def choices():
    """(name, text, room, need) of every box shown that has less than it needs"""
    short = []
    for b in page().findChildren(QtWidgets.QComboBox):
        if not b.isVisible() or not b.currentText():
            continue
        opt = QtWidgets.QStyleOptionComboBox()
        opt.initFrom(b)
        room = b.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, opt,
                                        QtWidgets.QStyle.SC_ComboBoxEditField, b).width()
        need = b.fontMetrics().horizontalAdvance(b.currentText())
        if room < need:
            short.append((b.objectName(), b.currentText(), room, need))
    return short


def picture(name):
    holder().grab().save(os.path.join(OUT, "numbers-%s.png" % name))


def make():
    """The features whose panels are looked at, by name"""
    doc = FreeCAD.newDocument(DOC)
    made = {}

    def sketch(body, box):
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.AttachmentSupport = (box, ["Face6"])
        sk.MapMode = "FlatFace"
        sk.addGeometry(Part.Circle(FreeCAD.Vector(5, 5, 0), FreeCAD.Vector(0, 0, 1), 2))
        return sk

    for kind in ("Pad", "Pocket", "Revolution", "Groove", "Hole", "Fillet", "Chamfer",
                 "Thickness", "AdditiveHelix", "LinearPattern", "PolarPattern"):
        body = doc.addObject("PartDesign::Body", "Body" + kind)
        box = body.newObject("PartDesign::AdditiveBox", "Box" + kind)
        box.Length = box.Width = box.Height = 10
        dressed = kind in ("Fillet", "Chamfer", "Thickness", "LinearPattern", "PolarPattern")
        sk = None if dressed else sketch(body, box)
        doc.recompute()
        f = body.newObject("PartDesign::" + kind, kind)
        if kind in ("Fillet", "Chamfer"):
            f.Base = (box, ["Edge1", "Edge2"])
        elif kind == "Thickness":
            f.Base = (box, ["Face6"])
        elif kind in ("LinearPattern", "PolarPattern"):
            f.Originals = [box]
            if kind == "LinearPattern":
                f.Direction = (box, ["Edge1"])
                f.Length = 125.5
            else:
                f.Axis = (box, ["Edge1"])
            f.Occurrences = 3
        else:
            f.Profile = sk
            if kind in ("Revolution", "Groove", "AdditiveHelix"):
                f.ReferenceAxis = (sk, ["V_Axis"])
            if kind in ("Pad", "Pocket"):
                f.Length = 125.5
        made[kind] = f
        doc.recompute()
    made["Hole"].Diameter = 3.5
    made["Hole"].Depth = 44.04
    doc.recompute()
    return made


def edit(f):
    FreeCADGui.getDocument(DOC).setEdit(f, 0)
    settle(2.5)
    return page() is not None


def end():
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(1.2)


def look_at(made, phase, tag, opening):
    for kind, f in made.items():
        show_tasks()
        name = "%s, %s" % (kind, phase)
        if not check("%s: its panel is shown" % name, edit(f)):
            end()
            continue
        shown = numbers()
        wrong = ["%s '%s' shows '%s'" % n for n in shown if n[1] != n[2]]
        note("INFO %s: %d px, %d numbers %s" % (name, holder().width(), len(shown),
                                               [n[1] for n in shown]))
        check("%s: every number whole" % name, not wrong, wrong)
        if opening:
            short = choices()
            wide = holder().width() >= mw().width() // 3 - 8
            check("%s: every box shows its text" % name, not short or wide, short)
        picture("%s-%s" % (kind, tag))
        end()


def values(pad):
    """A value that changes while the panel is open"""
    show_tasks()
    if not check("the Pad again: its panel is shown", edit(pad)):
        return
    box = page().findChild(QtWidgets.QAbstractSpinBox, "lengthEdit")
    other = page().findChild(QtWidgets.QAbstractSpinBox, "taperAngleEdit")
    line = box.findChild(QtWidgets.QLineEdit)
    other.setFocus()
    box.setProperty("rawValue", 1234567.25)
    settle(1.5)
    check("a longer value written by the program is whole", in_sight(box) == line.text(),
          (line.text(), in_sight(box)))
    box.setFocus()
    line.selectAll()
    settle(0.3)
    wide, field = holder().width(), box.width()
    QtTest.QTest.keyClicks(line, "123456789012.25")
    settle(1)
    check("one typed does not move the panel while it is typed",
          (holder().width(), box.width()) == (wide, field),
          ((wide, field), (holder().width(), box.width())))
    other.setFocus()
    settle(1.5)
    check("... and is whole when it is finished", in_sight(box) == line.text(),
          (line.text(), in_sight(box)))
    box.setFixedWidth(70)
    settle(1)
    seen, text = in_sight(box), line.text()
    check("held narrower than its value: precondition, not all of it is in sight", seen != text,
          (text, seen))
    check("held narrower than its value: the first figures", seen and text.startswith(seen),
          (text, seen))
    picture("Pad-held")
    end()


def says(w):
    """What Gui::WidgetBlinker blinks, one of these"""
    if isinstance(w, QtWidgets.QComboBox):
        return w.currentText()
    if isinstance(w, QtWidgets.QLineEdit):
        return w.placeholderText()
    if isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel)):
        return w.text().replace("&", "")
    return ""


def choose(box, text):
    index = box.findText(text)
    if index < 0:
        return False
    box.setCurrentIndex(index)
    box.activated.emit(index)
    return True


def waiting(name, start):
    """A pick waited for: the panel's width, second by second"""
    if not check("%s: the pick is asked for" % name, start()):
        return
    settle(2)  # it may take its place once, at the first blink
    widths, blinked = [], set()
    for _ in range(10):
        for _ in range(10):
            settle(0.1)
            blinked.add("Selecting" in [says(w) for w in page().findChildren(QtWidgets.QWidget)
                                        if w.isVisible()])
        widths.append(holder().width())
    check("%s: precondition, it waits and blinks" % name, blinked == {True, False}, blinked)
    check("%s: waiting for the pick, the width stays" % name, len(set(widths)) == 1, widths)


def picks(made, phase):
    def direction():
        return any(choose(b, "Select reference...")
                   for b in page().findChildren(QtWidgets.QComboBox)
                   if b.isVisible() and b.findText("Select reference...") >= 0)

    def to_face():
        if not choose(page().findChild(QtWidgets.QComboBox, "changeMode"), "Up to face"):
            return False
        # the panel may ask for the face by itself, its button in turns "Face"
        # and "Selecting": pressed then, it would stop asking
        shown = [b for b in page().findChildren(QtWidgets.QAbstractButton) if b.isVisible()]
        for _ in range(25):
            settle(0.1)
            if "Selecting" in [says(b) for b in shown]:
                return True
        face = next((b for b in shown if says(b) == "Face"), None)
        if face is None:
            return False
        face.click()
        return True

    for name, kind, start in (("the Pad's direction", "Pad", direction),
                              ("the Pad up to a face", "Pad", to_face),
                              ("the Linear pattern's direction", "LinearPattern", direction)):
        show_tasks()
        if check("%s, %s: its panel is shown" % (name, phase), edit(made[kind])):
            waiting("%s, %s" % (name, phase), start)
        end()


def narrow(pattern):
    show_tasks()
    edit(pattern)
    opened = holder().width()
    end()
    show_tasks()
    drag_overlay(200)
    edit(pattern)
    least = holder().width()
    picture("LinearPattern-200")
    check("the Linear pattern can be narrow", least <= opened - 80, (opened, least))
    wrong = ["%s '%s' shows '%s'" % n for n in numbers() if n[1] != n[2]]
    check("... with every number whole", not wrong, wrong)
    end()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        check("the %s look is applied" % LOOK, FreeCADGui.applyTheme(LOOK))
        settle(2.5)
        mw().resize(1400, 1000)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        made = make()
        show_tasks()
        if check("the Combo View is docked", lay(False)):
            show_tasks()
            look_at(made, "docked, as it opens", "docked", True)
            values(made["Pad"])
            picks(made, "docked")
            made["Pad"].Length = 125.5
            FreeCAD.getDocument(DOC).recompute()
        if check("the Combo View is laid over the view", lay(True)):
            show_tasks()
            look_at(made, "overlaid, as it opens", "overlaid", True)
            picks(made, "overlaid")
            narrow(made["LinearPattern"])
            show_tasks()
            drag_overlay(292)
            check("the overlay is dragged to 292", abs(holder().width() - 292) <= 4,
                  holder().width())
            look_at(made, "overlaid, dragged to 292 before", "292", False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
