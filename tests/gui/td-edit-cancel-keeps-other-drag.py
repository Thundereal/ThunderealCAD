"""Cancel of a dimension's edit takes back the edit's own drag, and no other's.

Register 358 (mini's D report, 2026-12-11): with dimension A in edit, B's
label dragged on the page, Cancel in A's panel took B's drag back too -- the
page is the view A's edit runs in, so every press and release on it counted
as A's (EditStepScope), and the "Drag Dimension" step B's drag opened was
listed among A's steps. notes' ruling: a drag of another object during an
edit does not belong to the edit; A's own drag does.

A box's view on a page, dimensions A (above) and B (below), EditSteps on
(View/EditStepEachChange, its default). Each drag is a real press, moves and
release on the page's viewport, of the dimension's label. Three rows, each
from a clean undo list, A in edit:
  - B dragged, then Cancel;
  - B dragged, then A's own label, then Cancel;
  - A's own label dragged, then B, then Cancel.
After each Cancel: A is out of edit; A is back where it was (its own drag
taken back); B stays where it was dragged; B's step is still in the undo
list, the only one there; and one undo then puts B back where it started,
A untouched -- the step that stayed is B's.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EditCancelOtherDrag"
UT = QtWidgets.QGraphicsItem.UserType
LABEL = UT + 107
TOL = 1e-6

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def in_edit():
    vp = FreeCADGui.getDocument(DOC).getInEdit()
    return vp.Object.Name if vp is not None else None


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def setup():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0.0, 0.0, 1.0)
    view.ScaleType = "Custom"
    view.Scale = 2.0
    view.X, view.Y = 110, 140
    doc.recompute()
    settle(3)
    flat = []
    n = 0
    while True:
        try:
            e = view.getEdgeByIndex(n)
        except Exception:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.y - b.y) < 1e-6 and e.Length > 1e-6:
            flat.append("Edge%d" % n)
        n += 1
    for name, edge, y in (("A", flat[0], 40), ("B", flat[1], -40)):
        d = doc.addObject("TechDraw::DrawViewDimension", name)
        d.Type = "Distance"
        d.References2D = [(view, edge)]
        d.X, d.Y = 0, y
        page.addView(d)
    doc.recompute()
    settle(3)
    page.ViewObject.doubleClicked()
    settle(3)
    gv = page_view()
    if gv is not None:
        gv.resetTransform()
        gv.scale(1.0, 1.0)
        settle(1)
    return doc


def label_of(gv, name):
    """The label of dimension `name`: A's is the upper one, B's the lower"""
    labels = sorted([it for it in gv.scene().items() if it.type() == LABEL],
                    key=lambda it: it.sceneBoundingRect().center().y())
    if len(labels) != 2:
        raise RuntimeError("expected two dimension labels, found %d" % len(labels))
    return labels[0] if name == "A" else labels[-1]


def mouse(gv, kind, pos, button, buttons):
    vp = gv.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def drag(gv, name):
    """Press on the label of `name`, move it 30 right and 50 up in ten steps,
    release; the item that took the press, by its type"""
    L = QtCore.Qt.LeftButton
    p = gv.mapFromScene(label_of(gv, name).sceneBoundingRect().center())
    mouse(gv, QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(gv, QtCore.QEvent.MouseButtonPress, p, L, L)
    g = gv.scene().mouseGrabberItem()
    q = p
    for i in range(1, 11):
        q = QtCore.QPoint(p.x() + 3 * i, p.y() - 5 * i)
        mouse(gv, QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton)
    settle(1)
    return g.type() if g is not None else None


def pos(doc, name):
    o = doc.getObject(name)
    return (float(o.X), float(o.Y))


def same(a, b):
    return abs(a[0] - b[0]) < TOL and abs(a[1] - b[1]) < TOL


def cancel_panel():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Cancel):
            box.button(QtWidgets.QDialogButtonBox.Cancel).click()
            settle(1.5)
            return True
    return False


def clean(doc, start):
    """No edit, A and B where they started, an empty undo list"""
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(0.5)
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    for name, (x, y) in start.items():
        o = doc.getObject(name)
        o.X, o.Y = x, y
    doc.recompute()
    doc.clearUndos()
    settle(1)


def row(doc, tag, order, start):
    gv = page_view()
    clean(doc, start)
    # as a double click on it starts it (ViewProviderDimension::startEdit)
    doc.getObject("A").ViewObject.doubleClicked()
    settle(2)
    if not check("%s: A is in edit" % tag, in_edit() == "A", "in edit %s" % in_edit()):
        return
    moved = {}
    for name in order:
        before = pos(doc, name)
        grabbed = drag(gv, name)
        moved[name] = pos(doc, name)
        if not check("%s: %s's label dragged moves %s" % (tag, name, name),
                     grabbed == LABEL and not same(before, moved[name]),
                     "grabbed %s, %s -> %s" % (grabbed, before, moved[name])):
            return
    note("INFO %s: before Cancel, undo %s" % (tag, list(doc.UndoNames)))
    if not check("%s: Cancel clicked" % tag, cancel_panel()):
        return
    names = list(doc.UndoNames)
    note("INFO %s: after Cancel, undo %s, A %s, B %s" % (tag, names, pos(doc, "A"),
                                                        pos(doc, "B")))
    check("%s: A is out of edit" % tag, in_edit() is None, "in edit %s" % in_edit())
    if "A" in order:
        check("%s: A's own drag is taken back" % tag, same(pos(doc, "A"), start["A"]),
              "A %s, it started at %s" % (pos(doc, "A"), start["A"]))
    check("%s: B stays where it was dragged" % tag, same(pos(doc, "B"), moved["B"]),
          "B %s, dragged to %s, it started at %s" % (pos(doc, "B"), moved["B"], start["B"]))
    if not check("%s: B's step stays, the only one in the undo list" % tag,
                 names == ["Drag Dimension"], "undo %s" % names):
        return
    a_now = pos(doc, "A")
    doc.undo()
    settle(1)
    check("%s: that step is B's -- undone, B is back where it started, A untouched" % tag,
          same(pos(doc, "B"), start["B"]) and same(pos(doc, "A"), a_now),
          "B %s (started %s), A %s (was %s)" % (pos(doc, "B"), start["B"], pos(doc, "A"),
                                                a_now))


def run():
    try:
        import TechDrawGui  # noqa: F401  the view providers
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        note("INFO EditStepEachChange %s, PerViewEdit %s" % (
            view.GetBool("EditStepEachChange", True), view.GetBool("PerViewEdit", False)))
        doc = setup()
        doc.UndoMode = 1
        if not check("the page view is up", page_view() is not None):
            return
        start = {"A": pos(doc, "A"), "B": pos(doc, "B")}
        row(doc, "B only", ("B",), start)
        row(doc, "B then A", ("B", "A"), start)
        row(doc, "A then B", ("A", "B"), start)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
