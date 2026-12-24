# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pictures a document is saved with, and one saved of the view, say no folder.

Register 987: what leaves with a document names a file, never a folder of the computer
it was saved on. The preview picture in it, thumbnails/Thumbnail.png, had the document's
full path among its texts (Thumb::URI), written only by a save with a window. A picture
of the view saved as PNG had its own full path as its Title.

  - a document saved with a preview: no text of the picture, packed or not, says the
    folder it is in, and there is no Thumb::URI;
  - one saved before, its picture still saying another computer's folder, opened and saved
    with no picture drawn anew: the text is gone, the other texts and every pixel stay;
  - a picture of the view: its Title is its name.

Every member of the saved files is looked through for the folder too, and every value the
history keeps, where the old preview is stored as well.
"""
import ctypes
import os
import shutil
import sqlite3
import struct
import time
import traceback
import zipfile
import zlib

import FreeCAD
import FreeCADGui
import ArchiveMembers
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MEMBER = "thumbnails/Thumbnail.png"
FOLDER = "zz private folder with a long name"
OLD = "/home/someone/another private folder with a long name/old.FCStd"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def texts(png):
    """{key: text} of a PNG's tEXt, zTXt and iTXt parts, read from the bytes:
    Qt packs a text longer than 40 letters."""
    out, at = {}, 8
    while at + 8 <= len(png):
        size, kind = struct.unpack(">I4s", png[at:at + 8])
        data = png[at + 8:at + 8 + size]
        at += 12 + size
        if kind not in (b"tEXt", b"zTXt", b"iTXt"):
            continue
        key, rest = data.split(b"\0", 1)
        if kind == b"zTXt":
            rest = zlib.decompress(rest[1:])
        elif kind == b"iTXt":
            packed = rest[0]
            rest = rest[2:].split(b"\0", 2)[2]
            rest = zlib.decompress(rest) if packed else rest
        out[key.decode("latin-1")] = rest.decode("utf-8", "replace")
    return out


def member(path, name=MEMBER):
    with zipfile.ZipFile(path) as z:
        if name not in z.namelist():
            return b""
    return ArchiveMembers.readFile(path, name)   # one packed with zstd too


def kept(data):
    """What a history's stored pictures say, unpacked, and every other value."""
    name = os.path.join(OUT, "history-%d.db" % time.time_ns())
    with open(name, "wb") as f:
        f.write(data)
    base = sqlite3.connect(name)
    out = []
    lib = ArchiveMembers._library()
    for enc, size, value in base.execute(
            "SELECT enc, size, data FROM entity WHERE enc IN ('raw', 'zstd')"):
        value = value if isinstance(value, bytes) else str(value).encode("utf-8")
        if enc == "zstd":
            whole = ctypes.create_string_buffer(max(size, 1))
            got = lib.ZSTD_decompress(whole, ctypes.c_size_t(size), value,
                                      ctypes.c_size_t(len(value)))
            if got != size:
                raise RuntimeError("a value of the history cannot be read")
            value = whole.raw[:size]
        if value[:4] == b"\x89PNG":
            value = "\n".join(texts(value).values()).encode("utf-8")
        out.append(value)
    base.close()
    return out


def places(path, words):
    found = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
    for name in names:
        data = member(path, name)
        if data[:4] == b"\x89PNG":
            data += "\n".join(texts(data).values()).encode("utf-8")
        elif data[:15] == b"SQLite format 3":
            data = b"\n".join(kept(data))
        found += [(name, w) for w in words if w.encode("utf-8") in data]
    return found


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        folder = os.path.join(OUT, FOLDER)
        # what an earlier run of this row left would be taken for this one's
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        doc = FreeCAD.newDocument("Picture")
        doc.SaveThumbnail = True
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        pump()
        path = os.path.join(folder, "new.FCStd")
        doc.saveAs(path)
        png = member(path)
        said = texts(png)
        check("a document is saved with its picture", len(png) > 0 and "Software" in said, sorted(said))
        check("the picture says no folder",
              "Thumb::URI" not in said and not [t for t in said.values() if FOLDER in t], said)
        check("no member of the file does", places(path, [FOLDER]) == [], places(path, [FOLDER]))

        shot = os.path.join(folder, "shot.png")
        FreeCADGui.ActiveDocument.ActiveView.saveImage(shot, 64, 64, "White", "my words")
        with open(shot, "rb") as f:
            said = texts(f.read())
        check("a picture of the view has its name as its title",
              said.get("Title") == "shot.png" and said.get("Description") == "my words", said)

        doc.SaveThumbnail = False
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        pump(10)

        # The same document as a program from before saved it elsewhere
        image = QtGui.QImage()
        image.loadFromData(png)
        image.setText("Thumb::URI", "file://" + OLD.replace(" ", "%20"))
        image.setText("Comment", "a text of its own")
        data = QtCore.QByteArray()
        buffer = QtCore.QBuffer(data)
        buffer.open(QtCore.QIODevice.WriteOnly)
        image.save(buffer, "PNG")
        old = os.path.join(folder, "old.FCStd")
        with zipfile.ZipFile(path) as a, zipfile.ZipFile(old, "w", zipfile.ZIP_DEFLATED) as b:
            for item in a.infolist():
                if item.filename != MEMBER:
                    b.writestr(item.filename, member(path, item.filename))
            b.writestr(MEMBER, bytes(data))
        check("the old file's picture says where it was",
              "someone" in texts(member(old)).get("Thumb::URI", ""), texts(member(old)))
        doc = FreeCAD.openDocument(old)
        pump()
        drawn = FreeCADGui.thumbnailRenders()
        doc.Label = "saved again"
        doc.save()
        check("no picture was drawn anew", FreeCADGui.thumbnailRenders() == drawn)
        png = member(old)
        said = texts(png)
        check("the old picture says no folder any more",
              len(png) > 0 and "Thumb::URI" not in said
              and not [t for t in said.values() if "someone" in t], said)
        check("its other texts stay", said.get("Comment") == "a text of its own", said)
        again = QtGui.QImage()
        again.loadFromData(png)
        check("and every pixel", not again.isNull() and again == image, again.size())
        check("no member of the old file says one",
              places(old, [FOLDER, "someone"]) == [], places(old, [FOLDER, "someone"]))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
