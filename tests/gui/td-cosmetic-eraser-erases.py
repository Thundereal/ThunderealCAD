"""The cosmetic eraser erases: the record goes, and stays gone (389).

The user, on a TechDraw page of the Windows stage: "if I remove it using
the TechDraw_CosmeticEraser tool button, it is gone and a few dimension
object got touched. If I refresh with worker recompute, the edge comes
right back."

The eraser takes what to erase from the DRAWN geometry, by the id the
drawing names it by. After a worker's recompute was put in, before 371,
that id named no record: nothing was removed, nothing said so, and the
recompute the eraser ran drew the edge again from its record.

A box seen from above with a cosmetic line (the one diagonal), a centre
line (the vertical through the middle) and a cosmetic vertex (at 5, 5),
and a dimension on two of the box's corners. Saved, opened with workers on,
and a worker's recompute put in first -- the user's state. Then for each of
the three, as the user does it -- selected on the view, the eraser's tool
button pressed:
  - its record is gone (one fewer), and it is no longer drawn;
  - it stays gone after another worker recompute, after the document is
    saved and opened again, and after an undo and a redo of something else;
  - (3) which objects the erase leaves touched, and that a recompute clears
    them (INFO and a claim).
And (2): an element whose record is not there -- removed behind the
drawing's back -- is not erased silently: the eraser says so, once, and so
does the Delete key.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector
STATE = {}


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


def by_worker(doc):
    """a worker's recompute of the document, put in"""
    box = doc.getObject("Box")
    box.Height = box.Height.Value + 1
    pool = FreeCAD.workerPool(doc)
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.5)
    end = time.time() + 120
    while (pool.recomputing() or making(doc)) and time.time() < end:
        pump(0.1)
    settle(doc)
    return pool.recomputeInfo()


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


def report():
    w = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return w.toPlainText() if w else ""


def erase(doc, kind):
    """as the user: the element selected on the view, the eraser's button"""
    view = doc.getObject("View")
    name = drawn(view, kind)
    FreeCADGui.Selection.clearSelection()
    if name:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, name)
    pump(0.3)
    FreeCADGui.runCommand("TechDraw_CosmeticEraser")
    settle(doc)
    FreeCADGui.Selection.clearSelection()
    return name


def make(path):
    doc = FreeCAD.newDocument("Erase389")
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
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(doc)
    view.makeCosmeticLine(V(-15, -10, 0), V(15, 10, 0))
    view.makeCenterLine(["Face0"], 0)
    view.makeCosmeticVertex(V(5, 5, 0))
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(view, "Vertex0"), (view, "Vertex1")]
    page.addView(dim)
    doc.recompute()
    settle(doc)
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(1.0)


def opened(path):
    doc = FreeCAD.openDocument(path)
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(2.0)
    return doc


def run():
    try:
        TDGEN.SetBool("StoreProjectedGeometry", True)
        WORKERS.SetBool("RecomputeCommand", True)
        path = os.path.join(OUT, "erase389.FCStd")
        make(path)
        for kind in ("a cosmetic edge", "a centre line", "a cosmetic vertex"):
            doc = opened(path)
            info = by_worker(doc)
            check(kind + ": first, a worker's recompute put in", info.get("Applied", 0) >= 1,
                  {k: info.get(k) for k in ("Applied", "Cancelled", "Failed")})
            view = doc.getObject("View")
            before = records(view, kind)
            name = erase(doc, kind)
            check(kind + ": found on the view and erased with the eraser", name is not None, name)
            touched = sorted(o.Name for o in doc.Objects if "Touched" in o.State)
            note("INFO %s: touched after the erase %s" % (kind, touched))
            check(kind + ": its record is gone", records(view, kind) == before - 1,
                  (before, records(view, kind)))
            check(kind + ": it is no longer drawn", drawn(view, kind) is None, drawn(view, kind))
            doc.recompute()
            settle(doc)
            left = sorted(o.Name for o in doc.Objects if "Touched" in o.State)
            check(kind + ": a recompute leaves nothing touched", not left, left)
            info = by_worker(doc)
            check(kind + ": after another worker recompute, still gone",
                  records(view, kind) == before - 1 and drawn(view, kind) is None,
                  (records(view, kind), drawn(view, kind), info.get("Applied")))
            again = os.path.join(OUT, "erased-%d.FCStd" % len(kind))
            doc.saveAs(again)
            FreeCAD.closeDocument(doc.Name)
            pump(1.0)
            doc = opened(again)
            view = doc.getObject("View")
            check(kind + ": saved and opened again, still gone",
                  records(view, kind) == before - 1 and drawn(view, kind) is None,
                  (records(view, kind), drawn(view, kind)))
            doc.openTransaction("Move View")
            view.X = view.X.Value + 5
            doc.commitTransaction()
            doc.undo()
            pump(0.5)
            doc.redo()
            settle(doc)
            check(kind + ": after an undo and a redo of something else, still gone",
                  records(view, kind) == before - 1 and drawn(view, kind) is None,
                  (records(view, kind), drawn(view, kind)))
            FreeCAD.closeDocument(doc.Name)
            pump(1.0)

        # (2): a record removed behind the drawing's back -- the eraser says so
        doc = opened(path)
        view = doc.getObject("View")
        tag = view.CosmeticEdges[0].Tag
        view.removeCosmeticEdge(tag)
        pump(0.5)
        if drawn(view, "a cosmetic edge") is None:
            note("INFO (2): the drawing let go of the edge with its record; nothing to force")
        before = report()
        said = []
        FreeCADGui.getMainWindow().statusBar().messageChanged.connect(said.append)
        name = erase(doc, "a cosmetic edge")
        text = report()[len(before):]
        hits = [line for line in text.splitlines() if "Could not erase" in line]
        note("INFO (2): selected %s; said %s; status %s" % (name, hits, said[-3:]))
        if name is not None:
            check("(2) an element with no record: the eraser says it could not erase it, once",
                  len(hits) == 1, hits)
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)

        # (2) the same by the Delete key (the view's own delete of a cosmetic)
        doc = opened(path)
        view = doc.getObject("View")
        line = view.CenterLines[0].Tag
        view.removeCenterLine(line)
        pump(0.5)
        name = drawn(view, "a centre line")
        before = report()
        FreeCADGui.Selection.clearSelection()
        if name:
            FreeCADGui.Selection.addSelection(doc.Name, view.Name, name)
            pump(0.3)
            FreeCADGui.runCommand("Std_Delete")
            settle(doc)
        hits = [line for line in report()[len(before):].splitlines() if "Could not erase" in line]
        note("INFO (2) Delete key: selected %s; said %s" % (name, hits))
        if name is not None:
            check("(2) by the Delete key: it says it could not erase it, once", len(hits) == 1,
                  hits)
            check("(2) by the Delete key: the view itself is not deleted",
                  doc.getObject("View") is not None)
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        TDGEN.RemBool("StoreProjectedGeometry")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
