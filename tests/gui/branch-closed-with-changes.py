# SPDX-License-Identifier: LGPL-2.1-or-later
"""A branch's own document closed with changes asks, as any other does (register 1553).

A branch of a file opened by itself, or an older version of it, was closed with its changes and no
word: by its window, with all others, and by leaving the program. A save of it does write them, into
the file's history on its branch.

Claims, for a branch "Side" opened by itself and its box made longer:
  1. its window closed: asked, the question names the file and the branch; saved, the change is on
     the branch, and what the file opens as is what it was;
  2. the same with the change made before its views are built;
  3. refused, it stays open; let go, it closes and the change with it;
  4. all closed, and the program left: asked as well;
  5. all closed with the file's own document open and changed too: both asked, both kept;
  6. Save All keeps it, and asks nothing at the close after;
  7. only opened, its views built or not, it is not marked and closes with no question.
An older version, changed: asked, and kept on a branch made for it, which is said once after. One
pinned, which cannot be changed: hidden an object in it, no question.
Where the history cannot be written: said why, and it stays open and marked, by its window and with
all closed. One with no window of its own, as a served branch is: asked about, but not where the
main window is not shown; the report has it then.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HOLD = 2500
PREFS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
STATE = {"done": False, "boxes": [], "answer": "Save", "count": 0, "said": []}


def hear(notifier, msg, level):
    STATE["said"].append(msg.strip())


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def answer_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["boxes"].append(w.text())
            button = w.button(getattr(QtWidgets.QMessageBox, STATE["answer"]))
            if not button:
                # What a user gets who only presses Enter
                button = w.defaultButton() or w.buttons()[0]
            button.click()
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, answer_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
    settle(0.3)


def marked(doc):
    return FreeCADGui.getDocument(doc.Name).Modified


def longer(doc, length):
    doc.openTransaction("Longer")
    doc.Target.Length = length
    doc.recompute()
    doc.commitTransaction()


def made(branch="Side"):
    """A file of two versions, the box 10 and 12 long, and a branch of the second"""
    close_all()
    STATE["count"] += 1
    path = os.path.join(OUT, "f%d.TStd" % STATE["count"]).replace("\\", "/")
    doc = FreeCAD.newDocument("F")
    doc.UndoMode = 1
    doc.openTransaction("Box")
    doc.addObject("Part::Box", "Target")
    doc.recompute()
    doc.commitTransaction()
    doc.saveAs(path)
    longer(doc, 12)
    doc.save()
    doc.createTransactionBranch(branch)
    doc.switchTransactionBranch("main")
    doc.save()
    close_all()
    return path


def opened(path, parked=False):
    if parked:
        VIEW.SetInt("TestDrainHoldMS", HOLD)
    doc = FreeCAD.openDocument(path + "@Side@")
    VIEW.RemInt("TestDrainHoldMS")
    if not parked:
        settle(1)
    return doc


def lengths(path):
    """What the file opens as, and what each branch of it has"""
    close_all()
    doc = FreeCAD.openDocument(path)
    found = {"": doc.Target.Length.Value}
    names = [b["name"] for b in doc.getTransactionBranches() if b["name"] != "main"]
    for name in names:
        found[name] = FreeCAD.openDocument(path + "@" + name + "@").Target.Length.Value
    close_all()
    return found


def said(text):
    return [line for line in STATE["said"] if text in line]


def by(command, answer, doc=None):
    """`command` given with `doc` the one in front, its questions answered: what they said"""
    if doc:
        FreeCAD.setActiveDocument(doc.Name)
    STATE["answer"] = answer
    STATE["boxes"] = []
    STATE["said"] = []
    if command == "quit":
        FreeCADGui.getMainWindow().close()
    else:
        FreeCADGui.runCommand(command)
    settle(0.8)
    return STATE["boxes"]


def names_it(boxes, path, branch="Side"):
    name = os.path.splitext(os.path.basename(path))[0]
    return len(boxes) == 1 and name in boxes[0] and ("branch " + branch) in boxes[0]


def a_branch():
    for parked, n in ((False, 1), (True, 2)):
        path = made()
        doc = opened(path, parked)
        longer(doc, 30)
        boxes = list(by("Std_CloseActiveWindow", "Save", doc))
        check("%d. its window closed: asked, by the file's name and the branch's" % n,
              names_it(boxes, path), boxes)
        found = lengths(path)
        check("%d. saved, it is on the branch, and the file as it was" % n,
              found == {"": 12, "Side": 30}, found)

    path = made()
    doc = opened(path)
    name = doc.Name
    longer(doc, 30)
    boxes = list(by("Std_CloseActiveWindow", "Cancel", doc))
    check("3. refused, it stays open", boxes and name in FreeCAD.listDocuments(), boxes)
    if name in FreeCAD.listDocuments():
        boxes = list(by("quit", "Cancel", doc))
        check("4. the program left: asked, and refused it stays",
              names_it(boxes, path) and name in FreeCAD.listDocuments(), boxes)
    else:
        check("4. the program left: asked, and refused it stays", False, "closed already")
        doc = opened(path)
        name = doc.Name
        longer(doc, 30)
    boxes = list(by("Std_CloseActiveWindow", "Discard", doc))
    check("3. let go, it closes", boxes and name not in FreeCAD.listDocuments(), boxes)
    found = lengths(path)
    check("3. and the change with it", found == {"": 12, "Side": 12}, found)

    path = made()
    longer(opened(path), 30)
    boxes = list(by("Std_CloseAllWindows", "Save"))
    check("4. all closed: asked", names_it(boxes, path), boxes)
    found = lengths(path)
    check("4. and kept", found == {"": 12, "Side": 30}, found)

    path = made()
    own = FreeCAD.openDocument(path)
    settle(1)
    longer(opened(path), 30)
    longer(own, 40)
    boxes = list(by("Std_CloseAllWindows", "Save"))
    check("5. the file's own document changed too: both asked", len(boxes) == 2, boxes)
    found = lengths(path)
    check("5. and both kept", found == {"": 40, "Side": 30}, found)

    path = made()
    doc = opened(path)
    longer(doc, 30)
    boxes = list(by("Std_SaveAll", "Cancel", doc))
    check("6. Save All asks nothing, and it is not marked then",
          not boxes and not marked(doc), (boxes, marked(doc)))
    boxes = list(by("Std_CloseAllWindows", "Cancel"))
    check("6. nor is asked at the close", not boxes and not FreeCAD.listDocuments(), boxes)
    found = lengths(path)
    check("6. it is kept", found == {"": 12, "Side": 30}, found)

    for parked in (False, True):
        path = made()
        doc = opened(path, parked)
        early = marked(doc)
        settle(HOLD / 1000 + 1.5)
        late = marked(doc)
        boxes = list(by("Std_CloseActiveWindow", "Cancel", doc))
        check("7. only opened%s: not marked, no question" % (", not built yet" if parked else ""),
              not early and not late and not boxes, (early, late, boxes))


def a_name():
    """A branch named as a place for a value is written"""
    path = made("50%2")
    doc = FreeCAD.openDocument(path + "@50%2@")
    settle(1)
    longer(doc, 30)
    boxes = list(by("Std_CloseActiveWindow", "Save", doc))
    check("a branch named 50%2 is called so",
          len(boxes) == 1 and "'f%d, branch 50%%2'" % STATE["count"] in boxes[0], boxes)
    found = lengths(path)
    check("and has the change", found == {"": 12, "50%2": 30}, found)


def a_version():
    path = made()
    own = FreeCAD.openDocument(path)
    doc = own.openTransactionVersion(1)
    FreeCAD.closeDocument(own.Name)
    settle(1)
    before = marked(doc)
    longer(doc, 30)
    boxes = list(by("Std_CloseActiveWindow", "Save", doc))
    check("an older version, changed: asked, by the branch made for it",
          not before and names_it(boxes, path, "main@v1"), (before, boxes))
    lines = said("main@v1")
    check("where it is kept is said, once", len(lines) == 1, lines)
    found = lengths(path)
    check("it is kept on that branch, all else as it was",
          found == {"": 12, "Side": 12, "main@v1": 30}, found)

    path = made()
    doc = FreeCAD.openDocument(path + "@v1")
    settle(1)
    doc.Target.ViewObject.Visibility = False
    settle(0.3)
    boxes = list(by("Std_CloseActiveWindow", "Cancel", doc))
    check("one pinned, an object hidden in it: no question", not boxes, boxes)


def not_written():
    """The history cannot be written: a file is not to have one, by the settings"""
    for command in ("Std_CloseActiveWindow", "Std_CloseAllWindows"):
        path = made()
        doc = opened(path)
        name = doc.Name
        longer(doc, 30)
        PREFS.SetInt("TransactionLog", 1)
        boxes = list(by(command, "Save", doc))
        PREFS.RemInt("TransactionLog")
        check(command + ", the history cannot be written: said why",
              len(boxes) == 3 and "history" in boxes[1], boxes)
        there = name in FreeCAD.listDocuments()
        check(command + ": it stays open, marked, with its change",
              there and marked(doc) and doc.Target.Length.Value == 30, there)


def no_window():
    main = FreeCADGui.getMainWindow()
    for shown in (True, False):
        path = made()
        own = FreeCAD.openDocument(path)
        doc = own.openTransactionBranch("Held", False)
        # The new branch is a change of the file, which its own document asks for
        FreeCADGui.getDocument(own.Name).save()
        settle(1)
        longer(doc, 30)
        if not shown:
            main.hide()
        boxes = list(by("Std_CloseAllWindows", "Save"))
        lines = said("not saved")
        main.show()
        settle(0.3)
        if shown:
            found = lengths(path)
            check("with no window of its own: asked, and kept",
                  names_it(boxes, path, "Held") and found == {"": 12, "Side": 12, "Held": 30},
                  (boxes, found))
        else:
            check("nor the main window shown: no question, the report has it",
                  not boxes and len(lines) == 1 and "branch Held" in lines[0]
                  and not FreeCAD.listDocuments(), (boxes, lines))


def run():
    try:
        PREFS.SetInt("AutoSaveTimeout", 0)
        PREFS.SetBool("WarnRecomputeOnRestore", False)
        FreeCAD.Console.AttachObserver(hear)
        answer_boxes()
        a_branch()
        a_name()
        a_version()
        not_written()
        no_window()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        VIEW.RemInt("TestDrainHoldMS")
        close_all()
        FreeCAD.Console.DetachObserver(hear)
        STATE["done"] = True
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
