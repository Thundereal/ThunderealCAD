"""A TechDraw extension command given the wrong selection says so (register 619).

Extend Line, Shorten Line and Change Line Attributes with a part's own edge
selected, Thread Hole/Bolt Side with one line, Thread Hole/Bolt Bottom,
Circle Centerlines with a straight line and Cosmetic Intersection Vertex with
one edge did nothing and said nothing -- some of them recorded an empty undo
step. Each now refuses with a box like the shared selection checks':
"Incorrect Selection", one line "<menu text>: select ...".

Claims, a part's view of a box on a default page, a cosmetic line in it:
  - each command above, with that wrong selection: exactly one box, titled
    "Incorrect Selection", its text "<the command's menu text>: select ...";
    no undo step; the view's cosmetic lines and centre lines unchanged;
  - Extend Line with the cosmetic line selected still extends it: no box,
    one undo step.
Each refusal runs twice: by the command's own name, and as its toolbar group
runs it (the group with the entry's index). A group runs its entries' code as
itself; the box names the entry all the same (td-extension-group-entries).

On macOS a message box has no title: Qt drops it there (windowTitle() is ''
whatever the product passes, register 721). The title claim is then that the
box shows no title -- so no other one can reach the user either; every other
claim is the same on every platform.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BOXES = []
# macOS: a QMessageBox has no window title (721); the box must then show none
TITLE = "" if sys.platform == "darwin" else "Incorrect Selection"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def watchdog():
    """a message box: noted and closed"""
    dlg = QtWidgets.QApplication.activeModalWidget()
    if isinstance(dlg, QtWidgets.QMessageBox):
        BOXES.append((dlg.windowTitle(), dlg.text()))
        dlg.accept()


def menu_text(cmd):
    return FreeCADGui.Command.get(cmd).getAction()[0].text().replace("&", "")


def run_cmd(doc, view, subs, cmd, group=None, index=None):
    del BOXES[:]
    FreeCADGui.Selection.clearSelection()
    for s in subs:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, s)
    settle(0.2)
    if group is None:
        FreeCADGui.runCommand(cmd)
    else:
        FreeCADGui.runCommand(group, index)
    settle(1.0)
    return list(BOXES)


def lines(view):
    return (len(view.CosmeticEdges), len(view.CenterLines))


# (command, what is selected, its name in the claim, the toolbar group that
# holds it and its index there -- None for a command in no group)
LINE = "TechDraw_ExtensionExtendShortenLineGroup"
THREADS = "TechDraw_ExtensionThreadsGroup"
CENTRES = "TechDraw_ExtensionCircleCenterLinesGroup"
WRONG = [
    ("TechDraw_ExtensionExtendLine", ["Edge0"], "a part's own edge", LINE, 0),
    ("TechDraw_ExtensionShortenLine", ["Edge0"], "a part's own edge", LINE, 1),
    ("TechDraw_ExtensionChangeLineAttributes", ["Edge0"], "a part's own edge", None, None),
    ("TechDraw_ExtensionThreadHoleSide", ["Edge0"], "one line", THREADS, 0),
    ("TechDraw_ExtensionThreadBoltSide", ["Edge0"], "one line", THREADS, 2),
    ("TechDraw_ExtensionThreadHoleBottom", ["Edge0"], "a straight line", THREADS, 1),
    ("TechDraw_ExtensionThreadBoltBottom", ["Edge0"], "a straight line", THREADS, 3),
    ("TechDraw_ExtensionCircleCenterLines", ["Edge0"], "a straight line", CENTRES, 0),
    ("TechDraw_ExtensionVertexAtIntersection", ["Edge0"], "one edge", None, None),
]
RUNS = [(c, s, w, None, None) for c, s, w, _, _ in WRONG] + \
    [(c, s, w, g, i) for c, s, w, g, i in WRONG if g]


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Wrong")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.5)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        doc.recompute()
        settle(1.5)
        view.makeCosmeticLine(FreeCAD.Vector(-20, -20, 0), FreeCAD.Vector(-5, -20, 0))
        doc.recompute()
        settle(1.0)
        geoms = len(view.getVisibleEdges())
        cosmetic = "Edge%d" % (geoms - 1)
        note("INFO %d visible edges; the cosmetic line is %s" % (geoms, cosmetic))
        if not TITLE:
            note("INFO macOS: a message box has no title here, so each box must show none")

        for cmd, subs, what, group, index in RUNS:
            name = menu_text(cmd)
            label = name if not group else "%s (from %s, %d)" % (name, group, index)
            undo0, lines0 = len(doc.UndoNames), lines(view)
            boxes = run_cmd(doc, view, subs, cmd, group, index)
            check("%s with %s: one box" % (label, what), len(boxes) == 1, boxes)
            if boxes:
                title, text = boxes[0]
                check("%s: titled %s" % (label, TITLE or "with no title (macOS)"),
                      title == TITLE, title)
                check("%s: its line says the command and what to select" % label,
                      text.startswith(name + ": select ") and "\n" not in text, text)
            added = doc.UndoNames[:len(doc.UndoNames) - undo0]
            check("%s: no undo step" % label, not added, added)
            check("%s: the view's lines as they were" % label, lines(view) == lines0,
                  (lines0, lines(view)))

        name = menu_text("TechDraw_ExtensionExtendLine")
        undo0 = len(doc.UndoNames)
        boxes = run_cmd(doc, view, [cosmetic], "TechDraw_ExtensionExtendLine")
        check("%s with the cosmetic line: no box" % name, not boxes, boxes)
        check("%s with the cosmetic line: one undo step" % name,
              len(doc.UndoNames) - undo0 == 1, doc.UndoNames[:2])
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


WATCH = QtCore.QTimer()
WATCH.setInterval(150)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
