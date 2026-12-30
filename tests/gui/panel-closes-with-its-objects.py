"""A panel closes by itself when an object it stands on is deleted (register 1473).

A panel that makes something is no edit, so Delete is offered while it is open. With
New Detail View open and the new detail deleted, neither OK nor Cancel did anything any
more. Such a panel names the objects it stands on (TaskDialog::closeWith()) and is
cancelled and closed when one of them goes. Claims, for the detail view's panel:
  - the detail, or the page, deleted by the Delete command: the panel closes by itself,
    no undo step is left open, another panel opens;
  - Undo then brings back what was deleted;
  - the detail taken away by Undo with its panel open: the panel closes, and Redo brings the
    detail back, in one whole step;
  - the view it is a detail of deleted by a script: the panel closes, making or editing;
  - an object it does not stand on deleted: it stays, and OK and Cancel do as ever.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Box = QtWidgets.QDialogButtonBox


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def panel():
    return bool(Gui.Control.activeDialog())


def press(role):
    # in a turn of its own: what it throws is the program's to tell, not this script's
    for box in Gui.getMainWindow().findChildren(Box):
        if box.isVisible() and box.button(role):
            QtCore.QTimer.singleShot(0, box.button(role).click)
            return True
    return False


def answer():
    """Yes to the question whether a page that is not empty is to go"""
    for box in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(box, QtWidgets.QMessageBox) and box.isVisible():
            yes = box.button(QtWidgets.QMessageBox.Yes)
            (yes.click if yes else box.close)()


asked = QtCore.QTimer()
asked.timeout.connect(answer)
asked.start(300)


def template():
    for root, _dirs, files in os.walk(App.getResourceDir() + "Mod/TechDraw/Templates"):
        for name in sorted(files):
            if name.startswith("A4_Landscape") and name.endswith(".svg"):
                return os.path.join(root, name)
    raise RuntimeError("no A4 template")


def drawing(edit):
    """a page with a view, and the panel of a new detail of it, or of one there is"""
    doc = App.newDocument("Closes")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    doc.addObject("App::FeaturePython", "Other")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = template()
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    if edit:
        detail = doc.addObject("TechDraw::DrawViewDetail", "Detail")
        detail.BaseView = view
        detail.Source = [box]
        page.addView(detail)
    doc.recompute()
    doc.clearUndos()
    yield 300
    page.ViewObject.doubleClicked()
    yield 1000
    if edit:
        Gui.ActiveDocument.setEdit(doc.Detail)
    else:
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, "View")
        Gui.runCommand("TechDraw_DetailView")
    yield 700
    check("the panel is open", panel())
    return doc


def closed(doc, label):
    check(label + ": the panel is closed, no edit and no step left open",
          not panel() and not Gui.getDocument(doc.Name).getInEdit()
          and not doc.HasPendingTransaction,
          (panel(), bool(Gui.getDocument(doc.Name).getInEdit()), doc.HasPendingTransaction))


def leave(doc):
    if panel():
        Gui.Control.closeDialog()
        yield 200
    App.closeDocument(doc.Name)
    yield 200


def steps():
    for name in ("Detail", "Page"):
        label = "%s deleted by hand" % name
        doc = yield from drawing(False)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, name)
        Gui.runCommand("Std_Delete")
        yield 1000
        check(label + ": it is gone", doc.getObject(name) is None, [o.Name for o in doc.Objects])
        closed(doc, label)
        check(label + ": and the detail with it", doc.getObject("Detail") is None)
        if name == "Page" and doc.getObject("Page") is None:
            for _ in range(3):
                if doc.getObject("Page") is None and doc.UndoCount:
                    doc.undo()
                    yield 300
            check(label + ": Undo brings the page back", doc.getObject("Page") is not None,
                  [o.Name for o in doc.Objects])
        elif not panel():
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, "View")
            Gui.runCommand("TechDraw_DetailView")
            yield 700
            check(label + ": another panel opens", panel() and [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDetail")])
            check(label + ": and is cancelled", press(Box.Cancel))
            yield 700
            closed(doc, label + ", the other one")
        yield from leave(doc)

    label = "Undo with the panel open"
    doc = yield from drawing(False)
    objects = sorted(o.Name for o in doc.Objects)
    Gui.runCommand("Std_Undo")
    yield 1000
    check(label + ": the detail is taken away", doc.getObject("Detail") is None)
    closed(doc, label)
    check(label + ": one step to redo, none to undo", (doc.UndoCount, doc.RedoCount) == (0, 1),
          (doc.UndoNames, doc.RedoNames))
    Gui.runCommand("Std_Redo")
    yield 700
    check(label + ": Redo brings it back, on its page and of its view",
          sorted(o.Name for o in doc.Objects) == objects
          and doc.Detail in doc.Page.Views and doc.Detail.BaseView == doc.View,
          [o.Name for o in doc.Objects])
    Gui.runCommand("Std_Undo")
    yield 700
    check(label + ": and Undo takes it away again, whole",
          doc.getObject("Detail") is None and len(doc.Page.Views) == 1 and doc.UndoCount == 0,
          (doc.UndoNames, [o.Name for o in doc.Objects]))
    yield from leave(doc)

    for edit in (False, True):
        label = "%s, its view deleted by a script" % ("edited" if edit else "new")
        doc = yield from drawing(edit)
        doc.removeObject("View")
        yield 800
        closed(doc, label)
        yield from leave(doc)

    for role, name in ((Box.Cancel, "Cancel"), (Box.Ok, "OK")):
        label = "another object deleted, " + name
        doc = yield from drawing(False)
        doc.removeObject("Other")
        yield 800
        check(label + ": the panel stays", panel())
        check(label + ": pressed", press(role))
        yield 800
        closed(doc, label)
        check(label + ": the detail is %s" % ("kept" if role == Box.Ok else "taken back"),
              bool(doc.getObject("Detail")) == (role == Box.Ok))
        yield from leave(doc)


running = steps()


def finish():
    asked.stop()
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
