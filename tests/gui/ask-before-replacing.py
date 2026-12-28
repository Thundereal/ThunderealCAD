"""A Save that puts a document beside its old file asks before it replaces one (register 1261).

Save in the window raises an old x.FCStd to this program's format, in x.TStd beside it. With an
x.TStd there already, perhaps the newer one, that went without a question. Claims:
  1. Save asks "x.TStd already exists. Replace it?", with the way out to another name; Cancel
     leaves both files as they are and the document changed and unsaved;
  2. "Another Name" brings Save As; left there, nothing is saved either;
  3. Yes replaces it, the file of before is kept as a backup, and the next Save asks nothing;
  4. a file this same document wrote, and nobody since, is no question;
  5. Save All asks too, and with Cancel writes neither document.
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


def path(name):
    return os.path.join(OUT, name)


def digest(name):
    with open(path(name), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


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


asked = []
answer = ["cancel"]
dialogs = []


def sweep():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QMessageBox):
            if "already exists" in w.text():
                names = {b.text().replace("&", ""): b for b in w.buttons()}
                asked.append((w.text(), sorted(names), w.defaultButton() is not None
                              and w.defaultButton().text().replace("&", "")))
                want = [b for n, b in names.items() if n.lower().startswith(answer[0])]
                (want[0].click if want else w.reject)()
            else:
                boxes.append(w.text())
                w.accept()
        elif isinstance(w, QtWidgets.QFileDialog):
            dialogs.append(w.windowTitle())
            w.reject()


def save(command="Std_Save"):
    had = len(asked), len(dialogs)
    Gui.runCommand(command)
    pump(1.0)
    return asked[had[0]:], dialogs[had[1]:]


def raised_before(stem):
    """An old file, a newer one beside it from an earlier day, and the old one open and changed"""
    box(stem.title(), stem + ".FCStd")
    doc = App.openDocument(path(stem + ".FCStd"))
    length(doc, 12)
    save()
    App.closeDocument(doc.Name)
    check(files(stem) == [stem + ".FCStd", stem + ".TStd"],
          "0 precondition, both files: %s" % files(stem))
    doc = App.openDocument(path(stem + ".FCStd"))
    length(doc, 20)
    pump(0.3)
    return doc


def state(stem, doc):
    return (digest(stem + ".FCStd"), digest(stem + ".TStd"), files(stem),
            os.path.basename(doc.FileName), Gui.getDocument(doc.Name).Modified)


def asks():
    doc = raised_before("old")
    before = state("old", doc)
    answer[0] = "cancel"
    said, _ = save()
    check(len(said) == 1 and "old.TStd already exists. Replace it?" in said[0][0],
          "1 Save asks: %s" % said)
    check(bool(said) and any("Another" in b for b in said[0][1]) and "Yes" in said[0][1]
          and "Cancel" in said[0][1] and said[0][2] != "Yes",
          "1 with another name as the way out, and Yes not the default: %s" % said)
    check(state("old", doc) == before and before[4],
          "1 Cancel leaves both files and the document as they were")
    answer[0] = "another"
    said, shown = save()
    check(len(said) == 1 and len(shown) == 1, "2 Another Name brings Save As: %s, %s"
          % (said, shown))
    check(state("old", doc) == before, "2 left there, nothing is saved")
    answer[0] = "yes"
    kept = before[1]
    said, _ = save()
    now = state("old", doc)
    backups = [f for f in os.listdir(OUT) if f.startswith("old.") and f.endswith("TBak")]
    check(len(said) == 1 and now[0] == before[0] and now[1] != kept and now[3] == "old.TStd",
          "3 Yes replaces the one, and only that: %s" % (now,))
    check(kept in [digest(f) for f in backups], "3 the file of before is a backup: %s" % backups)
    length(doc, 21)
    said, _ = save()
    check(not said and os.path.basename(doc.FileName) == "old.TStd", "3 the next Save asks nothing")
    App.closeDocument(doc.Name)


def own():
    box("Own", "own.FCStd")
    doc = App.openDocument(path("own.FCStd"))
    length(doc, 12)
    save()
    doc.saveAs(path("own.FCStd"))
    doc.SaveSchemaVersion = 5
    length(doc, 13)
    answer[0] = "cancel"
    left = digest("own.TStd")
    said, _ = save()
    check(not said and digest("own.TStd") != left and os.path.basename(doc.FileName) == "own.TStd",
          "4 its own file is no question: %s, %s" % (said, doc.FileName))
    App.closeDocument(doc.Name)


def all_of_them():
    one, two = raised_before("one"), raised_before("two")
    before = state("one", one), state("two", two)
    answer[0] = "cancel"
    said, _ = save("Std_SaveAll")
    check(len(said) == 1 and "already exists" in said[0][0], "5 Save All asks: %s" % said)
    check((state("one", one), state("two", two)) == before, "5 with Cancel it writes neither")
    for doc in (one, two):
        App.closeDocument(doc.Name)


def run():
    for part in (asks, own, all_of_them):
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
