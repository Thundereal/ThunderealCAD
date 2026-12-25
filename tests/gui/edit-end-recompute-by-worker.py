"""The recompute at the end of an edit -- a PartDesign dialog's OK, a
sketch's edit left -- makes the edited object here and, when what uses it
is long to make, hands that to a worker.

docs/WorkerProcess.md sec 31, the user 2026-11-20: "work on the rest of
items" (a task panel's OK). Claims:
  - a Pad's dialog, its Length changed, OK: the dialog is closed at once,
    the Pad made here, and what reads it -- a Python feature whose
    execute() took 1 s -- with a worker, its result coming from the
    worker's process;
  - a sketch's edit left after a change: the sketch made here, the rest
    by a worker the same way;
  - with nothing long after it, OK makes it all here at once.

"At once" is measured against the same edit's end with nothing long after
it, in the same run: no longer than that one plus half of what the long
object takes (SLEEP). Not a number of seconds of its own: what an OK takes
is the machine's -- 0.02 to 0.2 s for the same plain OK on the Windows box
from one run to the next -- and a box whose monitor sleeps paces its frames
about 6 times slower (docs/Testing.md, "A sleeping monitor slows the
frames"). What is claimed is the relation: the long object not waited for.

Register 406 (2026-12-11): each hand-over to a worker took a snapshot of
the document to the log, and that snapshot drew a new thumbnail from the
3D view on the GUI thread -- a framebuffer readback no worker reads; on a
Windows box it was most of the OK's second. Claims:
  - the Pad's OK and the sketch's edit left draw no thumbnail;
  - the Pad's OK takes no more than 2.5 times the sketch's leave of the
    same run: the two hand the same work over (on Windows the OK took 1.2
    to 1.9 times as long without the thumbnail; with it 1.7 to 3.8 times,
    as cheap as the readback happens to be -- the counts are what fail
    first), in the best of three: beside other work one pair of times went
    past it twice in an evening (0.14 s against 0.054, 2026-12-25);
  - a version taken right after a hand-over still carries its thumbnail,
    drawn once, where the workers' own version has none;
  - a save still draws the file's thumbnail, once, and the file has it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import Part  # noqa: F401
import Sketcher
import TestWorkerPool

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
# what the long object's execute() takes, the time an OK must not wait for
SLEEP = 1.0


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def typeInto(name, text):
    """`text` typed into the panel's field `name`, Return pressed"""
    from PySide import QtGui

    box = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QAbstractSpinBox, name)
           if w.isVisible()][0]
    box.setFocus()
    box.selectAll()
    for ch in text:
        QtWidgets.QApplication.sendEvent(
            box, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, getattr(QtCore.Qt, "Key_" + ch),
                                 QtCore.Qt.NoModifier, ch))
    QtWidgets.QApplication.sendEvent(box, QtGui.QKeyEvent(QtCore.QEvent.KeyPress,
                                                           QtCore.Qt.Key_Return,
                                                           QtCore.Qt.NoModifier))


def waitWorker(pool):
    end = time.time() + 60
    while pool.recomputing() and time.time() < end:
        pump(0.05)


def run():
    try:
        doc = FreeCAD.newDocument("EditEnd")
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = (doc.getObject("XY_Plane"), [""])
        sketch.MapMode = "FlatFace"
        pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
        for i in range(4):
            sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 5
        slow = doc.addObject("App::FeaturePython", "Slow")
        TestWorkerPool._Counted(slow)
        slow.Sleep = SLEEP
        slow.setExpression("Input", "Pad.Shape.Volume")
        doc.recompute()  # each made once here: what it takes is known
        pool = FreeCAD.workerPool(doc)
        check("made here first", slow.Result == 1000 and slow.MadeBy == os.getpid(),
              (slow.Result, slow.MadeBy))

        # A Pad's dialog
        FreeCADGui.ActiveDocument.setEdit(pad.Name)
        pump(1.0)
        typeInto("lengthEdit", "7")
        pump(1.0)  # the panel's preview made
        # The versions there are before it, and the workers' rows: a
        # version's own kind is named or unnamed, the row it was taken by
        # says what took it
        def workerRows():
            return len([r for r in doc.getTransactionLog() if r["kind"] == "workers"])

        before = {v["num"] for v in doc.getTransactionVersions()}
        rowsBefore = workerRows()
        drawn = FreeCADGui.thumbnailRenders()
        began = time.time()
        FreeCADGui.Control.activeTaskDialog().accept()
        padTook = time.time() - began
        drawn = FreeCADGui.thumbnailRenders() - drawn
        pump(0.2)
        # how long, judged below against the plain OK
        check("the Pad's OK closed the dialog", FreeCADGui.Control.activeDialog() is False)
        check("... and drew no thumbnail", drawn == 0, drawn)
        check("... the Pad made here", abs(pad.Shape.Volume - 700) < 1e-6
              and "Touched" not in pad.State, (pad.Shape.Volume, pad.State))
        check("... what reads it with a worker", pool.recomputing() and slow.Result == 1000,
              (pool.recomputeInfo(), slow.Result))
        waitWorker(pool)
        check("... and its result the worker's",
              slow.Result == 1400 and slow.MadeBy not in (0, os.getpid())
              and not [o.Name for o in doc.Objects if "Touched" in o.State],
              (slow.Result, slow.MadeBy, [o.State for o in doc.Objects]))

        # A version taken right after: a user's, which keeps its thumbnail
        THUMB = "thumbnails/Thumbnail.png"

        def entries(num):
            return [e[0] for v in doc.getTransactionVersions() if v["num"] == num
                    for e in v["manifest"]]

        workers = sorted(v["num"] for v in doc.getTransactionVersions()
                         if v["num"] not in before)
        rows = workerRows() - rowsBefore
        drawn = FreeCADGui.thumbnailRenders()
        num = doc.snapshotTransactionLog()
        drawn = FreeCADGui.thumbnailRenders() - drawn
        check("a version taken after the hand-over drew its thumbnail once and has it",
              num > 0 and drawn == 1 and THUMB in entries(num), (num, drawn))
        check("... where the version the workers were handed has none",
              rows == 1 and len(workers) == 1 and THUMB not in entries(workers[0]),
              (rows, workers, [THUMB in entries(n) for n in workers]))

        # A sketch's edit left
        FreeCADGui.ActiveDocument.setEdit(sketch.Name)
        pump(1.0)
        sketch.setDatum(4, FreeCAD.Units.Quantity("12 mm"))
        pump(0.3)
        drawn = FreeCADGui.thumbnailRenders()
        began = time.time()
        FreeCADGui.ActiveDocument.resetEdit()
        sketchTook = time.time() - began
        drawn = FreeCADGui.thumbnailRenders() - drawn
        pump(0.2)
        check("leaving the sketch drew no thumbnail", drawn == 0, drawn)
        pairs = [(padTook, sketchTook)]
        check("... the sketch made here", "Touched" not in sketch.State
              and abs(sketch.Shape.BoundBox.XLength - 12) < 1e-6, sketch.State)
        check("... the rest with a worker", pool.recomputing(), pool.recomputeInfo())
        waitWorker(pool)
        # Coincidences only: the bottom edge made 12 long, the square goes
        # askew -- the Pad what the sketch is, and Slow what the Pad is
        check("... made by it: the Pad from the sketch, Slow from the worker",
              abs(pad.Shape.Volume - 700) > 1 and slow.Result == 2 * round(pad.Shape.Volume)
              and slow.MadeBy not in (0, os.getpid())
              and not [o.Name for o in doc.Objects if "Touched" in o.State],
              (pad.Shape.Volume, slow.Result, slow.MadeBy))

        # One pair of short times is the neighbours' as much as the program's:
        # the best of three before it says no
        def pairAgain(length, datum):
            FreeCADGui.ActiveDocument.setEdit(pad.Name)
            pump(1.0)
            typeInto("lengthEdit", length)
            pump(1.0)
            began = time.time()
            FreeCADGui.Control.activeTaskDialog().accept()
            ok = time.time() - began
            waitWorker(pool)
            FreeCADGui.ActiveDocument.setEdit(sketch.Name)
            pump(1.0)
            sketch.setDatum(4, FreeCAD.Units.Quantity(datum))
            pump(0.3)
            began = time.time()
            FreeCADGui.ActiveDocument.resetEdit()
            left = time.time() - began
            waitWorker(pool)
            return ok, left

        for length, datum in (("6", "13 mm"), ("8", "14 mm")):
            if any(ok <= 2.5 * left for ok, left in pairs):
                break
            pairs.append(pairAgain(length, datum))
        check("the Pad's OK took no more than 2.5 times as long as leaving the sketch",
              any(ok <= 2.5 * left for ok, left in pairs),
              [(round(ok, 3), round(left, 3)) for ok, left in pairs])

        # Nothing long after it
        slow.Sleep = 0
        doc.recompute()
        FreeCADGui.ActiveDocument.setEdit(pad.Name)
        pump(1.0)
        typeInto("lengthEdit", "9")
        pump(1.0)
        began = time.time()
        FreeCADGui.Control.activeTaskDialog().accept()
        padPlain = time.time() - began
        pump(0.2)
        check("nothing long after: made here at once",
              not pool.recomputing() and slow.Result == 2 * round(pad.Shape.Volume)
              and slow.MadeBy == os.getpid() and pad.Length.Value == 9,
              (slow.Result, slow.MadeBy))
        FreeCADGui.ActiveDocument.setEdit(sketch.Name)
        pump(1.0)
        sketch.setDatum(4, FreeCAD.Units.Quantity("11 mm"))
        pump(0.3)
        began = time.time()
        FreeCADGui.ActiveDocument.resetEdit()
        sketchPlain = time.time() - began
        pump(0.2)
        check("nothing long after: leaving the sketch made it all here",
              not pool.recomputing() and "Touched" not in sketch.State
              and slow.Result == 2 * round(pad.Shape.Volume) and slow.MadeBy == os.getpid(),
              (slow.Result, slow.MadeBy, sketch.State))

        # "At once": against the same edit's end with nothing long after
        # it, in this run -- the long object's time not waited for
        for what, took, plain in (("the Pad's OK closed the dialog at once", padTook, padPlain),
                                  ("leaving the sketch came back at once", sketchTook,
                                   sketchPlain)):
            check(what, took < plain + 0.5 * SLEEP,
                  "%.3f s; with nothing long after %.3f s; bound %.3f s"
                  % (took, plain, plain + 0.5 * SLEEP))

        # A save draws the file's thumbnail, once
        import zipfile

        path = os.path.join(OUT, "Saved.FCStd")
        drawn = FreeCADGui.thumbnailRenders()
        doc.saveAs(path)
        drawn = FreeCADGui.thumbnailRenders() - drawn
        with zipfile.ZipFile(path) as z:
            has = "thumbnails/Thumbnail.png" in z.namelist()
        check("a save drew the file's thumbnail once, and the file has it",
              drawn == 1 and has, (drawn, has))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
