"""A file opened a second time by another path is the document that has it (register 1100).

A file reached through a link to its folder, on Windows a junction, was opened
beside the document that had it, after a question ("Duplicate file path"), and
each save of either asked again ("Identical physical path"). Two documents, the
first changed and not the active one. Claims:
  - the first one's file opened by the other path, as the file menu does it:
    no box, no document more, the first is the active one and its change is there;
  - it is saved with no box, and the file has the change;
  - a second document on the same file, as only a script makes one: its save is
    refused in the "Could not save document" box, and the file stays as it was.
"""
import os
import shutil
import subprocess
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from freecad import hiddenprocess

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def sweep():
    """Each box is noted and answered with No, which changes nothing"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        boxes.append((box.windowTitle(), box.text()))
        no = box.button(QtWidgets.QMessageBox.No)
        (no.click if no is not None else box.reject)()


def link_to(real, way):
    if os.name == "nt":
        hiddenprocess.run(["cmd", "/c", "mklink", "/J", way, real],
                          stdout=subprocess.DEVNULL, check=True)
    else:
        os.symlink(real, way)


def unlink(way):
    if os.path.islink(way):
        os.unlink(way)
    elif os.path.isdir(way):
        os.rmdir(way)


def value_in(path, top):
    copy = os.path.join(top, "looked at.FCStd")
    shutil.copyfile(path, copy)
    doc = FreeCAD.openDocument(copy, True)
    value = doc.A.Integer
    FreeCAD.closeDocument(doc.Name)
    os.remove(copy)
    return value


def claims(top):
    real, way = os.path.join(top, "the folder itself"), os.path.join(top, "by a link")
    os.makedirs(real)
    link_to(real, way)
    path = os.path.join(real, "Doc.FCStd")
    first = FreeCAD.newDocument("First")
    first.UndoMode = 1
    first.addObject("App::FeatureTest", "A").Integer = 1
    first.recompute()
    first.saveAs(path)
    first.openTransaction("change")
    first.A.Integer = 5
    first.commitTransaction()
    other = FreeCAD.newDocument("Other")
    other.addObject("App::FeatureTest", "B")
    settle(1)
    check("precondition: another document is the active one",
          FreeCAD.ActiveDocument.Name == other.Name)
    names = set(FreeCAD.listDocuments())

    FreeCADGui.loadFile(os.path.join(way, "Doc.FCStd"))
    settle(1)
    check("opened by the other path: no box", not boxes, boxes)
    check("... and no document more", set(FreeCAD.listDocuments()) == names,
          sorted(set(FreeCAD.listDocuments()) - names))
    check("... the first is the active one", FreeCAD.ActiveDocument.Name == first.Name,
          FreeCAD.ActiveDocument.Name)
    check("... its change is there", first.A.Integer == 5, first.A.Integer)

    del boxes[:]
    FreeCADGui.runCommand("Std_Save")
    settle(1)
    check("saved with no box", not boxes, boxes)
    check("... and the file has the change", value_in(path, top) == 5)

    second = FreeCAD.newDocument("Second")
    second.UndoMode = 1
    second.addObject("App::FeatureTest", "A").Integer = 7
    second.recompute()
    second.saveAs(os.path.join(top, "Second.FCStd"))
    second.FileName = path
    first.A.Integer = 6
    first.save()
    second.A.Integer = 8
    settle(0.5)
    FreeCAD.setActiveDocument(second.Name)
    FreeCADGui.ActiveDocument = FreeCADGui.getDocument(second.Name)
    del boxes[:]
    FreeCADGui.runCommand("Std_Save")
    settle(1)
    check("the second document's save is refused in a box",
          len(boxes) == 1 and "Not saved" in boxes[0][1], boxes)
    check("... and the file is as the first left it", value_in(path, top) == 6)
    unlink(way)


def run():
    top = os.path.realpath(tempfile.mkdtemp(prefix="fc-one-file-"))
    timer = QtCore.QTimer()
    timer.timeout.connect(sweep)
    timer.start(200)
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        claims(top)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        timer.stop()
        unlink(os.path.join(top, "by a link"))
        shutil.rmtree(top, True)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
