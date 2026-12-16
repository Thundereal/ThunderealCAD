"""BIM's IFC export preferences show "Export FreeCAD groups", and keep it.

preferences-ifc-export.ui puts the setting IfcExportStdGroups on a
Gui::PrefCheckableGroupBox, and inside that box the check box of
IfcGroupsAsAssemblies ("Export nested groups as assemblies"). The fork had
no such widget class: the form loader made nothing of the box, and the
check box in it went with it, since BIM came over from upstream
(82a8a4478d). Both settings could only be changed by editing the
parameters.

Claims, with Mod/Arch IfcExportStdGroups stored true and
IfcGroupsAsAssemblies stored false before the dialog opens:
  - the IFC export page has the box, a Gui::PrefCheckableGroupBox, checkable
    and checked as stored, and in it the check box, unchecked as stored;
  - the box unchecked and the check box checked, OK stores
    IfcExportStdGroups false and IfcGroupsAsAssemblies true;
  - opened again, the page shows what was stored.

Scored against the tree before the change: see the commit message.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ARCH = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
BOX = "groupBox_ExportFreeCADGroups"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def widgets(dialog):
    """The box and the check box in it, either None where not made"""
    box = None
    for w in dialog.findChildren(QtWidgets.QGroupBox, BOX):
        box = w
    inner = box.findChild(QtWidgets.QCheckBox, "checkBox_2") if box is not None else None
    return box, inner


def in_dialog(act):
    """Opens the preferences, runs act(dialog) once they are up, and closes
    them with OK. What act returns, or the error."""
    state = {"asked": []}

    def sweep():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            state["asked"].append(box.text())
            box.reject()

    sweeper = QtCore.QTimer()
    sweeper.timeout.connect(sweep)
    sweeper.start(400)

    def press():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is None or isinstance(dialog, QtWidgets.QMessageBox):
            state["error"] = "no preferences dialog"
            return
        try:
            state["result"] = act(dialog)
        except Exception:
            state["error"] = traceback.format_exc().replace("\n", " | ")
        dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()

    QtCore.QTimer.singleShot(2500, press)
    FreeCADGui.showPreferences("Import-Export")
    sweeper.stop()
    return state


def run():
    had = {k: (k in ARCH.GetBools(), ARCH.GetBool(k)) for k in
           ("IfcExportStdGroups", "IfcGroupsAsAssemblies")}
    try:
        ARCH.SetBool("IfcExportStdGroups", True)
        ARCH.SetBool("IfcGroupsAsAssemblies", False)

        def first(dialog):
            box, inner = widgets(dialog)
            seen = {
                "box": box.metaObject().className() if box is not None else None,
                "checkable": box is not None and box.isCheckable(),
                "checked": box is not None and box.isChecked(),
                "inner": inner is not None,
                "innerChecked": inner is not None and inner.isChecked(),
            }
            if box is not None and inner is not None:
                box.setChecked(False)
                inner.setChecked(True)
            return seen

        state = in_dialog(first)
        seen = state.get("result") or {}
        check("the preferences opened and closed", "result" in state, state.get("error", ""))
        check("the IFC export page has the box, a Gui::PrefCheckableGroupBox",
              seen.get("box") == "Gui::PrefCheckableGroupBox", seen.get("box"))
        check("the box is checkable and checked as stored",
              seen.get("checkable") and seen.get("checked"), seen)
        check("the check box is in it, unchecked as stored",
              seen.get("inner") and not seen.get("innerChecked"), seen)
        stored = (ARCH.GetBool("IfcExportStdGroups", True), ARCH.GetBool("IfcGroupsAsAssemblies", False))
        check("OK stores the box unchecked and the check box checked",
              stored == (False, True), "IfcExportStdGroups, IfcGroupsAsAssemblies = %s" % (stored,))

        state = in_dialog(lambda dialog: [
            (w.isChecked() if w is not None else None) for w in widgets(dialog)])
        check("opened again, the page shows what was stored",
              state.get("result") == [False, True], state.get("result", state.get("error")))
        check("nothing was asked", not state["asked"], state["asked"])
    finally:
        for key, (was, value) in had.items():
            if was:
                ARCH.SetBool(key, value)
            else:
                ARCH.RemBool(key)


def main():
    try:
        run()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
