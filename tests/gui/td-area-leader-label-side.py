"""An area dimension's leader, with no point chosen, ends a little inside the face on the
label's side (register 591).

The leader ended at the point of the face nearest its centre. For a face round a hole at
its middle, that is on the hole's edge -- at a side of the hole that had nothing to do with
the label -- so with the label on the other side the leader ran across the hole.

The ruling: with no point chosen, the leader ends at the point of the face nearest its
centre on the label's side, a little inside the face, never on an edge.

A 40 x 20 plate with a hole of radius 5 through its middle, seen from above at 2:1 (the
hole 10 mm across the drawing's radius), an area dimension of the plate, its label put on
the left and then on the right. Claims, for each side: the leader's end -- the handle,
shown while the dimension is selected -- is on the label's side of the hole; it is a little
inside the face, at least 1 mm of the drawing from the hole's edge and from the plate's
outline; and the leader, from its end to the label, does not cross the hole.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DIMENSION, LABEL, HANDLE = 65536 + 106, 65536 + 107, 65536 + 181
SCALE = 2.0
R = 5.0 * SCALE          # the hole's radius in the drawing
HALF = (20.0 * SCALE, 10.0 * SCALE)   # the plate's half sizes in the drawing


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
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind]


def leader_end():
    """the handle's place in the dimension's own frame, mm of the drawing, Y up"""
    shown = [it for it in items(HANDLE) if it.isVisible()]
    if not shown:
        return None
    local = items(DIMENSION)[0].mapFromScene(shown[0].sceneBoundingRect().center())
    return (local.x() / 10.0, -local.y() / 10.0)


def label_centre():
    lab = [it for it in items(LABEL) if it.isVisible()]
    if not lab:
        return None
    local = items(DIMENSION)[0].mapFromScene(lab[0].sceneBoundingRect().center())
    return (local.x() / 10.0, -local.y() / 10.0)


def segment_gap(a, b, c):
    """the distance from point c to the segment a-b"""
    ax, ay = a
    bx, by = b
    cx, cy = c
    dx, dy = bx - ax, by - ay
    t = ((cx - ax) * dx + (cy - ay) * dy) / (dx * dx + dy * dy or 1.0)
    t = max(0.0, min(1.0, t))
    return math.hypot(ax + t * dx - cx, ay + t * dy - cy)


def run():
    had_vg = TDGEN.GetBool("PageRendererVg", False)
    try:
        TDGEN.SetBool("PageRendererVg", False)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("LeaderSide")
        plate = doc.addObject("Part::Feature", "Plate")
        plate.Shape = Part.makeBox(40, 20, 5).cut(
            Part.makeCylinder(5, 5, FreeCAD.Vector(20, 10, 0)))
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [plate]
        view.Direction = (0.0, 0.0, 1.0)
        view.XDirection = (1.0, 0.0, 0.0)
        view.ScaleType = "Custom"
        view.Scale = SCALE
        view.X, view.Y = 120, 120
        doc.recompute()
        end = time.time() + 30
        face = None
        while face is None and time.time() < end:
            try:
                face = view.getFaceByIndex(0)
            except Exception:
                settle(0.5)
        if face is None:
            raise RuntimeError("the view has no Face0 after 30 s")
        dim = doc.addObject("TechDraw::DrawViewDimension", "Area")
        dim.Type = "Area"
        dim.References2D = [(view, "Face0")]
        page.addView(dim)
        doc.recompute()
        settle(2)
        page.ViewObject.doubleClicked()
        settle(3)
        note("INFO the area reads %r" % dim.getText())
        for side, (x, y) in (("left", (-55.0, 20.0)), ("right", (55.0, 20.0))):
            dim.X, dim.Y = x, y
            doc.recompute()
            settle(1.0)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, dim.Name)
            settle(1.0)
            e = leader_end()
            lab = label_centre()
            FreeCADGui.Selection.clearSelection()
            settle(0.3)
            if not check("the label on the %s: the leader's end shown" % side,
                         e is not None and lab is not None, (e, lab)):
                continue
            # the hole is at the view's middle, the dimension's frame the view's
            centre = (0.0, 0.0)
            on_side = (e[0] - centre[0]) * (lab[0] - centre[0]) > 0.0
            from_hole = math.hypot(e[0], e[1]) - R
            from_outline = min(HALF[0] - abs(e[0]), HALF[1] - abs(e[1]))
            check("the label on the %s: the leader ends on the label's side of the hole"
                  % side, on_side, "end %s, label %s" % (tuple(round(v, 2) for v in e),
                                                        tuple(round(v, 2) for v in lab)))
            check("the label on the %s: the end a little inside the face, at least 1 mm from "
                  "the hole's edge and the outline" % side,
                  from_hole >= 1.0 and from_outline >= 1.0,
                  "%.2f mm from the hole's edge, %.2f mm from the outline"
                  % (from_hole, from_outline))
            gap = segment_gap(e, lab, centre)
            check("the label on the %s: the leader does not cross the hole" % side,
                  gap >= R, "%.2f mm from the hole's centre, its radius %.1f" % (gap, R))
            check("the label on the %s: no point chosen (UseAreaLeaderPoint off)" % side,
                  not dim.UseAreaLeaderPoint)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        TDGEN.SetBool("PageRendererVg", had_vg)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
