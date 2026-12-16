"""A clipboard copy costs in proportion to what is copied.

Copy writes the selected geometry and its constraints out as a Python script,
which Paste runs. Three things in it grew with the SQUARE of the selection:

  - the command built its table of new geometry ids once per constraint;
  - it looked every constraint's geometry up in the selection by a linear
    search;
  - the converter built each of its two lists by formatting the whole list
    so far, plus one more line, once per element.

A copy of 4000 lines with a constraint each took 0.93 s; of 1000, 0.057 s:
sixteen times as long for four times as much.

Claims:

  - what is copied is what it was: a selection of normal and construction
    geometry with constraints among it, pasted back, comes out as the same
    geometry in the same order, construction as construction, with the same
    constraints on the new geometry;
  - four times as many elements take less than nine times as long (in
    proportion would be four; with the square, sixteen). The fastest of
    three copies is taken at each size.

Scored against the tree before the change: see the commit message.
"""
# gui-test: offscreen
# (scripts/gui-test.cmd: the copy goes through the system clipboard, which a
# desktop may refuse a process -- offscreen, Qt's clipboard is the process's
# own; nothing here reads pixels)
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
SMALL, LARGE = 1000, 4000
LIMIT = 9.0


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle():
    for _ in range(5):
        QtWidgets.QApplication.processEvents()


def idle(seconds):
    """Run the event loop for a while."""
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def round_trip():
    import Part
    import Sketcher

    doc = FreeCAD.newDocument("CopyRoundTrip")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)), False)
    sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 10, 0)), True)
    sk.addGeometry(Part.Circle(V(30, 5, 0), V(0, 0, 1), 4), False)
    sk.addGeometry(Part.LineSegment(V(0, 20, 0), V(10, 20, 0)), True)
    sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
    sk.addConstraint(Sketcher.Constraint("Radius", 2, 4.0))
    sk.addConstraint(Sketcher.Constraint("Distance", 3, 10.0))
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk, 0)
    settle()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(sk, ["Edge1", "Edge2", "Edge3", "Edge4"])
    settle()
    FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)
    if not QtWidgets.QApplication.clipboard().text().startswith("# Copied from sketcher."):
        note("SKIP: the clipboard refused the copy; run offscreen, "
             "where Qt's clipboard is the process's own")
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.resetEdit()
        FreeCAD.closeDocument(doc.Name)
        return False
    FreeCADGui.runCommand("Sketcher_Paste", 0)
    settle()
    doc.recompute()

    kinds = [g.TypeId for g in sk.Geometry]
    check("pasted, the geometry is there twice, in the same order",
          sk.GeometryCount == 8 and kinds[4:] == kinds[:4], kinds)
    flags = [sk.getConstruction(i) for i in range(sk.GeometryCount)]
    check("construction as construction", flags == [False, True, False, True] * 2, flags)
    got = [(c.Type, c.First, c.Second) for c in sk.Constraints]
    want = [("Horizontal", 0), ("Coincident", 0, 1), ("Radius", 2), ("Distance", 3)]
    first = [(t, a) if t != "Coincident" else (t, a, b) for t, a, b in got[:4]]
    second = [(t, a - 4) if t != "Coincident" else (t, a - 4, b - 4) for t, a, b in got[4:]]
    check("and the constraints are on the new geometry as on the old",
          len(got) == 8 and first == want and second == want, got)

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.ActiveDocument.resetEdit()
    FreeCAD.closeDocument(doc.Name)
    return True


def copy_time(count):
    """The fastest of three copies of `count` lines, each with a constraint."""
    import Part
    import Sketcher

    doc = FreeCAD.newDocument("CopyCost%d" % count)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry([Part.LineSegment(V(0, i, 0), V(10, i, 0)) for i in range(count)], False)
    sk.addConstraint([Sketcher.Constraint("Horizontal", i) for i in range(count)])
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk, 0)
    settle()
    FreeCADGui.Selection.clearSelection()
    # In one call, as the user's box selection does (addSelections). The
    # list form addSelection(obj, [subnames]) tells every observer of each
    # edge in turn, and in sketch edit each of those redoes the sketch's
    # highlight: 295 s for these 4000 edges on the Mac mini, 36.5 s on
    # Windows, and the run ended before any copy was timed. What is
    # measured is the copy, not that.
    FreeCADGui.Selection.addSelections([(sk, "Edge%d" % (i + 1)) for i in range(count)])
    settle()
    picked = FreeCADGui.Selection.getSelectionEx("", 0)
    # the element names as mapped (';g1;SKT.Edge1'): the part after the last dot
    names = [n.split(".")[-1]
             for n in sum((list(s.SubElementNames) for s in picked if s.Object == sk), [])]
    if not check("all %d edges are selected before the copies" % count,
                 sorted(names) == sorted("Edge%d" % (i + 1) for i in range(count)),
                 "%d selected" % len(names)):
        FreeCADGui.ActiveDocument.resetEdit()
        FreeCAD.closeDocument(doc.Name)
        return None
    FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)  # warm
    best = None
    for _ in range(3):
        # A program watching the clipboard (Windows) reads each copy, and
        # holds the clipboard open until this thread answers it: the next
        # copy then waits for it, and that wait is not the copy's cost
        idle(0.5)
        start = time.perf_counter()
        FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)
        took = time.perf_counter() - start
        best = took if best is None else min(best, took)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.ActiveDocument.resetEdit()
    FreeCAD.closeDocument(doc.Name)
    return best


def run():
    try:
        import SketcherGui  # noqa: F401  -- registers the commands

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        if round_trip():
            small = copy_time(SMALL)
            # a selection that fell short has said so; nothing to time then
            large = copy_time(LARGE) if small is not None else None
            if small is not None and large is not None:
                ratio = large / small if small > 0 else 0.0
                check("%d elements take less than %g times as long as %d"
                      % (LARGE, LIMIT, SMALL), 0.0 < ratio < LIMIT,
                      "%.3f s and %.3f s: %.1f times" % (large, small, ratio))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())

    try:
        FreeCADGui.Selection.clearSelection()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)



def clipboard_is_the_runs():
    """This test writes the clipboard. Only a run's own may be written: Qt's
    offscreen platform keeps a clipboard of the process's own, and
    gui-test.sh's Xvfb or headless compositor is the run's own
    (GT_PRIVATE_DISPLAY=1). A real window anywhere else -- a Windows hidden
    desktop shares its window station's clipboard, a Mac account has one --
    has the user's, and what the user copied is not overwritten."""
    return (QtWidgets.QApplication.platformName() == "offscreen"
            or os.environ.get("GT_PRIVATE_DISPLAY") == "1")


def guarded(entry):
    def start():
        if not clipboard_is_the_runs():
            note("SKIP this test writes the clipboard, and this run's clipboard is the user's "
                 "own (platform %s)" % QtWidgets.QApplication.platformName())
            note("DONE")
            QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)
            return
        platform = QtWidgets.QApplication.platformName()
        note("INFO the clipboard is this run's own: %s" % (
            "platform offscreen" if platform == "offscreen"
            else "GT_PRIVATE_DISPLAY=1 (platform %s)" % platform))
        entry()
    return start


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, guarded(run))
