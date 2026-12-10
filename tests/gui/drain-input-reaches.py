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
drain-claim-quit.py). It is opened; once the claim is out:
  - text is typed into a line edit of a window of the test's own;
  - Delete is pressed with Nest selected and the tree focused: the key
    reaches Std_Delete, which the edit guard refuses for a loading
    document;
  - a blocking sequence is started (Base.ProgressIndicator, made on the GUI
    thread): while it runs, the typed text and the main window's close are
    swallowed, as before.
After the drain the blocking sequence is tried again, with nothing else
running.

What is asserted:
  - the claim was out (the drain running) while the keys were typed;
  - the text typed during the drain reached the line edit;
  - Delete during the drain left Nest in the document;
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
HOLES = int(os.environ.get("GT_HOLES", "3000"))
PREMESH = "a shape pre-meshed at an open"
VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals")
REFUSAL = re.compile(r"(Std_Delete.*|.*still loading.*)")

MAKER = r"""
import math
import FreeCAD, Part

HOLES = %d


def plate(index):
    side = int(math.ceil(math.sqrt(HOLES)))
    pitch = 10.0 + 0.01 * index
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
obj.Shape = Part.makeCompound([Part.makeCompound([first, plate(1)]),
                               Part.makeCompound([first.translated(FreeCAD.Vector(0, 0, 10))])])
doc.recompute()
doc.saveAs(%r)
print("MADE")
"""

state = {"done": False, "drained": False, "said": [], "edit": None, "after": False}
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")


def note(msg):
    with open(RESULT, "a") as f:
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
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_input_reaches.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (HOLES, PATH))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        if not check("the file was made headless", os.path.exists(PATH),
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
        before = calls()
        FreeCAD.openDocument(PATH)
        QtCore.QTimer.singleShot(0, lambda: watch(before, time.monotonic()))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


QtCore.QTimer.singleShot(1500, build)
