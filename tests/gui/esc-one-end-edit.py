"""One key ends every edit (2026-12-09, the user: "I want to unify end of
edit with default Shift+ESC. no separate control for sketcher and
assembly"), and Std_ToggleNavigation is F8, not Esc.

Shift+Esc (Std_ResetEdit, End edit) ends a sketch, an assembly and a Part
edit; plain Esc leaves each of them on, unless the one general preference
View/EscapeEndsEdit is on -- then Esc ends all three, whatever the old
Sketcher LeaveSketchWithEscape / Assembly LeaveEditWithEscape left in a
configuration says (both are gone as controls). Claims:
  - defaults: in a sketch, an assembly and a Part edit, Esc in the view
    leaves the edit on and Shift+Esc ends it;
  - Shift+Esc ends a sketch edit with a tool active, and with the focus in
    the task panel;
  - EscapeEndsEdit on, LeaveSketchWithEscape and LeaveEditWithEscape stored
    false: Esc ends the sketch, the assembly and the Part edit;
  - in a mesh edit that toggles between navigation and edit (Add triangle),
    F8 toggles and Esc does not.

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
    with open(RESULT, "a") as f:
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
        edits = [("sketch", sk), ("Part edit", box)]
        if asm is not None:
            edits.insert(1, ("assembly", asm))

        # -- defaults: Esc stays, Shift+Esc ends ------------------------
        for name, obj in edits:
            enter(obj)
            if not check("%s: in edit" % name, in_edit()):
                leave()
                continue
            escape(view_widget())
            check("%s: Esc in the view leaves the edit on" % name, in_edit())
            view_widget().setFocus()
            settle(0.2)
            key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
            check("%s: Shift+Esc ends it" % name, not in_edit())
            leave()

        # -- Shift+Esc with a sketch tool active, and from the task panel --
        enter(sk)
        FreeCADGui.runCommand("Sketcher_CreateLine")
        settle(0.5)
        view_widget().setFocus()
        settle(0.2)
        key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
        check("Shift+Esc ends a sketch edit with a tool active", not in_edit())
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
        key(QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
        check("and Shift+Esc from there ends the sketch edit", not in_edit())
        leave()

        # -- EscapeEndsEdit on, the old per-workbench keys stored false ----
        FreeCAD.ParamGet(VIEW).SetBool("EscapeEndsEdit", True)
        FreeCAD.ParamGet(SKETCHER).SetBool("LeaveSketchWithEscape", False)
        FreeCAD.ParamGet(ASSEMBLY).SetBool("LeaveEditWithEscape", False)
        for name, obj in edits:
            enter(obj)
            if not in_edit():
                check("%s: in edit" % name, False)
                continue
            escape(view_widget())
            check("EscapeEndsEdit on, the old keys stored false: Esc ends the %s" % name,
                  not in_edit())
            leave()
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        FreeCAD.ParamGet(SKETCHER).RemBool("LeaveSketchWithEscape")
        FreeCAD.ParamGet(ASSEMBLY).RemBool("LeaveEditWithEscape")

        # -- F8, not Esc, toggles navigation and edit ----------------------
        import Mesh
        mesh = doc.addObject("Mesh::Feature", "Mesh")
        mesh.Mesh = Mesh.createBox(10, 10, 10)
        doc.recompute()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(DOC, "Mesh")
        view_widget().setFocus()
        settle(0.3)
        FreeCADGui.runCommand("Mesh_AddFacet")
        settle(0.8)
        viewer = gdoc().mdiViewsOfType("Gui::View3DInventor")[0].getViewer()
        before = viewer.isRedirectedToSceneGraph()
        check("Add triangle: the view's events go to the scene", before)
        view_widget().setFocus()
        settle(0.2)
        key(QtCore.Qt.Key_F8)
        after_f8 = viewer.isRedirectedToSceneGraph()
        check("F8 toggles to navigation", before and not after_f8, (before, after_f8))
        escape(view_widget())
        after_esc = viewer.isRedirectedToSceneGraph()
        check("and Esc does not toggle back", after_esc == after_f8, (after_f8, after_esc))
        key(QtCore.Qt.Key_F8)
        check("F8 toggles back", viewer.isRedirectedToSceneGraph() != after_f8)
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
