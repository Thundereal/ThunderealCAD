"""The dependency graph finds Graphviz with its setting unset (register 795).

GraphvizView read the Graphviz folder setting (Preferences, Paths/Graphviz),
whose default was "/usr/bin" on Linux and empty elsewhere: unset on Windows
and macOS the program run was "/dot", which is nowhere, and every dependency
graph said "Graphviz not found" -- also where a conda package had put dot and
unflatten beside FreeCAD, or on the PATH.

As ruled (notes, 2026-12-21): with the setting unset, the application's own
folder first (where conda puts them), then the PATH; a set folder still wins.

A new user's profile, the setting unset, a document with a box. Claims:
  - the dependency graph opens with no "Graphviz not found" box, and draws;
  - the setting set to a folder with no Graphviz in it: the box comes up,
    though the PATH has Graphviz -- the folder set is the one used.

The test's run-time environment has Graphviz on the PATH (the conda env; on
Linux /usr/bin), not in the application's folder of a build tree; the order of
the two is the C++ test GraphvizProgram's. SKIP where neither place has it.
Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import shutil
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATHS = "User parameter:BaseApp/Preferences/Paths"
# the box's text: its title is not shown on macOS, where QMessageBox gives
# windowTitle() as '' (mini's run: the box came up, its title empty)
NOT_FOUND = "Graphviz couldn't be found"
counts = {"pass": 0, "fail": 0}
seen = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def sweep():
    """Answers No to every message box, noting its text"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            seen.append(w.text())
            no = w.button(QtWidgets.QMessageBox.No)
            if no is not None:
                no.click()
            else:
                w.close()


sweeper = QtCore.QTimer()
sweeper.setInterval(200)
sweeper.timeout.connect(sweep)


def graph_views():
    return [w for w in mw().findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == "Gui::GraphvizView"]


def close_graph_views():
    for v in graph_views():
        holder = v.parentWidget()
        (holder if holder is not None else v).close()
    settle(0.5)


def drawn(view):
    """How many pixels of the graph's view differ from its corner's colour"""
    gv = view.findChild(QtWidgets.QGraphicsView)
    if gv is None:
        return -1
    img = gv.viewport().grab().toImage()
    bg = img.pixel(1, 1)
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            if img.pixel(x, y) != bg:
                n += 1
    return n


def dependency_graph():
    del seen[:]
    FreeCADGui.runCommand("Std_DependencyGraph")
    settle(6)
    return graph_views()


def run():
    own = QtCore.QCoreApplication.applicationDirPath()
    if not (shutil.which("dot") or shutil.which("dot", path=own)):
        note("SKIP no Graphviz here: 'dot' is neither beside the program (%s) nor on the PATH" % own)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)
        return
    try:
        grp = FreeCAD.ParamGet(PATHS)
        check("a new user's profile: the Graphviz setting is unset",
              grp.GetString("Graphviz") == "", grp.GetString("Graphviz"))
        doc = FreeCAD.newDocument("Graphviz")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Cylinder", "Cylinder")
        doc.recompute()
        settle(1.5)
        sweeper.start()

        views = dependency_graph()
        check("unset: no %r box" % NOT_FOUND, not any(NOT_FOUND in t for t in seen), seen)
        if check("unset: the dependency graph is open", len(views) == 1, len(views)):
            n = drawn(views[0])
            check("unset: the graph is drawn", n > 50, n)
        close_graph_views()

        empty = tempfile.mkdtemp(prefix="no-graphviz-", dir=OUT)
        grp.SetString("Graphviz", empty)
        dependency_graph()
        check("set to a folder with no Graphviz: the %r box comes up" % NOT_FOUND,
              any(NOT_FOUND in t for t in seen), seen)
        close_graph_views()
        grp.RemString("Graphviz")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        sweeper.stop()
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
