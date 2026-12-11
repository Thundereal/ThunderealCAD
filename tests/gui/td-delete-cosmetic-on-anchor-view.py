"""Delete with only a cosmetic element of a projection group's anchor view selected deletes it.

Register 394: a cosmetic vertex of the anchor view (Front) selected alone, Delete (Std_Delete)
was refused with "You cannot delete the anchor view of a projection group": the projection
group item's delete handler judged the view, never the cosmetic elements selected in it,
which a plain view's handler deletes as such.

A box; a page with a projection group (Front, the anchor; Right); on Front a cosmetic vertex
and a cosmetic line. Claims, for the vertex and then the line, each selected alone:
  - Delete puts up no message box;
  - the cosmetic record is gone from the view, the view and the group stay;
  - one undo brings the record back.
And, unchanged: the anchor view itself selected, Delete is refused with that message; the anchor
view and one of its cosmetics selected together, the same: refused, nothing deleted. A plain view
and one of its cosmetic vertices selected together: the view is deleted with no box (the whole
selection decides, as Delete on the view alone), and one undo brings it back with its vertex.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DeleteCosmeticAnchor"
V = FreeCAD.Vector
state = {"done": False, "boxes": []}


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


def sweep():
    """a modal box is read and closed, as a user would close it"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        state["boxes"].append(w.text())
        w.close()


def delete_selected():
    state["boxes"] = []
    FreeCADGui.runCommand("Std_Delete")
    settle(1.5)
    return list(state["boxes"])


def select_only(doc, obj, sub):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, obj.Name, sub)
    settle(0.3)


def vertex_name_of(view, tag):
    for i in range(len(view.getVertexNames())):
        try:
            cv = view.getCosmeticVertexBySelection("Vertex%d" % i)
        except Exception:
            continue
        if cv is not None and cv.Tag == tag:
            return "Vertex%d" % i
    return None


def edge_name_of(view, tag):
    for i in range(len(view.getEdgeNames())):
        try:
            ce = view.getCosmeticEdgeBySelection("Edge%d" % i)
        except Exception:
            continue
        if ce is not None and ce.Tag == tag:
            return "Edge%d" % i
    return None


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(sweep)
    timer.start(100)
    state["timer"] = timer
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        page = doc.addObject("TechDraw::DrawPage", "Page")
        page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        grp = doc.addObject("TechDraw::DrawProjGroup", "ProjGroup")
        page.addView(grp)
        grp.Source = [box]
        front = grp.addProjection("Front")
        grp.addProjection("Right")
        doc.recompute()
        settle(5)
        doc.recompute()
        settle(2)
        check("Front is the group's anchor", grp.Anchor is not None and grp.Anchor.Name == front.Name,
              grp.Anchor.Name if grp.Anchor is not None else None)
        vtag = front.makeCosmeticVertex(V(1.0, 1.0, 0.0))
        etag = front.makeCosmeticLine(V(-5.0, -5.0, 0.0), V(5.0, 5.0, 0.0))
        doc.recompute()
        settle(3)
        page.ViewObject.doubleClicked()
        settle(2)
        for kind, tag, name_of, count in (
                ("cosmetic vertex", vtag, vertex_name_of, lambda: len(front.CosmeticVertexes)),
                ("cosmetic line", etag, edge_name_of, lambda: len(front.CosmeticEdges))):
            sub = name_of(front, tag)
            if not check("the %s has a selection name" % kind, sub is not None, sub):
                continue
            before = count()
            select_only(doc, front, sub)
            boxes = delete_selected()
            check("%s of the anchor view selected alone: Delete puts up no message box" % kind,
                  not boxes, boxes)
            check("... the %s is gone, the view and the group stay" % kind,
                  count() == before - 1 and doc.getObject(front.Name) is not None
                  and doc.getObject(grp.Name) is not None, (before, count()))
            doc.undo()
            doc.recompute()
            settle(2)
            check("... one undo brings the %s back" % kind, count() == before, count())
        # unchanged: the anchor view itself is still refused
        select_only(doc, front, "")
        boxes = delete_selected()
        check("the anchor view itself selected: Delete refused with the anchor message",
              any("anchor" in b for b in boxes) and doc.getObject(front.Name) is not None, boxes)
        # the view AND one of its cosmetics selected together: the view's refusal wins,
        # nothing deleted, with the message
        sub = vertex_name_of(front, vtag)
        before = len(front.CosmeticVertexes)
        select_only(doc, front, "")
        FreeCADGui.Selection.addSelection(doc.Name, front.Name, sub)
        settle(0.3)
        note("INFO selected together: %s" % [(s.ObjectName, list(s.SubElementNames))
                                             for s in FreeCADGui.Selection.getSelectionEx()])
        boxes = delete_selected()
        check("the anchor view and its cosmetic vertex selected together: refused with the anchor "
              "message, nothing deleted",
              any("anchor" in b for b in boxes) and len(front.CosmeticVertexes) == before
              and doc.getObject(front.Name) is not None, (boxes, before, len(front.CosmeticVertexes)))
        # a plain view and one of its cosmetics selected together: the whole view decides, as
        # Delete on the view alone: the view goes, its cosmetics with it, and no error box (the
        # whole-object "" subname was handed to the cosmetics' name parser, which threw)
        plain = doc.addObject("TechDraw::DrawViewPart", "Plain")
        page.addView(plain)
        plain.Source = [box]
        plain.Direction = (0.0, 0.0, 1.0)
        plain.X, plain.Y = 200, 60
        doc.recompute()
        settle(3)
        ptag = plain.makeCosmeticVertex(V(1.0, 1.0, 0.0))
        doc.recompute()
        settle(2)
        psub = vertex_name_of(plain, ptag)
        select_only(doc, plain, "")
        FreeCADGui.Selection.addSelection(doc.Name, plain.Name, psub)
        settle(0.3)
        pbefore = len(plain.CosmeticVertexes)
        boxes = delete_selected()
        check("a plain view and its cosmetic vertex selected together: no box, the view deleted",
              not boxes and doc.getObject("Plain") is None, (boxes, doc.getObject("Plain") is None))
        doc.undo()
        doc.recompute()
        settle(2)
        back = doc.getObject("Plain")
        check("... one undo brings the view back with its cosmetic vertex",
              back is not None and len(back.CosmeticVertexes) == pbefore,
              len(back.CosmeticVertexes) if back is not None else None)
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
