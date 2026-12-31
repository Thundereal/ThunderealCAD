# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document recovered without some of its parts says so once, before they are gone (1492).

Two shapes of a file are damaged. The file is opened, a box of it changed, and the program
ends without a save. The Document Recovery dialog comes up at the next start-up; this script
runs before it and leaves such a session, as recovery-dialog-tells.py does. The case that
the file is still there, and the console's, are in src/Mod/Test/CrashRecovery.py.

Claims:
  - with the file gone too the dialog recovers the session, with the change that was made;
  - Save asks one question for the whole document, which names both objects and says that what
    is saved is without the parts; Cancel is its default, and leaves the document changed and
    no file written;
  - with a file at its place it says too that another name keeps that, and Cancel leaves it as
    it is; Save As does not say so;
  - Save writes it, and the next save asks nothing;
  - with the file still there nothing is asked, and it still has the damaged parts.
"""
import os
import shutil
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DEAD = 99999002
STATE = {"tries": 0}
boxes = []
others = []
answers = []
copy_to = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def stored(path, put=None):
    """The bytes of the two largest shapes as they are stored; `put` in their place"""
    with zipfile.ZipFile(path) as z:
        shapes = sorted((i for i in z.infolist() if i.filename.endswith(".brp")),
                        key=lambda i: -i.compress_size)[:2]
    found = []
    with open(path, "r+b" if put else "rb") as f:
        for i in shapes:
            f.seek(i.header_offset + 26)
            lengths = f.read(4)
            f.seek(i.header_offset + 30 + int.from_bytes(lengths[:2], "little")
                   + int.from_bytes(lengths[2:], "little"))
            if put:
                f.write(put * i.compress_size)
            found.append(put * i.compress_size if put else f.read(i.compress_size))
    return sorted(found)


def crashed(label):
    """A session on a file with two damaged shapes: the file and the folder it left"""
    path = os.path.join(OUT, label + ".TStd")
    doc = FreeCAD.newDocument(label)
    doc.addObject("Part::Box", "Box")
    for name, count in (("Rack", 30), ("Shelf", 40)):
        doc.addObject("Part::Feature", name).Shape = Part.makeCompound(
            [Part.makeBox(1, 1, 1 + i / 10, FreeCAD.Vector(2 * i, 0, 0)) for i in range(count)])
    doc.recompute()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    bad = stored(path, b"\xff")
    doc = FreeCAD.openDocument(path)
    empty = [len(doc.getObject(n).Shape.Faces) for n in ("Rack", "Shelf")]
    doc.UndoMode = 1
    doc.openTransaction("longer")
    doc.Box.Length = 33
    doc.recompute()
    doc.commitTransaction()
    settle(1500)    # the log's worker writes what was committed
    exe = FreeCAD.ConfigGet("ExeName") or "FreeCAD"
    cache = FreeCAD.getUserCachePath()
    home = os.path.join(cache, "%s_Doc_crashed%s_abcdef_%d" % (exe, label.lower(), DEAD))
    os.makedirs(home)
    for sub in ("history", "blobs"):
        if os.path.isdir(os.path.join(doc.TransientDir, sub)):
            shutil.copytree(os.path.join(doc.TransientDir, sub), os.path.join(home, sub))
    FreeCAD.closeDocument(doc.Name)
    with open(os.path.join(cache, "%s_%d.lock" % (exe, DEAD)), "w", encoding="utf-8"):
        pass
    check(label + ": the case arose, two shapes cannot be read", empty == [0, 0], empty)
    return path, home, bad


def answer():
    """Whatever is asked, noted and answered"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QFileDialog):
        if copy_to:
            w.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(copy_to.pop())
            w.accept()
        else:
            w.reject()
    elif isinstance(w, QtWidgets.QMessageBox) and "came back from the crash" not in w.text():
        # Another question on the way, of the format for one: go on
        others.append(w.text())
        going = [b for b in w.buttons() if w.buttonRole(b) in (
            QtWidgets.QMessageBox.AcceptRole, QtWidgets.QMessageBox.YesRole)]
        (going or [w.defaultButton()] or w.buttons())[0].click()
    elif isinstance(w, QtWidgets.QMessageBox):
        default = w.defaultButton()
        boxes.append({"text": w.text(), "more": w.informativeText(),
                      "default": w.standardButton(default) if default else None,
                      "plain": w.textFormat() == QtCore.Qt.PlainText})
        w.grab().save(os.path.join(OUT, "box%d.png" % len(boxes)))
        button = answers.pop(0) if answers else QtWidgets.QMessageBox.Cancel
        (w.button(button) or w.escapeButton() or w.buttons()[0]).click()


def command(name, *given):
    del boxes[:]
    answers[:] = given
    FreeCADGui.runCommand(name)
    settle(1000)
    return list(boxes)


def recovered(path):
    box = QtWidgets.QMessageBox
    doc = FreeCAD.ActiveDocument
    if not check("the dialog gave the document back, with its change",
                 doc is not None and doc.Box.Length.Value == 33,
                 doc and (doc.Name, doc.Box.Length.Value)):
        return
    check("without the two shapes", [len(doc.getObject(n).Shape.Faces)
                                     for n in ("Rack", "Shelf")] == [0, 0])
    asked = command("Std_Save", box.Cancel)
    said = asked[0] if asked else {"text": "", "more": "", "default": None, "plain": None}
    check("Save asks once for the whole document", len(asked) == 1, asked)
    check("... naming both", "Rack" in said["text"] and "Shelf" in said["text"], said["text"])
    check("... that what is saved is without them", "without these parts" in said["more"],
          said["more"])
    check("... and nothing of an original, which is gone", "another name" not in said["more"])
    check("... as plain text, with Cancel as the default",
          said["plain"] and said["default"] == box.Cancel, said)
    check("Cancel writes nothing", not os.path.exists(path))
    check("... and the document is still changed",
          FreeCADGui.getDocument(doc.Name).Modified)
    with open(path, "wb") as f:
        f.write(b"another state of it, without the parts")
    asked = command("Std_Save", box.Cancel)
    with open(path, "rb") as f:
        check("a file at its place: the question says that another name keeps it",
              len(asked) == 1 and "another name" in asked[0]["more"]
              and f.read() == b"another state of it, without the parts", asked)
    os.remove(path)
    copy_to[:] = [os.path.join(OUT, "Elsewhere.TStd")]
    asked = command("Std_SaveAs", box.Cancel)
    check("Save As asks too, not of another name",
          len(asked) == 1 and "another name" not in asked[0]["more"], asked)
    check("... and Cancel writes nothing", not os.path.exists(os.path.join(OUT, "Elsewhere.TStd")))
    asked = command("Std_Save", box.Save)
    check("Save, and so it is", len(asked) == 1 and os.path.exists(path), asked)
    doc.Box.Length = 44
    doc.recompute()
    asked = command("Std_Save")
    check("the next save asks nothing", not asked, asked)
    FreeCAD.closeDocument(doc.Name)


def still_there(path, home, bad):
    doc = FreeCAD.recoverDocument(home)
    settle(500)
    FreeCAD.setActiveDocument(doc.Name)
    check("the file still there: recovered with its change", doc.Box.Length.Value == 33)
    asked = command("Std_Save")
    check("... Save asks nothing", not asked, asked)
    check("... and the file has the damaged parts as they were", stored(path) == bad)
    FreeCAD.closeDocument(doc.Name)


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.metaObject().className() == "Gui::Dialog::DocumentRecovery":
            return w
    return None


def run(dlg):
    path, _home, _bad = STATE["gone"]
    tree = dlg.findChild(QtWidgets.QTreeWidget)
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    note("INFO the dialog: %s" % [(r.text(0), r.text(1), r.checkState(0)) for r in rows])
    start = [b for b in dlg.findChildren(QtWidgets.QPushButton)
             if b.text().replace("&", "") == "Start Recovery"][0]
    start.click()
    settle(2000)
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    note("INFO after it: %s, boxes %s" % ([(r.text(0), r.text(1), r.toolTip(1)) for r in rows],
                                          others))
    dlg.grab().save(os.path.join(OUT, "dialog.png"))
    dlg.accept()
    settle(1000)
    recovered(path)
    still_there(*STATE["there"])


def poll():
    dlg = dialog()
    if dlg is None:
        STATE["tries"] += 1
        if STATE["tries"] > 100:
            check("the recovery dialog comes up at start-up", False, "not in 20 s")
            finish()
            return
        QtCore.QTimer.singleShot(200, poll)
        return
    try:
        run(dlg)
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finish()


def finish():
    ASK.stop()
    for _ in range(3):
        w = QtWidgets.QApplication.activeModalWidget()
        if w is None:
            break
        w.reject() if hasattr(w, "reject") else w.close()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("INFO other questions on the way: %s" % others)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
# our own file dialog, which can be answered
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool("DontUseNativeDialog", True)
ASK = QtCore.QTimer()
ASK.timeout.connect(answer)
ASK.start(200)
try:
    STATE["there"] = crashed("Kept")
    # Not for the dialog: this one is recovered by hand
    aside = os.path.join(OUT, "kept-session")
    shutil.move(STATE["there"][1], aside)
    STATE["there"] = (STATE["there"][0], aside, STATE["there"][2])
    STATE["gone"] = crashed("Gone")
    os.remove(STATE["gone"][0])
except Exception:
    note("ABORT in the making: " + traceback.format_exc().replace("\n", " | "))
QtCore.QTimer.singleShot(1500, poll)
