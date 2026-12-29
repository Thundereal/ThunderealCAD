# SPDX-License-Identifier: LGPL-2.1-or-later
"""Opening a file again whose document is open does not take its edits away.

Register 1377. A document with a link to a file that is not there is marked as restored in
part. Opened again, it was closed without a question and read from its file, and what had
been changed in it since was gone.

A host with a box and a link into another file, which is taken away. Claims, in both
formats: the host opens; edited, and its file opened again by the window, and then by a
script, it is the same document with the edits; so it is where a document that links to
the host is opened. It still counts as changed, so closing it asks (1420). Not edited, and the other file back in its place, opening it again
finds the link.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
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


def close_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            note("INFO a box: %r" % w.text())
            w.done(0)
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def of_file(path):
    return [d for d in FreeCAD.listDocuments().values()
            if d.FileName and os.path.realpath(d.FileName) == os.path.realpath(path)]


def of_the_format(ext):
    far, host, above = (os.path.join(OUT, n + ext) for n in ("far", "host", "above"))
    away = far + ".away"
    doc = FreeCAD.newDocument("Far")
    doc.addObject("Part::Box", "Target").Length = 5
    doc.recompute()
    doc.saveAs(far)
    near = FreeCAD.newDocument("Host")
    near.addObject("Part::Box", "Mine").Length = 10
    near.addObject("App::Link", "Link").LinkedObject = doc.Target
    near.recompute()
    near.saveAs(host)
    top = FreeCAD.newDocument("Above")
    top.addObject("App::Link", "Link").LinkedObject = near.Mine
    top.recompute()
    top.saveAs(above)
    close_all()

    os.replace(far, away)
    FreeCADGui.open(host)
    settle(1.5)
    doc = of_file(host)[0]
    name = doc.Name
    check(ext + ": the host opens without its link", doc.Link.LinkedObject is None)
    doc.openTransaction("edit")
    doc.Mine.Length = 77
    doc.commitTransaction()
    doc.recompute()
    settle(0.3)
    for what, again in (
        ("by the window", lambda: FreeCADGui.open(host)),
        ("by a script", lambda: FreeCAD.openDocument(host)),
        ("by a document that links to it", lambda: FreeCADGui.open(above)),
    ):
        again()
        settle(1.2)
        docs = of_file(host)
        check("%s: opened again %s, it is the same with its edits" % (ext, what),
              len(docs) == 1 and docs[0].Name == name and docs[0].Mine.Length.Value == 77
              and docs[0].UndoCount > 0,
              [(d.Name, d.Mine.Length.Value, d.UndoCount) for d in docs])
        check("%s: opened again %s, it still counts as changed" % (ext, what),
              bool(docs) and FreeCADGui.getDocument(docs[0].Name).Modified)
        if not docs or docs[0].Mine.Length.Value != 77:
            break
    close_all()

    FreeCADGui.open(host)
    settle(1.5)
    os.replace(away, far)
    FreeCADGui.open(host)
    settle(1.5)
    docs = of_file(host)
    check(ext + ": not edited, opened again with the other file back, it has its link",
          len(docs) == 1 and docs[0].Link.LinkedObject is not None
          and docs[0].Link.LinkedObject.Length.Value == 5, docs)
    close_all()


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
