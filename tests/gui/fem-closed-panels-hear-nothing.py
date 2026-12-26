"""A closed FEM constraint panel hears no selection any more (register 1193)

Each step is a turn of the event loop of its own: a closed panel is deleted by
deleteLater(), which a script never sees carried out inside one callback of its own, and
the panel then still listens. That was reported as a fault once and was the script's.

The panels of a bearing, a gear, a pulley, a force and a fixed constraint, each closed by
OK, by Cancel, by Shift+Esc's command and with its document; then two faces and an edge
are selected. Claims: no panel is left, no message box comes up, and the constraint is on
what it was on.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
KINDS = ("Bearing", "Gear", "Pulley", "Force", "Fixed")
WAYS = ("OK", "Cancel", "Shift+Esc", "its document")
boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def panels():
    names = [w.metaObject().className() for w in QtWidgets.QApplication.allWidgets()]
    return [n for n in names if "TaskFem" in n]


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return


def close_boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        boxes.append(getattr(w, "text", lambda: "")()[:120])
        w.close()


def steps():
    import ObjectsFem

    count = 0
    for kind in KINDS:
        for way in WAYS:
            name = "%s, closed by %s" % (kind, way)
            count += 1
            doc = App.newDocument("Closed%d" % count)
            cylinder = doc.addObject("Part::Cylinder", "Cylinder")
            analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
            obj = getattr(ObjectsFem, "makeConstraint" + kind)(doc)
            analysis.addObject(obj)
            obj.References = [(cylinder, ("Face1",))]
            doc.recompute()
            yield 300
            obj.ViewObject.doubleClicked()
            yield 500
            check(name + ": precondition, its panel is up", len(panels()) == 1, panels())
            boxes.clear()
            if way == "OK":
                press(QtWidgets.QDialogButtonBox.Ok)
            elif way == "Cancel":
                press(QtWidgets.QDialogButtonBox.Cancel)
            elif way == "Shift+Esc":
                # Its command, whatever name that has here: Std_CancelEdit since 1190
                have = "Std_CancelEdit" in Gui.listCommands()
                Gui.runCommand("Std_CancelEdit" if have else "Std_ResetEdit")
            else:
                App.closeDocument(doc.Name)
                obj = None
                doc = App.newDocument("Other%d" % count)
                doc.addObject("Part::Cylinder", "Cylinder")
                doc.recompute()
            yield 500
            check(name + ": no panel is left", not panels(), panels())
            for sub in ("Face1", "Face2", "Edge1"):
                Gui.Selection.addSelection(doc.Name, "Cylinder", sub)
                yield 100
            Gui.Selection.clearSelection()
            yield 200
            check(name + ": a selection brings up no message box", not boxes, boxes)
            if obj is not None:
                on = [(o.Name, tuple(s)) for o, s in obj.References]
                check(name + ": the constraint is on what it was on",
                      on == [("Cylinder", ("Face1",))], on)
            App.closeDocument(doc.Name)
            yield 200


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
