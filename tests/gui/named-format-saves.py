"""The window's saves and a script's, and the name of the file (register 1220).

A script's name decides the format, so its save() writes a standard x.FCStd again as one. A Save
in the window raises such a file to this program's format, in x.TStd beside it (the user,
2026-10-14). Claims:
  1. a script saves the document the user has open: the standard file has the change, there is no
     second one, and the document keeps every version it had;
  2. the user's Save after it still writes x.TStd beside, says so in the box, and that file has
     all the versions; the standard file stays as the script left it;
  3. Save of a compact file renamed to x.FCStd writes x.TStd and leaves the renamed one, and the
     box gives that reason, and not another program's;
  4. with a file at x.TStd that nobody has opened, Save stays at x.FCStd, says so in the Report
     view, brings no box, and leaves the other as it is;
  5. a texture in a look, which a standard file does not hold, is said of a script's x.FCStd.
"""
import hashlib
import os
import shutil
import time
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
boxes = []


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def check(ok, text):
    note(("PASS " if ok else "FAIL ") + text)


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def sweep():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            boxes.append(w.text() + " | " + w.informativeText())
            w.accept()


def report():
    view = Gui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def path(name):
    return os.path.join(OUT, name)


def digest(name):
    with open(path(name), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def compact(name):
    with zipfile.ZipFile(path(name)) as archive:
        return b"<FCDocument " in archive.read("Document.xml")[:1000]


def files(stem):
    return sorted(f for f in os.listdir(OUT) if f.startswith(stem + ".") and f.endswith("Std"))


def box(name, target):
    doc = App.newDocument(name)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.saveAs(path(target))
    App.closeDocument(doc.Name)


def length(doc, value):
    doc.openTransaction("Length")
    doc.Box.Length = value
    doc.recompute()
    doc.commitTransaction()


def save():
    """Std_Save, and what it brought: the boxes, and the Report view's new lines"""
    had, text = len(boxes), report()
    Gui.runCommand("Std_Save")
    pump(1.0)
    return boxes[had:], report()[len(text):]


def script_then_window():
    box("Shared", "shared.FCStd")
    doc = App.openDocument(path("shared.FCStd"))
    length(doc, 11)
    doc.nameTransactionVersion(doc.snapshotTransactionLog(), "Milestone")
    versions = [(v["uuid"], v.get("name", "")) for v in doc.getTransactionVersions()]
    had = len(boxes)
    doc.save()
    pump(0.5)
    check(files("shared") == ["shared.FCStd"] and not compact("shared.FCStd")
          and not boxes[had:] and os.path.basename(doc.FileName) == "shared.FCStd",
          "1 a script's save writes the standard file again: %s, %s" % (files("shared"), boxes))
    now = [(v["uuid"], v.get("name", "")) for v in doc.getTransactionVersions()]
    check(set(versions) <= set(now) and "Milestone" in [n for _, n in now],
          "1 the document has its versions still: %d of %d"
          % (len(set(versions) & set(now)), len(versions)))
    left = digest("shared.FCStd")
    length(doc, 12)
    said, _ = save()
    check(files("shared") == ["shared.FCStd", "shared.TStd"] and compact("shared.TStd")
          and digest("shared.FCStd") == left
          and os.path.basename(doc.FileName) == "shared.TStd",
          "2 the user's Save writes the compact file beside: %s" % files("shared"))
    check(len(said) == 1 and "shared.TStd" in said[0] and "does not open in other" in said[0],
          "2 and says so: %s" % said)
    App.closeDocument(doc.Name)
    again = App.openDocument(path("shared.TStd"))
    names = [v.get("name", "") for v in again.getTransactionVersions()]
    check("Milestone" in names and again.Box.Length.Value == 12,
          "2 the file has the versions of before: %s" % names)
    App.closeDocument(again.Name)
    old = App.openDocument(path("shared.FCStd"))
    check(old.Box.Length.Value == 11, "1 the standard file has the script's change")
    App.closeDocument(old.Name)


def renamed():
    box("Renamed", "renamed.TStd")
    shutil.move(path("renamed.TStd"), path("renamed.FCStd"))
    left = digest("renamed.FCStd")
    doc = App.openDocument(path("renamed.FCStd"))
    length(doc, 13)
    said, _ = save()
    check(files("renamed") == ["renamed.FCStd", "renamed.TStd"]
          and digest("renamed.FCStd") == left
          and os.path.basename(doc.FileName) == "renamed.TStd",
          "3 Save writes the file of the right name: %s" % files("renamed"))
    check(len(said) == 1 and "name did not fit" in said[0] and "other FreeCAD" not in said[0],
          "3 and gives the reason: %s" % said)
    said, _ = save()
    check(not said and files("renamed") == ["renamed.FCStd", "renamed.TStd"],
          "3 a second Save is as any: %s" % said)
    App.closeDocument(doc.Name)


def taken():
    box("Mine", "taken.TStd")
    shutil.move(path("taken.TStd"), path("taken.FCStd"))
    doc = App.openDocument(path("taken.FCStd"))
    box("Theirs", "taken.TStd")
    left = digest("taken.TStd")
    length(doc, 14)
    said, lines = save()
    check(digest("taken.TStd") == left and os.path.basename(doc.FileName) == "taken.FCStd"
          and compact("taken.FCStd"), "4 a file nobody asked for is not written over")
    check(not said and "there already" in lines and "Save As" in lines,
          "4 the Report view says why: %s, %r" % (said, lines[-300:]))
    App.closeDocument(doc.Name)


def texture():
    image = QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(200, 40, 40))
    image.save(path("look.png"))
    doc = App.newDocument("Look")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.Box.ViewObject.ShapeAppearance.setTextureFile("basecolor", path("look.png"))
    check(bool(doc.Box.ViewObject.ShapeAppearance.getTexture(0)), "5 the look has a texture")
    pump(0.5)
    text = report()
    doc.saveAs(path("look.FCStd"))
    pump(0.5)
    lines = report()[len(text):]
    check("texture" in lines and "history" not in lines and "look.TStd" in lines,
          "5 a texture the file does not hold is said: %r" % lines[-300:])
    App.closeDocument(doc.Name)


def run():
    for part in (script_then_window, renamed, taken, texture):
        try:
            part()
        except Exception:
            note("FAIL %s: %s" % (part.__name__, traceback.format_exc().replace("\n", " | ")))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


sweeper = QtCore.QTimer()
sweeper.timeout.connect(sweep)
sweeper.start(200)
QtCore.QTimer.singleShot(3000, run)
