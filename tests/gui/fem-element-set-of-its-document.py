"""Restore in the panel of a FEM element set takes away the set of its own document,
never one of the same name in another (register 1237).

The panel kept the name of the set in one variable of the whole program, and took the
set away in its destructor, from the document active by then. The destructor runs a turn
after the panel is closed, and Restore leaves the panel open: with the document closed
the next one lost its set.

Two documents, each with a mesh and a set, both sets named alike. In the first the set's
panel, Restore, and then: OK and the other document made active in the same turn; Cancel
and the same; the document closed with the panel up; and OK with the other document's
own panel opened next. Each step is a turn of the event loop of its own: a closed panel
is deleted only then.
Claims: the other document has its set; the first, while it is open, has not; and with
one document alone Restore takes the set away as it did.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
SET = "ElementsSet"
OK, CANCEL = QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def panels():
    return [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == "FemGui::TaskCreateElementSet"]


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return True
    return False


def restore():
    for b in Gui.getMainWindow().findChildren(QtWidgets.QToolButton, "toolButton_Restore"):
        if b.isVisible():
            b.click()
            return True
    return False


def made(name):
    """A document with a mesh of one tetrahedron and a set on it"""
    import Fem

    doc = App.newDocument(name)
    mesh = Fem.FemMesh()
    for i, p in enumerate(((0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10))):
        mesh.addNode(*p, i + 1)
    mesh.addVolume([1, 2, 3, 4])
    obj = doc.addObject("Fem::FemMeshObject", "Mesh")
    obj.FemMesh = mesh
    chosen = doc.addObject("Fem::FemSetElementNodesObject", SET)
    chosen.FemMesh = obj
    doc.recompute()
    return doc


def has(name):
    doc = App.listDocuments().get(name)
    return doc is not None and doc.getObject(SET) is not None


def restored(name):
    """The panel of the set of a document, Restore pressed in it, as steps"""
    App.setActiveDocument(name)
    Gui.getDocument(name).setEdit(SET)
    yield 300
    check(name + ": precondition, the panel is up", len(panels()) == 1, len(panels()))
    check(name + ": precondition, Restore is there to press", restore())
    yield 300
    check(name + ": precondition, the panel stays and the set with it",
          len(panels()) == 1 and has(name), (len(panels()), has(name)))


def steps():
    made("Alone")
    yield 300
    yield from restored("Alone")
    press(OK)
    yield 400
    check("one document: Restore and OK take the set away", not has("Alone"))
    check("one document: the panel is gone", not panels())
    App.closeDocument("Alone")
    yield 300

    for how in ("OK", "Cancel", "its document closed", "OK, and the other's panel"):
        made("First")
        made("Second")
        yield 300
        yield from restored("First")
        note("INFO " + how)
        if how == "its document closed":
            App.closeDocument("First")
        else:
            press(CANCEL if how == "Cancel" else OK)
        App.setActiveDocument("Second")
        if how == "OK, and the other's panel":
            Gui.getDocument("Second").setEdit(SET)
        yield 500
        check(how + ": the other document has its set", has("Second"))
        if how != "its document closed":
            check(how + ": the first one's set is taken away", not has("First"))
        if how == "OK, and the other's panel":
            check(how + ": precondition, that panel is up", len(panels()) == 1, len(panels()))
            press(OK)
            yield 500
            check(how + ": ended by OK without Restore, it leaves the set", has("Second"))
        check(how + ": no panel is left", not panels(), len(panels()))
        for name in ("First", "Second"):
            if name in App.listDocuments():
                App.closeDocument(name)
        yield 300


def finish():
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


running = steps()


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(1500, step)
