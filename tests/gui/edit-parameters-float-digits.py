# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tools > Edit parameters keeps the digits of a float (register 1562).

It showed a float with six digits, asked for a new value with those, and OK wrote them:
123456.789 was 123457 after a look at it. A new float item was cut the same way.

Run with GT_SEED_CFG naming edit-parameters-float-digits.user.cfg, whose floats are
there from the start; one has more decimals than a preference is written with.

Claims:
  - each float stands in the list with a text that reads back as the same number, and
    a round one as it is usually written;
  - "Change value" asks with that number, and OK without a change leaves it to the digit;
  - a typed number is the one the group and the list have then, and so is that of a new
    float item, with the changes monitored and without;
  - renamed in the list, a float is the number it was.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
GROUP = "EditParametersFloatDigits"
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/" + GROUP)
SEEDED = {
    "Finer": 0.123456789012345,
    "Large": 1e22,
    "Long": 123456.789,
    "Round": 100000.0,
    "Small": 1e-7,
    "Tenth": 0.1,
}
SHOWN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def stored():
    return {name: value for _type, name, value in PARAM.GetContents() or []}


def listed():
    """The value list: the text of each float"""
    model = SHOWN["values"].model()
    return {
        model.index(row, 0).data(): model.index(row, 2).data() for row in range(model.rowCount())
    }


def index_of(name):
    model = SHOWN["values"].model()
    return [model.index(r, 0) for r in range(model.rowCount()) if model.index(r, 0).data() == name][0]


def reads_as(text, value):
    try:
        return float(text) == value
    except (TypeError, ValueError):
        return False


def trigger(text, *answers):
    """An entry of the list's menu, and an answer to each dialog it opens: a text or a
    number to type, or None for OK alone. Returns the numbers the dialogs asked with."""
    asked = []
    left = list(answers)

    def answer():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if not dialog:
            asked.append("no dialog")
            return
        value = left.pop(0)
        if isinstance(value, str):
            [e for e in dialog.findChildren(QtWidgets.QLineEdit) if e.isVisible()][0].setText(value)
        else:
            field = [s for s in dialog.findChildren(QtWidgets.QDoubleSpinBox) if s.isVisible()][0]
            asked.append(field.value())
            if value is not None:
                line = field.findChild(QtWidgets.QLineEdit)
                line.setText(field.locale().toString(value, "f", 6))
        if left:
            QtCore.QTimer.singleShot(400, answer)
        dialog.accept()

    QtCore.QTimer.singleShot(400, answer)
    menus = SHOWN["values"].findChildren(QtWidgets.QMenu)
    [a for m in menus for a in m.actions() if a.text() == text][0].trigger()
    return asked


def change(name, value):
    SHOWN["values"].setCurrentIndex(index_of(name))
    return trigger("Change value", value)


def monitor(on):
    SHOWN["window"].findChild(QtWidgets.QCheckBox, "checkBoxMonitor").setChecked(on)


def open_window():
    check("the seeded floats are there", stored() == SEEDED, stored())
    FreeCADGui.runCommand("Std_DlgParameter")
    window = [
        w
        for w in QtWidgets.QApplication.topLevelWidgets()
        if w.objectName() == "Gui__Dialog__DlgParameter"
    ][0]
    trees = {t.model().columnCount(): t for t in window.findChildren(QtWidgets.QTreeWidget)}
    SHOWN.update(window=window, groups=trees[1], values=trees[3])
    monitor(False)
    model = SHOWN["groups"].model()
    flags = QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive | QtCore.Qt.MatchWrap
    found = model.match(model.index(0, 0), QtCore.Qt.DisplayRole, GROUP, 1, flags)
    SHOWN["groups"].setCurrentIndex(found[0])


def look():
    texts = listed()
    for name, value in SEEDED.items():
        check("%s: its text reads back as %r" % (name, value),
              reads_as(texts.get(name), value), texts.get(name))
    check("a round number is written out", texts.get("Round") == "100000", texts.get("Round"))


def look_and_ok(name):
    asked = change(name, None)
    # the field has the decimals a preference is written with
    check("%s: Change value asks with it" % name, asked == [round(SEEDED[name], 12)], asked)
    check("%s: OK without a change leaves it" % name, stored()[name] == SEEDED[name], stored()[name])


def type_value(name, value):
    change(name, value)
    check("%s: typed, the group has %r" % (name, value), stored()[name] == value, stored()[name])
    check("and the list", reads_as(listed()[name], value), listed()[name])


def new_item(name):
    trigger("New float item", name, 123456.789)
    check("%s: the group has 123456.789" % name, stored().get(name) == 123456.789,
          stored().get(name))
    check("and the list", reads_as(listed().get(name), 123456.789), listed().get(name))


def rename():
    before = stored()["Long"]
    SHOWN["values"].model().setData(index_of("Long"), "Renamed", QtCore.Qt.EditRole)
    had = stored()
    check("Long: renamed, it is the number it was",
          had.get("Renamed") == before and "Long" not in had, had)


def finish():
    if "window" in SHOWN:
        SHOWN["window"].close()
    FreeCAD.ParamGet("User parameter:BaseApp").RemGroup(GROUP)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


STEPS = [open_window, look]
STEPS += [lambda name=name: look_and_ok(name) for name in SEEDED]
STEPS += [
    rename,
    lambda: new_item("New"),
    lambda: type_value("Tenth", 0.3),
    lambda: monitor(True),
    lambda: new_item("NewMonitored"),
    lambda: type_value("Small", 654321.987654),
]


def run_steps():
    if not STEPS:
        finish()
        return
    try:
        STEPS.pop(0)()
    except Exception:
        note("FAIL a step raised | " + traceback.format_exc().replace("\n", " | "))
        STEPS.clear()
    QtCore.QTimer.singleShot(300, run_steps)


QtCore.QTimer.singleShot(1500, run_steps)
