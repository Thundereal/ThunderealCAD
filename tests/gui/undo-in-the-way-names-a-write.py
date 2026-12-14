"""A Cancel refused for a write outside any step names what the write
changed (register 445, ruled (A)).

A sketch in edit in the first window, with PerViewEdit on. The edit's
own step, opened in its window, sets a Box's Length, a dynamic Count in
the Box's group "Extra" (named Extra_Count) and the Box's view LineWidth.
Then a step from the second window ('late write', not the edit's), and
after it writes outside any step to the same three properties. Cancel
of the sketch must take its step back from the log and is refused for
those writes.

Claims, from the box (objectName undoInTheWay):
  - it names each change on a line of its own, after the step it came
    after: "Changed after 'late write', outside any step: Length of
    Bracket";
  - the property as the property editor shows it, its group's prefix
    left out: "Count of Bracket", not "Extra_Count" or "Extra_ Count";
  - a view property by its editor name, with no "(display)" when the
    object has no property of that name: "Line Width of Bracket";
  - no line names 'late write' alone, as the box did before;
  - "Keep the edit" leaves everything as it is.
On the build before the fix the box lists "late write" and none of the
"Changed after" lines: those claims fail.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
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


def run():
    try:
        VIEW.SetBool("PerViewEdit", True)
        doc = FreeCAD.newDocument("UndoInTheWayNames")
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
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
        if len(views) != 2:
            note("ABORT no second 3D view")
            return
        v2 = views[1]

        activate(v1)
        check("the sketch is in edit in the first window", gdoc.setEdit(sketch, 0))
        settle(1000)

        # the edit's step: opened in its window
        activate(v1)
        doc.openTransaction("resize")
        box.Length = 20
        box.Extra_Count = 1
        box.ViewObject.LineWidth = 3
        doc.commitTransaction()
        # a step of the second window's, not the edit's
        activate(v2)
        doc.openTransaction("late write")
        box.Height = 7
        doc.commitTransaction()
        # outside any step
        box.Length = 30
        box.Extra_Count = 2
        box.ViewObject.LineWidth = 5
        settle(200)

        read_box_then("Keep the edit")
        activate(v1)
        FreeCADGui.Control.activeTaskDialog(view=v1).reject()
        settle(1000)

        got = state["box"]
        if not check("Cancel is refused and says so in the undoInTheWay box", got is not None):
            return
        text, info, detail, buttons = got
        lines = [l.strip() for l in info.splitlines() if l.strip()]
        note("INFO box: %r | lines: %r | buttons: %r" % (text, lines, buttons))
        head = "Changed after 'late write', outside any step: "
        check("the Length write is named by its property and the Box's Label",
              head + "Length of Bracket" in lines, lines)
        check("Extra_Count is named as the property editor shows it",
              head + "Count of Bracket" in lines, lines)
        check("no line spells the property's internal name",
              not any("Extra_" in l for l in lines), lines)
        check("the view's LineWidth by its editor name, no (display)",
              head + "Line Width of Bracket" in lines, lines)
        check("one line per change, and none naming 'late write' alone",
              len(lines) == 3 and "late write" not in lines, lines)
        check("Keep the edit leaves what was written",
              (box.Length.Value, box.Extra_Count, box.ViewObject.LineWidth) == (30.0, 2, 5.0),
              (box.Length.Value, box.Extra_Count, box.ViewObject.LineWidth))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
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
        FreeCADGui.resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
