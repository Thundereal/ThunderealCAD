# SPDX-License-Identifier: LGPL-2.1-or-later
"""STEPZ is unpacked and packed in a folder of its own, not under a name anybody
can tell beforehand (register 1412, GHSA-78hj-4hh8-w6f9).

An import wrote the STEP file to the temporary folder under the name of the file
imported, and an export did the same: what was there under that name was written
over, or, where it was a link, the file it led to; and it was taken away after.

A folder made for the test stands for the temporary one:
  - with a file of somebody's under that name, and with a link to one, an import
    and an export leave both as they are;
  - the shape goes out and comes in again;
  - nothing of the import or the export is left there.
"""
import os
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MARK = "somebody's own text"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def text_of(path):
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read(200).decode("latin-1")


def links_here(folder):
    """whether this account may make a link: not every one on Windows"""
    try:
        os.symlink(os.path.join(folder, "nothing"), os.path.join(folder, "try"))
    except OSError:
        return False
    os.remove(os.path.join(folder, "try"))
    return True


def volume(doc):
    return sum(o.Shape.Volume for o in doc.Objects if hasattr(o, "Shape")
               and not o.Shape.isNull() and not o.InList)


def go(kind, temp):
    """an export and an import of brick.stpZ with brick.stp there already"""
    import stepZ

    there = os.path.join(temp, "brick.stp")
    mine = os.path.join(OUT, "mine-%s.txt" % kind)
    if kind != "none":
        with open(mine if kind == "link" else there, "w", encoding="ascii") as f:
            f.write(MARK)
    if kind == "link":
        os.symlink(mine, there)
    was = sorted(os.listdir(temp))
    guarded = mine if kind == "link" else there

    doc = FreeCAD.newDocument("Brick")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    out = os.path.join(OUT, "out-%s" % kind)
    os.makedirs(out)
    file = os.path.join(out, "brick.stpZ")
    stepZ.export([box], file)
    settle()
    tag = {"none": "nothing there: ", "file": "a file there: ", "link": "a link there: "}[kind]
    check(tag + "the export is written", os.path.isfile(file) and os.path.getsize(file) > 200)
    if kind != "none":
        check(tag + "the export leaves it as it is",
              text_of(guarded) == MARK and os.path.lexists(there), text_of(guarded))
        # as it was, for the import
        if not os.path.lexists(there):
            os.symlink(mine, there) if kind == "link" else None
        with open(guarded, "w", encoding="ascii") as f:
            f.write(MARK)
    FreeCAD.closeDocument(doc.Name)

    before = set(FreeCAD.listDocuments())
    stepZ.open(file)
    settle(1.0)
    new = [d for n, d in FreeCAD.listDocuments().items() if n not in before]
    got = volume(new[0]) if len(new) == 1 else None
    check(tag + "the shape comes in", got is not None and abs(got - 1000.0) < 0.01, got)
    if kind != "none":
        check(tag + "the import leaves it as it is",
              text_of(guarded) == MARK and os.path.lexists(there), text_of(guarded))
    check(tag + "nothing is left in the temporary folder", sorted(os.listdir(temp)) == was,
          (was, sorted(os.listdir(temp))))
    for d in new:
        FreeCAD.closeDocument(d.Name)


def run():
    had = tempfile.tempdir
    try:
        for kind in ("none", "file", "link"):
            temp = os.path.join(OUT, "temp-" + kind)
            os.makedirs(temp)
            if kind == "link" and not links_here(temp):
                note("SKIP a link there: no link can be made here")
                continue
            tempfile.tempdir = temp
            go(kind, temp)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        tempfile.tempdir = had
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
