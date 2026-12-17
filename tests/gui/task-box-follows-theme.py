# SPDX-License-Identifier: LGPL-2.1-or-later
"""A task box's body follows the theme: a label in it reads in Light and Dark.

Register 595, found writing 594's screenshots on the Mac: under the Dark
theme every task box had a light grey body under the theme's white text,
even a bare Python task panel. A theme sent its "clear the built-in look"
to the task view's own panel only; each dialog's page has a panel of its
own (in the task view or hosted in a view), and one open when the theme
changed kept the platform's light look, which a widget's own sheet puts
above the theme's. And with no theme sheet (Classic) the Mac and Windows
built-in looks are fixed light ones whatever the palette, so a dark desktop
got the same light box under light text.

A plain Python task panel with a label and a button. Claims, the contrast of the label's ink against the box's body by WCAG's
measure, 4.5 to 1 or more:
  - in Classic, the panel opened there (the platform's built-in look);
  - in Dark, the same panel still open; the body dark;
  - in Light, the same panel still open;
  - in Dark, a panel opened after the theme; the body dark;
  - in Classic, a panel open as the palette turns dark (a dark desktop) and
    the look is applied again; the body dark.

Run through scripts/gui-test.sh, or by hand as `FreeCAD <this script>` with
GT_OUT set.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
counts = {"pass": 0, "fail": 0}
state = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def luminance(colour):
    c = QtGui.QColor(colour)
    parts = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        parts.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("A plain panel")
        lay = QtWidgets.QVBoxLayout(self.form)
        lab = QtWidgets.QLabel("A label in a task box, to be read")
        lab.setObjectName("probeLabel")
        lay.addWidget(lab)
        lay.addWidget(QtWidgets.QPushButton("A button"))

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


def label():
    for w in mw().findChildren(QtWidgets.QLabel, "probeLabel"):
        if w.isVisible():
            return w
    return None


def body_and_ink(tag):
    """the colour most of the box's body has, and, in the label, the one
    farthest from it in luminance that has a few pixels"""
    lab = label()
    if lab is None:
        return None, None, "no label"
    frame = lab
    while frame is not None and frame.property("class") != "content":
        frame = frame.parentWidget()
    if frame is None:
        return None, None, "the label is in no task box"
    img = frame.grab().toImage()
    img.save(os.path.join(OUT, "box-%s.png" % tag))
    scale = img.width() / max(1, frame.width())
    every = {}
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = img.pixelColor(x, y)
            key = (c.red() // 4 * 4, c.green() // 4 * 4, c.blue() // 4 * 4)
            every[key] = every.get(key, 0) + 1
    body = max(every, key=every.get)
    r = QtCore.QRect(lab.mapTo(frame, QtCore.QPoint(0, 0)), lab.size())
    inside = {}
    for y in range(int(r.top() * scale), int(r.bottom() * scale)):
        for x in range(int(r.left() * scale), int(r.right() * scale)):
            if 0 <= x < img.width() and 0 <= y < img.height():
                c = img.pixelColor(x, y)
                key = (c.red(), c.green(), c.blue())
                inside[key] = inside.get(key, 0) + 1
    bodyL = luminance(QtGui.QColor(*body))
    inks = [k for k, n in inside.items() if n >= 4]
    if not inks:
        return QtGui.QColor(*body).name(), None, "no ink in the label"
    ink = max(inks, key=lambda k: abs(luminance(QtGui.QColor(*k)) - bodyL))
    return QtGui.QColor(*body).name(), QtGui.QColor(*ink).name(), ""


def reads(name, tag, dark=None):
    body, ink, why = body_and_ink(tag)
    if ink is None:
        check(name, False, why)
        return
    ratio = contrast(body, ink)
    check(name, ratio >= 4.5, "body %s, ink %s, %.1f to 1" % (body, ink, ratio))
    if dark is not None:
        check("%s: the body %s" % (tag, "dark" if dark else "light"),
              (luminance(body) < 0.2) == dark, "body %s, luminance %.2f" % (body, luminance(body)))


def theme(name):
    ok = FreeCADGui.applyTheme(name)
    settle(2.5)
    note("INFO %s applied: %s" % (name, ok))
    return ok


def run():
    try:
        FreeCAD.newDocument("TaskBoxTheme")
        state["palette"] = QtGui.QPalette(QtWidgets.QApplication.palette())
        # made in Classic: the platform's built-in look
        theme("Classic")
        FreeCADGui.Control.showDialog(Panel())
        settle(1.0)
        reads("Classic: a label in the task box reads", "classic")
        theme("Dark")
        reads("Dark, the panel open since Classic: the label reads", "dark-open", dark=True)
        theme("Light")
        reads("Light, the same panel: the label reads", "light-open")
        FreeCADGui.Control.closeDialog()
        settle(0.5)
        theme("Dark")
        FreeCADGui.Control.showDialog(Panel())
        settle(1.0)
        reads("Dark, a panel opened after the theme: the label reads", "dark-after", dark=True)
        FreeCADGui.Control.closeDialog()
        settle(0.5)
        # Classic, no theme sheet, the desktop turning dark with the panel open
        theme("Classic")
        FreeCADGui.Control.showDialog(Panel())
        settle(1.0)
        dark = QtGui.QPalette(state["palette"])
        for role, colour in ((QtGui.QPalette.Window, "#2b2b2b"),
                             (QtGui.QPalette.WindowText, "#f0f0f0"),
                             (QtGui.QPalette.Base, "#1e1e1e"),
                             (QtGui.QPalette.Text, "#f0f0f0"),
                             (QtGui.QPalette.Button, "#3a3a3a"),
                             (QtGui.QPalette.ButtonText, "#f0f0f0")):
            dark.setColor(role, QtGui.QColor(colour))
        QtWidgets.QApplication.setPalette(dark)
        settle(0.5)
        # the look applied again on that palette, as a desktop's change of
        # scheme has it
        theme("Classic")
        note("INFO Classic on a dark palette: window %s, text %s" % (
            QtWidgets.QApplication.palette().color(QtGui.QPalette.Window).name(),
            QtWidgets.QApplication.palette().color(QtGui.QPalette.WindowText).name()))
        reads("Classic on a dark desktop, the panel open: the label reads", "classic-dark",
              dark=True)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        if "palette" in state:
            QtWidgets.QApplication.setPalette(state["palette"])
        try:
            FreeCADGui.applyTheme("Classic")
        except Exception:
            pass
        settle(0.5)
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
