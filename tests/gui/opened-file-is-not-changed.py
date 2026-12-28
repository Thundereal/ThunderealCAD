"""A large file in the standard format that was only opened is not changed
(register 1274).

Its shapes are read after the load, each on its first use. The first version of
the file's history, made at the end of the open, uses them all; and each one
read touched its object and was purged again, which is an edit to whoever
listens. While the view providers are still being built the window lets no such
word through. Where the file was large enough for them to be done inside the
open, the document was changed from then on: closing it asked "save your
changes?", and a Yes wrote a second file beside it.

What is done: a file of 200 solids and three plates of many holes is made by the
program without its window, in the standard format, as a file from another
program is. It is opened, looked at for some seconds, and closed by the
window's own command; and once more, closed right after the open.
Claims: it is at no time changed; no close asks anything, and the document is
gone after it; no file is written beside it. And one that is changed still
says so, and asks.

Run through scripts/gui-test.sh, or gui-test.cmd on Windows.
"""

import os
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore, QtWidgets

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.path.join(OUT, "result.txt")
PATH = os.path.join(OUT, "only-opened.FCStd")
SOLIDS = 200
HOLES = 3000
LOOK = 6.0
MAKER = r"""
import math
import FreeCAD, Part

HOLES = %d
side = int(math.ceil(math.sqrt(HOLES)))


def plate(index):
    pitch = 10.0 + 0.01 * index
    size = pitch * (side + 1)
    wires = [Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(size, 0, 0),
                               FreeCAD.Vector(size, size, 0), FreeCAD.Vector(0, size, 0),
                               FreeCAD.Vector(0, 0, 0)])]
    for k in range(HOLES):
        at = FreeCAD.Vector(pitch * (k %% side + 1), pitch * (k // side + 1), 0)
        hole = Part.Wire([Part.Circle(at, FreeCAD.Vector(0, 0, 1), 3.0).toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))


doc = FreeCAD.newDocument("OnlyOpened")
# The first read, and long to read: the bar runs events before the others are
doc.addObject("Part::Feature", "Plates").Shape = Part.makeCompound(
    [plate(0), plate(1).translated(FreeCAD.Vector(0, 0, 10)),
     plate(2).translated(FreeCAD.Vector(0, 0, 20))])
for k in range(%d):
    doc.addObject("Part::Feature", "Solid%%d" %% k).Shape = Part.makeCylinder(
        2 + 0.001 * k, 5, FreeCAD.Vector(30 * (k %% 20), -40 - 30 * (k // 20), 0))
doc.recompute()
# What another program's file is, whatever the name alone would give
doc.SaveSchemaVersion = 4
doc.saveAs(%r)
print("MADE")
"""

boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def sweep():
    """A box that asks: said, and answered so that the document goes unsaved"""
    box = QtWidgets.QApplication.activeModalWidget()
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    boxes.append(box.text().replace("\n", " ")[:120])
    for button in box.buttons():
        if box.buttonRole(button) == QtWidgets.QMessageBox.DestructiveRole:
            button.click()
            return
    box.reject()


SWEEP = QtCore.QTimer()
SWEEP.setInterval(100)
SWEEP.timeout.connect(sweep)


def wait(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if until is not None and until():
            return True
        time.sleep(0.005)
    return until is None


def opened():
    """Opens it; the document and whether it counted as changed right then"""
    doc = FreeCAD.openDocument(PATH)
    return doc, FreeCADGui.getDocument(doc.Name).Modified


def closed_by_the_window():
    """Std_CloseActiveWindow: the boxes it raised, and whether the document went"""
    del boxes[:]
    FreeCADGui.runCommand("Std_CloseActiveWindow")
    gone = wait(20, lambda: not FreeCAD.listDocuments())
    return list(boxes), gone


def make():
    maker = os.path.join(OUT, "make_only_opened.py")
    with open(maker, "w", encoding="utf-8") as f:
        f.write(MAKER % (HOLES, SOLIDS, PATH))
    cmd = os.path.join(FreeCAD.getHomePath(), "bin", FreeCAD.ConfigGet("ExeName") + "Cmd")
    if os.name == "nt":
        cmd += ".exe"
    done = hiddenprocess.run([cmd, maker], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=300)
    return check("the file was made without the window",
                 b"MADE" in done.stdout and os.path.exists(PATH),
                 "rc %d %s" % (done.returncode, done.stdout[-200:]))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        if not make():
            return
        SWEEP.start()
        doc, at_once = opened()
        gui = FreeCADGui.getDocument(doc.Name)
        seen, end = [], time.monotonic() + LOOK
        while time.monotonic() < end or doc.LiveImport:
            wait(0.05)
            seen.append(gui.Modified)
            if time.monotonic() > end + 120:
                break
        check("a file only opened is at no time changed", not at_once and not any(seen),
              "right after the open %s, then %d of %d looks" % (at_once, sum(seen), len(seen)))
        check("all of it is there", len(doc.Objects) == SOLIDS + 1, len(doc.Objects))
        asked, gone = closed_by_the_window()
        check("its close asks nothing, and the document is gone", not asked and gone,
              (asked, gone))

        doc, at_once = opened()
        asked, gone = closed_by_the_window()
        check("nor does a close right after the open", not at_once and not asked and gone,
              (at_once, asked, gone))
        beside = [n for n in os.listdir(OUT) if n.startswith("only-opened.")]
        check("no file was written beside it", beside == ["only-opened.FCStd"], beside)

        doc, at_once = opened()
        gui = FreeCADGui.getDocument(doc.Name)
        wait(120, lambda: not doc.LiveImport)
        doc.getObject("Solid3").Label = "Renamed"
        check("one that is changed says so", gui.Modified)
        asked, gone = closed_by_the_window()
        check("and its close asks", len(asked) == 1, asked)
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    finally:
        SWEEP.stop()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
