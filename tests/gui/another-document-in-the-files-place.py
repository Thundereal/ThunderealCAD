# SPDX-License-Identifier: LGPL-2.1-or-later
"""The file of an open document is replaced by a wholly different document (register 1059).

Claims:
  - while idle, the status bar and the log panel say that the file is another document by now
    and to save under another name, not that its changes will be merged;
  - said first as a save of this document, it is said again when the file becomes another;
  - Save shows its box with that reason and the offer of another name, which Yes opens the file
    dialog for; no merge is opened, the file there is as it was, the document still modified;
  - File > Revert says why it cannot, asks nothing, and leaves the document as it is;
  - saved under another name, the document is not modified and the notice is gone.
"""
import os
import shutil
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROOT = os.path.join(OUT, "strangerroot")
BOXES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=0):
    t = QtCore.QElapsedTimer()
    t.start()
    while True:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        if t.elapsed() >= ms:
            break


def boxes():
    # Any box that comes: its words kept, Yes where that is asked
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        BOXES.append(w.text() + " " + w.informativeText())
        yes = w.button(QtWidgets.QMessageBox.Yes)
        if yes:
            yes.click()
        else:
            w.accept()
    elif w is not None:
        BOXES.append("dialog " + w.metaObject().className() + " " + w.objectName())
        w.close()
    QtCore.QTimer.singleShot(150, boxes)


def panel():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return w
    return None


def labels(widget):
    return " ".join(l.text() for l in widget.findChildren(QtWidgets.QLabel)) if widget else ""


def bar_says(words, most=9000):
    said = ""
    t = QtCore.QElapsedTimer()
    t.start()
    while t.elapsed() < most:
        settle(200)
        said = labels(FreeCADGui.getMainWindow().statusBar())
        if words in said:
            break
    return said


def edit(doc, name, fn):
    doc.openTransaction(name)
    fn(doc)
    doc.recompute()
    doc.commitTransaction()


def made(name, kind):
    path = os.path.join(ROOT, name + ".TStd")
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    doc.SaveSchemaVersion = 5
    edit(doc, "create", lambda d: d.addObject(kind, "Thing"))
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    return path


def content(path):
    with open(path, "rb") as f:
        return f.read()


def run():
    p = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
    mode = p.GetInt("TransactionLog", 2)
    boxes()
    try:
        p.SetInt("TransactionLog", 2)
        shutil.rmtree(ROOT, True)
        os.makedirs(ROOT)
        stranger = made("Stranger", "Part::Sphere")
        path = made("Mine", "Part::Box")
        later = os.path.join(ROOT, "later.TStd")
        doc = FreeCAD.openDocument(path)
        doc.UndoMode = 1
        FreeCAD.setActiveDocument(doc.Name)
        edit(doc, "wider", lambda d: setattr(d.Thing, "Width", 12))
        doc.saveCopy(later)
        gdoc = FreeCADGui.getDocument(doc.Name)
        dock = panel()
        settle(500)

        # A later state of this document in the file, as another process saves it
        shutil.copyfile(later, path)
        said = bar_says("another process")
        check("precondition: a later save of this document is said as that",
              "another process" in said and "different document" not in said, said)
        shutil.copyfile(stranger, path)
        said = bar_says("different document")
        check("replaced by a different document, the status bar says so, and what to do",
              "different document" in said and "under another name" in said, said)
        settle(300)
        text = labels(dock)
        check("and so does the log panel, with no word of a merge",
              "different document" in text and "merged at the next save" not in text, text)

        edit(doc, "ours", lambda d: setattr(d.Thing, "Length", 20))
        before = content(path)
        del BOXES[:]
        try:
            gdoc.save()
        except Exception as e:
            note("INFO save raised %s" % e)
        settle(1500)
        check("Save says the reason and offers another name; Yes opens the file dialog",
              len(BOXES) == 2 and "different document" in BOXES[0]
              and "with a different name?" in BOXES[0] and "FileDialog" in BOXES[1], BOXES)
        check("... no side to pick, no merge waiting",
              not any("side" in b or "Merge" in b for b in BOXES)
              and doc.getLastSavePull()["pending"] == "", (BOXES, doc.getLastSavePull()))
        check("... the file there as it was, the document still modified",
              content(path) == before and gdoc.Modified, gdoc.Modified)

        del BOXES[:]
        FreeCADGui.runCommand("Std_Revert")
        settle(1500)
        check("Revert says why it cannot, and asks nothing",
              len(BOXES) == 1 and "different document" in BOXES[0]
              and "Do you want" not in BOXES[0], BOXES)
        check("... the document is as it was",
              [o.TypeId for o in doc.Objects] == ["Part::Box"] and doc.Thing.Length.Value == 20,
              [o.TypeId for o in doc.Objects])

        there = os.path.join(ROOT, "There.TStd")
        doc.saveAs(there)
        settle(4000)
        check("saved under another name: not modified, and the file there as it was",
              not gdoc.Modified and content(path) == before, gdoc.Modified)
        check("... and the notice is gone", "different document" not in labels(dock), labels(dock))
    except Exception:
        note("ABORT run:\n" + traceback.format_exc())
    finally:
        p.SetInt("TransactionLog", mode)
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
