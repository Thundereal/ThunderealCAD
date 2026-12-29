# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document open in part is not saved, and whoever tries is told.

Register 1395. A document read in part, for the links to it, cannot be saved: a file of
it would be without the objects that were not read. Its save said so in the report view
and counted as done, and it was closed with its changes and no question.

A host with a link into a file with two objects, of which one is read. Claims: not
changed, nothing is asked as all is closed. Changed: Save, Save All, Save As and Save a
Copy say it in a box, and no file is written; Close All asks, and Cancel leaves all open.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": [], "answer": QtWidgets.QMessageBox.Cancel}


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
            # Not the word that the host of the .FCStd was written as a .TStd
            if not w.text().startswith("<b>Saved as "):
                STATE["boxes"].append(w.text())
            w.done(int(STATE["answer"]))
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def asked(name, what, texts=1):
    """What the boxes say that come of `what`"""
    STATE["boxes"] = []
    what()
    settle(0.8)
    check(name, len(STATE["boxes"]) == texts
          and all("open in part" in text and "Part" in text for text in STATE["boxes"]),
          STATE["boxes"])


def of_the_format(ext):
    # Names of its own: Save All writes the host of the .FCStd as a .TStd
    far, host = (os.path.join(OUT, n + ext[1] + ext) for n in ("far", "host"))
    doc = FreeCAD.newDocument("Far")
    doc.addObject("Part::Box", "Target").Length = 5
    doc.addObject("Part::Box", "Other")
    doc.recompute()
    doc.saveAs(far)
    near = FreeCAD.newDocument("Host")
    near.addObject("App::Link", "Link").LinkedObject = doc.Target
    near.recompute()
    near.saveAs(host)
    close_all()

    FreeCADGui.open(host)
    settle(1.5)
    near = FreeCAD.ActiveDocument
    part = near.Link.LinkedObject.Document
    check(ext + ": the other file is open in part",
          part.Partial and [o.Name for o in part.Objects] == ["Target"], part.Label)
    # The host of an .FCStd counts as changed once what it links to is drawn,
    # which is another matter than the one that is open in part
    check(ext + ": it is not changed", not FreeCADGui.getDocument(part.Name).Modified)
    if FreeCADGui.getDocument(near.Name).Modified:
        near.save()
        settle(0.3)
    asked(ext + ": not changed, all is closed with no question",
          lambda: FreeCADGui.runCommand("Std_CloseAllWindows"), 0)
    check(ext + ": and is closed", not FreeCAD.listDocuments(), list(FreeCAD.listDocuments()))
    close_all()

    FreeCADGui.open(host)
    settle(1.5)
    near = FreeCAD.ActiveDocument
    part = near.Link.LinkedObject.Document
    part.Label = "Part"
    part.Target.Length = 7
    settle(0.5)
    with open(far, "rb") as file:
        was = file.read()
    files = sorted(os.listdir(OUT))
    asked(ext + ": Save says it", lambda: FreeCADGui.getDocument(part.Name).save())
    asked(ext + ": so does Save As", lambda: FreeCADGui.getDocument(part.Name).saveAs())
    asked(ext + ": and Save All", lambda: FreeCADGui.runCommand("Std_SaveAll"))
    with open(far, "rb") as file:
        check(ext + ": the file is as it was", file.read() == was)
    new = [name for name in sorted(os.listdir(OUT)) if name not in files]
    check(ext + ": and no other is written", not [n for n in new if n.startswith("far")], new)
    asked(ext + ": Close All asks", lambda: FreeCADGui.runCommand("Std_CloseAllWindows"))
    check(ext + ": cancelled, both are open", len(FreeCAD.listDocuments()) == 2
          and part.Target.Length.Value == 7, list(FreeCAD.listDocuments()))
    STATE["answer"] = QtWidgets.QMessageBox.Discard
    asked(ext + ": asked again", lambda: FreeCADGui.runCommand("Std_CloseAllWindows"))
    check(ext + ": discarded, both are closed", not FreeCAD.listDocuments(),
          list(FreeCAD.listDocuments()))
    STATE["answer"] = QtWidgets.QMessageBox.Cancel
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
