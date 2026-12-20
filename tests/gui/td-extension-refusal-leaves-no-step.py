"""A TechDraw extension command that refuses its selection says so, and
leaves no step open (register 627).

The positioning and cascade dimension commands, and the cosmetic arc,
circle, circle through three points, parallel and perpendicular lines,
opened their undo step and then returned on a selection they could not use
-- with no commit or abort. Upstream the step stays open and the next change
folds into it; here the step ends with its command's input (docs/
MultiViewEdit.md sec 12.2, the group rule), so it never did -- the two
claims on it are guards, true before and after. What was wrong here: the
dimension commands' boxes were titled with an internal name ("TechDraw
PosHorizChainDimension"), and the five cosmetic commands said nothing at
all. Each now refuses before its step opens.

A plate seen from above. For each command, given a selection it cannot use
(a vertex for the dimension commands, which take dimensions; one vertex for
the arc and the circles; two vertices for the lines, which take an edge and
a vertex):
  - its box is titled "Incorrect Selection", its line names the command as
    its menu shows it and says what to select;
  - no step is left open;
  - the next change, made in a step of its own ("Move the view"), undoes
    under its own name, and the undo list holds that one step more.
Each runs twice: by its own name, and as its toolbar group runs it (the group
with the entry's index). A group runs its entries' code as itself; the box
names the entry all the same (td-extension-group-entries).
And the group still does its entries' work: with a dimension selected, Insert
Prefix's group at 0 and 1 puts the diameter sign, then the square, in front of
its format spec -- the characters the entries put there, byte for byte.

On macOS a message box has no title: Qt drops it there (windowTitle() is ''
whatever the product passes, register 721). The title claim is then that the
box shows no title -- so no other one, such as an internal name, can reach the
user either; every other claim is the same on every platform.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ExtensionRefusal"
# macOS: a QMessageBox has no window title (721); the box must then show none
TITLE = "" if sys.platform == "darwin" else "Incorrect Selection"
# command, what it is given (view element names, found by kind), the toolbar
# group that holds it and its index there
POS = "TechDraw_ExtensionPosChainDimensionGroup"
CASCADE = "TechDraw_ExtensionCascadeDimensionGroup"
CIRCLES = "TechDraw_ExtensionDrawCirclesGroup"
LINES = "TechDraw_ExtensionLinePPGroup"
COMMANDS = [
    ("TechDraw_ExtensionPosHorizChainDimension", "vertex", POS, 0),
    ("TechDraw_ExtensionPosVertChainDimension", "vertex", POS, 1),
    ("TechDraw_ExtensionPosObliqueChainDimension", "vertex", POS, 2),
    ("TechDraw_ExtensionCascadeHorizDimension", "vertex", CASCADE, 0),
    ("TechDraw_ExtensionCascadeVertDimension", "vertex", CASCADE, 1),
    ("TechDraw_ExtensionCascadeObliqueDimension", "vertex", CASCADE, 2),
    ("TechDraw_ExtensionDrawCosmCircle", "vertex", CIRCLES, 0),
    ("TechDraw_ExtensionDrawCosmArc", "vertex", CIRCLES, 1),
    ("TechDraw_ExtensionDrawCosmCircle3Points", "vertex", CIRCLES, 2),
    ("TechDraw_ExtensionLineParallel", "two vertices", LINES, 0),
    ("TechDraw_ExtensionLinePerpendicular", "two vertices", LINES, 1),
]
RUNS = [(c, g, None, None) for c, g, _, _ in COMMANDS] + \
    [(c, g, grp, i) for c, g, grp, i in COMMANDS]
STATE = {"boxes": []}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = QtCore.QTime.currentTime().addMSecs(int(seconds * 1000))
    while QtCore.QTime.currentTime() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def mw():
    return FreeCADGui.getMainWindow()


def close_box():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        STATE["boxes"].append((w.windowTitle(), w.text()))
        w.close()
    else:
        QtCore.QTimer.singleShot(200, close_box)


def menu_text(command):
    cmd = FreeCADGui.Command.get(command)
    return cmd.getInfo()["menuText"].replace("&", "") if cmd else command


def prefixes(d, page, v):
    dim = d.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(v, "Edge0")]
    page.addView(dim)
    d.recompute()
    settle(1.0)
    spec = dim.FormatSpec
    group = "TechDraw_ExtensionInsertPrefixGroup"
    for index, sign in ((0, "\u2300"), (1, "\u25a1")):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(DOC, "Dim")
        STATE["boxes"] = []
        FreeCADGui.runCommand(group, index)
        settle(0.5)
        spec = sign + spec
        check("Insert Prefix's group at %d puts U+%04X in front of the format spec"
              % (index, ord(sign)),
              dim.FormatSpec == spec and not STATE["boxes"],
              (ascii(dim.FormatSpec), ascii(spec), STATE["boxes"]))


def run():
    try:
        import TechDrawGui  # noqa: F401
        if not TITLE:
            note("INFO macOS: a message box has no title here, so each box must show none")
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "TransactionLogCoalesceSeconds", 0)
        d = FreeCAD.newDocument(DOC)
        plate = d.addObject("Part::Feature", "Plate")
        plate.Shape = Part.makeBox(40, 20, 5)
        page = d.addObject("TechDraw::DrawPage", "Page")
        template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                         "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        v = d.addObject("TechDraw::DrawViewPart", "View")
        page.addView(v)
        v.Source = [plate]
        v.Direction = FreeCAD.Vector(0, 0, 1)
        v.X, v.Y = 140, 110
        d.recompute()
        d.UndoMode = 1
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        FreeCADGui.getDocument(DOC).getObject("Page").show()
        settle(4.0)
        d.clearUndos()
        for command, given, group, index in RUNS:
            name = menu_text(command)
            how = "" if group is None else " (from %s, %d)" % (group, index)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(DOC, "View", "Vertex0")
            if given == "two vertices":
                FreeCADGui.Selection.addSelection(DOC, "View", "Vertex1")
            before = list(d.UndoNames)
            STATE["boxes"] = []
            QtCore.QTimer.singleShot(300, close_box)
            if group is None:
                FreeCADGui.runCommand(command)
            else:
                FreeCADGui.runCommand(group, index)
            settle(0.8)
            boxes = STATE["boxes"]
            check("%s%s refused: its box titled %s, its line naming it"
                  % (name, how, TITLE or "with no title (macOS)"),
                  len(boxes) == 1 and boxes[0][0] == TITLE
                  and boxes[0][1].startswith(name + ":"), boxes)
            check("%s%s refused: no step left open" % (name, how),
                  not d.HasPendingTransaction and FreeCAD.getActiveTransaction() is None,
                  (d.HasPendingTransaction, FreeCAD.getActiveTransaction()))
            d.openTransaction("Move the view")
            v.X = v.X.Value + 1.0
            d.commitTransaction()
            d.recompute()
            after = list(d.UndoNames)
            check("%s%s refused: the next change undoes under its own name, one step"
                  % (name, how),
                  after[:1] == ["Move the view"] and len(after) == len(before) + 1,
                  (after[:3], len(before), len(after)))
            # whatever was left open is gone either way before the next one
            if d.HasPendingTransaction:
                d.abortTransaction()
        prefixes(d, page, v)
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1000, run)
