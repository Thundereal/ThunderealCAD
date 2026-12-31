# SPDX-License-Identifier: LGPL-2.1-or-later
"""A key renamed in Tools > Edit parameters keeps its line (register 1563).

With "Monitor" on, the window follows the changes of the group it shows. A rename takes
the old name out of the group: the window deleted the line that was being renamed, and the
rename went on with it, which could end the program.

A key of each kind is renamed, typed into the list's own field and by the list's model,
without and with Monitor. The list is longer than its window, and the new name sorts to
its other end.

Claims, for each:
  - the group has the value under the new name, as the kind it was, and not the old name;
  - the list has one line for it, with its kind and value;
  - it is the line that was renamed, it is the current one, and it is in view;
  - a value set afterwards, with Monitor on, shows in that line.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
GROUP = "EditParametersRenameKey"
OTHER = "EditParametersRenameKeyOther"
BASE = FreeCAD.ParamGet("User parameter:BaseApp")
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/" + GROUP)
# the kind as the group and the list call it, how it is set, a value, a second one, and
# what the list shows for them
KINDS = {
    "Float": ("Float", "Float", PARAM.SetFloat, 2.75, 3.5, "2.75", "3.5"),
    "Text": ("String", "Text", PARAM.SetString, "one", "two", "one", "two"),
    "Integer": ("Integer", "Integer", PARAM.SetInt, -7, 12, "-7", "12"),
    "Unsigned": ("Unsigned Long", "Unsigned", PARAM.SetUnsigned, 7, 12, "7", "12"),
    "Boolean": ("Boolean", "Boolean", PARAM.SetBool, True, False, "true", "false"),
}
SHOWN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def keys():
    """The group's keys without those that only make the list long"""
    return [each for each in PARAM.GetContents() or [] if not each[1].startswith("Filler")]


def lines():
    model = SHOWN["values"].model()
    rows = [
        tuple(model.index(row, col).data() for col in range(3)) for row in range(model.rowCount())
    ]
    return [row for row in rows if not row[0].startswith("Filler")]


def show(group):
    tree = SHOWN["groups"]
    model = tree.model()
    flags = QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive | QtCore.Qt.MatchWrap
    tree.setCurrentIndex(model.match(model.index(0, 0), QtCore.Qt.DisplayRole, group, 1, flags)[0])


def monitor(on):
    SHOWN["window"].findChild(QtWidgets.QCheckBox, "checkBoxMonitor").setChecked(on)


def open_window():
    PARAM.SetBool("There", True)
    BASE.GetGroup(OTHER).SetBool("There", True)
    FreeCADGui.runCommand("Std_DlgParameter")
    window = [
        w
        for w in QtWidgets.QApplication.topLevelWidgets()
        if w.objectName() == "Gui__Dialog__DlgParameter"
    ][0]
    trees = {t.model().columnCount(): t for t in window.findChildren(QtWidgets.QTreeWidget)}
    SHOWN.update(window=window, groups=trees[1], values=trees[3])


def make(kind, monitored):
    show(OTHER)
    monitor(False)
    PARAM.Clear()
    for i in range(60):
        PARAM.SetInt("Filler%02d" % i, i)
    KINDS[kind][2]("Before", KINDS[kind][3])
    monitor(monitored)
    show(GROUP)
    values = SHOWN["values"]
    model = values.model()
    row = [r for r in range(model.rowCount()) if model.index(r, 0).data() == "Before"][0]
    values.setCurrentIndex(model.index(row, 0))
    SHOWN["line"] = QtCore.QPersistentModelIndex(model.index(row, 0))


def rename_by_field():
    values = SHOWN["values"]
    values.edit(values.currentIndex())
    field = [e for e in values.findChildren(QtWidgets.QLineEdit) if e.isVisible()][0]
    field.setText("Renamed")
    for each in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.postEvent(
            field, QtGui.QKeyEvent(each, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier, "\r")
        )


def rename_by_model():
    values = SHOWN["values"]
    values.model().setData(values.currentIndex(), "Renamed", QtCore.Qt.EditRole)


def look(name, kind):
    stored, shown, set_value, value, second, text, second_text = KINDS[kind]
    check(name + ": the group has it under the new name", keys() == [(stored, "Renamed", value)],
          keys())
    check(name + ": the list has one line for it", lines() == [("Renamed", shown, text)], lines())
    line = SHOWN["line"]
    values = SHOWN["values"]
    here = values.currentIndex()
    check(name + ": it is the line that was renamed", line.isValid() and line.data() == "Renamed",
          line.data() if line.isValid() else "gone")
    check(name + ": it is the current one", here.siblingAtColumn(0).data() == "Renamed",
          here.siblingAtColumn(0).data())
    check(name + ": and in view",
          values.viewport().rect().contains(values.visualRect(here).center()),
          values.visualRect(here))
    monitor(True)
    set_value("Renamed", second)
    check(name + ": set again, it shows in that line", lines() == [("Renamed", shown, second_text)],
          lines())


def finish():
    if "window" in SHOWN:
        SHOWN["window"].close()
    BASE.RemGroup(GROUP)
    BASE.RemGroup(OTHER)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


STEPS = [open_window]
for on in (False, True):
    for way in (rename_by_field, rename_by_model):
        for each_kind in KINDS:
            title = "%s, %s, Monitor %s" % (
                each_kind, "typed" if way is rename_by_field else "by the model",
                "on" if on else "off")
            STEPS += [
                lambda kind=each_kind, monitored=on: make(kind, monitored),
                way,
                lambda name=title, kind=each_kind: look(name, kind),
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
    QtCore.QTimer.singleShot(250, run_steps)


QtCore.QTimer.singleShot(1500, run_steps)
