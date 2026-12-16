"""A constraint hovered in a sketch inside a Body highlights nothing of the Body.

The pointer names what it is over from the top of the tree: a constraint of a
sketch in a Body is preselected as Body + "Sketch.ConstraintN". The Body asks
the sketch for the path of "ConstraintN"; the sketch has none -- the edit
draws a constraint and its highlight itself (5451ba3327) -- and says so. The
Body's group lookup (LinkView::linkGetDetailPath) dropped that answer and
returned true with the path it had so far: no element, so the whole Body. In
render cache mode 3 every constraint hover then lit the Body's shape in the
preselection colour -- seen as a box's face turning yellow behind the sketch
while the pointer was on a Horizontal icon (register 561).

Measured here, all in mode 3, with a Body holding an additive box (the Body's
shape, left visible by the sketch's edit, as nothing of it depends on the
sketch) and a sketch around it:
- the Body resolves "Sketch.Constraint5" to no path, while "Sketch.Edge1"
  and "Sketch.Vertex1" still resolve;
- the pointer over the Horizontal icon preselects that constraint, and the
  box's face, in the middle of the view, keeps its colour.

Scored against the tree before the change: the Body resolved the constraint
to a node, and the box's face changed under the hover.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ConstraintInBodyHighlight"
state = {"done": False}

# the box's face, in the middle of the view: model x, y, and a pixel radius
FACE = (5, 5, 6)
# the Horizontal constraint's line: from (-20, -15) to (30, -15)
HLINE_MID = (5, -15)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def run():
    try:
        import Part
        import Sketcher

        V = FreeCAD.Vector
        FreeCADGui.getMainWindow().showMaximized()
        doc = FreeCAD.newDocument(DOC)
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 10
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        pts = [V(-20, -15, 0), V(30, -15, 0), V(30, 25, 0), V(-20, 25, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
        for i in range(4):
            sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
        doc.recompute()
        state.update(doc=doc, body=body, sketch=sk)
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.setEdit(sk, 0)
        state.update(gdoc=gdoc, view=gdoc.activeView())
        state["view"].fitAll()
        QtCore.QTimer.singleShot(2500, paths)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


def paths():
    try:
        check("render cache mode 3",
              FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
              .GetInt("RenderCache", 3) == 3)
        check("the box is shown while the sketch is edited",
              state["doc"].getObject("Box").Visibility)
        vp = state["body"].ViewObject
        got = {sub: vp.getDetailPathNode("Sketch." + sub) is not None
               for sub in ("Constraint5", "Edge1", "Vertex1")}
        check("the Body resolves a constraint of its sketch to no path",
              not got["Constraint5"], "Constraint5 %s" % got["Constraint5"])
        check("and still resolves the sketch's edge and vertex",
              got["Edge1"] and got["Vertex1"], "Edge1 %s, Vertex1 %s" % (
                  got["Edge1"], got["Vertex1"]))
        FreeCADGui.Selection.clearPreselection()
        state["view"].redraw()
        QtCore.QTimer.singleShot(800, plain)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


def dump(name):
    path = os.path.join(OUT, name)
    state["view"].saveRenderDump(path, "renderer")
    return QtGui.QImage(path)


def to_px(x, y):
    """A model point's image pixel, y from the top."""
    view = state["view"]
    px, py = view.getPointOnViewport(FreeCAD.Vector(x, y, 0))
    h = view.graphicsView().viewport().height() * view.graphicsView().viewport() \
        .devicePixelRatioF()
    return int(px), int(h - 1 - py)


def move(px, py):
    """A pointer move to image pixel (px, py), y from the top."""
    gv = state["view"].graphicsView()
    vp = gv.viewport()
    dpr = vp.devicePixelRatioF()
    pos = QtCore.QPointF(px / dpr, py / dpr)
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, pos, gv.mapToGlobal(pos.toPoint()),
                           QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    return [(pre.ObjectName, s) for s in pre.SubElementNames if s]


def face(img):
    cx, cy = to_px(FACE[0], FACE[1])
    r = FACE[2]
    return {(i, j): QtGui.QColor(img.pixel(i, j))
            for j in range(cy - r, cy + r + 1) for i in range(cx - r, cx + r + 1)}


def dist(a, b):
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


def plain():
    try:
        state["plain"] = dump("plain.png")
        # The icon sits off the line's middle by a screen-constant offset:
        # look for it with the pointer.
        mx, my = to_px(*HLINE_MID)
        found = None
        for dy in range(-30, 31, 2):
            for dx in range(-30, 31, 2):
                move(mx + dx, my + dy)
                if any(s.endswith("Constraint5") for _, s in preselected()):
                    found = (mx + dx, my + dy)
                    break
            if found:
                break
        check("the pointer preselects the Horizontal icon", found is not None,
              "%s %s" % (found, preselected()))
        state["view"].redraw()
        QtCore.QTimer.singleShot(800, hovered)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


def hovered():
    try:
        hov = dump("hover.png")
        a, b = face(state["plain"]), face(hov)
        changed = [k for k in a if dist(a[k], b[k]) > 60]
        check("the box's face keeps its colour while the icon is hovered",
              not changed, "%d of %d pixels changed" % (len(changed), len(a)))
        move(2, 2)
        FreeCADGui.Selection.clearPreselection()
        state["gdoc"].resetEdit()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
