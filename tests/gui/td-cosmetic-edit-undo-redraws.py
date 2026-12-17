# SPDX-License-Identifier: LGPL-2.1-or-later
"""An undo or a redo of Extend Line or Shorten Line draws the line it puts back.

Register 617 (opwin, stage 17): Extend Line on a 24 mm cosmetic line, then Undo.
The document's line went back to 24 mm, its record and its id with it, but the
view went on drawing the 28 mm line, even after a recompute. Extend and Shorten
take a cosmetic line out and add a new one; the undo puts the records back and
nothing redrew the view from them.

A box seen from the top, a horizontal cosmetic line above it and a centre line
through two of its corners. Claims, for Extend Line and Shorten Line on each:
  - the command changes the drawn line's length by twice the stretch;
  - an undo puts the drawn line back as it was -- in the view's geometry (what a
    selection reads) and on the page -- and the record with it;
  - a recompute after the undo leaves it so;
  - a redo draws the changed line again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CosmeticUndoRedraws"
STATE = {"done": False, "keep": []}
EDGE = QtWidgets.QGraphicsItem.UserType + 103
V = FreeCAD.Vector
VIEW_X, VIEW_Y = 120.0, 120.0
LINE_Y = 15.0  # the cosmetic line, above the box, in view units
TOL = 1e-3


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def name_of(view, tag, getter):
    for i in range(len(view.getEdgeNames())):
        try:
            line = getattr(view, getter)("Edge%d" % i)
        except Exception:
            continue
        if line is not None and line.Tag == tag:
            return "Edge%d" % i
    return None


def drawn(view, tag, getter):
    """(selection name, length of the edge the view holds for the record)"""
    sub = name_of(view, tag, getter)
    if sub is None:
        return None, None
    return sub, view.getEdgeBySelection(sub).Length


def page_line_length():
    """the length on the page of the horizontal edge drawn at the cosmetic
    line's height, in mm: a horizontal edge's box is its line and the same
    band all round, so its length is the long side less the short one"""
    gv = page_view()
    if gv is None:
        return None
    its = gv.scene().items()
    STATE["keep"].append(its)
    want_y = -(VIEW_Y + LINE_Y) * 10.0
    found = []
    for it in its:
        if it.type() != EDGE or not it.isVisible():
            continue
        r = it.sceneBoundingRect()
        if abs(r.center().y() - want_y) < 5.0 and r.width() > r.height():
            found.append((r.width() - r.height()) / 10.0)
    return found[0] if len(found) == 1 else found or None


def record_length(view, tag):
    for ce in view.CosmeticEdges:
        if ce.Tag == tag:
            return (ce.End - ce.Start).Length
    return None


def make():
    doc = FreeCAD.newDocument(DOC)
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(40, 20, 10)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = VIEW_X, VIEW_Y
    doc.recompute()
    settle(4)
    doc.recompute()
    settle(1)
    line = view.makeCosmeticLine(V(-12, LINE_Y, 0), V(12, LINE_Y, 0))
    # mode 2: through two points
    view.makeCenterLine(["Vertex0", "Vertex1"], 2)
    centre = view.CenterLines[-1].Tag
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, view, line, centre


def run_command(doc, view, sub, command):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    settle(0.3)
    FreeCADGui.runCommand(command, 0)
    settle(1.5)
    FreeCADGui.Selection.clearSelection()


def state(view, kind, tag):
    """what the view holds and draws for the line now: (tag, geometry
    length, page length or None, record length or None)"""
    getter = "getCosmeticEdgeBySelection" if kind == "cosmetic" else "getCenterLineBySelection"
    if kind == "cosmetic":
        # Extend and Shorten give a cosmetic line a new record: the one there
        tags = [ce.Tag for ce in view.CosmeticEdges]
        tag = tags[0] if len(tags) == 1 else tag
    _, length = drawn(view, tag, getter)
    page = page_line_length() if kind == "cosmetic" else None
    rec = record_length(view, tag) if kind == "cosmetic" else None
    return tag, length, page, rec


def near(a, b):
    return a is not None and b is not None and not isinstance(a, list) \
        and abs(a - b) < TOL * 10


def scenario(doc, view, kind, tag, command, sign):
    label = "%s, %s" % ("the cosmetic line" if kind == "cosmetic" else "the centre line",
                        "Extend Line" if sign > 0 else "Shorten Line")
    getter = "getCosmeticEdgeBySelection" if kind == "cosmetic" else "getCenterLineBySelection"
    before = state(view, kind, tag)
    sub, _ = drawn(view, before[0], getter)
    if not check("%s: the line is on the page" % label, sub is not None, before):
        return
    run_command(doc, view, sub, "TechDraw_Extension%sLine" % command)
    after = state(view, kind, before[0])
    note("INFO %s: before %s, after %s" % (label, before, after))
    changed = after[1] is not None and before[1] is not None \
        and abs(after[1] - before[1]) > 0.5 and (after[1] > before[1]) == (sign > 0)
    check("%s: the drawn line is %s" % (label, "longer" if sign > 0 else "shorter"), changed,
          (before[1], after[1]))
    doc.undo()
    settle(1.5)
    undone = state(view, kind, before[0])
    note("INFO %s: after the undo %s" % (label, undone))
    check("%s, undone: the view's geometry is the line as it was" % label,
          near(undone[1], before[1]), (undone[1], before[1]))
    if kind == "cosmetic":
        check("%s, undone: the page draws the line as it was" % label,
              near(undone[2], before[2]), (undone[2], before[2]))
        check("%s, undone: its record is as it was" % label,
              undone[0] == before[0] and near(undone[3], before[3]), (undone, before))
    doc.recompute()
    settle(2)
    again = state(view, kind, before[0])
    check("%s, undone and recomputed: the line as it was" % label,
          near(again[1], before[1]) and (kind != "cosmetic" or near(again[2], before[2])),
          (again, before))
    doc.redo()
    settle(1.5)
    redone = state(view, kind, before[0])
    check("%s, redone: the changed line is drawn again" % label,
          near(redone[1], after[1]) and (kind != "cosmetic" or near(redone[2], after[2])),
          (redone, after))
    # back to where it started, for the next row
    doc.undo()
    settle(1.5)
    doc.recompute()
    settle(1)


def run():
    try:
        doc, view, line, centre = make()
        for kind, tag in (("cosmetic", line), ("centre", centre)):
            for command, sign in (("Extend", 1), ("Shorten", -1)):
                scenario(doc, view, kind, tag, command, sign)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
