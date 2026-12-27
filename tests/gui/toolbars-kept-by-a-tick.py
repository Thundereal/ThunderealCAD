r"""A tick at one of the user's toolbars leaves the others in the settings (register 1246).

In Tools > Customize > Toolbars each toolbar has two boxes, for being shown and for a
pie menu. A tick set or taken there took all toolbars of that workbench out of the
settings and wrote that one back alone. The page writes the toolbars it lists once
more as it is left; but with another workbench chosen in its box first, those are the
other one's, and the user's were gone, with all that was in them.

Each case is two sessions of the program on a made home of its own. In the first the
dialog's own buttons make three toolbars, "One" and "Two" for every workbench and
"Three" for Part, and a fourth, "Four", for Part; the dialog is closed, opened again
and one box is clicked, another workbench is chosen in the dialog, and the program
ends. The second is started and looks at what there is:
  - hidden: "One" has its first box unticked;
  - pie menu: "One" has its third column's box unticked;
  - of Part: "Three" has its first box unticked;
  - closed: as "hidden", the dialog closed at once, no other workbench chosen.
Claims: all four are in the settings, each with its button, after the click and at the
next start; those not unticked are on the screen; the box clicked is as it was left.
"""

import json
import os
import shutil
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

STEP = os.environ.get("GT_TICK_STEP", "")
TOOLBARS = "User parameter:BaseApp/Workbench/%s/Toolbar"
ALL = {"Global": ["One", "Two"], "PartWorkbench": ["Four", "Three"]}
# the case: the workbench, its toolbar, the column of the box, the workbench chosen then
CASES = {"hidden": ("Global", "One", 0, "PartWorkbench"),
         "pie menu": ("Global", "One", 2, "PartWorkbench"),
         "of Part": ("PartWorkbench", "Three", 0, "Global"),
         "closed": ("Global", "One", 0, None)}


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        time.sleep(0.005)


def stored():
    """The user's toolbars in the settings: title to buttons, for each workbench"""
    found = {}
    for bench in ALL:
        group = FreeCAD.ParamGet(TOOLBARS % bench)
        found[bench] = {}
        for name in group.GetGroups():
            one = group.GetGroup(name)
            found[bench][one.GetString("Name")] = sorted(
                key for kind, key, _ in one.GetContents() or []
                if kind == "String" and key != "Name")
    return found


def on_screen():
    bars = FreeCADGui.getMainWindow().findChildren(QtWidgets.QToolBar)
    titles = [title for bench in ALL.values() for title in bench]
    return sorted(b.windowTitle() for b in bars if b.windowTitle() in titles and b.isVisible())


class Customize:
    """The dialog's page of toolbars, by its own widgets"""

    def __init__(self):
        FreeCADGui.runCommand("Std_DlgCustomize")
        settle(1.0)
        self.page = [w for w in QtWidgets.QApplication.allWidgets()
                     if w.metaObject().className() == "Gui::Dialog::DlgCustomToolbarsImp"][0]
        tabs = self.page.parentWidget()
        while not isinstance(tabs, QtWidgets.QTabWidget):
            tabs = tabs.parentWidget()
        tabs.setCurrentWidget(self.page)
        settle(0.3)
        self.tree = self.page.findChild(QtWidgets.QTreeWidget, "toolbarTreeWidget")

    def under(self, bench):
        box = self.page.findChild(QtWidgets.QComboBox, "workbenchBox")
        box.setCurrentIndex(box.findData(bench))
        settle(0.3)

    def bar(self, title):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).text(0) == title][0]

    def press(self, name):
        self.page.findChild(QtWidgets.QAbstractButton, name).click()
        settle(0.3)

    def make(self, title):
        """A new toolbar with one button, the first command there is"""
        def answer():
            box = QtWidgets.QApplication.activeModalWidget()
            box.findChild(QtWidgets.QLineEdit).setText(title)
            box.accept()

        QtCore.QTimer.singleShot(400, answer)
        self.press("newButton")
        commands = self.page.findChild(QtWidgets.QTreeWidget, "commandTreeWidget")
        # the first line is the separator's
        commands.setCurrentItem(commands.topLevelItem(1))
        self.tree.setCurrentItem(self.bar(title))
        self.press("moveActionRightButton")

    def close(self):
        self.page.window().close()
        settle(0.5)


def session(case, number):
    """What one start of the program does; what it saw"""
    bench, title, column, then = CASES[case]
    FreeCADGui.activateWorkbench("PartWorkbench")
    settle(1.0)
    if number == 2:
        dialog = Customize()
        dialog.under(bench)
        state = dialog.bar(title).checkState(column) == QtCore.Qt.Checked
        dialog.close()
        return {"stored": stored(), "screen": on_screen(), "ticked": state}
    dialog = Customize()
    for where, titles in ALL.items():
        dialog.under(where)
        for one in titles:
            dialog.make(one)
    dialog.close()
    made = stored()
    dialog = Customize()
    dialog.under(bench)
    dialog.bar(title).setCheckState(column, QtCore.Qt.Unchecked)
    settle(0.5)
    if then:
        dialog.under(then)
    dialog.close()
    return {"made": made, "stored": stored(), "screen": on_screen()}


def child():
    case, number = STEP.rsplit(":", 1)
    try:
        seen = session(case, int(number))
    except Exception:
        seen = {"error": traceback.format_exc()}
    with open(os.environ["GT_TICK_OUT"], "w", encoding="utf-8") as f:
        json.dump(seen, f)
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def parent():
    from freecad import hiddenprocess

    out = os.environ["GT_OUT"]
    result = os.environ.get("GT_RESULT", os.path.join(out, "result.txt"))

    def note(msg):
        with open(result, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")

    def check(name, cond, detail=""):
        note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
        return cond

    def run(case, number):
        """One session on the case's home, to its end; what it saw, or None"""
        home = os.path.join(out, "home-" + case.replace(" ", "-"))
        if number == 1:
            shutil.rmtree(home, ignore_errors=True)
            os.makedirs(home)
            mine = FreeCAD.ConfigGet("UserParameter")
            if mine and os.path.isfile(mine):
                shutil.copyfile(mine, os.path.join(home, "user.cfg"))
        said = os.path.join(home, "session-%d.json" % number)
        env = dict(os.environ)
        env.update(GT_TICK_STEP="%s:%d" % (case, number), GT_TICK_OUT=said,
                   FREECAD_USER_HOME=home)
        prog = hiddenprocess.Popen(
            [QtCore.QCoreApplication.applicationFilePath(),
             "--user-cfg", os.path.join(home, "user.cfg"),
             "--system-cfg", os.path.join(home, "system.cfg"),
             os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)],
            env=env, cwd=out, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 100
        while time.monotonic() < end and prog.poll() is None:
            settle(0.3)
        ended = prog.poll() is not None
        if not ended:
            prog.kill()
        seen = {}
        if os.path.exists(said):
            with open(said, encoding="utf-8") as f:
                seen = json.load(f)
        ok = check("%s, session %d: it ran and ended" % (case, number),
                   ended and seen and "error" not in seen,
                   seen.get("error", "").replace("\n", " | ") or prog.returncode)
        return seen if ok else None

    def titles(found):
        return {bench: sorted(found[bench]) for bench in found}

    try:
        for case, (_, title, column, _) in CASES.items():
            first = run(case, 1)
            if not first:
                continue
            check(case + ": precondition, four are made, each with a button",
                  titles(first["made"]) == ALL
                  and all(len(b) == 1 for of in first["made"].values() for b in of.values()),
                  first["made"])
            check(case + ": the box clicked, all four are in the settings as they were",
                  first["stored"] == first["made"], titles(first["stored"]))
            again = run(case, 2)
            if not again:
                continue
            check(case + ": and at the next start", again["stored"] == first["made"],
                  titles(again["stored"]))
            shown = sorted(t for of in ALL.values() for t in of if column or t != title)
            check(case + ": which shows them all but one that was hidden",
                  again["screen"] == shown, (again["screen"], shown))
            check(case + ": the box is as it was left", again["ticked"] is False)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, child if STEP else parent)
