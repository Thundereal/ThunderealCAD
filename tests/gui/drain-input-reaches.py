"""Input reaches the window while a progressive load's drain runs.

The progress bar's input filter swallows every key on the GUI thread and the
main window's close while a sequence owns the GUI thread -- a file read, a
recompute: the loop that keeps the thread must not be re-entered by the
user. It is installed by such a sequence and held through the teardown's
grace period, and the teardown waits for every sequence to end. A
progressive load's drain is a sequence too, sliced on the event loop so the
window stays usable (KeepInteractive), and it kept the file read's filter
alive for as long as it ran: no key reached any widget, and the window's
close was refused without a word, for the whole drain -- with the drain's
builds claimed by the pre-mesh (register 298) that is as long as a mesh
helper takes. Now the filter acts only while a sequence owning the GUI
thread lives (Base::SequencerManager::blockingCount).

What is done: a file made by a headless FreeCADCmd holds "Nest", a compound
the drain claims and a helper meshes for some seconds (as in
drain-claim-quit.py). How many holes take that long is the kernel's affair and
the machine's, and is looked for: such files are opened, each with more holes
than the one before it, until the drain of one is long enough. A last file with
as many, no shape of it met before, is opened; once the claim is out:
  - text is typed into a line edit of a window of the test's own;
  - Delete is pressed with Nest selected and the tree focused: the key
    reaches Std_Delete, which the edit guard refuses for a loading
    document;
  - Nest is renamed by keyboard in the tree (F2, a new name, Enter), and a
    new Label is typed into the property editor (Enter): each is refused by
    the edit guard (register 308) before the Label changes, with no box;
  - a blocking sequence is started (Base.ProgressIndicator, made on the GUI
    thread): while it runs, the typed text and the main window's close are
    swallowed, as before.
After the drain the blocking sequence is tried again, with nothing else
running.

What is asserted:
  - the claim was out (the drain running) while the keys were typed;
  - the text typed during the drain reached the line edit;
  - Delete during the drain left Nest in the document;
  - the F2 rename and the Label typed into the property editor were each
    refused by the edit guard, opened no modal box, and left Nest labelled
    Nest, the widget showing Nest; the drain was still running after them;
  - during a blocking sequence, during the drain and after it, the text
    did not reach the line edit and the main window's close was refused.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "input-reaches.FCStd")
HOLES = int(os.environ.get("GT_HOLES", "3000"))  # the first tried
MOST_HOLES = 30000
DRAIN = 4.0  # s that the drain is to take, the typing takes some 2
PREMESH = "a shape pre-meshed at an open"
VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals")
REFUSAL = re.compile(r"(Std_Delete.*|.*still loading.*)")
GUARD = "still being filled in"

MAKER = r"""
import math
import FreeCAD, Part

HOLES = %d


def plate(index):
    side = int(math.ceil(math.sqrt(HOLES)))
    pitch = 10.0 + 0.01 * index + 0.001 * %d
    size = pitch * (side + 1)
    wires = [Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(size, 0, 0),
                               FreeCAD.Vector(size, size, 0), FreeCAD.Vector(0, size, 0),
                               FreeCAD.Vector(0, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(FreeCAD.Vector(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             FreeCAD.Vector(0, 0, 1), 3.0)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))


doc = FreeCAD.newDocument("InputReaches")
obj = doc.addObject("Part::Feature", "Nest")
first = plate(0)
obj.Shape = Part.makeCompound([first, plate(1), first.translated(FreeCAD.Vector(0, 0, 10)),
                               first.Faces[0]])
doc.recompute()
doc.saveAs(%r)
print("MADE")
"""

state = {"done": False, "drained": False, "said": [], "edit": None, "after": False,
         "guard": [], "modals": []}
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if VISUAL.search(msg):
        state["drained"] = True
    m = REFUSAL.search(msg)
    if m:
        state["said"].append(m.group(1).strip()[:160])
    if GUARD in msg:
        state["guard"].append(msg.strip()[:160])


def watchdog():
    """A modal box is noted and closed: a test must not wait on one."""
    if state["done"]:
        return
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        text = box.windowTitle()
        if isinstance(box, QtWidgets.QMessageBox):
            text += ": " + box.text()
        state["modals"].append(text[:200])
        box.reject()
    QtCore.QTimer.singleShot(50, watchdog)


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def find(model, parent, text):
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        if str(model.data(index, QtCore.Qt.DisplayRole)) == text:
            return index
        if model.rowCount(index):
            inner = find(model, index, text)
            if inner is not None:
                return inner
    return None


def property_editor():
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if view.metaObject().className() == "Gui::PropertyEditor::PropertyEditor" \
                and view.isVisible() and view.model() is not None \
                and find(view.model(), QtCore.QModelIndex(), "Label") is not None:
            return view
    return None


def model_tree():
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if view.metaObject().className() == "Gui::TreeWidget" and view.isVisible():
            return view
    return None


def item_of(tree, label):
    found = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
    return found[0] if found else None


def select_nest(doc):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Nest")
    pump(0.3)


def verdict(what, doc, shown):
    nest = doc.getObject("Nest")
    check("%s during the drain: refused by the edit guard" % what, bool(state["guard"]),
          state["guard"][:1])
    check("%s during the drain: no modal box opened" % what, not state["modals"],
          state["modals"])
    check("%s during the drain: Nest kept its Label" % what,
          nest is not None and nest.Label == "Nest", nest.Label if nest else None)
    check("%s during the drain: the widget shows Nest" % what, shown == "Nest", repr(shown))
    del state["guard"][:]
    del state["modals"][:]
    # a step that wrote must not decide the next one's outcome
    if nest is not None and nest.Label != "Nest":
        nest.Label = "Nest"
        pump(0.3)


def tree_rename(doc):
    del state["guard"][:]
    del state["modals"][:]
    select_nest(doc)
    tree = model_tree()
    item = item_of(tree, "Nest") if tree else None
    if item is None:
        check("F2 rename in the tree: found", False, "no tree item Nest")
        return
    FreeCADGui.getMainWindow().activateWindow()
    tree.setCurrentItem(item)
    tree.setFocus()
    pump(0.1)
    QtTest.QTest.keyClick(tree, QtCore.Qt.Key_F2)
    pump(0.3)
    edit = QtWidgets.QApplication.focusWidget()
    if not isinstance(edit, QtWidgets.QLineEdit):
        # F2 goes nowhere when no window of FreeCAD holds the focus: open the
        # editor F2 opens (the rename commits through setData either way)
        note("INFO F2 opened no editor (focus %s); editItem used"
             % (type(edit).__name__ if edit else None))
        tree.editItem(item, 0)
        pump(0.3)
        edit = tree.viewport().findChild(QtWidgets.QLineEdit) or \
            QtWidgets.QApplication.focusWidget()
    if not isinstance(edit, QtWidgets.QLineEdit):
        check("F2 rename in the tree: the editor opened", False, type(edit).__name__)
        return
    edit.setFocus()
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, "Renamed")
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.5)
    item = item_of(tree, "Nest")
    verdict("an F2 rename in the tree", doc, item.text(0) if item else None)


def property_label(doc):
    del state["guard"][:]
    del state["modals"][:]
    select_nest(doc)
    view = property_editor()
    if view is None:
        check("a Label typed into the property editor: found", False,
              "no property editor showing Label")
        return
    model = view.model()
    name = find(model, QtCore.QModelIndex(), "Label")
    index = model.index(name.row(), 1, name.parent())
    view.setCurrentIndex(index)
    view.clicked.emit(index)
    pump(0.3)
    box = view.indexWidget(index)
    edit = box if isinstance(box, QtWidgets.QLineEdit) else \
        (box.findChild(QtWidgets.QLineEdit) if box else None)
    if edit is None:
        edit = QtWidgets.QApplication.focusWidget()
    if not isinstance(edit, QtWidgets.QLineEdit):
        check("a Label typed into the property editor: the editor opened", False,
              type(edit).__name__ if edit else None)
        return
    edit.setFocus()
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, "Renamed")
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.5)
    name = find(model, QtCore.QModelIndex(), "Label")
    shown = model.data(model.index(name.row(), 1, name.parent()), QtCore.Qt.DisplayRole)
    verdict("a Label typed into the property editor", doc, str(shown))


def calls():
    return Part.meshServiceInfo().get("Calls", {}).get(PREMESH, 0)


def line_edit():
    if state["edit"] is None:
        edit = QtWidgets.QLineEdit()
        edit.setWindowTitle("drain-input-reaches")
        edit.resize(300, 30)
        edit.show()
        state["edit"] = edit
    edit = state["edit"]
    edit.clear()
    edit.activateWindow()
    edit.setFocus()
    QtWidgets.QApplication.processEvents()
    return edit


def typed(text):
    edit = line_edit()
    QtTest.QTest.keyClicks(edit, text)
    return edit.text()


def blocking(when):
    """A sequence owning the GUI thread: keys and the close are swallowed."""
    mw = FreeCADGui.getMainWindow()
    seq = FreeCAD.Base.ProgressIndicator()
    seq.start("a blocking sequence", 10)
    try:
        got = typed("xyz")
        mw.close()
        open_docs = list(FreeCAD.listDocuments().keys())
        visible = mw.isVisible()
    finally:
        seq.stop()
    check("during a blocking sequence %s the text did not reach the line edit" % when,
          got == "", repr(got))
    check("during a blocking sequence %s the main window's close was refused" % when,
          visible and open_docs, "visible %s, documents %s" % (visible, open_docs))


def during():
    try:
        doc = FreeCAD.ActiveDocument
        out = not state["drained"] and bool(doc and doc.LiveImport)
        check("the drain was running (claim out, document loading)", out,
              "drained %s" % state["drained"])
        got = typed("abc")
        check("the text typed during the drain reached the line edit", got == "abc", repr(got))

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Nest")
        mw = FreeCADGui.getMainWindow()
        tree = None
        for view in mw.findChildren(QtWidgets.QTreeWidget):
            if view.isVisible():
                tree = view
                break
        mw.activateWindow()
        if tree is not None:
            tree.setFocus()
        QtWidgets.QApplication.processEvents()
        focus = QtWidgets.QApplication.focusWidget()
        QtTest.QTest.keyClick(mw.windowHandle(), QtCore.Qt.Key_Delete)
        QtWidgets.QApplication.processEvents()
        check("Delete during the drain left Nest in the document",
              doc.getObject("Nest") is not None,
              "focus %s; said %s" % (type(focus).__name__ if focus else None, state["said"]))
        note("INFO Delete during the drain: Nest %s; said %s"
             % ("kept" if doc.getObject("Nest") else "DELETED", state["said"]))

        tree_rename(doc)
        property_label(doc)
        check("the drain was still running after the keyboard edits",
              not state["drained"] and bool(doc.LiveImport), "drained %s" % state["drained"])

        blocking("during the drain")
        if state["drained"]:
            note("INFO the drain ended while the claims were taken")
        QtCore.QTimer.singleShot(50, after)
    except Exception:
        note("ABORT during:\n" + traceback.format_exc())
        finish()


def after(began=None):
    if began is None:
        began = time.monotonic()
    if not state["drained"]:
        if time.monotonic() - began < 120:
            QtCore.QTimer.singleShot(50, lambda: after(began))
            return
        check("the drain ended", False, "not in 120 s")
        finish()
        return
    # past the grace period of the drain's indicator
    QtCore.QTimer.singleShot(1000, after_drain)


def after_drain():
    try:
        blocking("after the drain")
    except Exception:
        note("ABORT after:\n" + traceback.format_exc())
    finish()


def watch(before, began):
    if state["done"]:
        return
    if state["drained"]:
        check("the drain was running (claim out, document loading)", False,
              "the drain ended first")
        finish()
        return
    if calls() <= before:
        if time.monotonic() - began < 30:
            QtCore.QTimer.singleShot(10, lambda: watch(before, began))
        else:
            check("the drain was running (claim out, document loading)", False,
                  "no call in 30 s")
            finish()
        return
    QtCore.QTimer.singleShot(300, during)


def finish():
    if state["done"]:
        return
    state["done"] = True
    RENDER.RemInt("CoarseDeferFaces")
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


def make(number, holes):
    """The file, by a headless program: number is of no shape's making twice"""
    from freecad import hiddenprocess
    script = os.path.join(OUT, "make_input_reaches.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(MAKER % (holes, number, PATH))
    if os.path.exists(PATH):
        os.remove(PATH)
    cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
    exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
    if not os.path.exists(exe):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
    proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
    return check("the file %d was made headless" % number, os.path.exists(PATH),
                 "rc %s %s" % (proc.returncode, proc.stderr[-500:]))


def enough_holes():
    """How many holes keep the drain busy for DRAIN seconds here; 0 where no file is made"""
    holes = HOLES
    for number in range(1, 7):
        if not make(number, holes):
            return 0
        began = time.monotonic()
        name = FreeCAD.openDocument(PATH).Name
        while not state["drained"] and time.monotonic() - began < 60:
            pump(0.02)
        took = time.monotonic() - began
        FreeCAD.closeDocument(name)
        state["drained"] = False
        note("INFO %d holes: drained after %.2f s" % (holes, took))
        if took >= DRAIN or holes >= MOST_HOLES:
            break
        holes = min(int(holes * min(max(DRAIN / took, 1.3), 3.0)), MOST_HOLES)
    for heard in ("said", "guard", "modals"):
        del state[heard][:]
    return holes


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        RENDER.SetBool("ProgressiveLoad", True)
        RENDER.SetBool("PreMeshOnLoad", True)
        RENDER.SetInt("CoarseDeferFaces", 100000)
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        QtCore.QTimer.singleShot(50, watchdog)
        holes = enough_holes()
        if not holes or not make(0, holes):
            finish()
            return
        before = calls()
        FreeCAD.openDocument(PATH)
        QtCore.QTimer.singleShot(0, lambda: watch(before, time.monotonic()))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


QtCore.QTimer.singleShot(1500, build)
