# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo and redo beside a binder that keeps a copy of what it binds (register 1074).

Such a binder makes its copy in a hidden temporary document, emptied for each new copy.
That document recorded the user's steps, under their numbers, and kept them as it was
emptied; Edit > Undo takes the steps of a number in every document, and there it took one
that named destroyed objects. Undo, redo, a recompute, undo again: a crash.

CMakeLists.txt has the C library overwrite freed memory for this row (MALLOC_PERTURB_), so
a use of it does not pass by luck.

Claims:
  - four rounds of undo and redo of three steps, a recompute after each: no crash, and the
    binder's shape that of the state the document is at, each time;
  - the hidden document has no steps;
  - a step that a hidden temporary document of a script took part in: Undo and Redo are the
    user's document's alone, and nothing is asked about the hidden one.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ASKED = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        ASKED.append(w.text().replace("\n", " "))
        w.reject()
    QtCore.QTimer.singleShot(200, boxes)


def command(name):
    FreeCADGui.runCommand(name)
    pump(0.3)


def size(binder):
    b = binder.Shape.BoundBox
    return round(b.XLength, 6), round(b.YLength, 6)


def binder_with_a_copy():
    doc = FreeCAD.newDocument("Model")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.addProperty("App::PropertyLength", "A")
    box.A = 20
    box.setExpression("Length", "A")
    box.setPropertyStatus("A", "CopyOnChange")
    doc.recompute()
    binder = doc.addObject("PartDesign::SubShapeBinder", "Binder")
    binder.Support = [(box, "")]
    binder.BindCopyOnChange = "Enabled"
    doc.recompute()
    doc.clearUndos()
    states = [size(binder)]
    steps = (("Binder A", binder, "A", 30), ("Box width", box, "Width", 17),
             ("Binder A again", binder, "A", 40))
    for name, obj, prop, value in steps:
        doc.openTransaction(name)
        setattr(obj, prop, value)
        doc.recompute()
        doc.commitTransaction()
        pump(0.3)
        states.append(size(binder))
    check("precondition: each step gives the binder another shape",
          states == [(20.0, 10.0), (30.0, 10.0), (30.0, 17.0), (40.0, 17.0)], states)
    hidden = [d for n, d in FreeCAD.listDocuments().items() if n.startswith("_tmp_binder_")]
    check("precondition: the copy is in a hidden document of its own",
          len(hidden) == 1 and len(hidden[0].Objects) > 0, len(hidden))
    for turn in range(1, 5):
        back, forth = [], []
        for _ in steps:
            command("Std_Undo")
            back.append(size(binder))
        for _ in steps:
            command("Std_Redo")
            forth.append(size(binder))
        check("round %d: each undo shows the state it goes back to" % turn,
              back == states[2::-1], back)
        check("round %d: each redo as well" % turn, forth == states[1:], forth)
        box.touch()
        doc.recompute()
        pump(0.3)
    check("the hidden document has no steps",
          all((d.UndoCount, d.RedoCount) == (0, 0) for d in hidden),
          [(d.UndoCount, d.RedoCount) for d in hidden])


def a_scripts_hidden_document():
    doc = FreeCAD.newDocument("Script")
    hidden = FreeCAD.newDocument("ScriptsHidden", hidden=True, temp=True)
    hidden.UndoMode = 1
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.ActiveDocument = FreeCADGui.getDocument(doc.Name)
    pump(0.3)
    doc.clearUndos()
    FreeCAD.setActiveTransaction("Both")
    doc.addObject("App::FeaturePython", "Shown")
    hidden.addObject("App::FeaturePython", "Helper")
    FreeCAD.closeActiveTransaction()
    hidden.openTransaction("The hidden one's own")
    hidden.addObject("App::FeaturePython", "Helper")
    hidden.commitTransaction()
    check("precondition: a step of both, and one more in the hidden document",
          doc.UndoNames == ["Both"] and hidden.UndoCount == 2,
          (doc.UndoNames, hidden.UndoNames))
    del ASKED[:]
    command("Std_Undo")
    check("Undo takes the step back, and asks nothing about a document nobody sees",
          not doc.Objects and not ASKED, (len(doc.Objects), ASKED))
    check("... and leaves the hidden document as it is", len(hidden.Objects) == 2,
          len(hidden.Objects))
    command("Std_Redo")
    check("Redo the same", len(doc.Objects) == 1 and len(hidden.Objects) == 2 and not ASKED,
          (len(doc.Objects), len(hidden.Objects), ASKED))


def run():
    boxes()
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("RecomputeOnUndo", True)
    for part in (a_scripts_hidden_document, binder_with_a_copy):
        try:
            part()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
