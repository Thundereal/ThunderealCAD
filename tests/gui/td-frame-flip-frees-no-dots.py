# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view's frame flipping with its selection frees none of its vertex dots.

Register 415. With the page's frames hidden, a view shows its frame while
anything of it is selected (docs/HandsOnQueue.md entry 155), and its vertex
dots and centre marks follow the frame (register 373). The frame flip
deleted the dots and made them again. A scene clearing its selection walks
a copy of what was selected: when the view's turn came before one of its
own selected dots, the view's deselect freed the dot, and the dot's turn
came after -- a crash in QGraphicsScene::clearSelection(), about one time in
eight (the order is the copy's hash order). Found by the cosmetic-delete
test: the anchor view and its cosmetic vertex selected, a second view
added and recomputed, the selection cleared.

Claims, frames hidden:
  - a view selected: its frame shows and so do its dots; the selection
    cleared: the very same dots (each marked while it was shown) are still
    the view's, hidden -- shown or hidden, never made again;
  - hidden, a dot is not picked: the page's item at its place is not it;
  - the sequence that crashed -- a view and its cosmetic vertex selected,
    a second view added, recomputed, given a cosmetic vertex, recomputed,
    the selection cleared -- ten times over in this one run, alive.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
UT = QtWidgets.QGraphicsItem.UserType
DOT = UT + 105  # QGIVertex, and QGICMark which is one
MARK_KEY = 0x415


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


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        if UT + 100 < it.type() < UT + 130 and abs((it.scenePos() - want).x()) + abs(
                (it.scenePos() - want).y()) < 1.0:
            return it
    return None


def dots(view):
    it = view_item(view)
    return [c for c in it.childItems() if c.type() == DOT] if it is not None else []


def vertex_name_of(view, tag):
    for i in range(len(view.getVertexNames())):
        try:
            cv = view.getCosmeticVertexBySelection("Vertex%d" % i)
        except Exception:
            continue
        if cv is not None and cv.Tag == tag:
            return "Vertex%d" % i
    return None


def make(name):
    doc = FreeCAD.newDocument(name)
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
    settle(3)
    doc.recompute()
    settle(1)
    vtag = front.makeCosmeticVertex(V(1.0, 1.0, 0.0))
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(2)
    page.ViewObject.ShowFrames = False
    settle(1)
    return doc, box, page, front, vtag


def run():
    try:
        doc, box, page, front, vtag = make("FrameFlip")
        # a view of its own on the page (a group's views sit in their group)
        solo = doc.addObject("TechDraw::DrawViewPart", "Solo")
        page.addView(solo)
        solo.Source = [box]
        solo.Direction = (0.0, 0.0, 1.0)
        solo.X, solo.Y = 200, 60
        doc.recompute()
        settle(2)
        # the view selected: its frame and dots shown, each dot marked
        FreeCADGui.Selection.addSelection(doc.Name, solo.Name, "")
        settle(1)
        shown = dots(solo)
        for d in shown:
            d.setData(MARK_KEY, "kept")
        check("frames hidden, the view selected: its dots are shown",
              bool(shown) and all(d.isVisible() for d in shown), len(shown))
        FreeCADGui.Selection.clearSelection()
        settle(1)
        after = dots(solo)
        check("the selection cleared: the same dots, none made again, all hidden",
              len(after) == len(shown) and all(d.data(MARK_KEY) == "kept" for d in after)
              and not any(d.isVisible() for d in after),
              (len(shown), len(after), sum(d.data(MARK_KEY) == "kept" for d in after),
               sum(d.isVisible() for d in after)))
        # hidden, not picked
        if after:
            pv = page_view()
            at = pv.mapFromScene(after[0].scenePos())
            picked = pv.itemAt(at)
            check("a hidden dot is not picked at its place",
                  picked is None or picked.type() != DOT,
                  picked.type() - UT if picked is not None else None)
        # said, not claimed: a recompute remaking the dots while one is selected
        page.ViewObject.ShowFrames = True
        settle(1)
        stag = solo.makeCosmeticVertex(V(2.0, 2.0, 0.0))
        doc.recompute()
        settle(2)
        sub = vertex_name_of(solo, stag)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, solo.Name, sub)
        settle(0.5)
        sel_before = sum(d.isSelected() for d in dots(solo))
        solo.touch()
        doc.recompute()
        settle(2)
        gui_sel = [s for s in FreeCADGui.Selection.getSelectionEx(doc.Name)
                   for n in s.SubElementNames if n == sub]
        note("INFO a recompute with the cosmetic vertex selected: dots selected on the page "
             "before %d, after %d; still in the selection: %s"
             % (sel_before, sum(d.isSelected() for d in dots(solo)), bool(gui_sel)))
        FreeCADGui.Selection.clearSelection()
        settle(0.5)
        FreeCAD.closeDocument(doc.Name)
        settle(1)

        # the sequence that crashed, ten times in this run
        for i in range(10):
            doc, box, page, front, vtag = make("FrameFlip%d" % i)
            sub = vertex_name_of(front, vtag)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, front.Name, "")
            FreeCADGui.Selection.addSelection(doc.Name, front.Name, sub)
            settle(0.3)
            plain = doc.addObject("TechDraw::DrawViewPart", "Plain")
            page.addView(plain)
            plain.Source = [box]
            plain.Direction = (0.0, 0.0, 1.0)
            plain.X, plain.Y = 200, 60
            doc.recompute()
            settle(1.5)
            plain.makeCosmeticVertex(V(1.0, 1.0, 0.0))
            doc.recompute()
            settle(1)
            FreeCADGui.Selection.clearSelection()
            settle(0.3)
            FreeCAD.closeDocument(doc.Name)
            settle(0.5)
        check("the view and its cosmetic vertex selected, a second view made, the selection "
              "cleared: ten times, alive", True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
