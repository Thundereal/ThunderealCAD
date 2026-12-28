# SPDX-License-Identifier: LGPL-2.1-or-later
"""A damaged entry of a document costs what is in it, the view's entries too.

Register 1342. One entry that could not be unpacked stopped the open of the whole document,
and a damaged thumbnail kept the application reading it for ever. DamagedEntryTest of the
Part tests damages each of the application's; here those the window writes are among them:
the colours of faces, the thumbnail, and GuiDocument.xml.

Claims, for each entry damaged in turn, in both formats: the document opens; every
object has its shape or mesh, but for the entry's own; every object's view has its
colours, but for the entry's own, and with GuiDocument.xml damaged (what is left of the
looks then is noted, not claimed). With Document.xml damaged the open is refused in a
box, nothing of it is left open, the file is as it was, and the application goes on.
"""
import os
import shutil
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": []}
HEARD = []
FACES = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 1.0, 0.0), (0.0, 1.0, 1.0)]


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
            STATE["boxes"].append(w.text())
            w.done(0)
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def hear(_notifier, message, level, *_rest):
    if str(level) == "Error":
        HEARD.append(message)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)


def make(path):
    import Mesh

    doc = FreeCAD.newDocument("Whole")
    for i, name in enumerate(("First", "Second")):
        box = doc.addObject("Part::Box", name)
        box.Length = 10 + i
    doc.addObject("Mesh::Feature", "Net").Mesh = Mesh.createBox(7, 8, 9)
    doc.recompute()
    settle(0.3)
    doc.First.ViewObject.DiffuseColor = FACES + [(0.5, 0.5, 0.5)]
    doc.Second.ViewObject.DiffuseColor = [(0.5, 0.5, 0.5)] + FACES
    settle(0.3)
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def values(doc):
    told = {}
    for name in ("First", "Second"):
        obj = doc.getObject(name)
        told[name + ".Shape"] = 0 if obj.Shape.isNull() else round(obj.Shape.Volume, 3)
        told[name + ".Colors"] = [
            tuple(round(c, 2) for c in each[:3]) for each in obj.ViewObject.DiffuseColor
        ]
    told["Net.Mesh"] = getattr(doc.Net.Mesh, "CountFacets", 0)
    return told


def damaged(path, entry, header=False):
    out = os.path.join(OUT, "damaged" + os.path.splitext(path)[1])
    shutil.copyfile(path, out)
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(entry)
    with open(out, "r+b") as file:
        if header:
            file.seek(info.header_offset)
            file.write(b"\0\0\0\0")
            return out
        file.seek(info.header_offset + 26)
        lengths = file.read(4)
        start = info.header_offset + 30
        start += int.from_bytes(lengths[:2], "little") + int.from_bytes(lengths[2:], "little")
        file.seek(start)
        file.write(b"\xff" * info.compress_size)
    return out


def of_the_format(ext):
    path = os.path.join(OUT, "whole" + ext)
    make(path)
    doc = FreeCAD.openDocument(path)
    settle(0.5)
    had = values(doc)
    close_all()
    check("%s: whole, it has its values" % ext, had["Net.Mesh"] == 12
          and had["First.Colors"][0] == FACES[0] and had["Second.Colors"][1] == FACES[0], had)
    with zipfile.ZipFile(path) as archive:
        entries = [each.filename for each in archive.infolist()]
    note("INFO %s entries: %s" % (ext, entries))
    check("%s: a thumbnail and the window's part are among them" % ext,
          "GuiDocument.xml" in entries and any("humbnail" in e for e in entries), entries)
    for entry in entries:
        if entry in ("README.txt", "Document.xml"):
            continue
        what = "%s with %s damaged" % (ext, entry)
        HEARD.clear()
        try:
            doc = FreeCAD.openDocument(damaged(path, entry))
        except Exception as error:
            check(what + ": it opens", False, error)
            close_all()
            continue
        settle(0.4)
        now = values(doc)
        other = sorted(key for key in had if now[key] != had[key])
        if entry == "GuiDocument.xml":
            note("INFO %s: other than it was: %s; boxes %s" % (what, other, STATE["boxes"]))
            other = [key for key in other if not key.endswith(".Colors")]
            lost = "The colours and the view settings of document '%s' could not be read"
            check(what + ": the report view says what is lost",
                  any(lost % doc.Label in line for line in HEARD), HEARD)
        base = os.path.basename(entry)
        own = [key for key in other if base.startswith(key.split(".")[0] + ".")]
        check(what + ": it opens, and nothing else is other than it was",
              other == own and len(own) <= 1, other)
        close_all()
        settle(0.2)
    # The document itself: refused, and the application goes on
    for header in (False, True):
        what = "%s with the document itself damaged%s" % (ext, " at its header" if header else "")
        host = FreeCAD.newDocument("Host")
        host.addObject("Part::Box", "Kept")
        host.recompute()
        file = damaged(path, "Document.xml", header)
        with open(file, "rb") as data:
            was = data.read()
        STATE["boxes"] = []
        FreeCADGui.open(file)
        settle(1)
        check(what + ": a box says so", any("damaged" in text for text in STATE["boxes"]),
              STATE["boxes"])
        check(what + ": nothing of it is open", list(FreeCAD.listDocuments()) == [host.Name],
              list(FreeCAD.listDocuments()))
        with open(file, "rb") as data:
            check(what + ": the file is as it was", data.read() == was)
        close_all()
        settle(0.3)
        check(what + ": the application goes on", make_after(), "a document made after it")


def make_after():
    doc = FreeCAD.newDocument("After")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(0.3)
    good = box.isValid() and FreeCADGui.getDocument(doc.Name).ActiveView is not None
    close_all()
    return good


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
            "SaveThumbnail", True)
        close_boxes()
        FreeCAD.Console.AttachObserver(hear)
        for ext in (".TStd", ".FCStd"):
            of_the_format(ext)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        STATE["done"] = True
        FreeCAD.Console.DetachObserver(hear)
        close_all()
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
