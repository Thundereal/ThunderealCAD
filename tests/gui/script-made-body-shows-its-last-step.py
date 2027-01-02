"""A body made by a script is seen through its last step, as one made by hand is.

Register 1698. body.newObject() of a macro, or of a program without a window,
left every building step of the body shown, one in the other; a file made that
way opened so, every part too large by what its pockets take away.

Claims:
  - a macro run in the window: one step of the body is shown, its last, and
    the views say the same as the objects;
  - a file made by the console program, which has no views: the same when it
    is opened, for .FCStd and .TStd;
  - the body is as large on the screen as its last step: what is picked where
    the pocket is, is the pocket's floor.
"""
import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from freecad import hiddenprocess
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MACRO = '''
import FreeCAD as App, Part
doc = App.newDocument("Made")
body = doc.addObject("PartDesign::Body", "Body")
block = body.newObject("PartDesign::AdditiveBox", "Block")
block.Length, block.Width, block.Height = 20, 20, 10
sketch = body.newObject("Sketcher::SketchObject", "Sketch")
sketch.addGeometry(Part.Circle(App.Vector(10, 10, 0), App.Vector(0, 0, 1), 6))
sketch.Placement.Base.z = 10
sketch.Visibility = False
pocket = body.newObject("PartDesign::Pocket", "Pocket")
pocket.Profile = sketch
pocket.Length = 5
doc.recompute()
'''


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if cond else " | " + str(detail)))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def look(doc, tag):
    while Gui.isBuildingVisuals():
        settle(50)
    settle(500)
    steps = [doc.Block, doc.Pocket]
    check(tag + "the pocket is made", doc.Pocket.isValid(), doc.Pocket.State)
    check(tag + "the last step alone is shown",
          [o.Visibility for o in steps] == [False, True], [o.Visibility for o in steps])
    check(tag + "and the views say the same",
          [o.ViewObject.Visibility for o in steps] == [False, True],
          [o.ViewObject.Visibility for o in steps])
    view = Gui.getDocument(doc.Name).ActiveView
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    settle(500)
    at = view.getPointOnViewport(App.Vector(10, 10, 5))
    hit = view.getObjectInfo((int(at[0]), int(at[1])))
    check(tag + "the pocket's floor is what is seen in it",
          hit is not None and abs(hit["z"] - 5) < 0.01, hit)
    App.closeDocument(doc.Name)
    settle(200)


def run():
    Gui.activateWorkbench("PartDesignWorkbench")
    settle(500)
    exec(compile(MACRO, "macro", "exec"), {"__name__": "__main__"})
    look(App.ActiveDocument, "a macro in the window: ")

    script = os.path.join(OUT, "make_bodies.py")
    files = [os.path.join(OUT, "made" + end) for end in (".FCStd", ".TStd")]
    with open(script, "w", encoding="utf-8") as f:
        f.write(MACRO + "for name in %r:\n    doc.saveAs(name)\n" % files)
    # Named after the program: ThunderealCmd on a Thundereal build
    program = os.path.join(App.getHomePath(), "bin", App.ConfigGet("ExeName") + "Cmd"
                           + (".exe" if sys.platform == "win32" else ""))
    done = hiddenprocess.run([program, script], capture_output=True, timeout=90)
    if check("the console program makes the files", all(os.path.exists(p) for p in files),
             (done.stdout + done.stderr)[-800:]):
        for path in files:
            look(App.openDocument(path), os.path.basename(path) + " by the console: ")


def go():
    try:
        run()
    except Exception:
        note("FAIL the script ended in an error | " + traceback.format_exc())
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, go)
