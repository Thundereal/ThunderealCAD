"""A cosmetic edge erased with the eraser, undone and redone: no crash,
and gone, back, gone (389).

The eraser deleted the edge's record while the copy of the list that the
undo and the transaction log keep held the same record: the log, saving that
copy on its thread, read a deleted record, and FreeCAD crashed -- on every
erase that removed a record. Here as the user does it: the page open, the
edge selected on its view, the eraser's tool button; then Edit > Undo and
Edit > Redo.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    return any(getattr(o, "waitingForResult", lambda: False)() for o in doc.Objects
               if hasattr(o, "waitingForResult"))


def settle(doc, seconds=60):
    end = time.time() + seconds
    pump(0.5)
    while (making(doc) or doc.Recomputing) and time.time() < end:
        pump(0.1)
    pump(1.0)


def edges(view):
    """the view's drawn edges: (name, start, end)"""
    out = []
    for i in range(200):
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        p, q = e.Vertexes[0].Point, e.Vertexes[-1].Point
        out.append(("Edge%d" % i, p, q))
    return out


def vertices(view):
    out = []
    for i in range(400):
        try:
            v = view.getVertexByIndex(i)
        except Exception:
            break
        if v is None:
            break
        out.append(("Vertex%d" % i, v.Point))
    return out


def drawn(view, kind):
    """the element's name in the drawing, found by its shape, not its record"""
    if kind == "a cosmetic edge":
        for name, p, q in edges(view):
            if abs(p.x - q.x) > 5 and abs(p.y - q.y) > 5:
                return name
    elif kind == "a centre line":
        for name, p, q in edges(view):
            if abs(p.x - q.x) < 0.5 and abs(p.x) < 0.5 and abs(p.y - q.y) > 25:
                return name
    else:
        for name, p in vertices(view):
            if abs(abs(p.x) - 5) < 0.5 and abs(abs(p.y) - 5) < 0.5:
                return name
    return None


def records(view, kind):
    return len({"a cosmetic edge": view.CosmeticEdges, "a centre line": view.CenterLines,
                "a cosmetic vertex": view.CosmeticVertexes}[kind])




def run():
    try:
        doc = FreeCAD.newDocument("EraseUndo389")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 40, 30, 20
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = V(0, 0, 1)
        doc.recompute()
        settle(doc)
        doc.openTransaction("Cosmetic line")
        tag = view.makeCosmeticLine(V(-15, -10, 0), V(15, 10, 0))
        doc.commitTransaction()
        doc.recompute()
        settle(doc)
        FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
        pump(2.0)
        kind = "a cosmetic edge"
        name = drawn(view, kind)
        check("the cosmetic edge is drawn", name is not None, name)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, name)
        pump(0.3)
        FreeCADGui.runCommand("TechDraw_CosmeticEraser")
        settle(doc)
        FreeCADGui.Selection.clearSelection()
        check("erased: its record is gone and it is not drawn",
              records(view, kind) == 0 and drawn(view, kind) is None,
              (records(view, kind), drawn(view, kind)))
        FreeCADGui.runCommand("Std_Undo")
        settle(doc)
        doc.recompute()
        settle(doc)
        back = [e.Tag for e in view.CosmeticEdges]
        check("undone: it is back, with its id, and drawn",
              back == [tag] and drawn(view, kind) is not None, (back, tag, drawn(view, kind)))
        FreeCADGui.runCommand("Std_Redo")
        settle(doc)
        doc.recompute()
        settle(doc)
        check("redone: gone again", records(view, kind) == 0 and drawn(view, kind) is None,
              (records(view, kind), drawn(view, kind)))
        check("no crash: the session goes on", True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
