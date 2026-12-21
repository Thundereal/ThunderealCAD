"""The link commands' test does not make the tree catch up when nothing is selected (register 840).

The main window asks every command whether it is active about four times a
second (MainWindow::_updateActions). Std_LinkReplace and Std_LinkUnlink
answer through TreeWidget::getSelection(), which first makes the tree catch
up synchronously -- every item for every object made since it last did --
and they did so with nothing selected too. After a progressive load the
first such ask built the whole tree in that one turn: 0.46 s for 18,000
objects on dell, 0.6-0.77 s on a Mac (mini's trace).

What is done: objects are made with no event loop turn in between, so the
tree has them all pending; then, with nothing selected, each link command
is asked whether it is active. The Tree log (at Log level) says when the
tree runs its update ("begin update status").

What is asserted:
  - with nothing selected, neither command makes the tree update, and
    neither is active;
  - the ask takes under 20 ms with 3000 objects pending;
and, that the commands still work where they apply:
  - a box selected inside a group: Std_LinkReplace is active;
  - a link to the box selected inside the group: Std_LinkUnlink is active.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: the tree updates in the ask, and the ask takes
the tree's whole catch-up.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PENDING = int(os.environ.get("GT_PENDING", "3000"))
BOUND = 0.020


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


class TreeUpdates:
    """Counts the tree's "begin update status" log lines."""

    def __init__(self):
        self.n = 0

    def __call__(self, notifier, msg, level):
        if "begin update status" in msg:
            self.n += 1


def ask(name, updates):
    cmd = FreeCADGui.Command.get(name)
    before = updates.n
    t0 = time.monotonic()
    active = cmd.isActive()
    took = time.monotonic() - t0
    return active, updates.n - before, took


def run():
    FreeCAD.setLogLevel("Tree", "Log")
    updates = TreeUpdates()
    FreeCAD.Console.AttachObserver(updates)
    try:
        doc = FreeCAD.newDocument("Flush")
        pump(1.0)
        FreeCADGui.Selection.clearSelection()
        for name in ("Std_LinkReplace", "Std_LinkUnlink"):
            # made with no turn in between: the tree has them all to catch
            # up on, a batch of its own for each command
            for i in range(PENDING):
                doc.addObject("Part::Feature", "F")
            active, flushed, took = ask(name, updates)
            note("INFO nothing selected, %d objects pending: %s.isActive() %s, the tree updated"
                 " %d times in it, %.3f s" % (PENDING, name, active, flushed, took))
            check("nothing selected: %s does not make the tree update" % name, flushed == 0,
                  "%d updates" % flushed)
            check("nothing selected: %s is not active" % name, not active, active)
            check("nothing selected: %s answers in under %d ms with %d objects pending"
                  % (name, BOUND * 1e3, PENDING), took < BOUND, "%.3f s" % took)
        pump(2.0)

        # where the commands apply they still do
        import Part
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        box = doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(1, 1, 1)
        group.addObject(box)
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = box
        group.addObject(link)
        doc.recompute()
        pump(1.0)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Group", "Box.")
        pump(0.5)
        active = FreeCADGui.Command.get("Std_LinkReplace").isActive()
        check("a box selected inside a group: Std_LinkReplace is active", active, active)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Group", "Link.")
        pump(0.5)
        active = FreeCADGui.Command.get("Std_LinkUnlink").isActive()
        check("a link to the box selected inside the group: Std_LinkUnlink is active", active,
              active)
        FreeCADGui.Selection.clearSelection()
    finally:
        FreeCAD.Console.DetachObserver(updates)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
