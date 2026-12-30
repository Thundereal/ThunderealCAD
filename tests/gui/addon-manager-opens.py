# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Addon Manager opens, lists an addon, and shows its page and its branches.

Register 1527. It asked for names of Qt 5 that Qt 6 does not have: for the
colour of the window, which ended it before its first dialog was up; for the
settings of a web page, where the program has Qt WebEngine; and for the day an
installed addon is of, in the list, on the page and in the list of branches.

It is opened by its command in a fresh home. Nothing is asked of the network:
the check for a connection says there is one, and the list gets one addon,
installed, instead of what is downloaded. Closed with an addon newly installed, it
asks whether to start again (1511).

Usage: Thundereal addon-manager-opens.py
Env: GT_OUT (required), GT_RESULT (default GT_OUT/result.txt)
"""

import datetime
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
seen = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def told(text):
    """The day is in the text, whatever the order the system has for it"""
    return all(part in text for part in ("23", "11", "26"))


def addonOfADay():
    from Addon import Addon

    # a place on this computer where nothing answers
    addon = Addon("Days", "http://127.0.0.1:9/days", Addon.Status.NO_UPDATE_AVAILABLE, "main")
    addon.installed_version = "1.2.3"
    # as the time of a file is, with a fraction
    addon.updated_timestamp = datetime.datetime(2026, 11, 23, 12, 30, 15, 500000).timestamp()
    return addon


def firstRun(box):
    seen.append("first run")
    check("its first dialog is up, the warning in a colour",
          "color:rgb(" in box.labelWarning.styleSheet(), box.labelWarning.styleSheet())
    box.accept()


def manager(box):
    from package_details import PackageDetails
    from package_list import PackageListItemDelegate

    seen.append("manager")
    addon = box.addon
    text = PackageListItemDelegate.get_expanded_update_string(addon)
    check("the list tells the day of an installed addon", told(text), text)
    table = box.command.packageList.ui.listPackages
    check("the addon is in the list", table.model().rowCount() == 1, table.model().rowCount())
    search = box.command.packageList.ui.lineEditFilter
    for text, rows in (("day", 1), ("week", 0), ("", 1)):
        search.setText(text)
        settle()
        found = table.model().rowCount()
        check("searched for '%s'" % text, found == rows, found)
    box.command.table_row_activated(addon)
    settle()
    page = box.findChild(PackageDetails)
    check("its page is shown", page is not None and page.isVisible())
    text = page.ui.labelPackageDetails.text()
    check("and tells the day", told(text), text)
    box.command.on_buttonBack_clicked()
    settle()
    check("Back goes to the list", table.isVisible() and not page.isVisible())
    # as after an addon was installed
    box.command.restart_required = True
    asked = []

    def later():
        question = QtWidgets.QApplication.activeModalWidget()
        if isinstance(question, QtWidgets.QMessageBox):
            asked.append(question.text())
            question.button(QtWidgets.QMessageBox.Cancel).click()

    QtCore.QTimer.singleShot(1500, later)
    box.close()
    settle(2)
    check("closed after an addon was installed, it asks for a restart", len(asked) == 1, asked)
    # On macOS the loop of the closed dialog ends with the next event of the system: the
    # question's loop took the one that was to end it, and nobody is at the mouse here
    QtCore.QTimer.singleShot(
        1000, lambda: QtCore.QAbstractEventDispatcher.instance().interrupt())


def answer():
    """The dialog that is up, each once"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is None or getattr(answer, "busy", False):
        return
    answer.busy = True
    try:
        if box.objectName() == "AddonManager_Main_Window":
            manager(box)
        elif hasattr(box, "labelWarning"):
            firstRun(box)
        else:
            check("no other dialog comes up", False, (box.objectName(), box.windowTitle()))
            box.close()
    except Exception:
        check("the dialog is as it should be", False, traceback.format_exc()[-700:])
        box.close()
    answer.busy = False


def branches():
    try:
        import git
    except ImportError:
        note("SKIP branches: this computer has no GitPython")
        return
    from change_branch import ChangeBranchDialog

    folder = os.path.join(OUT, "addon")
    repo = git.Repo.init(folder, initial_branch="main")
    with repo.config_writer() as config:
        config.set_value("user", "name", "Nobody")
        config.set_value("user", "email", "nobody@example.com")
    day = "2026-11-23T12:30:15"
    repo.index.commit("one", author_date=day, commit_date=day)
    dialog = ChangeBranchDialog(folder)
    model = dialog.item_model
    shown = [str(model.data(model.index(0, i)) or "") for i in range(model.columnCount())]
    check("a branch has the day of its last change", any(map(told, shown)), shown)


def run():
    timer = QtCore.QTimer()
    try:
        import AddonManager

        def startup(command):
            addon = addonOfADay()
            command.add_addon_repo(addon)
            command.packageList.setEnabled(True)
            command.dialog.command, command.dialog.addon = command, addon

        AddonManager.CommandAddonManager.startup = startup
        AddonManager.ConnectionCheckerGUI.start = lambda self: self.connection_available.emit()
        timer.timeout.connect(answer)
        timer.start(500)
        FreeCADGui.runCommand("Std_AddonMgr")
        settle(1)
        check("the first dialog came, then the manager", seen == ["first run", "manager"], seen)
        branches()
    except Exception:
        check("the script goes through", False, traceback.format_exc()[-700:])
    finally:
        timer.stop()
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
