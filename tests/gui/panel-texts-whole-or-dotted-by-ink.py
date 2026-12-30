"""A button's text in a task panel is drawn whole or ends in "...", judged by what is drawn (1186).

A text too long for its button in a task panel is shortened with "..." where the program
reckons that it has too little room. It reckons with the room the style gives. In the bare
style of Windows 11 (Classic) that is more than what is drawn: 3 px for a check box and a
radio button, 12 px for a push button. "Tapered" at 66 px read "Taperec", with no "...".
A claim that reckons by the same rule does not see that, so here only the picture counts.

A check box, a radio button and a push button stand in a task panel, and each has a twin
beside it, which the program leaves alone. Both are drawn at each width from the first that
has room for three letters and the dots, by the twin's picture, to Qt's own hint. The ink of
a text is what differs from the same button without it. A push button's text is centred: at
a display scale of 125 % or 150 % it begins at another fraction of a pixel at each width, and
the same letters have other pixels. So a text is known by its pictures at PHASES widths, one
after the other, which have all the fractions of these scales.

Claims, in Classic, Light and Dark, for each of the three:
  - at each width the text is whole, or a shorter one that ends in "..." is;
  - it is whole wherever the twin's is, on Linux and macOS a push button's from the
    next pixel on: it is centred, and the air on both sides may just do where the
    figures do not say so ("Reversed" on Linux). On Windows they say so to the pixel,
    and one more would be a fault. On a display scaled by a fraction, from
    the next pixel on, a push button from the one after: the text's start and the
    button's edge fall between two pixels of the screen there and are put on one
    or the other by where the button stands. One that just fits in this picture,
    drawn from 0, would lose its edge in another place of the window (register
    1200). On macOS at one pixel to the point a push button's text may lack one pixel
    at an edge that it covers in part only.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TEXTS = ("Tapered", "Reversed")
KINDS = (QtWidgets.QCheckBox, QtWidgets.QRadioButton, QtWidgets.QPushButton)
# the least width TaskTextFit::fit() gives a widget is kept in this property: with it the
# panel may shorten the text
FEW = "fitMinWidth"
FEW_WIDTH = 30
PHASES = 8
# a column at a text's edge no darker than this part of its darkest is a pixel partly covered
PARTLY = 0.5
DOTS = "\u2026"


def note(msg):
    with open(RESULT, "a", encoding="ascii", errors="backslashreplace") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def drawn(w, text, width):
    """The button with this text and this width, as it is drawn. No turn of the event loop
    goes by, so no layout takes the width back"""
    if w.text() != text:
        w.setText(text)
    # the panel holds one that has the room at its whole width, and no resize goes below it
    w.setMinimumWidth(0)
    w.resize(width, w.height())
    if w.width() != width:
        raise RuntimeError("%d px wide where %d were asked for" % (w.width(), width))
    return w.grab().toImage()


def ink(w, text, width):
    """The columns of the picture that have the text in them, blank ones on either side left
    out. Where the text is counts, and not its colours: at the least widths the "T" of a push
    button stands on the button's frame in Classic, and is another grey there (register 1214)"""
    image, bare = drawn(w, text, width), drawn(w, " ", width)
    columns = [tuple(image.pixel(x, y) != bare.pixel(x, y) for y in range(image.height()))
               for x in range(image.width())]
    seen = [x for x, column in enumerate(columns) if any(column)]
    return tuple(columns[seen[0]:seen[-1] + 1]) if seen else ()


def pictures(w, text, wide):
    """The ink of the text with room, at each fraction of a pixel that it can begin at"""
    return {ink(w, text, wide + more) for more in range(PHASES)}


def but_for_an_edge(w, text, wide):
    """On macOS, on a screen of one pixel to the point: the ink of the whole text without
    its first or its last column, where that pixel is no more than partly covered. The
    system smooths a letter past the place its figures give it, and at one width a push
    button's text is short of that part of a pixel ("Tapered", at the tip of its "T").
    Shortened for it, a word that is there to read would be gone"""
    if sys.platform != "darwin" or float(w.devicePixelRatioF()) != 1.0:
        return set()
    found = set()
    for more in range(PHASES):
        image, bare = drawn(w, text, wide + more), drawn(w, " ", wide + more)
        dark = [max(abs(QtGui.qGray(image.pixel(x, y)) - QtGui.qGray(bare.pixel(x, y)))
                    for y in range(image.height())) for x in range(image.width())]
        columns = ink(w, text, wide + more)
        seen = [x for x, d in enumerate(dark) if d]
        if not columns or seen[-1] - seen[0] + 1 != len(columns):
            continue
        if dark[seen[0]] <= PARTLY * max(dark):
            found.add(columns[1:])
        if dark[seen[-1]] <= PARTLY * max(dark):
            found.add(columns[:-1])
    return found


def button(kind, text, parent):
    w = kind(text, parent)
    if kind is QtWidgets.QPushButton:
        w.setAutoDefault(False)
    w.setFocusPolicy(QtCore.Qt.NoFocus)
    return w


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Texts")
        rows = QtWidgets.QVBoxLayout(self.form)
        self.fitted = {}
        for kind in KINDS:
            for text in TEXTS:
                w = button(kind, text, self.form)
                w.setProperty(FEW, FEW_WIDTH)
                w.setMinimumWidth(FEW_WIDTH)
                rows.addWidget(w)
                self.fitted[kind, text] = w
        # the twins are in the same panel, for the same look, and without the property
        self.twins = {}
        for kind in KINDS:
            for text in TEXTS:
                w = button(kind, text, self.form)
                rows.addWidget(w)
                self.twins[kind, text] = w


def look(theme, panel, kind, text):
    w, twin = panel.fitted[kind, text], panel.twins[kind, text]
    tag = "%s, %s '%s'" % (theme, kind.__name__, text)
    hint = twin.sizeHint().width()
    wide = hint + 60
    whole = ink(twin, text, wide)
    if not check("%s: precondition, with room it is drawn, in the panel as by the twin" % tag,
                 whole and ink(w, text, wide) == whole, (len(whole), hint)):
        return
    wholes = pictures(twin, text, wide)
    if kind is QtWidgets.QPushButton:
        wholes |= but_for_an_edge(twin, text, wide)
    short = set().union(*(pictures(twin, text[:n] + DOTS, wide) for n in range(len(text))))
    few = pictures(twin, text[:3] + DOTS, wide)
    least = next(x for x in range(FEW_WIDTH, hint) if ink(twin, text[:3] + DOTS, x) in few)
    cut, dotted, first = [], [], None
    # both ends of a push button's text, which is centred, and one of the others'
    careful = 2 if kind is QtWidgets.QPushButton else 1
    if float(w.devicePixelRatioF()).is_integer():
        # Exact on Windows, where the figures and the picture agree at whole scales
        careful = 0 if sys.platform == "win32" else careful - 1
    for width in range(least, hint + 3):
        there = ink(w, text, width)
        fits = ink(twin, text, width) in wholes
        if fits and first is None:
            first = width
        if there not in wholes and there not in short:
            cut.append((width, len(there)))
        if fits and there not in wholes and width >= first + careful:
            dotted.append(width)
    w.setText(text)
    twin.setText(text)
    note("INFO %s: %d px of ink, three letters from %d on, whole from %s on, Qt's hint %d"
         % (tag, len(whole), least, first, hint))
    check("%s: precondition, it is not whole at the least width" % tag,
          first is not None and first > least, (least, first))
    check("%s: at each width it is whole or ends in '...'" % tag, not cut,
          "neither at (width, ink): %s" % cut if cut else "")
    check("%s: whole wherever it has the room" % tag, not dotted, dotted)


def run():
    try:
        for theme in ("Classic", "Light", "Dark"):
            check("the %s look is applied" % theme, FreeCADGui.applyTheme(theme))
            settle(2.5)
            panel = Panel()
            FreeCADGui.Control.showDialog(panel)
            settle(1)
            try:
                for kind in KINDS:
                    for text in TEXTS:
                        look(theme, panel, kind, text)
            finally:
                FreeCADGui.Control.closeDialog()
                settle(0.5)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
