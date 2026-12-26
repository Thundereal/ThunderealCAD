"""A long plain tooltip is wrapped after the pointer was on something in the 3D view too.

The user, 2026-12-25, of the Pick button of an annotation's panel: "it is just a
single line". The program shows a tip with a label of its own once it has shown
a first one -- of what is under the pointer in the 3D view -- and from there on
every widget's tip came as one line, up to the width of the screen.

Claims, before the pointer was in the view and after, then in each theme, for
buttons with a tip:
  - a long one: no wider than 70 letters of its own font and its frame, three
    lines or more, all of its words there; by both labels as wide in letters,
    some allowed;
  - a long one with < and & in it, likewise, and those signs shown;
  - two short lines stay two;
  - one with a line break and a long line after it: the break is kept, the line
    wrapped;
  - rich text is as wide after as before, a frame's difference allowed;
  - at the lower right of the screen the whole tip is on it;
and after it is the program's own label that shows it, or this tests nothing.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LONG = ("Press, then pick in the 3D view the face, edge or point this is to be on; with "
        "Ctrl several. The value and the place follow at once. Press again or Esc to end "
        "picking.")
SHORT = "The first line\nand the second"
SIGNS = ("A length < 10 mm & a width > 3 mm are asked for here, or the value is refused; a "
         "length of 10 mm & more is taken as it is typed, whatever the width of the part.")
BROKEN = "First.\n" + LONG
RICH = "<b>Rich</b> text, laid out as it is written."


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def tip_of(button):
    """(class, width, height, text, height of a line, width of a letter) of the
    tip its help event shows. The program's label has a font of its own, on
    macOS a larger one than Qt's"""
    pos = button.rect().center()
    QtWidgets.QApplication.sendEvent(button, QtGui.QHelpEvent(
        QtCore.QEvent.ToolTip, pos, button.mapToGlobal(pos)))
    settle(0.6)
    for w in QtWidgets.QApplication.topLevelWidgets():
        name = w.metaObject().className()
        if name in ("QTipLabel", "Gui::TipLabel") and w.isVisible():
            text = w.text()
            font = w.font()
            for inner in w.findChildren(QtWidgets.QLabel):
                if not text and inner.text():
                    text, font = inner.text(), inner.font()
            fm = QtGui.QFontMetrics(font)
            return name, w.width(), w.height(), text, fm.height(), fm.horizontalAdvance("x")
    return None


def claims(when, buttons, own):
    def limit(letter):
        return 70 * letter + 40

    found = {}
    for key in buttons:
        QtWidgets.QToolTip.hideText()
        settle(0.5)
        found[key] = tip_of(buttons[key])
    if not check("%s: each shows its tip" % when, None not in found.values(), found):
        return None
    check("%s: shown by %s" % (when, "the program's own label" if own else "Qt's"),
          all((f[0] == "Gui::TipLabel") == own for f in found.values()),
          [f[0] for f in found.values()])
    _name, width, height, text, line, letter = found["long"]
    check("%s: the long tip is wrapped" % when, width <= limit(letter) and height >= 3 * line,
          (width, height, limit(letter), line))
    check("%s: with all of its words" % when, text.split() == LONG.split(), text)
    _name, width, height, text, line, letter = found["signs"]
    check("%s: one with < and & is wrapped, the signs as written" % when,
          width <= limit(letter) and height >= 2 * line and text.split() == SIGNS.split(),
          (width, height, limit(letter), text))
    _name, width, height, text, line, letter = found["broken"]
    check("%s: a break is kept, the long line after it wrapped" % when,
          width <= limit(letter) and height >= 4 * line and text.startswith("First.\n")
          and text.split() == BROKEN.split(), (width, height, limit(letter), text))
    _name, _width, height, text, line, _letter = found["short"]
    check("%s: two lines stay two" % when, text == SHORT and 2 * line <= height < 3 * line + 8,
          (height, line, text))
    return found


def run():
    try:
        main = FreeCADGui.getMainWindow()
        main.showNormal()
        main.resize(1200, 800)
        dock = QtWidgets.QDockWidget("Tips", main)
        holder = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(holder)
        buttons = {}
        for key, tip in (("long", LONG), ("signs", SIGNS), ("broken", BROKEN),
                         ("short", SHORT), ("rich", RICH)):
            buttons[key] = QtWidgets.QPushButton(key)
            buttons[key].setToolTip(tip)
            lay.addWidget(buttons[key])
        dock.setWidget(holder)
        main.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        doc = FreeCAD.newDocument("Tips")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1)
        before = claims("before the pointer was in the view", buttons, False)

        from PySide6 import QtTest
        port = view.graphicsView().viewport()
        for dx in (6, 3, 0):
            glob = port.mapToGlobal(port.rect().center() + QtCore.QPoint(dx, 0))
            QtGui.QCursor.setPos(glob)
            QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(glob))
            settle(0.4)
        pre = FreeCADGui.Selection.getPreselection()
        check("the pointer is on the box in the 3D view", pre.ObjectName == "Box", pre.ObjectName)
        settle(0.5)
        FreeCADGui.Selection.clearPreselection()
        after = claims("after", buttons, True)
        if before and after:
            for key, room in (("rich", 12), ("short", 12), ("long", 60)):
                # in the letters of the font before
                was, now = before[key][1], after[key][1] * before[key][5] / after[key][5]
                check("the %s tip is as wide after as before" % key, abs(was - now) <= room,
                      (was, after[key][1], before[key][5], after[key][5]))
        for theme in ("Light", "Dark"):
            FreeCADGui.applyTheme(theme)
            settle(1.5)
            claims("after, " + theme, buttons, True)
        # by itself at the corner of the screen
        area = main.screen().geometry()
        corner = QtWidgets.QPushButton("corner")
        corner.setToolTip(LONG)
        corner.setWindowFlags(QtCore.Qt.FramelessWindowHint)
        corner.resize(60, 24)
        corner.move(area.right() - 62, area.bottom() - 26)
        corner.show()
        settle(0.5)
        got = tip_of(corner)
        tip = [w for w in QtWidgets.QApplication.topLevelWidgets()
               if w.metaObject().className() == "Gui::TipLabel" and w.isVisible()]
        check("at the corner of the screen: the whole tip is on it",
              bool(tip) and area.contains(tip[0].geometry()),
              (got and got[1:3], tip and tip[0].geometry(), area))
        corner.close()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
