"""A document closed while its load is still building view providers.

A progressive load returns from the open with the view providers still to
be built, and builds them afterwards in slices on the GUI thread
(Gui::Document::runDeferredRestoreSlice). A slice says how it is going
through a progress sequence, and the progress bar runs events from inside
the slice. An event run there can close the document: a timer of a script
or a macro, a test. The close deleted the Gui document whose member
function the slice is, and the App document after it, and the slice went
on: into a reader that was null, a view that was gone, freed memory
(docs/HandsOnLog.md, entry 47: 5 closes of 6 on one branch, 1 of 12 on
another, by where the timer happened to fall). tests/gui/
close-during-visual-drain.py is the same for the drain that follows this
one, Part's.

Now such a close goes ahead -- the views, the tree, the application's
list -- and the two documents are deleted when the slice has unwound.

What is done: a document of some hundred solids is made and saved; then,
several times over in one process, it is opened, and closed from a timer
that fires INSIDE a slice: the timer runs every millisecond and closes the
first time it finds the document restoring -- which, after the open has
returned, it is only while a slice of the drain is on the stack. (The bar
runs events once in a fifth of a second, and this drain is through in a
few of those: there is no choosing a later one.) Once it is closed and
reopened in the same breath. After all of it the document is opened and
left to finish.

A slice lets the timer in only when the bar runs events inside it, and the
bar does that once a slice has worked a fifth of a second. Two things are
needed for that, and a fast machine had neither (Mac mini, M2, 2026-12-05;
in the eleven loads of a run the timer was never inside a slice):
  - a slice allowed to run that long: at the default budget of 100 ms the
    slices took 107 to 146 ms. The budget is raised for this run
    (ProgressiveLoadBudgetMS 1000, put back at the end);
  - a drain with that much work in it: at a budget of 1000 ms the whole
    drain of 1500 objects was one slice of 210 ms. So where a load gives
    the timer no moment inside a slice twice running, the document is made
    again with twice the objects, up to four times as many (INFO says so).
On a slow machine nothing of this is needed, and nothing in it is assumed:
not the count of slices, not their length. A load that gives the timer no
moment inside one is done again, and if none ever does, the first check
FAILs.

What is asserted:
  - every close came from inside a slice (the document was restoring when
    the timer closed it; a load that gave the timer no such moment is done
    again, up to six times in all);
  - the process lived, and came back to its event loop each time (a hang
    ends in the driver's timeout, with no DONE);
  - no document is left over after each close;
  - one of the closes is the window's own (Std_CloseActiveWindow, what
    Ctrl+W runs) and not closeDocument(): it comes back -- it used to ask
    "save your changes?", the document counting as modified for as long as
    its view providers were being built -- and the document is gone with
    its view soon after;
  - each closed document is deleted soon after: its Python object no
    longer answers;
  - a load after all of that still finishes: every object has its view
    provider, built (as many objects as the document has by then).

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change (a810955c86): no check
reached, the process dead at the first close.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "drain.FCStd")
COUNT = 1500
# The most the document is grown to (the header), and after how many loads in a row that gave
# the timer no moment inside a slice
MOST = 4 * COUNT
GROW_AFTER = 2
# Loads closed from inside a slice, and one more closed and reopened there
CLOSES = 4
# The one of them closed by the command of the window's close, not by closeDocument()
BY_COMMAND = 1
# The slice budget for this run (the header): well past the bar's fifth of a second
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
BUDGET_MS = 1000

state = {"done": False, "cycle": -1, "armed": False, "inside": 0, "closed": 0, "left": 0,
         "reopen": False, "old": [], "gone": 0, "attempt": 0, "retries": 0,
         "count": COUNT, "missed": 0,
         "boxes": []}

WATCH = QtCore.QTimer()
WATCH.setInterval(1)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def watch():
    """Every millisecond: between two slices, and from inside one when the bar runs events."""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        # A close that asks: said, and answered so that the close goes on
        text = box.text() if isinstance(box, QtWidgets.QMessageBox) else type(box).__name__
        state["boxes"].append(text.replace("\n", " ")[:120])
        discard = None
        if isinstance(box, QtWidgets.QMessageBox):
            for button in box.buttons():
                if box.buttonRole(button) == QtWidgets.QMessageBox.DestructiveRole:
                    discard = button
        if discard is not None:
            discard.click()
        else:
            box.reject()
        return
    if not state["armed"]:
        return
    doc = FreeCAD.ActiveDocument
    if doc is None or not doc.Restoring:
        return
    state["armed"] = False
    state["inside"] += 1
    state["missed"] = 0
    close_now(doc)


WATCH.timeout.connect(watch)


def close_now(doc=None):
    try:
        by_command = doc is not None and state["cycle"] == BY_COMMAND
        if doc is not None:
            state["old"].append(doc)
        if by_command:
            # What Ctrl+W runs: the view's own close, which asks its document whether it may.
            # The view goes when the event loop is back where it was asked, and the document
            # with its last view: after the slice, so what is to be seen here is that the
            # command comes back at all -- it asked "save your changes?" of a document that
            # was only opened, and waited for an answer -- and that the document is gone by
            # the next cycle, left alone.
            FreeCADGui.runCommand("Std_CloseActiveWindow")
            state["asked"] = True
        else:
            for name in list(FreeCAD.listDocuments().keys()):
                FreeCAD.closeDocument(name)
            state["left"] += len(FreeCAD.listDocuments())
        state["closed"] += 1
        if state["reopen"]:
            # In the same breath: the same name is a new document's now
            FreeCAD.openDocument(PATH)
    except Exception:
        note("ABORT closing:\n" + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(2500, next_cycle)


def deleted(doc):
    try:
        doc.Name
    except ReferenceError:
        return True
    except Exception:
        return True
    return False


def next_cycle():
    if state["done"]:
        return
    try:
        # The document closed in the cycle before has had its slice unwind
        if state.pop("asked", False):
            state["command"] = len(FreeCAD.listDocuments())
        state["gone"] = sum(1 for doc in state["old"] if deleted(doc))
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        state["cycle"] += 1
        if state["cycle"] > CLOSES:
            QtCore.QTimer.singleShot(200, last_load)
            return
        # The last cycle is the close-and-reopen
        state["reopen"] = state["cycle"] == CLOSES
        FreeCAD.openDocument(PATH)
        # From here on a restoring document is a slice on the stack
        state["armed"] = True
        state["attempt"] += 1
        attempt = state["attempt"]
        QtCore.QTimer.singleShot(8000, lambda: unseen(attempt))
    except Exception:
        note("ABORT cycle %d:\n%s" % (state["cycle"], traceback.format_exc()))
        finish()


def unseen(attempt):
    """A load whose drain went through with the bar never running events inside a slice: the
    fifth of a second can fall between two of them. Not a close of the kind wanted; the cycle is
    done again."""
    if not state["armed"] or state["attempt"] != attempt or state["done"]:
        return
    state["armed"] = False
    state["retries"] += 1
    state["missed"] += 1
    note("INFO cycle %d: the timer was never inside a slice, again (%d)"
         % (state["cycle"], state["retries"]))
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    if state["missed"] >= GROW_AFTER and state["count"] < MOST:
        # A drain through before the bar ran events in it (the header): more work in it
        state["missed"] = 0
        make(min(2 * state["count"], MOST))
        note("INFO the drain gave the timer no moment inside a slice %d times running: the "
             "document is made again with %d objects" % (GROW_AFTER, state["count"]))
    if state["retries"] <= 6:
        state["cycle"] -= 1
    QtCore.QTimer.singleShot(500, next_cycle)


def last_load():
    try:
        WATCH.stop()
        doc = FreeCAD.openDocument(PATH)
        state["last"] = doc.Name
    except Exception:
        note("ABORT last load:\n" + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(15000, verdict)


def verdict():
    try:
        cycles = CLOSES + 1
        check("every close came from inside a slice of the drain",
              state["inside"] == cycles, "%d of %d" % (state["inside"], cycles))
        check("the process lived through every close and came back to its event loop",
              state["closed"] == cycles, "%d of %d" % (state["closed"], cycles))
        check("no document was left over by a close", state["left"] == 0, state["left"])
        check("the window's own close (Std_CloseActiveWindow), from inside a slice, came back "
              "and its document went with the view", state.get("command") == 0,
              state.get("command"))
        check("no close raised a box: a document that was only opened has nothing to ask about",
              not state["boxes"], state["boxes"][:3])
        check("each closed document was deleted once its slice had unwound",
              state["gone"] == len(state["old"]) and state["gone"] == state["inside"],
              "%d of %d" % (state["gone"], len(state["old"])))
        doc = FreeCAD.getDocument(state["last"])
        built = 0
        for obj in doc.Objects:
            view = obj.ViewObject
            if view is None:
                continue
            box = view.getBoundingBox()
            if box.isValid() and box.DiagonalLength > 0:
                built += 1
        check("a load after all of it finishes: every view provider is there and built",
              len(doc.Objects) == state["count"] and built == state["count"],
              "%d of %d objects, %d built" % (len(doc.Objects), state["count"], built))
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    WATCH.stop()
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    if "budget" in state:
        if state["budget"] is None:
            RENDER.RemInt("ProgressiveLoadBudgetMS")
        else:
            RENDER.SetInt("ProgressiveLoadBudgetMS", state["budget"])
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        state["budget"] = (RENDER.GetInt("ProgressiveLoadBudgetMS")
                           if "ProgressiveLoadBudgetMS" in RENDER.GetInts() else None)
        RENDER.SetInt("ProgressiveLoadBudgetMS", BUDGET_MS)
        note("INFO ProgressiveLoad %s, ProgressiveLoadBudgetMS %d for this run (was %s)"
             % (RENDER.GetBool("ProgressiveLoad", True), RENDER.GetInt("ProgressiveLoadBudgetMS"),
                "unset" if state["budget"] is None else state["budget"]))
        make(COUNT)
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


def make(count):
    """The document of 'count' solids, saved to PATH"""
    try:
        doc = FreeCAD.newDocument("Drain")
        for i in range(count):
            kind = i % 3
            if kind == 0:
                obj = doc.addObject("Part::Box", "B%d" % i)
                obj.Length = 20 + (i % 7)
            elif kind == 1:
                obj = doc.addObject("Part::Sphere", "S%d" % i)
                obj.Radius = 8 + 0.01 * i
            else:
                obj = doc.addObject("Part::Cylinder", "C%d" % i)
                obj.Radius = 6 + 0.01 * i
                obj.Height = 30
            obj.Placement.Base = FreeCAD.Vector(70 * (i % 40), 70 * (i // 40), 0)
        doc.recompute()
        doc.saveAs(PATH)
        FreeCAD.closeDocument(doc.Name)
        state["count"] = count
        note("INFO %d objects saved" % count)
    except Exception:
        note("ABORT making the document:\n" + traceback.format_exc())
        finish()


def start():
    build()
    if not state["done"]:
        WATCH.start()
        QtCore.QTimer.singleShot(300, next_cycle)


QtCore.QTimer.singleShot(1000, start)
