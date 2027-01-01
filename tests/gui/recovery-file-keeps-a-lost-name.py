"""The recovery file of a document keeps the name of a value's file that is lost
(register 1304).

A mesh or a shape whose file is not in the document reads as empty. A save keeps
the name it had and writes no file for it; so does the recovery file, which is a
folder used again by each automatic save. Two documents, one of each format, with
the files of a shape and of a mesh left out. Claims, for both:
  - the automatic save names both and has no file for either;
  - given real values, the next one has their files;
  - that undone, the one after names what was lost and has no file of that name,
    the one of the real value least of all;
  - what is read from it has both empty, and says that a file is missing.
They are opened by the window, and the box that shows what could not be read (register
1343) is answered; it names both.
"""
import os
import re
import tempfile
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import ArchiveMembers

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCGROUP = "User parameter:BaseApp/Preferences/Document"
VALUES = (("Plain", "Shape"), ("Net", "Mesh"))
BOXES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def answer_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            BOXES.append(w.text())
            w.done(0)


def files_of(names, read):
    """The name each value's file has, and the entry that is it ("" for none)"""
    xml = read("Document.xml").decode("utf-8")
    content = {}
    if "blobs/Content.xml" in names:
        for one in re.findall(r"<F [^>]*>", read("blobs/Content.xml").decode("utf-8")):
            found = [re.search(r' %s="([^"]*)"' % key, one) for key in "hn"]
            if all(found):
                content[found[0].group(1)] = "blobs/" + found[1].group(1)
    told = {}
    data = xml[xml.index("<ObjectData") :]
    for obj, prop in VALUES:
        part = data[data.index('<Object name="%s"' % obj) :]
        part = part[part.index('<Property name="%s"' % prop) :]
        part = part[: part.index("</Property>")]
        name = re.search(r'\b(?:hash|file)="([^"]*)"', part)
        name = name.group(1) if name else ""
        entry = name if name in names else content.get(name, "")
        told[obj] = (name, entry if entry in names else "")
    return told


def of_archive(path):
    with zipfile.ZipFile(path) as archive:
        return files_of(archive.namelist(), lambda name: ArchiveMembers.read(archive, name))


def of_folder(folder):
    names = []
    for at, _dirs, files in os.walk(folder):
        names += [os.path.relpath(os.path.join(at, f), folder).replace("\\", "/") for f in files]

    def read(name):
        with open(os.path.join(folder, name), "rb") as f:
            return f.read()

    return files_of(names, read)


def make(folder, ext):
    """A document opened from a file that lacks two of its files"""
    import Mesh
    import Part

    doc = FreeCAD.newDocument("Whole")
    doc.addObject("Part::Feature", "Plain").Shape = Part.makeCylinder(6, 11)
    doc.addObject("Mesh::Feature", "Net").Mesh = Mesh.createBox(7, 8, 9)
    doc.recompute()
    whole = os.path.join(folder, "whole" + ext)
    doc.saveAs(whole)
    FreeCAD.closeDocument(doc.Name)
    gone = [entry for _name, entry in of_archive(whole).values()]
    path = os.path.join(folder, "broken%s" % ext)
    with zipfile.ZipFile(path, "w") as out:
        for info, data in ArchiveMembers.members(whole):
            if info.filename not in gone:
                out.writestr(info, data)
    told = of_archive(path)
    check("%s: two files are left out" % ext,
          "" not in gone and all(name and not entry for name, entry in told.values()), told)
    # By the window: one that a script opens brings no box (register 1620)
    FreeCADGui.loadFile(path, "FreeCAD")
    doc = FreeCAD.ActiveDocument
    doc.UndoMode = 1
    return doc, {obj: name for obj, (name, _entry) in told.items()}


def saved_automatically(docs):
    """Waits for the next automatic save of each: the folder of it"""
    folders = {}
    start = time.time()
    for ext, (doc, _names) in docs.items():
        folders[ext] = os.path.join(doc.TransientDir, "fc_recovery_files")
    waiting = dict(folders)
    while waiting and time.time() - start < 100:
        pump(1)
        for ext, folder in list(waiting.items()):
            at = os.path.join(folder, "Document.xml")
            if os.path.exists(at) and os.path.getmtime(at) > start:
                del waiting[ext]
    pump(3)  # its files are written by other threads
    check("an automatic save of each", not waiting, list(waiting))
    return folders if not waiting else {}


def run():
    import Mesh
    import Part

    group = FreeCAD.ParamGet(DOCGROUP)
    group.SetInt("TransactionLog", 0)
    group.SetBool("AutoSaveEnabled", True)
    group.SetBool("AutoSaveCompressed", False)
    group.SetInt("AutoSaveTimeout", 1)
    timer = QtCore.QTimer()
    timer.timeout.connect(answer_boxes)
    timer.start(200)
    try:
        with tempfile.TemporaryDirectory(prefix="fc-lost-", ignore_cleanup_errors=True) as at:
            docs = {ext: make(at, ext) for ext in (".TStd", ".FCStd")}
            for doc, _names in docs.values():
                doc.Plain.Label = "Named anew"
            folders = saved_automatically(docs)
            check("a box names both", any("Shape of" in box and "Mesh of" in box
                                          for box in BOXES), BOXES)
            for ext, folder in folders.items():
                told = of_folder(folder)
                check("%s: the names, and no file" % ext, told
                      == {obj: (name, "") for obj, name in docs[ext][1].items()}, told)
            for doc, _names in docs.values():
                doc.openTransaction("real values")
                doc.Plain.Shape = Part.makeBox(1, 1, 1)
                doc.Net.Mesh = Mesh.createBox(1, 1, 1)
                doc.commitTransaction()
            for ext, folder in saved_automatically(docs).items():
                told = of_folder(folder)
                check("%s: real values have files" % ext,
                      all(entry for _name, entry in told.values()), told)
            for doc, _names in docs.values():
                doc.undo()
            for ext, folder in saved_automatically(docs).items():
                told = of_folder(folder)
                check("%s: undone, the names, and no file" % ext, told
                      == {obj: (name, "") for obj, name in docs[ext][1].items()}, told)
                heard = []

                def hear(_notifier, message, level, *_rest):
                    if str(level) in ("Warning", "Error"):
                        heard.append(message)

                FreeCAD.Console.AttachObserver(hear)
                back = FreeCAD.openDocument(os.path.join(folder, "Document.xml"))
                FreeCAD.Console.DetachObserver(hear)
                check("%s: read from it, both are empty" % ext,
                      back.Plain.Shape.isNull() and back.Net.Mesh.CountFacets == 0)
                for name, _entry in told.values():
                    check("%s: and %s is said to be missing" % (ext, name[:14]),
                          any(name in line for line in heard), heard)
                FreeCAD.closeDocument(back.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        for name in ("TransactionLog", "AutoSaveTimeout"):
            group.RemInt(name)
        for name in ("AutoSaveEnabled", "AutoSaveCompressed"):
            group.RemBool(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
