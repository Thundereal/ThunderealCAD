"""A property's range that is not static, and the undo's copy of the property
(register 1172).

A path's Start Index goes up to the length of the path, a FEM filter's clip
value from the least to the largest of its field. The range was a member of the
view provider or the filter, and the property had a pointer to it. The undo
keeps copies of properties, with the same pointer, for longer than the object
lives: dropped, a copy asked the freed member whether it is to be deleted, and
freed what never was allocated. Run with MALLOC_PERTURB_, which writes over
freed memory: there it is so every time.

Claims, for a CAM path, a FEM contour and a FEM clip filter and a weld symbol's
tile:
  - made and changed, each in a step of its own, and the document closed: the
    program goes on;
  - made, changed, deleted, the steps dropped and the document closed, and the
    same with the deletion undone and done again: it goes on;
  - the path's Start Index still goes no further than its path, one made longer
    and shorter, and back by an undo.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(count=20):
    for _ in range(count):
        QtWidgets.QApplication.processEvents()


def step(doc, name, change):
    doc.openTransaction(name)
    result = change()
    doc.commitTransaction()
    pump()
    return result


def path(moves):
    import Path

    return Path.Path([Path.Command("G1", {"X": float(i), "Y": float(i % 3)})
                      for i in range(moves)])


def make_path(doc):
    obj = doc.addObject("Path::Feature", "Toolpath")
    obj.Path = path(20)
    return obj


def change_path(obj):
    obj.ViewObject.StartIndex = 5
    obj.ViewObject.ShowCount = 6


def change(prop, value):
    def do(obj):
        setattr(obj, prop, value)
    return do


def kinds():
    yield "a CAM path", make_path, change_path
    try:
        import Fem  # noqa: F401
    except ImportError:
        note("INFO no FEM in this build")
    else:
        for name, prop, value in (("FemPostContoursFilter", "NumberOfContours", 7),
                                  ("FemPostScalarClipFilter", "Value", 0.5)):
            if "Fem::" + name in FreeCAD.ActiveDocument.supportedTypes():
                yield "FEM's " + name, (lambda doc, n=name: doc.addObject("Fem::" + n, n)), \
                    change(prop, value)
    import TechDraw  # noqa: F401

    yield "a weld symbol's tile", \
        (lambda doc: doc.addObject("TechDraw::DrawTileWeld", "Tile")), change("TileRow", -1)


def run():
    try:
        FreeCADGui.activateWorkbench("CAMWorkbench") \
            if "CAMWorkbench" in FreeCADGui.listWorkbenches() else None
        FreeCAD.newDocument("Kinds")
        listed = list(kinds())
        FreeCAD.closeDocument("Kinds")
        for what, make, alter in listed:
            # The object goes first as a document is closed, the steps after it
            doc = FreeCAD.newDocument("Range")
            doc.UndoMode = 1
            obj = step(doc, "Made", lambda: make(doc))
            step(doc, "Changed", lambda: alter(obj))
            FreeCAD.closeDocument(doc.Name)
            pump()
            check("%s made, changed, the document closed" % what, True)
            for again in (False, True):
                doc = FreeCAD.newDocument("Range")
                doc.UndoMode = 1
                obj = step(doc, "Made", lambda: make(doc))
                step(doc, "Changed", lambda: alter(obj))
                name = obj.Name
                step(doc, "Deleted", lambda: doc.removeObject(name))
                if again:
                    doc.undo()
                    pump()
                    doc.redo()
                    pump()
                doc.clearUndos()
                pump()
                FreeCAD.closeDocument(doc.Name)
                pump()
                check("%s made, changed, deleted%s, the steps dropped, the document closed"
                      % (what, ", undone and done again" if again else ""), True)

        doc = FreeCAD.newDocument("Bounds")
        doc.UndoMode = 1
        obj = step(doc, "Made", lambda: make_path(doc))
        vp = obj.ViewObject

        def furthest():
            vp.StartIndex = 1000
            return vp.StartIndex

        first = furthest()
        step(doc, "Longer", lambda: setattr(obj, "Path", path(50)))
        longer = furthest()
        doc.undo()
        pump()
        back = furthest()
        step(doc, "Shorter", lambda: setattr(obj, "Path", path(8)))
        shorter = furthest()
        check("the Start Index goes no further than the path, as it is",
              (first, longer, back, shorter) == (19, 49, 19, 7), (first, longer, back, shorter))
        FreeCAD.closeDocument(doc.Name)
        pump()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
