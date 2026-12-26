"""What a FEM constraint's panel changes is one step of Undo (register 1192)

The panels open their step only where none is open. Most of them tint the faces the
constraint is on as they come up, which is a write to the part outside a step and is
recorded as an implicit one, and that was taken for the panel's own: an OK could not be
undone, and Cancel left what had been changed.

Sixteen kinds. In each a panel is opened, the constraint changed with it up, and the panel
closed. Claims:
  - OK: one step more in Undo; Undo takes the change back, Redo brings it again;
  - Cancel: the change is gone, Undo has what it had, and Redo has the one step;
  - the part has the colours it had, after OK, after its Undo, its Redo and after Cancel,
    its own and those on the screen.
In five of them a second face is picked by the panel's Add as well, which tints that one
inside the step: OK, its Undo and Redo, and Cancel, with the same claims on the faces the
constraint is on and on the part's colours; with both picked the two are tinted on the
screen, and the part's own colours are not written.
In the heat flux's panel the film coefficient is typed as well, and Cancel takes it back.

Each step is a turn of the event loop of its own: a closed panel is deleted by
deleteLater(), and takes its tint off the part only then.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
KINDS = (
    "Heatflux", "Temperature", "Pressure", "Force", "Fixed", "Displacement", "Contact",
    "Transform", "PlaneRotation", "Spring", "RigidBody", "InitialTemperature",
    "FluidBoundary", "Bearing", "Gear", "Pulley",
)
# On two faces
TWO = ("Contact",)
# Whose panel has an Add for one more face
ADDS = ("Heatflux", "Temperature", "Pressure", "Fixed", "Displacement")
OK = QtWidgets.QDialogButtonBox.Ok
CANCEL = QtWidgets.QDialogButtonBox.Cancel


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return


def close_boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("INFO a message box: " + getattr(w, "text", lambda: "")()[:120])
        w.close()


def colours(part):
    return [tuple(round(c, 3) for c in colour[:3]) for colour in part.ViewObject.DiffuseColor]


def drawn(part):
    """The face colours on the screen, read off its nodes: a panel's tint is there only"""
    return [tuple(round(c, 3) for c in colour[:3])
            for colour in part.ViewObject.getDrawnColors().get("Face", [])]


def faces(obj):
    return sorted(sub for _, subs in obj.References for sub in subs)


def tint(part, own):
    """The part's colours, one for all or one a face, are the ones it had"""
    now, seen = colours(part), drawn(part)
    return set(now) == set(own) and set(seen) == set(own), (now, seen, own)


def steps():
    import ObjectsFem

    for kind in KINDS:
        doc = App.newDocument("Steps" + kind)
        doc.UndoMode = 1
        part = doc.addObject("Part::Cylinder", "Cylinder")
        analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
        obj = getattr(ObjectsFem, "makeConstraint" + kind)(doc)
        analysis.addObject(obj)
        if kind != "InitialTemperature":
            obj.References = [(part, ("Face1", "Face2") if kind in TWO else ("Face1",))]
        doc.recompute()
        yield 200
        own = colours(part)
        doc.clearUndos()

        obj.ViewObject.doubleClicked()
        yield 300
        check(kind + ": precondition, its panel is up", bool(Gui.Control.activeDialog()))
        obj.Label2 = "changed"
        yield 50
        press(OK)
        yield 300
        check(kind + ", OK: closed, the change is there and one step in Undo",
              not Gui.Control.activeDialog() and obj.Label2 == "changed" and doc.UndoCount == 1,
              (obj.Label2, doc.UndoNames))
        check(kind + ", OK: the part has its colours", *tint(part, own))
        doc.undo()
        yield 100
        check(kind + ", OK: Undo takes the change back", obj.Label2 == "" and doc.RedoCount == 1,
              (obj.Label2, doc.UndoNames, doc.RedoNames))
        check(kind + ", OK and Undo: the part has its colours", *tint(part, own))
        doc.redo()
        yield 100
        check(kind + ", OK: Redo brings it again", obj.Label2 == "changed", obj.Label2)
        check(kind + ", OK, Undo and Redo: the part has its colours", *tint(part, own))

        doc.clearUndos()
        obj.ViewObject.doubleClicked()
        yield 300
        film = None
        if kind == "Heatflux":
            film = str(obj.FilmCoef)
            for spin in Gui.getMainWindow().findChildren(QtWidgets.QAbstractSpinBox):
                if spin.objectName() == "qsb_film_coef" and spin.isVisible():
                    spin.setProperty("rawValue", 77.0)
            yield 100
            check(kind + ": precondition, the film coefficient follows its field",
                  str(obj.FilmCoef) != film, (film, str(obj.FilmCoef)))
        obj.Label2 = "changed again"
        yield 50
        press(CANCEL)
        yield 300
        check(kind + ", Cancel: the change is gone, Undo as before, one step in Redo",
              obj.Label2 == "changed" and doc.UndoCount == 0 and doc.RedoCount == 1,
              (obj.Label2, doc.UndoNames, doc.RedoNames))
        if film is not None:
            check(kind + ", Cancel: the film coefficient is what it was",
                  str(obj.FilmCoef) == film, (film, str(obj.FilmCoef)))
        check(kind + ", Cancel: the part has its colours", *tint(part, own))

        for way in (OK, CANCEL) if kind in ADDS else ():
            doc.clearUndos()
            said = kind + ", a face added, " + ("OK" if way == OK else "Cancel")
            obj.ViewObject.doubleClicked()
            yield 300
            for button in Gui.getMainWindow().findChildren(QtWidgets.QAbstractButton):
                if button.objectName() == "btnAdd" and button.isVisible():
                    if not button.isChecked():
                        button.click()
            yield 50
            Gui.Selection.addSelection(doc.Name, part.Name, "Face2")
            yield 100
            check(said + ": precondition, the constraint is on both and they are tinted",
                  faces(obj) == ["Face1", "Face2"] and len(drawn(part)) == 3
                  and all(c not in own for c in drawn(part)[:2]) and drawn(part)[2] in own,
                  (faces(obj), drawn(part)))
            check(said + ": the tint is in the view only, the part's colours are not written",
                  set(colours(part)) == set(own), (colours(part), own))
            press(way)
            yield 300
            if way == OK:
                check(said + ": on both, one step in Undo",
                      faces(obj) == ["Face1", "Face2"] and doc.UndoCount == 1,
                      (faces(obj), doc.UndoNames))
                check(said + ": the part has its colours", *tint(part, own))
                doc.undo()
                yield 100
                check(said + " and Undo: on the one again", faces(obj) == ["Face1"], faces(obj))
                check(said + " and Undo: the part has its colours", *tint(part, own))
                doc.redo()
                yield 100
                check(said + ", Undo and Redo: on both",
                      faces(obj) == ["Face1", "Face2"], faces(obj))
                check(said + ", Undo and Redo: the part has its colours", *tint(part, own))
                doc.undo()
                yield 100
            else:
                check(said + ": on the one again, Undo as before",
                      faces(obj) == ["Face1"] and doc.UndoCount == 0, (faces(obj), doc.UndoNames))
                check(said + ": the part has its colours", *tint(part, own))
        App.closeDocument(doc.Name)
        yield 50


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


box_timer = QtCore.QTimer()
box_timer.timeout.connect(close_boxes)
box_timer.start(80)
QtCore.QTimer.singleShot(1500, step)
