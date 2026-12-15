# SPDX-License-Identifier: LGPL-2.1-or-later
"""Opening a document whose Document.xml is cut short says so in a box, and the
application goes on.

Register 495. A document file cut short -- a disk that filled, a save that was killed --
took the application down on open. Now the open fails with an error that names the file
and says it is incomplete or damaged.

A document saved, a copy of it with its Document.xml cut inside an object's properties,
the copy opened as File > Open opens a file. Claims: a box says the file is incomplete or
damaged and names it; after the box, the application is still running, and no document
is left open but the one that was.

A copy with its GuiDocument.xml cut short instead, read by the same XML reader: the
application goes on, and the document opens with its objects (what it holds is whole;
only how it was shown is lost).
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "box": None}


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


def answer_box():
    """the box the open shows: its text kept, then closed"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["box"] = w.text() + " " + w.informativeText()
            w.done(0)
            return
    if STATE["box"] is None:
        QtCore.QTimer.singleShot(200, answer_box)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        src = FreeCAD.newDocument("Whole")
        box = src.addObject("Part::Box", "Box")
        cyl = src.addObject("Part::Cylinder", "Cylinder")
        cut = src.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, cyl
        src.recompute()
        whole = os.path.join(OUT, "whole.FCStd")
        src.saveAs(whole)
        FreeCAD.closeDocument(src.Name)
        settle(0.5)
        damaged = os.path.join(OUT, "damaged.FCStd")
        with zipfile.ZipFile(whole) as zin, zipfile.ZipFile(damaged, "w") as zout:
            for info in zin.infolist():
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    continue
                data = zin.read(info.filename)
                if info.filename == "Document.xml":
                    data = data[: data.find(b"<Part ElementMap") + 200]
                zout.writestr(info.filename, data)
        # a document with something in it: an empty, untouched one is closed by an
        # open as a matter of course
        host = FreeCAD.newDocument("Host")
        host.addObject("Part::Box", "Kept")
        host.recompute()
        host_name = host.Name
        settle(0.5)
        QtCore.QTimer.singleShot(300, answer_box)
        FreeCADGui.open(damaged)
        settle(1.5)
        text = STATE["box"]
        note("INFO the box said: %r" % text)
        check("a box says the file is incomplete or damaged and names it",
              text is not None and "incomplete or damaged" in text and "damaged.FCStd" in text,
              text)
        left = sorted(FreeCAD.listDocuments())
        check("the application goes on; no document left open but the one that was",
              left == [host_name], left)

        gui_cut = os.path.join(OUT, "guicut.FCStd")
        with zipfile.ZipFile(whole) as zin, zipfile.ZipFile(gui_cut, "w") as zout:
            for info in zin.infolist():
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    continue
                data = zin.read(info.filename)
                if info.filename == "GuiDocument.xml":
                    data = data[: len(data) // 2]
                zout.writestr(info.filename, data)
        STATE["box"] = None
        QtCore.QTimer.singleShot(300, answer_box)
        FreeCADGui.open(gui_cut)
        settle(2)
        opened = [d for d in FreeCAD.listDocuments().values()
                  if d.FileName and os.path.basename(d.FileName) == "guicut.FCStd"]
        note("INFO GuiDocument.xml cut: box %r, documents %s"
             % (STATE["box"], sorted(FreeCAD.listDocuments())))
        check("GuiDocument.xml cut short: the application goes on, the document opens with "
              "its objects", opened and opened[0].getObject("Cut") is not None,
              sorted(FreeCAD.listDocuments()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
