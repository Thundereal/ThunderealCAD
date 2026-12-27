"""A line drawn with Draft is one undo step, and one that was cancelled is none.

Register 770. Draft's Line, Polyline, B-spline and Bezier curve commands and
BIM's Leader show what is drawn so far with a hidden object of their own,
made as the command begins and removed as it ends. Its making was the
command's own undo step: "Line" stood in the undo list before a point was
given, stayed there after Escape, and stood under "Create Wire" once the
line was made, where a second Undo changed nothing to be seen. It also ended
the steps that could be redone. Draft's Bezier tools and BIM's spline tools,
the two buttons that hold several of these commands, made the step under
their own names.

Claims, for each command: begun, it adds no step; cancelled, it leaves no
step and no object, and what could be redone still can; ended, it leaves the
one step that makes the object; one Undo takes the object back and leaves
the box that was there, the next Undo takes the box, and two Redos bring both
back, with nothing of the command's own beside them.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
POINTS = [V(0, 0, 0), V(10, 0, 0), V(20, 10, 0), V(35, 10, 0)]

# the command, its member where it is a group, how many points end or make
# it (0: only cancelled here, it is drawn with the mouse), the step it leaves
COMMANDS = [
    ("Draft_Line", 0, 2, "Create Wire"),
    ("Draft_Wire", 0, 3, "Create Wire"),
    ("Draft_BSpline", 0, 3, "Create B-Spline"),
    ("Draft_BezCurve", 0, 3, "Create B" + chr(0xE9) + "zier Curve"),
    ("Draft_CubicBezCurve", 0, 0, ""),
    ("Draft_BezierTools", 1, 3, "Create B" + chr(0xE9) + "zier Curve"),
    ("BIM_SplineTools", 0, 3, "Create B-Spline"),
    ("BIM_Leader", 0, 3, "Create Leader"),
]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def tool():
    return getattr(FreeCAD, "activeDraftCommand", None)


def names(doc):
    return [o.Name for o in doc.Objects]


def with_box():
    doc = FreeCAD.newDocument("OneStep")
    doc.openTransaction("Box")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.commitTransaction()
    pump(0.4)
    return doc


def begin(doc, what, command, member):
    before = names(doc)
    FreeCADGui.runCommand(command, member)
    pump(0.4)
    running = tool()
    if not check("%s: it runs, its preview made" % what, running is not None
                 and len(names(doc)) == len(before) + 1, names(doc)):
        return None
    return running


def cancelled(command, member):
    what = "%s, cancelled" % command
    doc = with_box()
    doc.undo()
    pump(0.2)
    check("%s: before it, the box can be redone" % what,
          (doc.UndoNames, doc.RedoNames, names(doc)) == ([], ["Box"], []),
          (doc.UndoNames, doc.RedoNames, names(doc)))
    running = begin(doc, what, command, member)
    if running:
        check("%s: begun, it adds no step" % what, doc.UndoNames == [], doc.UndoNames)
        running.finish()
        pump(0.6)
        check("%s: it leaves no step and no object" % what,
              (doc.UndoNames, names(doc)) == ([], []), (doc.UndoNames, names(doc)))
        check("%s: what could be redone still can" % what, doc.RedoNames == ["Box"],
              doc.RedoNames)
        doc.redo()
        pump(0.3)
        check("%s: Redo brings the box and nothing else" % what, names(doc) == ["Box"],
              names(doc))
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


def made(command, member, count, step):
    what = "%s, ended" % command
    doc = with_box()
    running = begin(doc, what, command, member)
    if running:
        for p in POINTS[:count]:
            running.numericInput(p.x, p.y, p.z)
            pump(0.2)
        if tool() is running:
            running.finish()
        pump(0.8)
        if tool():  # it goes on with the next one
            tool().finish()
            pump(0.6)
        check("%s: it leaves one step" % what, doc.UndoNames == [step, "Box"], doc.UndoNames)
        both = names(doc)
        check("%s: it leaves one object" % what, len(both) == 2 and both[0] == "Box", both)
        doc.undo()
        pump(0.3)
        check("%s: one Undo takes it back, and not the box" % what,
              (doc.UndoNames, names(doc)) == (["Box"], ["Box"]), (doc.UndoNames, names(doc)))
        doc.undo()
        pump(0.3)
        check("%s: the next Undo takes the box" % what,
              (doc.UndoNames, names(doc)) == ([], []), (doc.UndoNames, names(doc)))
        doc.redo()
        doc.redo()
        pump(0.3)
        check("%s: two Redos bring both back, and nothing else" % what,
              (doc.UndoNames, doc.RedoNames, names(doc)) == ([step, "Box"], [], both),
              (doc.UndoNames, doc.RedoNames, names(doc)))
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").SetBool(
            "ContinueMode", False)
        # BIM's welcome, a modal box, comes with its first use in a new profile
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM").SetBool("FirstTime", False)
        FreeCADGui.activateWorkbench("BIMWorkbench")
        FreeCADGui.activateWorkbench("DraftWorkbench")
        pump(0.5)
        for command, member, count, step in COMMANDS:
            cancelled(command, member)
            if count:
                made(command, member, count, step)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
