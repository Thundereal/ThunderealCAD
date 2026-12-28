# SPDX-License-Identifier: LGPL-2.1-or-later
"""Link in BIM's Objects Library links the document chosen in the library (register 1228).

"Links the selected object in the current document. Only works in offline mode." It never did:
its code asked for a function, a module and a check box that are not there, and whatever went
wrong was told as "It is not possible to link because the main document is closed."

A library folder made here, with a document of two objects and a STEP file. Claims, by the
panel's own list and button:
  - a document of the library: an App::Link in the model for each object at its top, to the
    library's own file, with its name; one undo step; the model stays the active document;
  - the library's file is as it was, and no file is added to the library or beside the model;
  - the model saved, closed and opened again has the shapes;
  - a STEP file, nothing chosen, and a model that has no file yet: nothing is made, and what
    is said is what is the matter.
"""
import hashlib
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LIB = os.path.join(OUT, "library").replace("\\", "/")
PARTS = FreeCAD.ParamGet("User parameter:Plugins/parts_library")
BIM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def files(folder):
    return {n: hashlib.sha1(open(os.path.join(folder, n), "rb").read()).hexdigest()
            for n in sorted(os.listdir(folder))
            # nor the marker beside a document that is open, which goes with it
            if not n.startswith(".~") and not n.endswith((".FCBak", ".TBak", ".lock"))}


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def button(name):
    for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPushButton, name):
        if b.isVisible():
            return b
    return None


def choose(name):
    """The library's row called `name`, chosen in the panel's own list"""
    link = button("buttonLink")
    # Another panel has a tree of that name, with items of its own
    tree = next(t for t in link.window().findChildren(QtWidgets.QTreeView, "tree")
                if t.isVisible() and not isinstance(t, QtWidgets.QTreeWidget))
    end = time.monotonic() + 15
    while time.monotonic() < end:
        model, root = tree.model(), tree.rootIndex()
        for row in range(model.rowCount(root)):
            index = model.index(row, 0, root)
            if index.data(QtCore.Qt.DisplayRole) == name:
                tree.setCurrentIndex(index)
                settle()
                return True
        settle(0.2)
    return False


def press():
    before = len(report())
    button("buttonLink").click()
    settle(1.0)
    return report()[before:]


def panel(doc):
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("BIM_Library")
    settle(1.5)
    return button("buttonLink") is not None


def close_panel():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    settle()


def run():
    try:
        os.makedirs(LIB)
        chair = FreeCAD.newDocument("Chair")
        chair.SaveSchemaVersion = 4
        for name, size in (("Seat", 40), ("Back", 60)):
            box = chair.addObject("Part::Box", name)
            box.Label = "Chair " + name
            box.Length = size
        chair.recompute()
        chair.saveAs(LIB + "/Chair.FCStd")
        FreeCAD.closeDocument(chair.Name)
        Part.makeBox(5, 6, 7).exportStep(LIB + "/Plate.step")
        PARTS.SetString("destination", LIB)
        BIM.SetBool("LibraryOnline", False)
        # Ticked, the box shows the other formats too
        BIM.SetBool("LibraryFCStdOnly", True)
        BIM.SetBool("FirstTime", False)
        BIM.SetBool("3DPreview", False)
        FreeCADGui.activateWorkbench("BIMWorkbench")
        settle(1.0)

        house = FreeCAD.newDocument("House")
        house.UndoMode = 1
        check("the panel is up", panel(house))
        check("the library's document is listed", choose("Chair.FCStd"))
        said = press()
        check("a model with no file: nothing is made", not house.Objects, house.Objects)
        check("... and it says to save it first", "Save the working file" in said, said)
        close_panel()

        there = os.path.join(OUT, "model")
        os.makedirs(there)
        house.saveAs(os.path.join(there, "House.TStd"))
        library, beside = files(LIB), sorted(files(there))
        house.clearUndos()
        panel(house)
        said = press()
        check("nothing chosen: nothing is made", not house.Objects, house.Objects)
        check("... and the model is not called closed", "is closed" not in said, said)
        check("the STEP file is listed", choose("Plate.step"))
        said = press()
        check("a STEP file: nothing is made", not house.Objects, house.Objects)
        check("... and it says that only documents are linked",
              "is closed" not in said and "document" in said, said)
        choose("Chair.FCStd")
        said = press()
        links = [o for o in house.Objects if o.isDerivedFrom("App::Link")]
        check("a document: a link for each object at its top",
              sorted(o.Label for o in links) == ["Chair Back", "Chair Seat"],
              ([(o.Label, o.TypeId) for o in house.Objects], said))
        check("... to the library's own file",
              links and all(os.path.samefile(o.LinkedObject.Document.FileName, LIB + "/Chair.FCStd")
                            for o in links))
        check("... with its shapes", sorted(round(o.Shape.Volume if hasattr(o, "Shape") else
              Part.getShape(o).Volume) for o in links) == [4000, 6000])
        check("... in one undo step", house.UndoCount == 1, house.UndoNames)
        check("the model is the active document", FreeCAD.ActiveDocument.Name == house.Name)
        check("the library is as it was", files(LIB) == library, files(LIB).keys())
        check("no file beside the model", sorted(files(there)) == beside, sorted(files(there)))
        close_panel()
        house.save()
        path = house.FileName
        for name in list(FreeCAD.listDocuments()):
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        again = FreeCAD.openDocument(path)
        settle(1.0)
        check("saved and opened again, the links have their shapes",
              sorted(round(Part.getShape(o).Volume) for o in again.Objects) == [4000, 6000],
              [(o.Label, o.State) for o in again.Objects])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        close_panel()
        for name in list(FreeCAD.listDocuments()):
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
