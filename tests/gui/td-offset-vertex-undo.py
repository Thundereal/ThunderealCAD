"""Add Offset Vertex is one named undo step (register 624).

A plate from (0, 0) to (40, 20) seen from above, its corner vertex picked.
  - Add Offset Vertex, 5 across and 7 up, OK: one undo step, named "Add
    offset vertex", and a cosmetic vertex 5 across and 7 up from the corner.
  - Undo: the vertex gone, nothing open; Redo: back.
  - Add Offset Vertex again, Cancel: no step, no vertex.
On the build before, OK made the vertex with no step at all: Undo did not
take it back.
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "OffsetVertexUndo"
STEP_NAME = "Add offset vertex"
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def view():
    return doc().getObject("View")


def mw():
    return FreeCADGui.getMainWindow()


def cosmetic_count():
    return len(view().CosmeticVertexes)


def vertexes():
    out = []
    for i in range(256):
        try:
            v = view().getVertexByIndex(i)
        except Exception:
            break
        if v is None:
            break
        out.append(v.Point)
    return out


def press(which):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(which)
        if button is not None and button.isVisible():
            button.click()
            return True
    return False


def start_tool():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", STATE["corner"])
    STATE["undo"] = list(doc().UndoNames)
    STATE["count"] = cosmetic_count()
    FreeCADGui.runCommand("TechDraw_CommandAddOffsetVertex")


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5)
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [plate]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.XDirection = FreeCAD.Vector(1, 0, 0)
    v.ScaleType = "Custom"
    v.Scale = 1.0
    v.X, v.Y = 140.0, 110.0
    d.recompute()
    d.UndoMode = 1
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(4000)
def offset_ok():
    pts = vertexes()
    # the corner lowest and leftmost: the view's coordinates are centred
    low = min(range(len(pts)), key=lambda i: (pts[i].x + pts[i].y))
    STATE["corner"] = "Vertex%d" % low
    STATE["at"] = pts[low]
    note("INFO the corner %s at (%.3f, %.3f)" % (STATE["corner"], pts[low].x, pts[low].y))
    doc().clearUndos()
    start_tool()


@step(1500)
def fill_ok():
    sx = mw().findChild(QtWidgets.QDoubleSpinBox, "dSpinBoxX")
    sy = mw().findChild(QtWidgets.QDoubleSpinBox, "dSpinBoxY")
    if not check("Add Offset Vertex's panel is open", sx is not None and sy is not None):
        raise RuntimeError("no panel")
    sx.setValue(5.0)
    sy.setValue(7.0)
    check("OK pressed", press(QtWidgets.QDialogButtonBox.Ok))


@step(1500)
def judge_ok():
    new = list(doc().UndoNames)
    added = new[:len(new) - len(STATE["undo"])]
    check("OK: one undo step, named \"%s\"" % STEP_NAME, added == [STEP_NAME],
          (added, new[:3]))
    check("... nothing left open", not doc().HasPendingTransaction)
    want = STATE["at"] + FreeCAD.Vector(5, 7, 0)
    pts = vertexes()
    check("... a cosmetic vertex 5 across and 7 up from the corner",
          cosmetic_count() == STATE["count"] + 1
          and any(math.hypot(p.x - want.x, p.y - want.y) < 1e-3 for p in pts),
          (cosmetic_count(), [(round(p.x, 3), round(p.y, 3)) for p in pts[-2:]]))
    if doc().UndoCount:
        doc().undo()
        doc().recompute()


@step(1500)
def judge_undo():
    check("Undo: the vertex gone", cosmetic_count() == STATE["count"], cosmetic_count())
    check("... nothing open", not doc().HasPendingTransaction)
    if doc().RedoCount:
        doc().redo()
        doc().recompute()


@step(1500)
def judge_redo():
    check("Redo: the vertex back", cosmetic_count() == STATE["count"] + 1, cosmetic_count())
    start_tool()


@step(1500)
def cancel():
    check("Cancel pressed", press(QtWidgets.QDialogButtonBox.Cancel))


@step(1500)
def judge_cancel():
    check("Cancel: no step", list(doc().UndoNames) == STATE["undo"],
          (doc().UndoNames[:3], STATE["undo"][:3]))
    check("... no vertex, nothing open",
          cosmetic_count() == STATE["count"] and not doc().HasPendingTransaction,
          (cosmetic_count(), doc().HasPendingTransaction))


def finish():
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
