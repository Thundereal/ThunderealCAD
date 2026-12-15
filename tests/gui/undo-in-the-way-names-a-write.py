"""A Cancel refused for a write outside any step names what the write
changed (register 445, ruled (A)).

A sketch in edit in the first window, with PerViewEdit on. The edit's own
step, then a step from the second window ('late write', not the edit's),
then writes outside any step to what the edit's step changed. Cancel of
the sketch must take its step back from the log and is refused for those
writes. The edit's step changes the sketch -- so it is the edit's, by the
rule that a change to the object in edit is a step of that edit's -- and with
it a Box's Length, a dynamic Count in the Box's group "Extra" (named
Extra_Count) and the Box's view LineWidth. Then outside any step the same
three are written.

A step is the edit's only when it changes the object in edit or is opened
inside its view's event handling: a step opened from a script that changes
only the Box is nobody's edit's, and Cancel then refuses nothing (the first
form of this row, which never saw the box). And a write to the object in
edit is the edit's too, whoever makes it: a step through the sketch's own
panel, whose writes are the sketch's, is never refused for a later write --
Cancel takes that write back with it (tried: the constraint renamed in the
panel, then again outside any step; Cancel undid both).

Claims, from the box (objectName undoInTheWay):
  - it is shown: Cancel is refused;
  - it names each change on a line of its own, after the step it came
    after: "Changed after 'late write', outside any step: <what> of <label>";
  - the property as the property editor shows it, its group's
    prefix left out: "Count of Bracket", not "Extra_Count" or "Extra_
    Count"; a view property by its editor name, with no "(display)" when
    the object has no property of that name: "Line Width of Bracket";
  - no line names 'late write' alone, as the box did before;
  - "Keep the edit" leaves everything as it is.
On the build before the fix the box lists "late write" and none of the
"Changed after" lines: the naming claims fail, the box is still shown.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
import Sketcher
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
HEAD = "Changed after 'late write', outside any step: "
state = {"done": False, "box": None}

VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HAD_PER_VIEW = "PerViewEdit" in VIEW.GetBools()
PER_VIEW_WAS = VIEW.GetBool("PerViewEdit", False)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        QtCore.QCoreApplication.processEvents()


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    settle(150)


def read_box_then(button):
    """When the undoInTheWay box is up: keep what it says, press `button`"""
    state["box"] = None

    def look():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible() \
                    and w.objectName() == "undoInTheWay":
                state["box"] = (w.text(), w.informativeText(), w.detailedText(),
                                [b.text().replace("&", "") for b in w.buttons()])
                for b in w.buttons():
                    if b.text().replace("&", "") == button:
                        b.click()
                        return
                w.reject()
                return
        QtCore.QTimer.singleShot(100, look)
    QtCore.QTimer.singleShot(200, look)

    # never a hang: a box still up after 10 s is closed
    def deadline():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                note("FAIL a box still up after 10 s, closed: %r" % w.text())
                w.reject()
    QtCore.QTimer.singleShot(10000, deadline)


def setup(name):
    """A document with a sketch (one line, one named constraint) and a Box,
    two 3D views of it, the sketch in edit in the first"""
    doc = FreeCAD.newDocument(name)
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sketch.renameConstraint(0, "level")
    box = doc.addObject("Part::Box", "Box")
    box.Label = "Bracket"
    box.addProperty("App::PropertyInteger", "Extra_Count", "Extra", "a count")
    doc.recompute()
    doc.UndoMode = 1
    doc.clearUndos()
    gdoc = FreeCADGui.getDocument(doc.Name)
    settle()

    v1 = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
    activate(v1)
    FreeCADGui.runCommand("Std_ViewCreate")
    settle()
    views = gdoc.mdiViewsOfType("Gui::View3DInventor")
    if not check("%s: a second 3D view" % name, len(views) == 2, len(views)):
        return None
    v2 = views[1]
    activate(v1)
    if not check("%s: the sketch is in edit in the first window" % name,
                 gdoc.setEdit(sketch, 0)):
        return None
    settle(1000)
    return doc, gdoc, sketch, box, v1, v2


def late_write(doc, box, v2):
    """A step of the second window's, not the edit's: it changes the Box's
    Height, which no claim is about"""
    activate(v2)
    doc.openTransaction("late write")
    box.Height = 7
    doc.commitTransaction()


def cancel_and_read(v1, tag):
    """Cancel the sketch in the first window; the box's lines, or None"""
    read_box_then("Keep the edit")
    activate(v1)
    dialog = FreeCADGui.Control.activeTaskDialog(view=v1)
    if not check("%s: the sketch's task dialog is up in the first window" % tag,
                 dialog is not None):
        return None
    dialog.reject()
    settle(1000)
    got = state["box"]
    if not check("%s: Cancel is refused and says so in the undoInTheWay box" % tag,
                 got is not None):
        return None
    text, info, detail, buttons = got
    lines = [l.strip() for l in info.splitlines() if l.strip()]
    note("INFO %s box: %r | lines: %r | buttons: %r" % (tag, text, lines, buttons))
    return lines


def by_script():
    """The edit's step from a script: it changes the sketch too, so it is
    the edit's; with it the Box's Length, Count and LineWidth"""
    made = setup("UndoInTheWayScript")
    if made is None:
        return
    doc, gdoc, sketch, box, v1, v2 = made
    activate(v1)
    doc.openTransaction("resize")
    sketch.renameConstraint(0, "flat")
    box.Length = 20
    box.Extra_Count = 1
    box.ViewObject.LineWidth = 3
    doc.commitTransaction()
    late_write(doc, box, v2)
    # outside any step
    box.Length = 30
    box.Extra_Count = 2
    box.ViewObject.LineWidth = 5
    settle(200)

    lines = cancel_and_read(v1, "script")
    if lines is None:
        return
    check("script: the Length write is named by its property and the Box's Label",
          HEAD + "Length of Bracket" in lines, lines)
    check("script: Extra_Count is named as the property editor shows it",
          HEAD + "Count of Bracket" in lines, lines)
    check("script: no line spells the property's internal name",
          not any("Extra_" in l for l in lines), lines)
    check("script: the view's LineWidth by its editor name, no (display)",
          HEAD + "Line Width of Bracket" in lines, lines)
    check("script: one line per change, and none naming 'late write' alone",
          len(lines) == 3 and "late write" not in lines, lines)
    check("script: Keep the edit leaves what was written",
          (box.Length.Value, box.Extra_Count, box.ViewObject.LineWidth) == (30.0, 2, 5.0),
          (box.Length.Value, box.Extra_Count, box.ViewObject.LineWidth))


def close_all():
    try:
        FreeCADGui.resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    settle()


def run():
    try:
        VIEW.SetBool("PerViewEdit", True)
        for case in (by_script,):
            try:
                case()
            except Exception:
                note("ABORT %s:\n%s" % (case.__name__, traceback.format_exc()))
            close_all()
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if HAD_PER_VIEW:
        VIEW.SetBool("PerViewEdit", PER_VIEW_WAS)
    else:
        VIEW.RemBool("PerViewEdit")
    try:
        close_all()
    except Exception:
        note("ABORT closing:\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
