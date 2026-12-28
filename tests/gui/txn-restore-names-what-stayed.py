"""A restore from the versions panel that could not take everything back says
what kept what it had, by the names the user sees (register 1282).

The panel called the restore and returned: a value whose file is not in the
history stayed as it was, and the user saw the step made and nothing else.
A box with seven files, in a document opened again; the files some of them had
before the last change are lost by hand in its log. The restore is chosen in the
menu of the version's row; what the message box says is read as text. Claims:
  - a restore that takes all back shows no message;
  - with two files lost, the message names both as "<property> of
    <label>", the property as the property view shows it, and only those;
  - with seven, five names and "and 2 more";
  - the report view has each of the seven, with its reason;
  - what is not lost is the version's, and one undo takes all back;
  - a version that cannot be read at all: the message says that nothing was restored,
    and the document is as it was, with no step made;
  - a display property whose file is gone, in a version read whole, is said to be the
    box's, though the document has a property of the same name: that one is the version's.
"""
import os
import sqlite3
import tempfile
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCGROUP = "User parameter:BaseApp/Preferences/Document"
EXTRA = ["PartNumber", "Supplier", "Colour", "Finish", "DrawingNumber", "CheckedBy", "Remark"]
SHOWN = ["Part Number", "Supplier", "Colour", "Finish", "Drawing Number", "Checked By", "Remark"]

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def panel():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def versions_list(log):
    for t in log.findChildren(QtWidgets.QTreeWidget):
        h = t.headerItem()
        if h is not None and h.columnCount() > 1 and h.text(0) == "Num" and h.text(1) == "Kind":
            return t
    return None


def row_of(tree, num):
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if int(item.data(0, QtCore.Qt.UserRole) or 0) == num:
            return item
    return None


def shown(kind):
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, kind) and w.isVisible():
            return w
    return None


def restore_by_menu(tree, num):
    """The row's "Restore to version": the text of the message that comes, None
    for none"""
    seen = {"chosen": False, "box": None}

    def watch():
        menu = shown(QtWidgets.QMenu)
        if menu is not None and not seen["chosen"]:
            for a in menu.actions():
                if a.text().replace("&", "") == "Restore to version %d" % num:
                    seen["chosen"] = True
                    menu.setActiveAction(a)
                    QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Return)
                    return
        box = shown(QtWidgets.QMessageBox)
        if box is not None:
            seen["box"] = box.text()
            box.button(QtWidgets.QMessageBox.Ok).click()

    timer = QtCore.QTimer()
    timer.timeout.connect(watch)
    timer.start(100)
    item = row_of(tree, num)
    tree.setCurrentItem(item)
    tree.scrollToItem(item)
    tree.customContextMenuRequested.emit(tree.visualItemRect(item).center())
    pump(1.0)
    timer.stop()
    check("the row's menu has the restore", seen["chosen"])
    return seen["box"]


def text_of(path):
    with open(path, encoding="utf-8") as at:
        return at.read()


def state(doc):
    box = doc.getObject("Box")
    return [box.Height.Value] + [text_of(getattr(box, name)) for name in EXTRA]


def put(folder, box, age):
    for prop in EXTRA:
        source = os.path.join(folder, "%s.txt" % prop)
        with open(source, "w", encoding="utf-8") as out:
            out.write("%s %s" % (age, prop))
        setattr(box, prop, source)


def make(folder, name):
    doc = FreeCAD.newDocument("Restored")
    doc.UndoMode = 1
    doc.openTransaction("make")
    box = doc.addObject("Part::Box", "Box")
    box.Label = "Bracket"
    for prop in EXTRA:
        box.addProperty("App::PropertyFileIncluded", prop, "Order", "")
    put(folder, box, "old")
    doc.recompute()
    doc.commitTransaction()
    path = os.path.join(folder, name)
    doc.saveAs(path)
    old = state(doc)
    doc.openTransaction("change")
    box.Height = 25
    put(folder, box, "new")
    doc.recompute()
    doc.commitTransaction()
    doc.save()
    new = state(doc)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    doc.UndoMode = 1
    return doc, old, new


def damage(doc, props, readable=True):
    """The logged value each had before its last change: with a file that is nowhere, or
    text that is no value"""
    db = sqlite3.connect(os.path.join(doc.TransientDir, "history", "log.db"))
    box = doc.getObject("Box")
    done = 0
    for prop in props:
        ref = ""
        for row in doc.getTransactionLog():
            for op in doc.getTransactionOps(row["seq"]) if row["name"] == "change" else []:
                if op["cid"] == box.ID and op["prop"] == prop and op["before"]:
                    ref = op["before"]
        text = b"<FileIncluded has"
        if readable:
            text = b'<FileIncluded hash="%040x" name="%s.txt"/>\n' % (0xAA, prop.encode())
        done += db.execute(
            "UPDATE entity SET enc='raw', base=NULL, size=?, data=? WHERE hash=?",
            (len(text), text, bytes.fromhex(ref)),
        ).rowcount
    db.commit()
    db.close()
    return done


def reported():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return [l for l in w.toPlainText().splitlines() if "was not taken back" in l]
    return []


def case(folder, count):
    what = "%d lost" % count
    doc, old, new = make(folder, "case%d.TStd" % count)
    pump(1.0)
    if not check(what + ": the files are lost", damage(doc, EXTRA[:count]) == count):
        return
    dock, log = panel()
    dock.show()
    dock.raise_()
    pump(1.0)
    first = min(v["num"] for v in doc.getTransactionVersions())
    before = len(reported())
    text = restore_by_menu(versions_list(log), first)
    if count == 0:
        check(what + ": no message", text is None, text)
    else:
        said = [line for line in (text or "").splitlines() if " of Bracket" in line]
        names = ["%s of Bracket" % name for name in SHOWN[:count]]
        check(what + ": named as the user sees them", len(said) == min(count, 5)
              and set(said) <= set(names), said)
        more = [line for line in (text or "").splitlines() if "more" in line]
        check(what + ": how many more", more == (["... and %d more" % (count - 5)]
                                                 if count > 5 else []), more)
    pump(0.5)
    lines = reported()[before:]
    check(what + ": the report view has each", len(lines) == count
          and all("Bracket" in line for line in lines), lines[:2])
    expected = [old[0]] + [new[1 + i] if i < count else old[1 + i] for i in range(len(EXTRA))]
    check(what + ": the rest is the version's", state(doc) == expected, state(doc))
    doc.undo()
    check(what + ": one undo takes it back", state(doc) == new, state(doc))
    FreeCAD.closeDocument(doc.Name)


def unreadable(folder):
    what = "not to be read"
    doc, _, new = make(folder, "unreadable.TStd")
    pump(1.0)
    if not check(what + ": the value is damaged", damage(doc, EXTRA[:1], False) == 1):
        return
    dock, log = panel()
    dock.show()
    dock.raise_()
    pump(1.0)
    steps = doc.UndoCount
    text = restore_by_menu(versions_list(log), min(v["num"] for v in doc.getTransactionVersions()))
    check(what + ": the message says so", bool(text) and "nothing was restored" in text, text)
    check(what + ": the document is as it was", state(doc) == new and doc.UndoCount == steps,
          (state(doc), doc.UndoNames))
    FreeCAD.closeDocument(doc.Name)


def file_in(owner):
    return text_of(owner.Drawing)


def same_name(folder):
    """The box's display and the document each have a file "Drawing"; the display's
    first one is lost, and the rows up to the last version are trimmed, so that the
    first is read whole"""
    what = "same name"
    doc = FreeCAD.newDocument("SameName")
    doc.UndoMode = 1
    doc.openTransaction("make")
    box = doc.addObject("Part::Box", "Box")
    box.Label = "Bracket"
    box.ViewObject.addProperty("App::PropertyFileIncluded", "Drawing", "Order", "")
    doc.addProperty("App::PropertyFileIncluded", "Drawing", "Order", "")
    doc.commitTransaction()
    path = os.path.join(folder, "same-name.TStd")
    for text in ("first", "second", "third"):
        doc.openTransaction(text)
        for owner, name in ((box.ViewObject, "display"), (doc, "document")):
            source = os.path.join(folder, "%s-%s.txt" % (text, name))
            with open(source, "w", encoding="utf-8") as out:
                out.write(text + " " + name)
            owner.Drawing = source
        doc.commitTransaction()
        if text == "first":
            doc.saveAs(path)
            first = doc.getTransactionVersions()[-1]["num"]
            doc.nameTransactionVersion(first, "kept")
        else:
            doc.save()
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    doc.UndoMode = 1
    box = doc.getObject("Box")
    lost = set()
    # by its step: a file included later has the name of the first
    for row in doc.getTransactionLog():
        for op in doc.getTransactionOps(row["seq"]) if row["name"] == "first" else []:
            value = doc.getTransactionValue(op["after"]) if op["after"] else None
            if op["prop"] == "Drawing" and value and "first-display.txt" in value[0]:
                lost.add(op["after"])
    text = (b'<FileIncluded hash="00000000000000000000000000000000000000aa"'
            b' name="first-display.txt"/>\n')
    db = sqlite3.connect(os.path.join(doc.TransientDir, "history", "log.db"))
    for ref in lost:
        db.execute("UPDATE entity SET enc='raw', base=NULL, size=?, data=? WHERE hash=?",
                   (len(text), text, bytes.fromhex(ref)))
    db.commit()
    db.close()
    check(what + ": the display's first file is lost", len(lost) == 1, lost)
    last = doc.getTransactionVersions()[-1]["num"]
    check(what + ": the rows are trimmed", doc.trimTransactionBranch("main", last) > 0)
    left = []
    doc.restoreTransactionVersion(first, left)
    note("INFO %s: %s" % (what, left))
    check(what + ": the box's display property alone is said",
          [(e["object"], e["label"], e["property"], bool(e["view"])) for e in left]
          == [("Box", "Bracket", "Drawing", True)], left)
    check(what + ": the document's is the version's", file_in(doc) == "first document",
          file_in(doc))
    check(what + ": the display's is as it was", file_in(box.ViewObject) == "third display",
          file_in(box.ViewObject))
    FreeCAD.closeDocument(doc.Name)


def run():
    group = FreeCAD.ParamGet(DOCGROUP)
    group.SetInt("TransactionLog", 2)
    try:
        with tempfile.TemporaryDirectory(prefix="fc-restore-", ignore_cleanup_errors=True) as at:
            for count in (0, 2, 7):
                case(at, count)
            unreadable(at)
            group.SetBool("ViewObjectTransaction", True)
            same_name(at)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    group.RemInt("TransactionLog")
    group.RemBool("ViewObjectTransaction")
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
