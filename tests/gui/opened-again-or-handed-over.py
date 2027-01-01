# SPDX-License-Identifier: LGPL-2.1-or-later
"""The user is told what a file could not give back, however they have it opened.

Register 1620. The box that names it is for who opened the file by the window; a script has
the report view. Two ways of the user's do not go by the Open command: the tree's reload of a
document that is open in part, and a file that is handed to a program that runs already.

A host links to one of two objects of another file; the length of the other object cannot be
read. Claims, for each format:
  - the host opened by a script, the other file is open in part, and there is no box;
  - a double click on that one in the tree reads it whole, and one box names the value;
  - the file handed over as a second start of the program hands it, one box names the value;
  - opened by a script after that, there is no box: neither way leaves the next open to count
    as the user's.

The file is handed over by the signal that the program's own receiver emits, in this program.
The receiver itself is not in the row: every running program of the same name listens under
one name, and the file could reach another than this.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

import ArchiveMembers

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": []}
VALUE = "\nLength of Second\n"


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


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.3)


def make(far, host):
    doc = FreeCAD.newDocument("Far")
    for name, length in (("First", 5), ("Second", 6)):
        doc.addObject("Part::Box", name).Length = length
        doc.getObject(name).Label = name
    doc.recompute()
    doc.saveAs(far)
    near = FreeCAD.newDocument("Host")
    near.addObject("App::Link", "Link").LinkedObject = doc.First
    near.recompute()
    near.saveAs(host)
    close_all()
    members = ArchiveMembers.members(far)
    with zipfile.ZipFile(far, "w") as archive:
        for info, data in members:
            if info.filename == "Document.xml":
                text = data.decode("utf-8")
                at = text.index('<Object name="Second"', text.index("<ObjectData"))
                at = text.index('<Property name="Length"', at)
                data = (text[:at] + re.sub(r'value="[^"]*"', 'valu="1"', text[at:],
                                           count=1)).encode("utf-8")
            archive.writestr(info, data)


def tree_row(label):
    """The tree that shows the document of this label, and its row there. By the model: an
    item got from Python may be gone by the next line"""
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible():
            continue
        model = tree.model()
        for i in range(model.rowCount()):
            top = model.index(i, 0)
            for row in [top] + [model.index(n, 0, top) for n in range(model.rowCount(top))]:
                if str(row.data()).split(" ")[0] == label:
                    return tree, QtCore.QPersistentModelIndex(row)
    return None, None


def one_box(name):
    text = STATE["boxes"][0] if STATE["boxes"] else ""
    check(name, len(STATE["boxes"]) == 1 and VALUE in text, STATE["boxes"])


def of_the_format(ext):
    far, host = (os.path.join(OUT, name + ext[1] + ext) for name in ("far", "host"))
    make(far, host)

    STATE["boxes"] = []
    near = FreeCAD.openDocument(host)
    settle(2)
    part = near.Link.LinkedObject.Document
    if not check(ext + ": by a script, the other file is open in part",
                 part.Partial and part.getObject("Second") is None, part.Name):
        return close_all()
    check(ext + ": and there is no box", STATE["boxes"] == [], STATE["boxes"])

    tree, row = tree_row(part.Label)
    if check(ext + ": the tree has the document", row is not None, part.Label):
        tree.scrollTo(QtCore.QModelIndex(row))
        settle(0.3)
        QtTest.QTest.mouseDClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                 tree.visualRect(QtCore.QModelIndex(row)).center())
        settle(2.5)
        whole = [doc for doc in FreeCAD.listDocuments().values()
                 if os.path.normcase(os.path.abspath(doc.FileName))
                 == os.path.normcase(os.path.abspath(far))]
        check(ext + ": a double click there reads it whole",
              len(whole) == 1 and not whole[0].Partial
              and whole[0].getObject("Second") is not None, [doc.Name for doc in whole])
        one_box(ext + ": and one box names the value that could not be read")
    close_all()

    STATE["boxes"] = []
    message = [QtCore.QByteArray(b"OpenFile:" + far.encode("utf-8"))]
    # Not QMetaObject.invokeMethod: it looks for the type by another of its names
    sent = QtWidgets.QApplication.instance().emit(
        QtCore.SIGNAL("messageReceived(QList<QByteArray>)"), message)
    settle(2.5)
    check(ext + ": a file that is handed over is opened",
          sent and len(FreeCAD.listDocuments()) == 1, (sent, list(FreeCAD.listDocuments())))
    one_box(ext + ": and one box names the value of it")
    close_all()

    STATE["boxes"] = []
    FreeCAD.openDocument(far)
    settle(2.5)
    check(ext + ": by a script after that there is no box", STATE["boxes"] == [], STATE["boxes"])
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
