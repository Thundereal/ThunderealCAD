# SPDX-License-Identifier: LGPL-2.1-or-later
"""A task panel's title is drawn whole, the lower part of its g, p and y too (976).

Found on the manual's pictures: in the Light and Dark looks "Move View to a different Page"
had its last letters cut at the bottom. Their style sheets give the title no border, and Qt's
own drawing of a button without one keeps a frame's width free above and below: 13 px were
left for a line of 14.

GT_THEME picks the look (FreeCADGui.applyTheme): Classic, Light or Dark. A panel of two boxes,
one titled in letters that go below the line and one in letters that do not. Claims:
  - each title is drawn over as many rows of pixels as with all the room it wants, its header
    made 60 high;
  - so it is in letters a fifth larger;
  - in letters of the usual size the header is as high as it was: what the platform's panel
    scheme says (headerSize in src/Gui/QSint/actionpanel), 28 on a Mac and 25 elsewhere.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEME = os.environ.get("GT_THEME", "Light")
HEADER = 28 if sys.platform == "darwin" else 25
TITLES = ("Edge type, page gypqj", "Move the Box")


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
        time.sleep(0.02)


class Panel:
    def __init__(self):
        self.form = []
        for title in TITLES:
            box = QtWidgets.QWidget()
            box.setWindowTitle(title)
            box.setWindowIcon(FreeCADGui.getIcon("document-new"))
            QtWidgets.QVBoxLayout(box).addWidget(QtWidgets.QLabel("what is in it"))
            self.form.append(box)


def title_button(text):
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QToolButton):
        if w.property("class") == "header" and w.text() == text and w.isVisible():
            return w
    return None


def rows(button):
    """How many rows of pixels the title's letters are drawn over: from the first to the last
    that is another without them"""
    header, text = button.parentWidget(), button.text()
    drawn = header.grab().toImage()
    button.setText(" ")
    bare = header.grab().toImage()
    button.setText(text)
    settle(0.1)
    ink = [y for y in range(drawn.height())
           if any(drawn.pixel(x, y) != bare.pixel(x, y)
                  for x in range(min(drawn.width(), bare.width())))]
    return ink[-1] - ink[0] + 1 if ink else 0


def body():
    FreeCADGui.applyTheme(THEME)
    settle(1.5)
    FreeCAD.newDocument("Titles")
    settle(0.5)
    FreeCADGui.Control.showDialog(Panel())
    settle(1.5)
    for text in TITLES:
        button = title_button(text)
        if not check("the title '%s' is there" % text, button is not None):
            continue
        header = button.parentWidget()
        check("'%s': the header is as high as it was" % text, header.height() == HEADER,
              "%d, not %d" % (header.height(), HEADER))
        header.grab().save(os.path.join(OUT, "title-%s-%d.png" % (THEME, TITLES.index(text))))
        for size in ("usual", "larger"):
            if size == "larger":
                px = button.fontInfo().pixelSize()
                button.setStyleSheet(button.styleSheet() + "QToolButton { font-size: %dpx; }"
                                     % round(px * 1.2))
                settle(0.5)
                note("INFO letters of %d px, then %d; header %d high"
                     % (px, button.fontInfo().pixelSize(), header.height()))
            here = rows(button)
            high = header.height()
            header.setFixedHeight(60)
            settle(0.3)
            whole = rows(button)
            header.setFixedHeight(high)
            settle(0.3)
            check("'%s', %s letters: drawn whole" % (text, size), here == whole > 0,
                  "%d rows of %d" % (here, whole))


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    FreeCADGui.Control.closeDialog()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
