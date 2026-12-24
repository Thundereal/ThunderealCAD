"""The sketcher's Fix external geometry takes only the one element that is the lost one for certain.

Register 1048. The command writes a new reference without showing which
element it took, so it takes one only where one element came of the lost
geometry. Where several did -- an edge cut in two -- or where what answers
is only related to it -- the other part of an edge that was split, this part
gone -- which one is meant is the user's to say: the reference is left as it
is, missing, and the command says how many it left.

A plate 60 x 20 x 10 and three cuts one on another; the first notches the
middle of the top back edge, the other two are beside the plate. A sketch on
the top takes three edges of the result as external geometry: the right part
of the back edge, the whole front edge, the whole left edge. Then the first
cut is widened and takes the right part of the back edge away (its left
part, which came of the same edge, stays); the second trims the front edge's
end (one edge came of it); the third notches the left edge in two.

Claims:
  - recomputed, the three external geometries are marked missing;
  - the command, on the three: the front edge's is fixed, on the trimmed
    edge; the other two stay missing, their references as they were;
  - it says that 2 references are left as they are;
  - one step of undo puts the fixed one back as missing.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import Sketcher
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FixExternal"
V = FreeCAD.Vector

state = {"done": False}
SAID = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def hear(notifier, message, level):
    SAID.append((level, notifier, message.strip()))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def edge_from_to(shape, a, b):
    """The straight edge of shape that runs from a to b, as "EdgeN"; None where there is none"""
    ends = sorted([tuple(a), tuple(b)])
    for i, e in enumerate(shape.Edges):
        if len(e.Vertexes) != 2:
            continue
        got = sorted(tuple(v.Point) for v in e.Vertexes)
        if all(abs(g - w) < 1e-6 for p, q in zip(got, ends) for g, w in zip(p, q)):
            return "Edge%d" % (i + 1)
    return None


def box(doc, name, size, at):
    obj = doc.addObject("Part::Box", name)
    obj.Length, obj.Width, obj.Height = size
    obj.Placement.Base = V(*at)
    return obj


def cut(doc, name, base, tool):
    obj = doc.addObject("Part::Cut", name)
    obj.Base, obj.Tool = base, tool
    return obj


def externals(sketch):
    """(missing, reference, ends in the sketch) of each external geometry after the two axes"""
    got = []
    for geo in sketch.ExternalGeo[2:]:
        facade = Sketcher.ExternalGeometryFacade(geo)
        ends = sorted(
            (round(p.x, 6), round(p.y, 6)) for p in (geo.StartPoint, geo.EndPoint)
        )
        got.append((facade.testFlag("Missing"), facade.Ref, ends))
    return got


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0
        )
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        pump(30)
        FreeCAD.Console.AttachObserver(hear)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        gdoc = FreeCADGui.getDocument(DOC)
        plate = box(doc, "Plate", (60, 20, 10), (0, 0, 0))
        back = box(doc, "BackTool", (10, 10, 6), (25, 15, 7))
        front = box(doc, "FrontTool", (15, 10, 6), (50, -5, 27))
        side = box(doc, "SideTool", (10, 4, 6), (-5, 8, 27))
        first = cut(doc, "First", plate, back)
        second = cut(doc, "Second", first, front)
        third = cut(doc, "Third", second, side)
        doc.recompute()
        names = [
            edge_from_to(third.Shape, (35, 20, 10), (60, 20, 10)),
            edge_from_to(third.Shape, (0, 0, 10), (60, 0, 10)),
            edge_from_to(third.Shape, (0, 0, 10), (0, 20, 10)),
        ]
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.Placement = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        if None not in names:
            for name in names:
                sketch.addExternal("Third", name)
        doc.recompute()
        before = externals(sketch)
        if not check(
            "a sketch with three edges of the result as external geometry, none missing",
            None not in names and len(before) == 3 and not any(e[0] for e in before),
            (names, before),
        ):
            return finish()

        back.Length = 40  # to x 65: the right part of the back edge is gone
        front.Placement.Base = V(50, -5, 7)  # the front edge ends at x 50
        side.Placement.Base = V(-5, 8, 7)  # the left edge in two
        doc.recompute()
        pump(20)
        lost = externals(sketch)
        there = (
            edge_from_to(third.Shape, (0, 20, 10), (25, 20, 10)),
            edge_from_to(third.Shape, (0, 0, 10), (50, 0, 10)),
            edge_from_to(third.Shape, (0, 0, 10), (0, 8, 10)),
            edge_from_to(third.Shape, (0, 12, 10), (0, 20, 10)),
        )
        if not check(
            "the cuts changed and recomputed: the three external geometries are missing; "
            "the back edge's other part, the trimmed front edge and the left edge's two "
            "parts are there",
            len(lost) == 3 and all(e[0] for e in lost) and None not in there,
            (lost, there),
        ):
            return finish()

        gdoc.setEdit(sketch.Name)
        pump(120)
        FreeCADGui.Selection.clearSelection()
        for i in range(3):
            FreeCADGui.Selection.addSelection(sketch, "ExternalEdge%d" % (i + 1))
        pump(30)
        del SAID[:]
        undo = doc.UndoCount
        FreeCADGui.runCommand("Sketcher_FixExternal")
        pump(120)
        # the fixed one is listed after the missing ones: each is told by what it holds
        now = externals(sketch)
        fixed = [e for e in now if not e[0]]
        check(
            "the command fixes the front edge's geometry alone: one edge came of it, the "
            "trimmed one, and the geometry is on it",
            len(now) == 3
            and len(fixed) == 1
            and fixed[0][2] == [(0.0, 0.0), (50.0, 0.0)]
            and fixed[0][1] not in [e[1] for e in lost],
            now,
        )
        check(
            "the back edge's stays missing, its reference as it was: the part that is left "
            "is related to the lost one, not the same edge",
            len(now) == 3 and (True, lost[0][1], lost[0][2]) in now,
            (now, lost[0]),
        )
        check(
            "the left edge's stays missing, its reference as it was: two edges came of it",
            len(now) == 3 and (True, lost[2][1], lost[2][2]) in now,
            (now, lost[2]),
        )
        told = [text for level, who, text in SAID if "left as they are" in text]
        check(
            "the command says that 2 references are left as they are",
            len(told) == 1 and "2 external geometry reference(s) left as they are" in told[0],
            (told, [s for s in SAID if s[0] != "Log"][-6:]),
        )
        steps = doc.UndoCount - undo
        doc.undo()
        pump(60)
        again = externals(sketch)
        check(
            "one step of undo puts the fixed one back as missing",
            steps == 1 and len(again) == 3 and all(e[0] for e in again),
            (steps, again),
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
