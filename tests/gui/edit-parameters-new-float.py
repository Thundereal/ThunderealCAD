# SPDX-License-Identifier: LGPL-2.1-or-later
"""A float that is set while Tools > Edit parameters is open is a float there (register 1560).

The window follows the changes of a group it shows. A float that was new to it got the
item of an unsigned number: 2.75 stood there as 2, each change of it added one more line,
and a value typed there became an unsigned number beside the float.

Claims, for a float set by a script while the window shows its group:
  - it has one line, a Float, with its decimals;
  - set again it still has one line, with the new value;
  - "Change value" asks with its decimals, and the group then has the typed number, as
    the one float it was.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
GROUP = "EditParametersNewFloat"
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/" + GROUP)
WINDOW = "Gui__Dialog__DlgParameter"
SHOWN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def lines():
    """The value list: name, type and value of each line"""
    model = SHOWN["values"].model()
    return [
        tuple(model.index(row, col).data() for col in range(3)) for row in range(model.rowCount())
    ]


def one_float(value):
    had = lines()
    return len(had) == 1 and had[0][:2] == ("Typed", "Float") and number(had[0][2]) == value


def open_window():
    PARAM.SetBool("There", True)  # so that the group is there to be shown
    FreeCADGui.runCommand("Std_DlgParameter")
    window = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.objectName() == WINDOW][0]
    trees = {t.model().columnCount(): t for t in window.findChildren(QtWidgets.QTreeWidget)}
    SHOWN.update(window=window, groups=trees[1], values=trees[3])
    window.findChild(QtWidgets.QCheckBox, "checkBoxMonitor").setChecked(True)
    model = SHOWN["groups"].model()
    found = model.match(
        model.index(0, 0),
        QtCore.Qt.DisplayRole,
        GROUP,
        1,
        QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive | QtCore.Qt.MatchWrap,
    )
    SHOWN["groups"].setCurrentIndex(found[0])
    PARAM.RemBool("There")
    check("the window shows the group, with nothing in it", lines() == [], lines())


def set_float():
    PARAM.SetFloat("Typed", 2.75)
    check("a new float has one line, a Float of 2.75", one_float(2.75), lines())


def set_again():
    PARAM.SetFloat("Typed", 3.25)
    check("set again it still has one line, of 3.25", one_float(3.25), lines())


def type_value():
    asked = []

    def answer():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if not dialog:
            asked.append("no dialog")
            return
        field = [
            s for s in dialog.findChildren(QtWidgets.QAbstractSpinBox) if s.isVisibleTo(dialog)
        ][0]
        asked.append(field.text())
        if isinstance(field, QtWidgets.QDoubleSpinBox):
            field.setValue(4.125)
        dialog.accept()

    values = SHOWN["values"]
    values.setCurrentIndex(values.model().index(0, 0))
    QtCore.QTimer.singleShot(500, answer)
    # the first menu of the list is its own, "Change value" what it does by default
    [m for m in values.findChildren(QtWidgets.QMenu) if m.defaultAction()][0].defaultAction().trigger()
    shown = asked[0].replace(",", ".") if asked else None
    check("Change value asks with 3.25", number(shown) == 3.25, asked)
    had = PARAM.GetContents()
    check("the group has the typed 4.125, a float and nothing else",
          had == [("Float", "Typed", 4.125)], had)
    check("and so has the window", one_float(4.125), lines())


def finish():
    if "window" in SHOWN:
        SHOWN["window"].close()
    FreeCAD.ParamGet("User parameter:BaseApp").RemGroup(GROUP)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


STEPS = [open_window, set_float, set_again, type_value]


def run_steps():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("FAIL %s | %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS.clear()
    QtCore.QTimer.singleShot(300, run_steps)


QtCore.QTimer.singleShot(1500, run_steps)
