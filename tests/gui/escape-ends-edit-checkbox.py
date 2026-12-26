"""Preferences > Display > Navigation, "Escape ends the edit": the one
control for whether a plain Escape ends an edit (View/EscapeEndsEdit),
for every edit, the sketch's and the assembly's included.

Through the real Preferences dialog. Claims:
  - the page has the checkbox, unticked by default, its tooltip naming
    End edit and Cancel edit; it is the only one: no other page (Sketcher's
    had one) holds a checkbox for the parameter;
  - ticked and OK: the parameter is on, and a plain Escape in a sketch edit
    ends it, with no status bar notice;
  - unticked and OK: off again, and Escape keeps the edit and says so in
    the status bar, naming the checkbox;
  - ticked through its parameter: the page opened afterwards shows it
    ticked, and a page already open follows at once;
  - End edit's tooltip names the page.
The dialog is shut with close() where nothing is to be applied: reject()
would put back what the dialog read when it opened (its revert), over the
parameter's change.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscCheckbox"
VIEW = "User parameter:BaseApp/Preferences/View"
said = []
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def until(cond, bound=20.0):
    end = time.monotonic() + bound
    while time.monotonic() < end:
        if cond():
            return True
        settle(0.1)
    return cond()


def gdoc():
    return FreeCADGui.getDocument(DOC)


def in_edit():
    return gdoc().getInEdit() is not None


def gl():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0].graphicsView().viewport()


def notices():
    """The status bar's Escape notices so far (they name the checkbox)"""
    return [m for m in said if "Escape ends the edit" in m]


def escape():
    w = gl()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.8)


def enter(sk):
    gdoc().setEdit(sk)
    settle(1.0)
    gl().setFocus()
    settle(0.3)


def leave():
    if in_edit():
        gdoc().resetEdit()
        settle(0.5)


def param():
    return FreeCAD.ParamGet(VIEW).GetBool("EscapeEndsEdit", False)


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def open_dialog():
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    settle(0.5)
    return dialog()


def ok(dlg):
    dlg.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")
    settle(0.5)


def close(dlg):
    dlg.close()
    if not until(lambda: dialog() is None):
        raise RuntimeError("the preferences dialog did not close")
    settle(0.5)


def boxes(dlg):
    """The checkboxes bound to View/EscapeEndsEdit, by their page"""
    found = {}
    for w in dlg.findChildren(QtWidgets.QCheckBox):
        if bytes(w.property("prefEntry") or b"") == b"EscapeEndsEdit":
            found[page_of(w)] = w
    return found


def box(dlg):
    return boxes(dlg).get("Gui::Dialog::DlgSettingsNavigation")


def page_of(w):
    p = w.parentWidget()
    while p is not None:
        if p.inherits("Gui::Dialog::PreferencePage"):
            return p.metaObject().className()
        p = p.parentWidget()
    return None


def run():
    try:
        import Part

        p = FreeCAD.ParamGet(VIEW)
        p.RemBool("EscapeEndsEdit")
        FreeCADGui.getMainWindow().statusBar().messageChanged.connect(said.append)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0),
                                        FreeCAD.Vector(10, 5, 0)), False)
        doc.recompute()
        settle(1.0)

        # -- 1: the checkbox ------------------------------------------------
        dlg = open_dialog()
        b = box(dlg)
        if not check("Display > Navigation has an Escape ends the edit checkbox",
                     b is not None, sorted(str(k) for k in boxes(dlg))):
            close(dlg)
            return
        others = [k for k in boxes(dlg) if k != "Gui::Dialog::DlgSettingsNavigation"]
        check("no other page holds one (the Sketcher page's is gone)", not others, others)
        check("its text", b.text() == "Escape ends the edit", b.text())
        check("unticked by default", not b.isChecked())
        check("its tooltip names End edit and Cancel edit",
              "End edit" in b.toolTip() and "Cancel edit" in b.toolTip(), b.toolTip())

        # -- 2: ticked -> Escape ends the edit -------------------------------
        b.setChecked(True)
        ok(dlg)
        check("ticked and OK: EscapeEndsEdit is on", param())
        enter(sk)
        del said[:]
        escape()
        check("a plain Escape in a sketch edit ends it", not in_edit())
        check("with no notice", not notices(), notices())
        leave()

        # -- 3: unticked -> Escape keeps the edit ---------------------------
        dlg = open_dialog()
        b = box(dlg)
        check("the page shows it ticked", b.isChecked())
        b.setChecked(False)
        ok(dlg)
        check("unticked and OK: off again", not param())
        enter(sk)
        del said[:]
        escape()
        check("a plain Escape keeps the edit", in_edit())
        check("and says so in the status bar", len(notices()) >= 1, notices())
        # -- 4: ticked elsewhere (the parameter), the page follows ------------
        p.SetBool("EscapeEndsEdit", True)
        settle(0.3)
        check("ticked through its parameter", param())
        leave()
        dlg = open_dialog()
        b = box(dlg)
        check("the page opened afterwards shows it ticked", b.isChecked())
        # a page already open follows a change made elsewhere
        p.SetBool("EscapeEndsEdit", False)
        settle(0.3)
        check("an open page follows the parameter at once", not b.isChecked())
        p.SetBool("EscapeEndsEdit", True)
        settle(0.3)
        check("(both ways)", b.isChecked())
        close(dlg)
        check("closed without applying, it stays on", param())

        # -- 5: End edit's tooltip -------------------------------------------
        tip = FreeCADGui.Command.get("Std_ResetEdit").getInfo()["toolTip"]
        check("End edit's tooltip names the page",
              "Escape ends the edit" in tip and "Display > Navigation" in tip, tip)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
    d = dialog()
    if d is not None:
        d.close()
    try:
        leave()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
