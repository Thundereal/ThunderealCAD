"""A paste makes what it pasted (register 1003).

A lone box copied and pasted, the document saved and opened again: "Some
document(s) require recomputation for migration purpose ... Do you want to
recompute now?", of a document made the same day. A copy is written with no
names of its elements and no version of them, and read in, a shape with no
version is one saved by an older program: its object is marked for the
recompute that names it again. The paste left it so, touched and with that
mark, its faces with no names until the user's next recompute; saved before
that, the mark was kept and the open asked.

As ruled (notes, 2026-12-25): the paste makes what it pasted, inside its own
step. Only the pasted objects and what they need among themselves: what waited
before the paste waits after it. One undo step with the paste; a redo brings
the names back with it. Failed, the paste stands and the objects are marked.
A document set to skip recomputes: no recompute, as before. doc.copyObject
from a script stays as it is: a script says itself when to recompute.

Claims, in the Part workbench, a box, a cylinder, the cut of the two, a Part
feature and a lone box, the cylinder made wider so that the cut waits:
  - the four pasted by Std_Copy and Std_Paste: none is touched or marked, the
    box, the cylinder and the cut have their elements' names; the cut that
    waited still waits, as it was, and the pasted cut is made of the pasted
    cylinder; one undo step was added;
  - undone, they are gone; redone, they are back, not touched, with names;
  - saved as it is and opened again: no box asks anything;
  - Std_DuplicateSelection: the same of what it made;
  - pasted into another document: the same there;
  - a cut in error (its tool gone) copied with its base: the paste stands,
    both are there, and the cut is in error or touched as its original is;
  - the document set to skip recomputes: pasted objects are there and marked,
    nothing was made;
  - doc.copyObject from a script: marked as before.
And says, without a claim: the seconds a paste of 200 boxes takes.

The copy goes through the system clipboard: offscreen, where Qt's clipboard
is the process's own. Nothing here reads pixels.
"""
# gui-test: offscreen
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def sweep():
    """A box that asks: noted, and answered No (or closed)"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is None:
        return
    text = w.text() if isinstance(w, QtWidgets.QMessageBox) else ""
    boxes.append((w.metaObject().className(), w.windowTitle(), text.replace("\n", " ")))
    note("INFO a box: %s | %s | %s" % boxes[-1])
    if isinstance(w, QtWidgets.QMessageBox):
        no = w.button(QtWidgets.QMessageBox.No)
        if no is not None:
            no.click()
            return
    w.close()


def names(o):
    try:
        return o.Shape.ElementMapSize
    except Exception:
        return -1


def said(objs):
    return [(o.Name, list(o.State), names(o)) for o in objs]


def waits(o):
    return "Touched" in o.State or "MigrationPending" in o.State or o.MustExecute


def model(name):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius = 2
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = box, cyl
    feat = doc.addObject("Part::Feature", "Feature")
    feat.Shape = Part.makeBox(3, 4, 5)
    doc.addObject("Part::Box", "Lone")
    doc.recompute()
    doc.saveAs(os.path.join(OUT, name + ".FCStd"))
    FreeCADGui.setActiveDocument(name)
    settle(0.5)
    return doc


def select(doc, picked):
    FreeCADGui.Selection.clearSelection()
    for n in picked:
        FreeCADGui.Selection.addSelection(doc.getObject(n))
    settle(0.3)


def by_command(doc, command, into=None):
    """What \\a command, after a copy when it is Std_Paste, adds to \\a into"""
    into = into or doc
    had = set(o.Name for o in into.Objects)
    if command == "Std_Paste":
        FreeCADGui.runCommand("Std_Copy")
        settle(0.5)
        if into is not doc:
            FreeCAD.setActiveDocument(into.Name)
            FreeCADGui.setActiveDocument(into.Name)
            settle(0.5)
    FreeCADGui.runCommand(command)
    settle(1.5)
    return [o for o in into.Objects if o.Name not in had]


def made(tag, new, count, named):
    """\\a new is \\a count objects, none waiting, the first \\a named with names"""
    ok = check("%s: %d objects are added" % (tag, count), len(new) == count, said(new))
    if not ok:
        return False
    ok = check("%s: none of them is touched or marked" % tag,
               not any(waits(o) for o in new), said(new))
    return check("%s: they have their elements' names" % tag,
                 all(names(o) > 0 for o in new[:named]), said(new)) and ok


def opened_again(doc):
    path, name = doc.FileName, doc.Name
    FreeCAD.closeDocument(name)
    settle(0.5)
    before = len(boxes)
    doc = FreeCAD.openDocument(path)
    settle(1.5)
    return doc, boxes[before:]


def pasted():
    doc = model("Pasted")
    # the cylinder made wider: a primitive makes itself, the cut of it waits
    volume = doc.Cut.Shape.Volume
    doc.Cyl.Radius = 3
    settle(0.5)
    check("precondition: the cut waits, its cylinder made wider",
          waits(doc.Cut) and abs(doc.Cut.Shape.Volume - volume) < 1e-6,
          (list(doc.Cut.State), doc.Cut.MustExecute, doc.Cut.Shape.Volume, volume))
    steps = doc.UndoCount
    select(doc, ["Box", "Cyl", "Cut", "Feature"])
    new = by_command(doc, "Std_Paste")
    made("pasted", new, 4, 3)
    check("pasted: what waited before waits after, not made",
          waits(doc.Cut) and abs(doc.Cut.Shape.Volume - volume) < 1e-6,
          (list(doc.Cut.State), doc.Cut.MustExecute, doc.Cut.Shape.Volume, volume))
    copy = next((o for o in new if o.TypeId == "Part::Cut"), None)
    check("pasted: the pasted cut is made of the pasted, wider cylinder",
          copy is not None and copy.Shape.Volume < volume - 1, (copy and copy.Shape.Volume, volume))
    check("pasted: one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
    fresh = [o.Name for o in new]
    doc.undo()
    settle(0.5)
    check("pasted, undone: they are gone", not any(doc.getObject(n) for n in fresh),
          [o.Name for o in doc.Objects])
    doc.redo()
    settle(0.5)
    back = [doc.getObject(n) for n in fresh]
    if check("pasted, redone: they are back", all(back), [o.Name for o in doc.Objects]):
        check("pasted, redone: none is touched or marked, and they have their names",
              not any(waits(o) for o in back) and all(names(o) > 0 for o in back[:3]),
              said(back))
    # saved as it is, with no recompute: the cut still waits
    doc.save()
    doc, asked = opened_again(doc)
    check("pasted, saved and opened again: no box asks anything", not asked, asked)
    check("pasted, saved and opened again: none of the pasted waits",
          not any(waits(doc.getObject(n)) for n in fresh),
          said([doc.getObject(n) for n in fresh]))
    FreeCAD.closeDocument(doc.Name)


def duplicated():
    doc = model("Duplicated")
    select(doc, ["Box", "Cyl", "Cut"])
    new = by_command(doc, "Std_DuplicateSelection")
    made("duplicated", new, 3, 3)
    FreeCAD.closeDocument(doc.Name)


def between():
    doc = model("From")
    other = FreeCAD.newDocument("Into")
    settle(0.5)
    FreeCADGui.setActiveDocument("From")
    FreeCAD.setActiveDocument("From")
    select(doc, ["Box", "Cyl", "Cut"])
    new = by_command(doc, "Std_Paste", other)
    made("pasted into another document", new, 3, 3)
    FreeCAD.closeDocument("Into")
    FreeCAD.closeDocument("From")


def in_error():
    doc = model("InError")
    doc.Cut.Tool = None
    doc.recompute()
    check("precondition: the cut is in error, its tool gone", "Invalid" in doc.Cut.State,
          list(doc.Cut.State))
    select(doc, ["Box", "Cut"])
    new = by_command(doc, "Std_Paste")
    if check("a cut in error pasted with its base: the paste stands, two objects",
             len(new) == 2, said(new)):
        cut = next((o for o in new if o.TypeId == "Part::Cut"), None)
        box = next((o for o in new if o.TypeId == "Part::Box"), None)
        check("a cut in error pasted: the box is made, with its names",
              box is not None and not waits(box) and names(box) > 0, said(new))
        check("a cut in error pasted: the cut says so, in error or still to make",
              cut is not None and ("Invalid" in cut.State or waits(cut)), said(new))
    FreeCAD.closeDocument(doc.Name)


def skipping():
    doc = model("Skipping")
    doc.RecomputesFrozen = True
    select(doc, ["Box", "Cyl", "Cut"])
    new = by_command(doc, "Std_Paste")
    if check("a document that skips recomputes: three objects are added", len(new) == 3,
             said(new)):
        check("a document that skips recomputes: nothing was made, they are marked",
              all(waits(o) for o in new) and all(names(o) == 0 for o in new), said(new))
    doc.RecomputesFrozen = False
    FreeCAD.closeDocument(doc.Name)


def by_script():
    doc = model("ByScript")
    copies = doc.copyObject([doc.Box, doc.Cyl, doc.Cut], False)
    settle(0.5)
    check("doc.copyObject from a script: as before, three objects, marked",
          len(copies) == 3 and all(waits(o) for o in copies), said(copies))
    doc.save()
    doc, asked = opened_again(doc)
    note("INFO doc.copyObject, saved with no recompute and opened again: boxes %s" % (asked,))
    FreeCAD.closeDocument(doc.Name)


def many():
    doc = FreeCAD.newDocument("Many")
    for i in range(200):
        b = doc.addObject("Part::Box", "B%03d" % i)
        b.Placement.Base = FreeCAD.Vector(12 * (i % 20), 12 * (i // 20), 0)
    doc.recompute()
    FreeCADGui.setActiveDocument("Many")
    settle(1)
    select(doc, [o.Name for o in doc.Objects])
    FreeCADGui.runCommand("Std_Copy")
    settle(0.5)
    had = len(doc.Objects)
    start = time.perf_counter()
    FreeCADGui.runCommand("Std_Paste")
    took = time.perf_counter() - start
    # together they may be long enough for a worker (four times the bar of
    # one): then they are handed over once the command is back, and come later
    settle(0.3)
    pool = FreeCAD.workerPool(doc)
    jobs = pool.recomputeInfo()["Started"]
    end = time.perf_counter() + 180
    while pool.recomputing() and time.perf_counter() < end:
        settle(0.1)
    whole = time.perf_counter() - start
    settle(1)
    new = doc.Objects[had:]
    note("INFO 200 boxes pasted: back in %.2f s, %d job(s) for a worker, all there after "
         "%.2f s; %d added, %d of them wait, %d with names" % (
             took, jobs, whole, len(new), sum(1 for o in new if waits(o)),
             sum(1 for o in new if names(o) > 0)))
    FreeCAD.closeDocument("Many")


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartWorkbench")
        settle(1.5)
        for case in (pasted, duplicated, between, in_error, skipping, by_script, many):
            try:
                case()
            except Exception:
                check("%s ran" % case.__name__, False,
                      traceback.format_exc().replace("\n", " | "))
                for n in list(FreeCAD.listDocuments()):
                    FreeCAD.closeDocument(n)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


timer = QtCore.QTimer()
timer.timeout.connect(sweep)
timer.start(300)
QtCore.QTimer.singleShot(3000, run)
