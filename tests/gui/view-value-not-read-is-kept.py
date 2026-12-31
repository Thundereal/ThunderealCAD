# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view's value that could not be read is not written over by what shows instead.

Register 1587. A property of a view whose reading threw showed its type's own value, and the
next save wrote that over what the file had.

A box and a cylinder, the box with a line width of its own, saved in a file and in a folder;
the width damaged in it so that its reader throws. Opened with the views read at once and
after the open, in slices. Claims: what follows it in the record is read; saved after an
edit, of the view and of the object, the width stands there as it was found; that repaired,
it is read; given a value, that one is saved, and the damaged text is gone. One that was lost
before the file was saved, which says so, is told by each save, once and by name, until it is
given a value.
"""
import os
import re
import time
import traceback
import zipfile

import ArchiveMembers
import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
RIGHT = '<Float value="7"/>'
WRONG = '<Float valeu="7"/>'
STATE = {"done": False}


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
    """The box that says what could not be read"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            note("INFO a box: %r" % w.text())
            w.done(0)
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, sweep)


def text(path):
    if os.path.isdir(path):
        with open(os.path.join(path, "Box.Gui.xml"), encoding="utf-8", newline="") as file:
            return file.read()
    with zipfile.ZipFile(path) as archive:
        return ArchiveMembers.read(archive, "GuiDocument.xml").decode("utf-8")


def write(path, new):
    if os.path.isdir(path):
        with open(os.path.join(path, "Box.Gui.xml"), "w", encoding="utf-8", newline="") as file:
            file.write(new)
        return
    entries = list(ArchiveMembers.members(path))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for info, data in entries:
            archive.writestr(info.filename,
                             new.encode("utf-8") if info.filename == "GuiDocument.xml" else data)


def opened(path):
    doc = FreeCAD.openDocument(path)
    end = time.time() + 60
    while doc.Loading and time.time() < end:
        settle(0.1)
    settle(0.5)
    return doc


def closed(doc):
    FreeCAD.closeDocument(doc.Name)
    settle(0.2)


def saved(path):
    doc = FreeCAD.newDocument("Views")
    box = doc.addObject("Part::Box", "Box")
    doc.addObject("Part::Cylinder", "Cylinder")
    doc.recompute()
    box.ViewObject.LineWidth = 7
    box.ViewObject.PointSize = 9
    if not path.endswith(".TStd"):
        os.makedirs(path)
    doc.saveAs(path)
    closed(doc)


def left(save):
    """What a save says it was done without"""
    lines = []

    def hear(_who, message, level, *_rest):
        if str(level) == "Warning" and "was saved without" in message:
            lines.append(message.strip())

    FreeCAD.Console.AttachObserver(hear)
    try:
        save()
    finally:
        FreeCAD.Console.DetachObserver(hear)
    return lines


def lost(label, path):
    saved(path)
    now, count = re.subn(r'(<Property name="LineWidth" [^>]*)>', r'\1 unread="1">', text(path),
                         count=1)
    if not check(label + ": the width is marked", count == 1):
        return
    write(path, now)
    doc = opened(path)
    doc.Box.ViewObject.PointSize = 5
    lines = left(doc.save)
    check(label + ": a save says that it is without it, once",
          len(lines) == 1 and "Box.LineWidth" in lines[0], lines)
    doc.Box.ViewObject.LineWidth = 3
    lines = left(doc.save)
    check(label + ": given a value, it says nothing", not lines, lines)
    closed(doc)


def one(label, path):
    saved(path)
    whole = text(path)
    if not check(label + ": the width stands in the file once", whole.count(RIGHT) == 1,
                 whole.count(RIGHT)):
        return
    write(path, whole.replace(RIGHT, WRONG))
    doc = opened(path)
    check(label + ": what follows it is read", doc.Box.ViewObject.PointSize == 9,
          doc.Box.ViewObject.PointSize)
    doc.Box.Length = 20
    doc.recompute()
    doc.Box.ViewObject.PointSize = 5
    doc.save()
    closed(doc)
    now = text(path)
    if not check(label + ": saved, it stands there as it was found", now.count(WRONG) == 1,
                 now[now.find('name="LineWidth"'):][:200]):
        return
    write(path, now.replace(WRONG, RIGHT))
    doc = opened(path)
    check(label + ": repaired, it is read, and the edit too",
          (doc.Box.ViewObject.LineWidth, doc.Box.ViewObject.PointSize) == (7, 5),
          (doc.Box.ViewObject.LineWidth, doc.Box.ViewObject.PointSize))
    closed(doc)
    write(path, now)
    doc = opened(path)
    doc.Box.ViewObject.LineWidth = 3
    doc.save()
    closed(doc)
    check(label + ": given a value, that is saved", WRONG not in text(path))
    doc = opened(path)
    check(label + ": and read", doc.Box.ViewObject.LineWidth == 3, doc.Box.ViewObject.LineWidth)
    closed(doc)


def run():
    try:
        document = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        document.SetInt("AutoSaveTimeout", 0)
        document.SetBool("WarnRecomputeOnRestore", False)
        sweep()
        for progressive in (True, False):
            RENDER.SetBool("ProgressiveLoad", progressive)
            for form in ("file", "folder"):
                label = "%s, %s" % (form, "in slices" if progressive else "at once")
                name = "views%d" % progressive + (".TStd" if form == "file" else "")
                one(label, os.path.join(OUT, name))
                lost(label, os.path.join(OUT, "lost-" + name))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
