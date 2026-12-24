# SPDX-License-Identifier: LGPL-2.1-or-later
"""No way a picture of the view is saved leaves a folder's name in it.

Register 1009. The "Title" of a PNG was the full path it was saved to, the home
folder in it, in a compressed text part. That a picture saved with a comment has
its name as its title is saved-picture-says-no-folder.py's (987); here are the
other ways:
  - saveImage() without a comment, with an empty one and with "$MIBA", under a
    name with a space and letters of another script, and by a relative path;
  - the same as JPEG, whose comment holds what a PNG has in its texts;
  - BMP, TIFF and WebP, where this Qt writes them;
  - "Save picture", by its dialog;
  - saveRenderDump(), with the JSON it writes beside the picture.
A picture is saved into a folder with a telling name, where its document is too.
Its texts are read unpacked, and the file is searched as it is. The texts that
say who made it, when, and the comment are there.
"""

import os
import shutil
import struct
import time
import traceback
import zlib

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TELLING = "Telling-Folder-Xq7"
FOLDER = os.path.join(OUT, TELLING)
counts = {"pass": 0, "fail": 0}
other = []  # what the file dialog is to be answered with


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def png_texts(data):
    """The text parts of a PNG, unpacked."""
    texts, at = {}, 8
    while at + 8 <= len(data):
        (size,) = struct.unpack(">I", data[at : at + 4])
        kind, body = data[at + 4 : at + 8], data[at + 8 : at + 8 + size]
        at += size + 12
        if kind not in (b"tEXt", b"zTXt", b"iTXt"):
            continue
        key, _, rest = body.partition(b"\0")
        if kind == b"zTXt":
            rest = zlib.decompress(rest[1:])
        elif kind == b"iTXt":
            packed = rest[0]
            rest = rest[2:].split(b"\0", 2)[2]
            rest = zlib.decompress(rest) if packed else rest
        texts[key.decode("latin-1")] = rest.decode("utf-8", "replace")
    return texts


def jpeg_comments(data):
    comments, at = [], 2
    while at + 4 <= len(data) and data[at] == 0xFF and data[at + 1] != 0xDA:
        (size,) = struct.unpack(">H", data[at + 2 : at + 4])
        if data[at + 1] == 0xFE:
            comments.append(data[at + 4 : at + 2 + size].decode("utf-8", "replace"))
        at += size + 2
    return comments


def look(what, name, title=None, comment=None):
    """The picture `name` in the folder: no folder's name in it, its texts."""
    path = os.path.join(FOLDER, name)
    if not check(what + ": the picture is there", os.path.isfile(path), name):
        return
    with open(path, "rb") as f:
        data = f.read()
    texts = {}
    if data.startswith(b"\x89PNG"):
        texts = png_texts(data)
    elif data.startswith(b"\xff\xd8"):
        texts = {"comment %d" % i: c for i, c in enumerate(jpeg_comments(data))}
        # Qt's own may come beside ours
        texts["Description"] = "\n".join(texts.values())
    named = {k: v for k, v in texts.items() if TELLING in v or os.path.dirname(OUT) in v}
    check(what + ": no text of it names a folder", not named, named)
    check(what + ": nor does the file as it is", TELLING.encode() not in data)
    if title is not None:
        check(what + ": its title is its name", texts.get("Title") == title, texts.get("Title"))
        there = [k for k in ("Author", "Creation Time", "Software") if texts.get(k)]
        check(what + ": who made it and when is there", len(there) == 3, there)
    if comment is not None:
        check(
            what + ": the comment is there",
            comment in texts.get("Description", ""),
            texts.get("Description", "")[:80],
        )


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    """Gives the picture's file dialog the name wanted, else closes a dialog."""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if other:
            box.selectNameFilter([f for f in box.nameFilters() if "*.png" in f.lower()][0])
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(other.pop())
            box.accept()
        else:
            box.reject()
    elif isinstance(box, QtWidgets.QMessageBox):
        note("dialog: " + box.text())
        box.close()


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    dialog = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    dialog.SetBool("DontUseNativeDialog", True)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetString("OffscreenImageFormat", "PNG")
    try:
        shutil.rmtree(FOLDER, ignore_errors=True)
        os.makedirs(FOLDER)
        doc = FreeCAD.newDocument("Picture")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        # the document is in the folder too: no text is to name it from there
        doc.saveAs(os.path.join(FOLDER, "part.FCStd"))
        view = FreeCADGui.activeDocument().activeView()
        view.fitAll()

        def save(name, *comment):
            view.saveImage(os.path.join(FOLDER, name), 160, 120, "White", *comment)

        made_by = "Screenshot created by"
        for kind in ("png", "jpg"):
            title = "%s." + kind if kind == "png" else None
            for name, given, wanted in (
                ("plain", (), "<MIBA"),
                ("miba", ("$MIBA",), "<MIBA"),
                ("none", ("",), made_by),
                ("given", ("a comment of the user's",), "a comment of the user's"),
            ):
                if kind == "png" and name == "given":
                    continue  # 987's row
                save(name + "." + kind, *given)
                look(
                    "saveImage(), %s, %s" % (kind, name),
                    name + "." + kind,
                    title and title % name,
                    wanted,
                )
        # a name with a space and letters of another script; one relative to
        # the current folder
        save("ein Bild \u00e4\u4e2d.png")
        look("another script's name", "ein Bild \u00e4\u4e2d.png", "ein Bild \u00e4\u4e2d.png")
        here = os.getcwd()
        os.chdir(OUT)
        try:
            view.saveImage(TELLING + "/relative.png", 160, 120, "White")
        finally:
            os.chdir(here)
        look("a relative path", "relative.png", "relative.png")
        for kind in ("bmp", "tiff", "webp"):
            try:
                save("plain." + kind)
            except Exception as e:  # not every Qt writes each
                note("no %s: %s" % (kind, e))
                continue
            if os.path.isfile(os.path.join(FOLDER, "plain." + kind)):
                look("saveImage(), " + kind, "plain." + kind)

        settle(1.0)
        timer.start(100)
        other.append(os.path.join(FOLDER, "dialog.png"))
        FreeCADGui.runCommand("Std_ViewScreenShot")
        settle(1.0)
        timer.stop()
        check("Save picture: its dialog came", not other, other)
        look("Save picture", "dialog.png", "dialog.png")

        for source in ("renderer", "framebuffer"):
            try:
                view.saveRenderDump(os.path.join(FOLDER, source + ".png"), source=source)
            except Exception as e:
                note("no dump of the %s: %s" % (source, e))
                continue
            look("saveRenderDump(), " + source, source + ".png")
        for name in sorted(os.listdir(FOLDER)):
            if name.endswith(".json"):
                with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
                    check(
                        "the JSON beside a dump names no folder: " + name, TELLING not in f.read()
                    )
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
