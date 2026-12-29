# SPDX-License-Identifier: LGPL-2.1-or-later
"""The colors of faces that cannot be read are told, and kept in the file.

Register 1341. A part with many faces, each in a color of its own, has the colors in a
file inside the document. With that damaged the part was in one color, or in made-up ones,
without a word, and the next save wrote that.

Claims, in both formats, each file with colors damaged in turn: opened in the window, a box
names the looks of the part, or the colors the file has are all there, being in it twice;
the part has its shape and is in no error; saved and opened again the box says so again,
the damaged file being there as it was; and once the part is given colors, they are saved,
and nothing is said.
"""
import os
import shutil
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": []}
MANY = 40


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
            STATE["boxes"].append(" ".join((w.text(), w.informativeText(), w.detailedText())))
            w.done(0)
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def colors(shift=0):
    return [((i + shift) % 7 / 7, i % 5 / 5, i % 3 / 3) for i in range(6 * MANY)]


def shown(doc):
    return [tuple(round(c, 2) for c in each[:3]) for each in doc.Many.ViewObject.DiffuseColor]


def rounded(values):
    return [tuple(round(c, 2) for c in each) for each in values]


def opened(path):
    STATE["boxes"] = []
    FreeCADGui.open(path)
    settle(2.0)
    return FreeCAD.ActiveDocument


def stored(path, entry):
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(entry)
    with open(path, "rb") as file:
        file.seek(info.header_offset + 26)
        lengths = file.read(4)
        start = info.header_offset + 30
        start += int.from_bytes(lengths[:2], "little") + int.from_bytes(lengths[2:], "little")
        file.seek(start)
        return start, info.CRC, info.file_size, file.read(info.compress_size)


def damaged(path, entry):
    out = os.path.join(OUT, "damaged" + os.path.splitext(path)[1])
    shutil.copyfile(path, out)
    start, _crc, _size, data = stored(path, entry)
    with open(out, "r+b") as file:
        file.seek(start)
        file.write(b"\xff" * len(data))
    return out


def of_the_format(ext):
    path = os.path.join(OUT, "whole" + ext)
    doc = FreeCAD.newDocument("Whole")
    boxes = [Part.makeBox(1, 1, 1, FreeCAD.Vector(2 * i, 0, 0)) for i in range(MANY)]
    doc.addObject("Part::Feature", "Many").Shape = Part.makeCompound(boxes)
    doc.recompute()
    settle(0.3)
    doc.Many.ViewObject.DiffuseColor = colors()
    settle(0.3)
    doc.saveAs(path)
    close_all()
    doc = opened(path)
    check(ext + ": whole, it has its colors", shown(doc) == rounded(colors()))
    check(ext + ": and no box", not STATE["boxes"], STATE["boxes"])
    close_all()
    with zipfile.ZipFile(path) as archive:
        entries = [
            each
            for each in archive.namelist()
            if any(word in each for word in ("Appearance", "DiffuseColor"))
        ]
    check(ext + ": they are in a file of their own", bool(entries), entries)
    told = 0
    for entry in entries:
        what = "%s with %s damaged" % (ext, entry)
        file = damaged(path, entry)
        doc = opened(file)
        said = [text for text in STATE["boxes"] if "Many" in text]
        whole = shown(doc) == rounded(colors())
        note("INFO %s: boxes %s, colors whole %s" % (what, STATE["boxes"], whole))
        # Told with the colors whole: another look of it is lost
        check(what + ": it is told, or nothing is lost", bool(said) or whole)
        check(what + ": the part has its shape, and no error",
              len(doc.Many.Shape.Faces) == 6 * MANY and doc.Many.isValid(),
              doc.Many.getStatusString())
        if not said:
            close_all()
            continue
        told += not whole
        again = os.path.join(OUT, "again" + ext)
        doc.saveAs(again)
        settle(0.5)
        close_all()
        with zipfile.ZipFile(again) as archive:
            names = archive.namelist()
        check(what + ": saved, the file is there as it was",
              entry in names and stored(again, entry)[1:] == stored(file, entry)[1:], names)
        doc = opened(again)
        check(what + ": opened again, it is told again",
              any("Many" in text for text in STATE["boxes"]), STATE["boxes"])
        # The part's own look, and those of its faces
        doc.Many.ViewObject.ShapeColor = (0.2, 0.4, 0.6)
        doc.Many.ViewObject.DiffuseColor = colors(3)
        settle(0.3)
        doc.save()
        settle(0.5)
        close_all()
        doc = opened(again)
        check(what + ": given colors, it has them", shown(doc) == rounded(colors(3)))
        check(what + ": and nothing is said", not STATE["boxes"], STATE["boxes"])
        close_all()
    check(ext + ": one of them at least was the only place of the colors", told > 0, told)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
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
