"""One key ends every edit (2026-12-09, the user: "I want to unify end of
edit with default Shift+ESC. no separate control for sketcher and
assembly"), and Std_ToggleNavigation is F8, not Esc.

Since register 1190 Shift+Esc is Std_CancelEdit, which takes the changes
back where the edit's panel has a Cancel, and Std_ResetEdit has Shift+Enter
(ok-and-cancel-keys.py); what is claimed here of the edit's end holds for it.

Shift+Esc ends a sketch, an assembly and a Part
edit; plain Esc leaves each of them on, unless the one general preference
View/EscapeEndsEdit is on -- then Esc ends all three, whatever the old
Sketcher LeaveSketchWithEscape / Assembly LeaveEditWithEscape left in a
configuration says (both are gone as controls). Claims:
  - defaults: in a sketch, an assembly and a Part edit, Esc in the view
    leaves the edit on and Shift+Esc ends it;
  - an assembly ended by Shift+Esc stays ended: the next edit's end does
    not bring it back (it did: its request to be restored after an
    interruption outlived the user's end of it); a sketch edited from inside
    the assembly edit still returns to the assembly, and a second Shift+Esc
    ends that;
  - Shift+Esc ends a sketch edit with a tool active, and with the focus in
    the task panel;
  - EscapeEndsEdit on, LeaveSketchWithEscape and LeaveEditWithEscape stored
    false: Esc ends the sketch, the assembly and the Part edit;
  - Std_ToggleNavigation's shortcut is F8, and Esc is no key of it.

The Part edit is the Transform edit (mode 1): a primitive's default edit is
its parameter dialog, which Escape rejects as any task dialog's Cancel.

Shift+Esc and F8 go through QTest, which passes Qt's shortcut map as a real
key does; the plain Escapes are sent to the view as the sketch tests send
them (tests/gui/end-edit-command.py).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscOneEndEdit"
VIEW = "User parameter:BaseApp/Preferences/View"
SKETCHER = "User parameter:BaseApp/Preferences/Mod/Sketcher"
ASSEMBLY = "User parameter:BaseApp/Preferences/Mod/Assembly"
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


def gdoc():
    return FreeCADGui.getDocument(DOC)


def in_edit():
    return gdoc().getInEdit() is not None


def focus():
    return QtWidgets.QApplication.focusWidget() or FreeCADGui.getMainWindow()


def view_widget():
    view = gdoc().mdiViewsOfType("Gui::View3DInventor")[0]
    return view.graphicsView().viewport()


def escape(target=None):
    w = target or focus()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.8)


def key(k, mods=QtCore.Qt.NoModifier):
    QtTest.QTest.keyClick(focus(), k, mods)
    settle(0.8)


def diag():
    mdi = FreeCADGui.activeView()
    aw = QtWidgets.QApplication.activeWindow()
    return "end-edit active %s, view %s, active window %s, focus %s" % (
        FreeCADGui.Command.get("Std_ResetEdit").isActive(),
        type(mdi).__name__ if mdi else None,
        aw.metaObject().className() if aw else None,
        focus().metaObject().className())


def task_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::TaskView::TaskView" and w.isVisible():
            return w
    return None


def enter(obj, mode=0):
    gdoc().setEdit(obj, mode)
    settle(1.0)
    view_widget().setFocus()
    settle(0.3)


def leave():
    if in_edit():
        gdoc().resetEdit()
        settle(0.5)
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
        settle(0.3)


def run():
    try:
        import Part

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 5, 0)), False)
        asm = None
        try:
            import AssemblyGui  # noqa: F401
            asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        except Exception as e:
            note("INFO no assembly: %s" % e)
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1.0)
        edits = [("sketch", sk, 0), ("Part transform edit", box, 1)]
        if asm is not None:
            edits.insert(1, ("assembly", asm, 0))

        # -- defaults: Esc stays, Shift+Esc ends ------------------------
        for name, obj, mode in edits:
            enter(obj, mode)
            if not check("%s: in edit" % name, in_edit()):
                leave()
                continue
            escape(view_widget())
            check("%s: Esc in the view leaves the edit on" % name, in_edit())
            view_widget().setFocus()
            settle(0.2)
            before = diag()
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            check("%s: Shift+Esc ends it" % name, not in_edit(), before)
            leave()

        # -- the assembly: ended stays ended, interrupted comes back ---------
        if asm is not None:
            enter(asm)
            view_widget().setFocus()
            settle(0.2)
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            enter(box, 1)
            view_widget().setFocus()
            settle(0.2)
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            ie = gdoc().getInEdit()
            check("an assembly ended by Shift+Esc does not come back when the next edit ends",
                  ie is None, ie.TypeId if ie else None)
            leave()
            enter(asm)
            enter(sk)
            ie = gdoc().getInEdit()
            check("a sketch edited from inside the assembly edit", ie is not None
                  and ie.TypeId.startswith("SketcherGui"), ie.TypeId if ie else None)
            view_widget().setFocus()
            settle(0.2)
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            ie = gdoc().getInEdit()
            check("returns to the assembly on Shift+Esc", ie is not None
                  and ie.TypeId.startswith("AssemblyGui"), ie.TypeId if ie else None)
            view_widget().setFocus()
            settle(0.2)
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            check("and a second Shift+Esc ends that", not in_edit())
            leave()

        # -- Shift+Esc with a sketch tool active, and from the task panel --
        enter(sk)
        FreeCADGui.runCommand("Sketcher_CreateLine")
        settle(0.5)
        view_widget().setFocus()
        settle(0.2)
        before = diag()
        key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
        check("Shift+Esc ends a sketch edit with a tool active", not in_edit(), before)
        leave()
        enter(sk)
        tv = task_view()
        target = None
        if tv is not None:
            for w in tv.findChildren(QtWidgets.QWidget):
                if w.isVisible() and w.focusPolicy() != QtCore.Qt.NoFocus:
                    target = w
                    break
        if target is not None:
            target.setFocus()
            settle(0.3)
        check("the focus is in the task panel",
              target is not None and tv.isAncestorOf(focus()),
              type(focus()).__name__)
        before = diag()
        key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
        check("and Shift+Esc from there ends the sketch edit", not in_edit(), before)
        leave()

        # -- EscapeEndsEdit on, the old per-workbench keys stored false ----
        FreeCAD.ParamGet(VIEW).SetBool("EscapeEndsEdit", True)
        FreeCAD.ParamGet(SKETCHER).SetBool("LeaveSketchWithEscape", False)
        FreeCAD.ParamGet(ASSEMBLY).SetBool("LeaveEditWithEscape", False)
        for name, obj, mode in edits:
            enter(obj, mode)
            if not in_edit():
                check("%s: in edit" % name, False)
                continue
            before = diag()
            escape(view_widget())
            check("EscapeEndsEdit on, the old keys stored false: Esc ends the %s" % name,
                  not in_edit(), before)
            leave()
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        FreeCAD.ParamGet(SKETCHER).RemBool("LeaveSketchWithEscape")
        FreeCAD.ParamGet(ASSEMBLY).RemBool("LeaveEditWithEscape")

        # -- F8, not Esc, toggles navigation and edit ----------------------
        nav = FreeCADGui.Command.get("Std_ToggleNavigation")
        keys = [QtGui.QKeySequence(k).toString() for k in nav.getShortcut().split(",") if k]
        check("Std_ToggleNavigation's shortcut is F8", keys == ["F8"], keys)
        action = nav.getAction()[0] if nav.getAction() else None
        seqs = [k.toString() for k in action.shortcuts()] if action is not None else None
        check("and Esc is no key of its action", seqs is not None and "Esc" not in seqs, seqs)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for path, name in ((VIEW, "EscapeEndsEdit"), (SKETCHER, "LeaveSketchWithEscape"),
                       (ASSEMBLY, "LeaveEditWithEscape")):
        FreeCAD.ParamGet(path).RemBool(name)
    try:
        leave()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
