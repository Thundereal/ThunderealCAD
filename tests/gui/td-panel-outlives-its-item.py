"""A drawing's panel goes on without what it shows, and closes without what it edits.

Register 1465. The panels of a dimension, a balloon and a leader line edit an object
and show an item of its page. The page drops the item while the object is still
there -- taken off the page, or its view deleted -- and the panels went on with the
item they were opened with: in a macro or the console, as Delete is refused in an edit.

Claims, for each of the three, each change of the panel an undo step of its own and not:
  - the object taken off its page: the panel stays, what is entered goes into the
    object, Cancel closes it;
  - the same, and OK closes it, what was entered kept;
  - the view it stands on deleted: the object is in edit and so stays, and its panel;
    what is entered goes into it, Cancel closes the panel. A leader line's panel names
    its view as what it stands on (1473): it closes by itself, and the line stays;
  - the object deleted: it goes as the edit ends, by Cancel;
  - its making undone: the object is gone, and the panel closes by itself, no edit
    and no undo step left open.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
V = App.Vector
OK, CANCEL = QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def panel():
    return Gui.Control.activeDialog()


def field(kind, name):
    return [w for w in Gui.getMainWindow().findChildren(kind, name) if w.isVisible()][0]


def press(role):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(role):
            box.button(role).click()
            return True
    return False


def type_in(name, text):
    return lambda: field(QtWidgets.QLineEdit, name).setText(text)


def choose(name, index):
    return lambda: field(QtWidgets.QComboBox, name).setCurrentIndex(index)


# the object: its type, its values, what is entered, where that goes, and what it is then
PANELS = {
    "dimension": ("DrawViewDimension", {"Type": "Distance"},
                  type_in("leFormatSpecifier", "entered"), "FormatSpec", "entered"),
    "balloon": ("DrawViewBalloon", {"X": 10, "Y": 10},
                type_in("leText", "entered"), "Text", "entered"),
    "leader": ("DrawLeaderLine", {"WayPoints": [V(0, 0, 0), V(10, 10, 0), V(20, 10, 0)]},
               choose("cboxStartSym", 3), "StartSymbol", None),
}


def drawn(key):
    kind, values, _enter, _name, _entered = PANELS[key]
    doc = App.newDocument("Drawn")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    doc.recompute()
    doc.clearUndos()
    doc.openTransaction("Made")
    made = doc.addObject("TechDraw::" + kind, "Made")
    if key == "dimension":
        made.References2D = [(view, "Edge1")]
    elif key == "balloon":
        made.SourceView = view
    else:
        made.LeaderParent = view
    for name, value in values.items():
        setattr(made, name, value)
    page.addView(made)
    doc.recompute()
    doc.commitTransaction()
    return doc


def case(key, mode, what):
    """a document with the panel open, handed to what happens then"""
    label = "%s, %s, %s" % (key, mode, what)
    doc = drawn(key)
    yield 300
    doc.Page.ViewObject.doubleClicked()
    yield 500
    Gui.ActiveDocument.setEdit(doc.Made)
    yield 400
    check(label + ": the panel is open", panel())
    return doc, label


def entered(doc, key, label):
    _kind, _values, enter, name, wanted = PANELS[key]
    before = getattr(doc.Made, name)
    enter()
    yield 300
    now = getattr(doc.Made, name)
    check(label + ": what is entered goes into it", now != before and now == (wanted or now),
          (before, now))
    return now


def nothing_left(doc, label):
    check(label + ": the panel is closed, and nothing left open",
          not panel() and not Gui.getDocument(doc.Name).getInEdit()
          and not doc.HasPendingTransaction,
          (bool(panel()), bool(Gui.getDocument(doc.Name).getInEdit()),
           doc.HasPendingTransaction))


def steps():
    for mode, each in (("steps of their own", True), ("one step", False)):
        VIEW.SetBool("EditStepEachChange", each)
        for key in PANELS:
            for role, name in ((CANCEL, "Cancel"), (OK, "OK")):
                doc, label = yield from case(key, mode, "taken off its page, " + name)
                doc.Page.removeView(doc.Made)
                yield 300
                check(label + ": the panel stays", panel())
                now = yield from entered(doc, key, label)
                check(label + ": pressed", press(role))
                yield 400
                nothing_left(doc, label)
                if role == OK:
                    check(label + ": it is kept", getattr(doc.Made, PANELS[key][3]) == now)
                App.closeDocument(doc.Name)
                yield 200
            doc, label = yield from case(key, mode, "its view deleted")
            doc.removeObject("View")
            yield 500
            if key == "leader":
                check(label + ": it stays", doc.getObject("Made"))
            else:
                check(label + ": it stays, and the panel", doc.getObject("Made") and panel())
                yield from entered(doc, key, label)
                check(label + ": pressed", press(CANCEL))
                yield 400
            nothing_left(doc, label)
            App.closeDocument(doc.Name)
            yield 200
            doc, label = yield from case(key, mode, "it is deleted")
            doc.removeObject("Made")
            yield 500
            check(label + ": it stays while it is in edit", doc.getObject("Made") and panel())
            check(label + ": pressed", press(CANCEL))
            yield 500
            nothing_left(doc, label)
            check(label + ": it is gone then", doc.getObject("Made") is None)
            App.closeDocument(doc.Name)
            yield 200
            doc, label = yield from case(key, mode, "its making undone")
            while doc.getObject("Made") and doc.UndoCount:
                doc.undo()
                yield 100
            yield 500
            check(label + ": it is gone", doc.getObject("Made") is None)
            nothing_left(doc, label)
            if panel():
                Gui.Control.closeDialog()
                yield 200
            App.closeDocument(doc.Name)
            yield 200


running = steps()


def finish():
    VIEW.RemBool("EditStepEachChange")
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
