# SPDX-License-Identifier: LGPL-2.1-or-later
"""A worker's put-in of a shape equal to the one there is told once, and the
view still draws it (register 412).

A value restored from a log fragment is told to its owner once: the
restore's bracket tells it, and a set of the same property inside the
bracket's own compare -- a shape named by its file and read on first use
-- is not told again. A worker's shape equal to the one there is still a
new value (another shape, the same geometry): the compare finds it changed
and it is told once, where it was told twice. A view made before the
put-in must still draw the shape, not an empty or stale one.

Claims, a box drawn in a 3D view, touched and recomputed by a worker with
nothing changed:
  - made by the worker (Applied 1, ExecutedHere 0);
  - its Shape is told once;
  - the 3D view's picture is the one from before, and not empty.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


class Counter:
    def __init__(self):
        self.n = 0

    def slotChangedObject(self, obj, prop):
        if obj.Name == "Box" and prop == "Shape":
            self.n += 1


def picture(name):
    path = os.path.join(OUT, name)
    FreeCADGui.ActiveDocument.ActiveView.saveImage(path, 400, 300, "White")
    return QtGui.QImage(path)


def differing(a, b):
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def ink(img):
    white = QtGui.QColor("white").rgb()
    return sum(1 for y in range(0, img.height(), 4) for x in range(0, img.width(), 4)
               if img.pixel(x, y) != white)


def run():
    try:
        import Part  # noqa: F401

        doc = FreeCAD.newDocument("SameShape")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        pump(1.0)
        pool = FreeCAD.workerPool(doc)
        check("the pool starts", pool.start(), pool.info()["Reason"])
        before = picture("before.png")
        counter = Counter()
        FreeCAD.addDocumentObserver(counter)
        box.touch()
        counter.n = 0
        ok = pool.recompute()
        end = time.time() + 120
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        pump(1.0)
        info = pool.recomputeInfo()
        check("made by the worker", ok and info.get("Applied") == 1
              and info.get("ExecutedHere") == 0, info)
        check("its Shape, equal to the one there, is told once", counter.n == 1, counter.n)
        after = picture("after.png")
        check("the view draws what it drew before, not an empty picture",
              differing(before, after) == 0 and ink(after) > 50,
              (differing(before, after), ink(after)))
        FreeCAD.removeDocumentObserver(counter)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(2000, run)
