# A length a worker writes into an object has the decimal sign the program has,
# whatever the operating system's is (register 1726). A worker has no window
# and was told nothing of the setting.
#
# Claims, by a Draft label of an edge's length and a real worker: with the
# numbers as German, then as English while the worker stands ready, the text the
# worker's recompute puts in is the one a recompute of this process gives.

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from FreeCAD import Vector
from PySide6 import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(ascii(msg)[1:-1] + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def refresh(doc):
    """Std_Refresh, its recompute made by a worker and waited for; whether it was"""
    pool = FreeCAD.workerPool(doc)
    applied = pool.recomputeInfo()["Applied"]
    FreeCADGui.runCommand("Std_Refresh")
    end = time.time() + 60
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    info = pool.recomputeInfo()
    return info["Applied"] == applied + 1 and info["ExecutedHere"] == 0


def follow(language):
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("Language", language)
    general.SetInt("UseLocaleFormatting", 1)
    pump(0.6)  # the numbers follow a moment later


def run():
    import Draft

    workers = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
    workers.RemBool("RecomputeCommand")
    workers.SetInt("Workers", 1)
    doc = FreeCAD.newDocument("Numbers")
    box = doc.addObject("Part::Box", "Box")
    box.Length = 12.25
    doc.recompute()
    edge = next("Edge%d" % (i + 1) for i, e in enumerate(box.Shape.Edges)
                if abs(e.Length - 12.25) < 1e-9)
    label = Draft.make_label(target_point=Vector(0, 0, 0), placement=Vector(5, 5, 0),
                             target_object=box, subelements=edge, label_type="Length")
    doc.recompute()
    for language, sign in (("German", ","), ("English", "."), ("German", ",")):
        follow(language)
        box.touch()
        doc.recompute()
        here = list(label.Text)
        check("%s: written here with its sign" % language, sign in here[0], here)
        box.touch()
        check("%s: recomputed by a worker" % language, refresh(doc))
        check("%s: the worker writes the same" % language, list(label.Text) == here,
              list(label.Text))


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    note("DONE")
    QtWidgets.QApplication.instance().exit(0)
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, main)
