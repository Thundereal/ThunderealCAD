"""A look is changed after a sketch was edited, and while one is (register 1439).

The line in the sketch's panel that tells what the solver found was given the
program's style of that moment for its own. A look with another widget style
deletes that one, and as every widget was drawn again the program ended: edit a
sketch, close it, choose another look. An assembly's joint has the same line.
Claims: the program goes on as the look is changed there and back after a sketch
was edited and closed, while one is open, and once its document is closed.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
LOOKS = ("Light", "Dark", "Classic")
V = App.Vector


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return good


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def look(name):
    done = Gui.applyTheme(name)
    settle(2)
    return done


def sketch(doc, name, fixed):
    made = doc.addObject("Sketcher::SketchObject", name)
    made.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 5, 0)))
    if fixed:
        made.addConstraint([
            Sketcher.Constraint("Coincident", 0, 1, -1, 1),
            Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10),
            Sketcher.Constraint("DistanceY", 0, 1, 0, 2, 5),
        ])
    return made


def run():
    try:
        look("Classic")
        Gui.activateWorkbench("SketcherWorkbench")
        doc = App.newDocument("Look")
        free, fixed = sketch(doc, "Free", False), sketch(doc, "Fixed", True)
        doc.recompute()

        for each in (free, fixed):
            Gui.ActiveDocument.setEdit(each)
            settle(1)
            shown = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QLabel, "labelStatus")
                     if w.isVisible()]
            check("%s: the panel tells what the solver found" % each.Name, shown,
                  [w.text() for w in shown])
            Gui.ActiveDocument.resetEdit()
            settle(0.5)
            for name in LOOKS:
                check("%s: chosen after %s was closed" % (name, each.Name), look(name))
            Gui.ActiveDocument.setEdit(each)
            settle(1)
            for name in LOOKS:
                check("%s: chosen with %s open" % (name, each.Name), look(name))
            Gui.ActiveDocument.resetEdit()
            settle(0.5)
        App.closeDocument(doc.Name)
        for name in LOOKS:
            check("%s: chosen with the document closed" % name, look(name))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
