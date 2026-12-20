"""The Selection preferences page opens with no layout warning, and the tool
tip's X and Y offsets have a row of their own, side by side.

Register 758. The page is generated (Tools/params_utils.py, widgets_init), and
its definition puts the tool tip's two offsets on one row
(DlgSettingsSelection.py). The generator added a row's layout to its group once
for each setting in it, so the second offset's turn added a layout that already
had a parent, and Qt warned "QLayout::addChildLayout: layout QHBoxLayout
already has a parent" every time the page was made.

Claims, on Preferences > General > Selection:
  - opening it prints no QLayout warning;
  - the X and Y offsets sit on one row, X then Y, each with its label;
  - that row is their own: the corner above it and the font size below it are
    on rows of their own.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEPS = []
MESSAGES = []
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def on_message(kind, context, text):
    MESSAGES.append(text)
    previous = STATE.get("previous")
    if previous:
        previous(kind, context, text)


def by_entry(dlg, kind, entry):
    for w in dlg.findChildren(kind):
        if bytes(w.property("prefEntry") or b"").decode() == entry:
            return w
    return None


def row_of(widget):
    """The vertical middle of a widget, in its page's coordinates"""
    page = widget.window()
    return widget.mapTo(page, widget.rect().center()).y()


def left_of(widget):
    return widget.mapTo(widget.window(), QtCore.QPoint(0, 0)).x()


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


@step(2000)
def open_the_page():
    STATE["previous"] = QtCore.qInstallMessageHandler(on_message)
    # the dialog is modal from here: the steps after this one run inside it,
    # and this call returns when the last of them has closed it
    QtCore.QTimer.singleShot(0, advance)
    # General's fourth page is Selection (src/Gui/resource.cpp)
    FreeCADGui.showPreferences("General", 3)


@step(2500)
def the_page():
    dlg = dialog()
    if not check("the preferences dialog is open", dlg is not None):
        return
    layout_warnings = [m for m in MESSAGES if "QLayout" in m]
    check("opening the Selection page prints no layout warning", not layout_warnings,
          "; ".join(layout_warnings[:3]))

    x = by_entry(dlg, QtWidgets.QSpinBox, "PreselectionToolTipOffsetX")
    y = by_entry(dlg, QtWidgets.QSpinBox, "PreselectionToolTipOffsetY")
    corner = by_entry(dlg, QtWidgets.QComboBox, "PreselectionToolTipCorner")
    size = by_entry(dlg, QtWidgets.QSpinBox, "PreselectionToolTipFontSize")
    found = {"X": x, "Y": y, "corner": corner, "font size": size}
    if not check("the page has the tool tip's corner, X, Y and font size",
                 all(found.values()),
                 "missing: %s" % [k for k, v in found.items() if v is None]):
        return
    check("the four are shown", all(w.isVisible() for w in found.values()),
          {k: w.isVisible() for k, w in found.items()})

    rows = {k: row_of(w) for k, w in found.items()}
    tall = max(x.height(), 1)
    check("X and Y sit on one row", abs(rows["X"] - rows["Y"]) < tall / 2, rows)
    check("Y is to the right of X", left_of(y) > left_of(x) + x.width(),
          "X at %d (width %d), Y at %d" % (left_of(x), x.width(), left_of(y)))
    check("the corner is on a row of its own, above the offsets",
          rows["corner"] < rows["X"] - tall / 2, rows)
    check("the font size is on a row of its own, below the offsets",
          rows["font size"] > rows["X"] + tall / 2, rows)

    # each offset has its label just before it on the row: Y's between X's
    # box and Y's box (the generated labels carry no object name)
    for name, box, after in (("X", x, None), ("Y", y, x)):
        start = left_of(after) + after.width() if after else -1
        labels = [w for w in dlg.findChildren(QtWidgets.QLabel)
                  if w.isVisible() and w.text()
                  and abs(row_of(w) - rows[name]) < tall / 2
                  and start <= left_of(w) < left_of(box)]
        check("the %s offset has its label before it on its row" % name, len(labels) == 1,
              [w.text() for w in labels])


def finish():
    previous = STATE.pop("previous", None)
    QtCore.qInstallMessageHandler(previous)
    dlg = dialog()
    if dlg is not None:
        dlg.reject()
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
            if fn is not open_the_page:
                advance()
            return
        if fn is not open_the_page:
            advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
