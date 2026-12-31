# SPDX-License-Identifier: LGPL-2.1-or-later
"""An open says in one box what is missing in the file or damaged.

Register 1304, 1343. An object whose stored shape was not in the document, or could not
be read, was empty after the open, and at most a line of the report view told of a file
by its hash.

A document of eight shapes and a mesh is saved in both formats, and files of it are taken
out of the archive or cut short. Claims, for each format: one box, after the window has
the document; it names the first five by property and label, and says how many more
there are; a label with markup in it is shown as it is; the report view names all of
them; the document is not marked as changed; a whole document shows no box; and two
damaged documents of which one links to the other, opened together, show one.

And (1363) an object whose properties cannot be read, and a property whose value cannot,
are named in that box too when the window opens the document, and it says that a save
writes them as they are now. Opened by a script there is no box for them, and the report
view has them. The document keeps its file.

Nor is there one for a shape that is missing or damaged, or, of a folder, for an object whose
own file cannot be read, where a script opened the document (1620): the report view names them
and the objects are in error. Opened by the window, one box names that object, and says that
the document is not saved automatically until its file is put right (1623); it does not say
that the next recompute makes it again, as it does of a shape.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import ArchiveMembers

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": []}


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
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["boxes"].append((w.windowTitle(), w.text(), w.textFormat()))
            w.done(0)
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


class Heard:
    def __enter__(self):
        self.lines = []
        FreeCAD.Console.AttachObserver(self.hear)
        return self

    def __exit__(self, *_):
        FreeCAD.Console.DetachObserver(self.hear)

    def hear(self, _notifier, message, level, *_rest):
        if str(level) in ("Warning", "Error"):
            self.lines.append(message)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def make(path, linked=None, size=1):
    import Mesh
    import Part

    doc = FreeCAD.newDocument("Whole")
    for i in range(8):
        obj = doc.addObject("Part::Feature", "Plain%d" % i)
        obj.Shape = Part.makeBox(size + i, 2, 3)
        obj.Label = "Part %d" % i if i != 1 else "<b>Bold</b> 1"
    doc.addObject("Mesh::Feature", "Net").Mesh = Mesh.createBox(7, 8, 9)
    if linked:
        doc.addObject("App::Link", "Far").LinkedObject = linked
    doc.recompute()
    doc.saveAs(path)
    name = doc.Name
    settle(0.3)
    return name


def spoiled(path, names):
    """The files of these objects gone, or cut short for every other one"""
    out = []
    for info, data in ArchiveMembers.members(path):
        base = os.path.basename(info.filename)
        which = [i for i, name in enumerate(names) if base.startswith(name + ".Shape.br")
                 or base.startswith(name + ".Mesh.")]
        if which and which[0] % 2 == 0:
            continue
        if which:
            data = data[: len(data) // 2]
        out.append((info, data))
    with zipfile.ZipFile(path, "w") as archive:
        for info, data in out:
            archive.writestr(info, data)


def of_the_format(ext):
    path = os.path.join(OUT, "one" + ext)
    make(path)
    close_all()
    STATE["boxes"] = []
    FreeCADGui.open(path)
    settle(2)
    check("%s: a whole document shows no box" % ext, STATE["boxes"] == [], STATE["boxes"])
    close_all()

    names = ["Plain%d" % i for i in range(7)] + ["Net"]
    spoiled(path, names)
    with Heard() as heard:
        FreeCADGui.open(path)
        settle(2)
    doc = FreeCAD.ActiveDocument
    boxes = STATE["boxes"]
    check("%s: one box" % ext, len(boxes) == 1, boxes)
    text = boxes[0][1] if boxes else ""
    note("INFO %s the box: %r" % (ext, boxes))
    listed = [line for line in text.split("\n") if " of " in line and line.startswith("Shape")]
    check("%s: it names the first five" % ext,
          listed == ["Shape of Part 0", "Shape of <b>Bold</b> 1", "Shape of Part 2",
                     "Shape of Part 3", "Shape of Part 4"], listed)
    check("%s: and how many more" % ext, "... and 3 more" in text, text)
    check("%s: as plain text" % ext, boxes and boxes[0][2] == QtCore.Qt.PlainText)
    check("%s: and that a recompute makes them again" % ext,
          "next recompute" in text and "a crash loses" not in text, text)
    for i, name in enumerate(names):
        label = doc.getObject(name).Label
        why = "its stored %s %s" % ("mesh" if name == "Net" else "shape",
                                    "cannot be read" if i % 2 else "is missing in the file")
        check("%s: the report view has %s" % (ext, name),
              any(label + ": " + why in line for line in heard.lines))
    check("%s: the document is not changed by it" % ext,
          not FreeCADGui.getDocument(doc.Name).Modified)
    settle(1.5)
    check("%s: and no second box" % ext, len(STATE["boxes"]) == 1, STATE["boxes"])
    close_all()

    STATE["boxes"] = []
    with Heard() as heard:
        doc = FreeCAD.openDocument(path)
        settle(2.5)
    check("%s: by a script there is no box for the shapes" % ext, STATE["boxes"] == [],
          STATE["boxes"])
    for i, name in enumerate(names):
        why = doc.getObject(name).Label + ": its stored"
        check("%s: by a script the report view has %s" % (ext, name),
              any(why in line for line in heard.lines))
        check("%s: by a script %s is in error" % (ext, name), not doc.getObject(name).isValid(),
              doc.getObject(name).getStatusString())
    close_all()

    # Of other shapes: a file that is missing is taken from an open document
    # that has the same
    far, near = os.path.join(OUT, "far" + ext), os.path.join(OUT, "near" + ext)
    linked = FreeCAD.getDocument(make(far)).getObject("Plain7")
    make(near, linked, 31)
    close_all()
    spoiled(far, ["Plain7"])  # the one the other links to: no other is read
    spoiled(near, ["Plain2"])
    STATE["boxes"] = []
    FreeCADGui.open(near)
    settle(2.5)
    text = STATE["boxes"][0][1] if STATE["boxes"] else ""
    check("%s: one box for two documents that open together" % ext,
          len(STATE["boxes"]) == 1 and "Shape of Part 7" in text and "Shape of Part 2" in text,
          STATE["boxes"])
    close_all()
    values_not_read(ext)
    STATE["boxes"] = []


def values_not_read(ext):
    path = os.path.join(OUT, "boxes" + ext)
    doc = FreeCAD.newDocument("Boxes")
    for i in range(3):
        box = doc.addObject("Part::Box", "Box%d" % i)
        box.Length = 21 + i
        box.Label = "Part %d" % i
    doc.recompute()
    doc.saveAs(path)
    close_all()
    parts = ArchiveMembers.members(path)
    with zipfile.ZipFile(path, "w") as archive:
        for info, data in parts:
            if info.filename == "Document.xml":
                text = data.decode("utf-8")
                at = text.index('<Object name="Box1"', text.index("<ObjectData"))
                text = text[:at] + re.sub(r'(<Properties[^>]*?) Count="[0-9]+"', r"\1",
                                          text[at:], count=1)
                at = text.index('<Object name="Box2"', at)
                at = text.index('<Property name="Length"', at)
                text = text[:at] + re.sub(r'value="[^"]*"', 'valu="1"', text[at:], count=1)
                data = text.encode("utf-8")
            archive.writestr(info, data)
    STATE["boxes"] = []
    with Heard() as heard:
        FreeCADGui.open(path)
        settle(2)
    note("INFO %s values not read: %r" % (ext, STATE["boxes"]))
    text = STATE["boxes"][0][1] if STATE["boxes"] else ""
    check("%s: one box names the object and the value that could not be read" % ext,
          len(STATE["boxes"]) == 1 and "\nBox1\n" in text and "\nLength of Part 2\n" in text,
          STATE["boxes"])
    check("%s: and says that a save writes what there is" % ext,
          "saved as it is now" in text and "Keep a copy" in text, text)
    doc = FreeCAD.ActiveDocument
    check("%s: the document keeps its file" % ext, bool(doc.FileName), doc.FileName)
    check("%s: the rest is read" % ext, doc.Box0.Length.Value == 21, doc.Box0.Length)
    check("%s: the report view has both" % ext, any("Box1" in line for line in heard.lines)
          and any("Box2.Length" in line for line in heard.lines), heard.lines)
    close_all()
    STATE["boxes"] = []
    FreeCAD.openDocument(path)
    settle(2)
    check("%s: opened by a script there is no box" % ext, STATE["boxes"] == [], STATE["boxes"])
    close_all()


def own_file_not_read():
    path = os.path.join(OUT, "folder")
    os.makedirs(path)
    doc = FreeCAD.newDocument("Folder")
    for i in range(2):
        doc.addObject("Part::Box", "Box%d" % i).Length = 21 + i
    doc.recompute()
    doc.saveAs(path)
    close_all()
    file = os.path.join(path, "Box1.xml")
    with open(file, "rb") as had:
        text = had.read()
    at = text.rindex(b"</Property>")
    with open(file, "wb") as out:
        out.write(text[:at] + text[at + len(b"</Property>"):])
    for how in ("window", "script"):
        STATE["boxes"] = []
        with Heard() as heard:
            if how == "window":
                FreeCADGui.loadFile(path, "FreeCAD")
            else:
                FreeCAD.openDocument(path)
            settle(2.5)
        doc = FreeCAD.ActiveDocument
        note("INFO folder by the %s: %r" % (how, STATE["boxes"]))
        if how == "window":
            check("folder: one box names the object",
                  len(STATE["boxes"]) == 1 and "\nBox1\n" in STATE["boxes"][0][1],
                  STATE["boxes"])
            text = STATE["boxes"][0][1] if STATE["boxes"] else ""
            check("folder: and says that a crash loses what is not saved",
                  "a crash loses" in text and "not saved automatically" in text, text)
            check("folder: and not that a recompute makes it again",
                  "next recompute" not in text, text)
        else:
            check("folder: by a script there is no box", STATE["boxes"] == [], STATE["boxes"])
        check("folder by the %s: the report view has its file" % how,
              any("'Box1.xml' cannot be read" in line for line in heard.lines), heard.lines)
        check("folder by the %s: it is in error, and the other is not" % how,
              not doc.Box1.isValid() and doc.Box0.isValid(),
              (doc.Box1.getStatusString(), doc.Box0.getStatusString()))
        close_all()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        close_boxes()
        for ext in (".TStd", ".FCStd"):
            of_the_format(ext)
        own_file_not_read()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        STATE["done"] = True
        close_all()
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
