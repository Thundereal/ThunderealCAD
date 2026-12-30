# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shape drawn in less detail for want of memory gets the rest when there is memory (register 1541).

A finer mesh that a mesh helper has not the memory for is given up, and the shape stays drawn with
its coarse one. The view took what it had asked for as still under way and never asked again: the
shape stayed coarse with all the memory in the world, turned or not, until something made it new.

The helpers are given a made machine (FC_TEST_HELPER_ROOM_MB) of which 512 MB are to be left
(LevelMemoryFloorMB): nothing here fills the real one. Nobody touches the view after an edit.

Claims:
  1. where a plate's full detail has not the room, the plate is there within seconds, in less;
  2. for as long as there is no more memory it is not tried again, and nothing is painted;
  3. where there is more, but not enough, it is tried once and waits again;
  4. with enough, the full detail is there within some seconds, once;
  5. one that is deleted, one that gets another shape, and one whose document is closed wait no
     longer; the deletion undone, it waits again;
  6. three that wait get theirs one after another, never two at a time;
  7. the report view says once in all that shapes are shown in less detail;
  8. the program ends in good order with one still waiting: the run's own exit says so.
"""

import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from pivy import coin
from PySide import QtCore, QtWidgets
from PySide6 import QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = 850  # some 400 MB to a helper, at the detail below
# A helper that made one before has much of that still, and is ended for what it grows by: after
# the first has come, those that are to be refused are twice as big
BIG = 2 * HOLES
# MB free in the made machine. MORE is half as much again over the 512 to be left as SHORT is,
# which is when it is tried again, and still short of what a plate takes
SHORT, MORE, ENOUGH = 700, 840, 4000
SAID = "Not enough free memory to draw some shapes in full detail"
V = FreeCAD.Vector
lines = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def heard(notifier, msg, level):
    if SAID in msg:
        lines.append(msg)


def pump(seconds, until=None, each=None):
    """Runs the event loop so long, or until that holds: how long it took"""
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        QtWidgets.QApplication.processEvents()
        if each:
            each()
        if until and until():
            break
        time.sleep(0.01)
    return round(time.monotonic() - began, 1)


def machine(free):
    os.environ["FC_TEST_HELPER_ROOM_MB"] = str(free)


def plate(holes, pitch=10.0):
    side = int(math.ceil(math.sqrt(holes)))
    size = pitch * (side + 1)
    wires = [
        Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0), V(0, size, 0), V(0, 0, 0)])
    ]
    for k in range(holes):
        circle = Part.Circle(
            V(pitch * (k % side + 1), pitch * (k // side + 1), 0), V(0, 0, 1), pitch * 0.3
        )
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def triangles(obj):
    """How many the view draws of it"""
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoBrepFaceSet"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(obj.ViewObject.RootNode)
    count = 0
    for i in range(search.getPaths().getLength()):
        parts = search.getPaths().get(i).getTail().getField("partIndex")
        count += sum(parts.getValues(0)) if parts.getNum() else 0
    return count


def jobs(obj):
    """What the refinements did, and how many are out"""
    stats = obj.ViewObject.getLevelJobStats()
    stats["out"] = stats["started"] - stats["landed"] - stats["refused"] - stats["dropped"]
    return stats


def ended():
    return Part.meshServiceInfo()["MemoryEnded"]


class Paints(QtCore.QObject):
    count = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False


def shown(name, count, holes=HOLES):
    """A document with so many plates in one view"""
    doc = FreeCAD.newDocument(name)
    view = FreeCADGui.getDocument(name).activeView()
    view.setAnimationEnabled(False)
    out = []
    for i in range(count):
        obj = doc.addObject("Part::Feature", "Plate")
        obj.ViewObject.Deviation = 0.01
        obj.ViewObject.AngularDeflection = 5.7
        # its own geometry each: nothing shared between them
        obj.Shape = plate(holes + len(made))
        obj.Placement.Base = V(i * 500, 0, 0)
        made.append(obj.Name)
        out.append(obj)
    doc.recompute()
    view.viewTop()
    view.fitAll()
    return doc, out


made = []


def run():
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    try:
        render.SetInt("LevelMemoryFloorMB", 512)
        FreeCAD.Console.AttachObserver(heard)

        def waits(obj):
            return jobs(obj).get("waiting", 0)

        machine(SHORT)
        before = ended()
        first, (one,) = shown("One", 1)
        took = pump(20, lambda: triangles(one) > 0)
        check(
            "1. the plate is there within seconds", triangles(one) > 0 and took < 10, "%s s" % took
        )
        pump(60, lambda: ended() > before)
        pump(2)
        coarse = triangles(one)
        check("setup: its full detail had not the room", ended() == before + 1, ended() - before)
        check("setup: and it waits", waits(one) == 1, jobs(one))

        port = max(
            FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget),
            key=lambda w: w.isVisible() * w.width() * w.height(),
        )
        paints = Paints()
        port.installEventFilter(paints)
        pump(12)
        port.removeEventFilter(paints)
        check(
            "2. it is not tried again with no more memory", ended() == before + 1, ended() - before
        )
        check("2. nothing is painted while it waits", paints.count == 0, paints.count)

        machine(MORE)
        took = pump(30, lambda: ended() > before + 1)
        check(
            "3. with some more memory it is tried once more",
            ended() == before + 2,
            "%d endings, the last after %s s" % (ended() - before, took),
        )
        pump(12)
        check(
            "3. and waits again",
            ended() == before + 2 and waits(one) == 1 and triangles(one) == coarse,
            (ended() - before, jobs(one), triangles(one)),
        )

        machine(ENOUGH)
        landed = jobs(one)["landed"]
        took = pump(45, lambda: triangles(one) > 3 * coarse)
        fine = triangles(one)
        check(
            "4. with enough memory the full detail comes, the view untouched",
            fine > 3 * coarse,
            "%d triangles, %d before, after %s s" % (fine, coarse, took),
        )
        if fine <= 3 * coarse:
            note("INFO the rest is about what waits, and is left out")
            FreeCAD.closeDocument(first.Name)
            return
        pump(5)
        check(
            "4. it comes once, and none waits",
            waits(one) == 0 and jobs(one)["landed"] == landed + 1,
            jobs(one),
        )

        machine(SHORT)
        doc, three = shown("Gone", 3, BIG)
        pump(120, lambda: waits(one) == 3)
        check("setup: three wait again", waits(one) == 3, jobs(one))
        name = three[0].Name
        doc.openTransaction("Delete")
        doc.removeObject(name)
        doc.commitTransaction()
        pump(1)
        check("5. one that is deleted waits no longer", waits(one) == 2, waits(one))
        doc.undo()
        pump(20, lambda: waits(one) == 3)
        back = doc.getObject(name)
        check(
            "5. the deletion undone, it is drawn and waits again",
            waits(one) == 3 and triangles(back) > 0,
            (waits(one), triangles(back)),
        )
        doc.removeObject(name)
        pump(1)
        three[1].Shape = Part.makeBox(300, 300, 2)
        doc.recompute()
        pump(1)
        check("5. nor one that gets another shape", waits(one) == 1, waits(one))
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        check("5. nor one whose document is closed", waits(one) == 0, waits(one))
        machine(ENOUGH)
        started = jobs(one)["started"]
        pump(8)
        check(
            "5. nothing is made for any of them",
            jobs(one)["started"] == started,
            jobs(one)["started"] - started,
        )

        machine(SHORT)
        _doc, three = shown("Three", 3)
        pump(120, lambda: waits(three[0]) == 3)
        pump(2)
        coarse = [triangles(p) for p in three]
        check(
            "setup: three wait", waits(three[0]) == 3 and min(coarse) > 0, (jobs(three[0]), coarse)
        )
        most = [0]

        def look():
            most[0] = max(most[0], jobs(three[0])["out"])

        base = jobs(three[0])["out"]
        machine(ENOUGH)
        took = pump(120, lambda: all(triangles(p) > 3 * c for p, c in zip(three, coarse)), look)
        check(
            "6. three that wait all get their detail",
            all(triangles(p) > 3 * c for p, c in zip(three, coarse)),
            "%s, after %s s" % ([triangles(p) for p in three], took),
        )
        check("6. one after another", most[0] - base == 1, most[0] - base)

        check("7. the report view says it once", len(lines) == 1, len(lines))

        machine(SHORT)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        doc, (last,) = shown("Last", 1, BIG)
        pump(60, lambda: waits(last) == 1)
        # Saved, so that the program ends without a question and with it open
        doc.saveAs(os.path.join(OUT, "last.FCStd"))
        pump(1)
        check("8. setup: one waits as the program ends", waits(last) == 1, jobs(last))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        render.RemInt("LevelMemoryFloorMB")
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
