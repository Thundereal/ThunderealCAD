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
returned, it is only while a slice of the drain is on the stack. Once it is
closed and reopened in the same breath. After all of it the document is
opened and left to finish.

A slice lets the timer in only when the bar runs events inside it, and the
bar does that a fifth of a second after it last did. The row does not wait
for a slice to be that slow of itself (register 905: on a Mac mini 1 close
of 5 came from inside one, with up to 6000 objects). It makes it so: an
observer told of the first view provider a slice makes sleeps there for
0.3 s, as an add-on's might work there, and the bar's next step, for the
next object of the same slice, runs events. The slice is allowed to go on
that long by its budget (ProgressiveLoadBudgetMS 1000 for this run, put
back at the end). Events run at the end of the open can bring a slice in there,
before the row looks, and one of 1000 ms made every view provider in that one
turn (register 905, a loaded Windows box, 1 open of 5). So the drain is held for
a second and a half after the load (View/TestDrainHoldMS), and until the open
has returned the budget is 1 ms, should it take longer than that.

What is asserted:
  - every close came from inside a slice (the document was restoring when
    the timer closed it);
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
    provider, built.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change (a810955c86): no check
reached, the process dead at the first close.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "drain.FCStd")
COUNT = 600
# Longer than the fifth of a second after which the progress bar runs events again
SLOW = 0.3
# Loads closed from inside a slice, and one more closed and reopened there
CLOSES = 4
# The one of them closed by the command of the window's close, not by closeDocument()
BY_COMMAND = 1
# The slice budget for this run (the header): well past the bar's fifth of a second
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
BUDGET_MS = 1000
# And until an open has returned, and how long the drain waits after the load: no slice comes
# in before the row looks, and one that did would make a few view providers, not all
OPEN_BUDGET_MS = 1
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HOLD_MS = 1500

state = {"done": False, "cycle": -1, "armed": False, "inside": 0, "closed": 0, "left": 0,
         "reopen": False, "old": [], "gone": 0, "slept": False,
         "opening": False, "made": [0, 0],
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


class SlowView:
    """Slow at the first view provider that a slice makes (the header)"""

    def slotCreatedObject(self, _view):
        state["made"][0 if state["opening"] else 1] += 1
        if state["armed"] and not state["slept"]:
            state["slept"] = True
            time.sleep(SLOW)


SLOW_VIEW = SlowView()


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
        state["made"] = [0, 0]
        state["opening"] = True
        RENDER.SetInt("ProgressiveLoadBudgetMS", OPEN_BUDGET_MS)
        FreeCAD.openDocument(PATH)
        RENDER.SetInt("ProgressiveLoadBudgetMS", BUDGET_MS)
        state["opening"] = False
        # From here on a restoring document is a slice on the stack
        state["slept"] = False
        state["armed"] = True
        cycle = state["cycle"]
        QtCore.QTimer.singleShot(20000, lambda: unseen(cycle))
    except Exception:
        note("ABORT cycle %d:\n%s" % (state["cycle"], traceback.format_exc()))
        finish()


def unseen(cycle):
    """The timer was never inside a slice of this load: the row's own making did not work"""
    if not state["armed"] or state["cycle"] != cycle or state["done"]:
        return
    state["armed"] = False
    note("INFO cycle %d: the timer was never inside a slice (an observer slept in it: %s; "
         "view providers made inside the open %d, after it %d, of %d)"
         % (cycle, state["slept"], state["made"][0], state["made"][1], COUNT))
    next_cycle()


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
              len(doc.Objects) == COUNT and built == COUNT,
              "%d of %d objects, %d built" % (len(doc.Objects), COUNT, built))
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    WATCH.stop()
    try:
        FreeCADGui.removeDocumentObserver(SLOW_VIEW)
    except Exception:
        pass  # not added: the document could not be made
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    VIEW.RemInt("TestDrainHoldMS")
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
        VIEW.SetInt("TestDrainHoldMS", HOLD_MS)
        note("INFO ProgressiveLoad %s, ProgressiveLoadBudgetMS %d for this run (was %s)"
             % (RENDER.GetBool("ProgressiveLoad", True), RENDER.GetInt("ProgressiveLoadBudgetMS"),
                "unset" if state["budget"] is None else state["budget"]))
        make()
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


def make():
    """The document of COUNT solids, saved to PATH"""
    try:
        doc = FreeCAD.newDocument("Drain")
        for i in range(COUNT):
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
        note("INFO %d objects saved" % COUNT)
    except Exception:
        note("ABORT making the document:\n" + traceback.format_exc())
        finish()


def start():
    build()
    if not state["done"]:
        FreeCADGui.addDocumentObserver(SLOW_VIEW)
        WATCH.start()
        QtCore.QTimer.singleShot(300, next_cycle)


QtCore.QTimer.singleShot(1000, start)
