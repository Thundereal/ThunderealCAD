# SPDX-License-Identifier: LGPL-2.1-or-later
"""A command that opens a file by its path leaves the document alone that has it open.

Registers 1420, 1421. Claims, each for a file that is open with a change not saved: the
external reference's Open, the BIM library's Link and a project template loaded into another
document leave the document open, with its change, and it still counts as changed, so closing
it asks. After a template the document it was loaded into is the active one, and a template
that was not open is closed again. The library's panel closes the preview it has made, and
no document of the user's that is named like it.

  scripts/gui-test.sh tests/gui/commands-keep-the-open-document.py /tmp/keep
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def saved(name):
    path = os.path.join(OUT, name + ".FCStd")
    doc = FreeCAD.newDocument(name)
    doc.addObject("Part::Box", "Box").Length = 10
    doc.recompute()
    doc.saveAs(path)
    return doc, path


def changed(name):
    doc, path = saved(name)
    doc.openTransaction("edit")
    doc.Box.Length = 77
    doc.commitTransaction()
    doc.recompute()
    settle(0.3)
    return doc.Name, path


def kept(what, name):
    doc = FreeCAD.listDocuments().get(name)
    found = doc and (doc.Box.Length.Value, FreeCADGui.getDocument(name).Modified)
    check(what + ": the open document stays with its change", found == (77, True), found)


def active(doc, after):
    names = (FreeCAD.ActiveDocument.Name, FreeCADGui.ActiveDocument.Document.Name)
    check("after %s, the document worked in is the active one" % after,
          names == (doc.Name, doc.Name), names)


def load_template(path):
    from bimcommands import BimProjectManager

    dialog = QtGui.QFileDialog
    asked = dialog.getOpenFileName
    dialog.getOpenFileName = staticmethod(lambda *args, **kwargs: (path, ""))
    try:
        manager = BimProjectManager.BIM_ProjectManager()
        # its panel is not shown: what it fills in there comes after the file is closed
        manager.form = FreeCADGui.PySideUic.loadUi(":/ui/dialogProjectManager.ui")
        manager.loadTemplate()
    finally:
        dialog.getOpenFileName = asked
    settle(0.5)


def library_panel():
    from bimcommands import BimLibrary

    BimLibrary.PARAMS.SetBool("LibraryOnline", False)
    BimLibrary.PARAMS.SetBool("3DPreview", False)
    panel = BimLibrary.BIM_Library_TaskPanel(offlinemode=True)
    FreeCADGui.Control.showDialog(panel)
    settle(0.5)
    return panel


def claims():
    import Arch

    work, _ = saved("Work")
    name, path = changed("Referenced")
    FreeCAD.setActiveDocument(work.Name)
    reference = Arch.makeReference(path)
    work.recompute()
    settle(0.3)
    reference.ViewObject.Proxy.onOpen()
    settle(0.5)
    kept("the external reference's Open", name)

    name, path = changed("Library")
    FreeCAD.setActiveDocument(work.Name)
    FreeCAD.openDocument(path, hidden=True)
    settle(0.5)
    kept("the library's Link", name)

    name, path = changed("Template")
    FreeCAD.setActiveDocument(work.Name)
    load_template(path)
    kept("a project template", name)
    active(work, "a template that is open")

    other, path = saved("Closed")
    FreeCAD.closeDocument(other.Name)
    before = set(FreeCAD.listDocuments())
    FreeCAD.setActiveDocument(work.Name)
    load_template(path)
    check("a template that was not open is closed again",
          set(FreeCAD.listDocuments()) == before, sorted(FreeCAD.listDocuments()))
    active(work, "one that was not")

    name, path = changed("Viewer")
    FreeCAD.setActiveDocument(work.Name)
    library_panel().reject()
    settle(0.5)
    kept("the library's panel closed, one named like its preview", name)
    FreeCAD.setActiveDocument(work.Name)
    before = set(FreeCAD.listDocuments())
    panel = library_panel()
    panel.form.check3DPreview.setChecked(True)
    settle(0.5)
    made = set(FreeCAD.listDocuments()) - before
    panel.reject()
    settle(0.5)
    kept("the library's preview made and closed", name)
    check("... and the preview it made is closed",
          len(made) == 1 and set(FreeCAD.listDocuments()) == before, sorted(made))


def run():
    try:
        claims()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
