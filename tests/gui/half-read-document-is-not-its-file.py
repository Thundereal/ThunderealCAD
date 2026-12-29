# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document of which only a part could be read is open, and is not its file.

Register 1363. An object that could not be read ended the reading: the objects after it
had their defaults, the document kept the file's name, and the next save wrote it over
the file. File > Open's own command warned of that, and no other way of opening did.

Files made here, of four boxes, one with an object that has no name in it, one that says
it has more objects than it has. Claims, for each and in both formats, opened as a file
that is dropped is opened: one box says that only a part could be read and names the
file; a document is open, marked as incomplete and with no file; Save asks for a name and
proposes one beside the file; the file is as it was; it is not in the list of recent
files. A file with an object of an unknown type opens without that object as any other,
with its name and no box. A revert to such a file leaves the document as it was, and says
so.
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import ArchiveMembers

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": [], "asked": []}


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


def close_boxes():
    """What a box says, and what a file dialog proposes; Yes to a question"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QMessageBox):
            STATE["boxes"].append(w.text())
            yes = w.button(QtWidgets.QMessageBox.Yes)
            cancel = w.button(QtWidgets.QMessageBox.Cancel)
            if cancel:
                cancel.click()
            elif yes:
                yes.click()
            else:
                w.done(0)
        elif isinstance(w, QtWidgets.QFileDialog):
            line = w.findChild(QtWidgets.QLineEdit)
            STATE["asked"].append((w.directory().absolutePath(), line.text() if line else ""))
            w.reject()
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def make(path):
    doc = FreeCAD.newDocument("Plan")
    for i in range(4):
        doc.addObject("Part::Box", "Box%d" % i).Length = 10 + i
    doc.recompute()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    settle(0.2)


def changed(path, name, old, new):
    """A copy of the file with one text of its objects' data another"""
    out = os.path.join(OUT, name + os.path.splitext(path)[1])
    with zipfile.ZipFile(out, "w") as archive:
        for info, data in ArchiveMembers.members(path):
            if info.filename == "Document.xml":
                at = 0 if "type=" in old else data.index(b"<ObjectData")
                rest = data[at:].replace(old.encode(), new.encode(), 1)
                assert rest != data[at:], old
                data = data[:at] + rest
            archive.writestr(info, data)
    return out


def bytes_of(path):
    with open(path, "rb") as data:
        return data.read()


def recent():
    group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    return [os.path.basename(group.GetString(name)) for name in group.GetStrings()]


def half(path, what, lengths):
    was = bytes_of(path)
    STATE["boxes"], STATE["asked"] = [], []
    try:
        FreeCADGui.open(path)
    except Exception as error:
        note("INFO %s: %r" % (what, error))
    settle(1.5)
    base = os.path.basename(path)
    note("INFO %s: boxes %r" % (what, STATE["boxes"]))
    check(what + ": one box says so", len(STATE["boxes"]) == 1
          and "Only a part of this could be read" in STATE["boxes"][0]
          and base in STATE["boxes"][0], STATE["boxes"])
    docs = list(FreeCAD.listDocuments().values())
    if not check(what + ": a document is open", len(docs) == 1, docs):
        close_all()
        return
    doc = docs[0]
    check(what + ": it has no file, and says that it is incomplete",
          doc.FileName == "" and "(incomplete)" in doc.Label, (doc.FileName, doc.Label))
    check(what + ": the objects are read, but for one that cannot be",
          [o.Length.Value for o in doc.Objects] == lengths,
          [o.Length.Value for o in doc.Objects])
    check(what + ": it is not in the list of recent files", base not in recent(), recent())
    FreeCADGui.runCommand("Std_Save", 0)
    settle(0.8)
    stem = os.path.splitext(base)[0]
    asked = STATE["asked"]
    check(what + ": Save asks for a name beside the file", len(asked) == 1
          and os.path.realpath(asked[0][0]) == os.path.realpath(OUT)
          and asked[0][1].startswith(stem + " (recovered)"), asked)
    check(what + ": the file is as it was", bytes_of(path) == was)
    close_all()


def of_the_format(ext):
    path = os.path.join(OUT, "plan" + ext)
    make(path)
    nameless = changed(path, "nameless", '<Object name="Box1"', '<Object nome="Box1"')
    half(nameless, ext + ", an object without its name", [10, 10, 12, 13])
    counted = changed(path, "counted", '<ObjectData Count="', '<ObjectData Count="9')
    half(counted, ext + ", more objects than there are", [10, 11, 12, 13])
    # A script is told by the exception, and nothing stays open
    try:
        FreeCAD.openDocument(counted)
        raised = ""
    except Exception as error:
        raised = str(error)
    check(ext + ", more objects than there are: a script gets the exception, and no document",
          raised and not FreeCAD.listDocuments(), (raised, list(FreeCAD.listDocuments())))
    close_all()

    STATE["boxes"] = []
    other = changed(path, "other", 'type="Part::Box" name="Box1"', 'type="Part::Bix" name="Box1"')
    FreeCADGui.open(other)
    settle(1)
    doc = FreeCAD.ActiveDocument
    check(ext + ", an unknown type: it opens as any other, without that object",
          STATE["boxes"] == [] and os.path.basename(doc.FileName) == os.path.basename(other)
          and [o.Length.Value for o in doc.Objects] == [10, 12, 13],
          (STATE["boxes"], doc.FileName, [o.Name for o in doc.Objects]))
    close_all()

    # The file changed on the disk while the document is open. One of its boxes
    # is hidden: its shape is asked for by nobody until it is saved
    doc = FreeCAD.openDocument(path)
    settle(0.5)
    doc.Box3.ViewObject.Visibility = False
    doc.openTransaction("edit")
    doc.Box2.Length = 77
    doc.commitTransaction()
    doc.recompute()
    undos = doc.UndoCount
    with open(path, "wb") as file:
        file.write(bytes_of(nameless))
    STATE["boxes"] = []
    FreeCADGui.runCommand("Std_Revert", 0)
    settle(1.5)
    note("INFO %s revert: %r" % (ext, STATE["boxes"]))
    left = [d for d in FreeCAD.listDocuments().values()]
    check(ext + ", a revert that fails says so",
          any("as it was before" in text for text in STATE["boxes"]), STATE["boxes"])
    check(ext + ", ... and the document is what it was", len(left) == 1
          and os.path.basename(left[0].FileName) == os.path.basename(path)
          and [o.Length.Value for o in left[0].Objects] == [10, 11, 77, 13],
          [(d.FileName, d.Label, [o.Length.Value for o in d.Objects]) for d in left])
    doc = left[0]
    views = [sub.widget() for sub in
             FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow) if sub.widget()]
    check(ext + ", ... it counts as changed", FreeCADGui.getDocument(doc.Name).Modified
          and any(view.isWindowModified() for view in views),
          [(view.windowTitle(), view.isWindowModified()) for view in views])
    check(ext + ", ... and it is said that the undo steps are gone",
          undos > 0 and doc.UndoCount == 0
          and any("undo steps" in text for text in STATE["boxes"]), (undos, STATE["boxes"]))
    STATE["boxes"] = []
    FreeCADGui.runCommand("Std_CloseActiveWindow", 0)
    settle(1)
    check(ext + ", ... closing it asks", len(STATE["boxes"]) == 1 and FreeCAD.listDocuments(),
          STATE["boxes"])
    doc = list(FreeCAD.listDocuments().values())[0]
    volumes = [round(o.Shape.Volume, 6) for o in doc.Objects]
    check(ext + ", ... every shape is there, the hidden one's too",
          volumes == [1000, 1100, 7700, 1300], volumes)
    kept = os.path.join(OUT, "kept" + ext)
    doc.saveAs(kept)
    close_all()
    doc = FreeCAD.openDocument(kept)
    settle(0.5)
    volumes = [round(o.Shape.Volume, 6) for o in doc.Objects]
    check(ext + ", ... and in its file, saved", volumes == [1000, 1100, 7700, 1300]
          and not doc.Box3.ViewObject.Visibility, volumes)
    close_all()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool(
            "DontUseNativeDialog", True)
        close_boxes()
        for ext in (".TStd", ".FCStd"):
            of_the_format(ext)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        STATE["done"] = True
        close_all()
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
