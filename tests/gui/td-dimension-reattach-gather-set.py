# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reattach on a dimension gathers its picks into a new set; armed, the view's dots show.

The user, 2026-12-13, "yes, do it that way": Reattach replaced references one
for one, so a one-edge horizontal distance could not become a two-vertex
one -- each vertex pick replaced the edge and left a single vertex. And "so
the multiple reference selection is still not in yet? also, when selection
mode is one, show the vertex for the owner view if toggle frame is off".

The rules (notes, 2026-12-13): a pick that leaves a set valid for the
dimension's type (the create commands' checks) puts it on the references at
once; a set that can still grow keeps Reattach down, a full one ends it; a
pick that leaves a set that is not valid yet changes nothing and the status
bar says what it needs; a pick that can make no valid set is dropped, said.
Esc or a second press ends, the last set put on kept; Cancel takes the edit
back. One press is one undo step. OK with picks that make no set yet says so
and keeps the panel open. Armed, the view the references are on shows its
vertex dots as with its frame on; other views are left; the page's frames
setting is not changed; every end hides them again.

Two boxes seen from above; a page with two views of them ("View", "Other"),
frames off. Claims:
  - vertex, then vertex: nothing put on after the first, said; the second
    makes the horizontal distance, put on, Reattach up; one undo step;
  - edge, then vertex: the edge put on at once, Reattach still down, said
    "is enough for a distance"; the vertex makes the set: put on, up; one
    undo step (each change a step), and with each change a step off;
  - two edges: the second parallel edge makes the set;
  - an edge not parallel to the first: dropped, said, the first kept;
    Esc ends, the first kept; Cancel takes it back;
  - a horizontal distance between two vertices one above the other:
    the second dropped, said;
  - its own edge picked again: nothing changed, said, no undo step;
  - OK with one vertex picked: the panel stays, the status bar says what
    it needs, nothing changed;
  - armed: View's dots all shown, Other's none, the frames setting off;
    hidden again after a full set, Esc, a second press, OK, Cancel, the
    panel closed, and the document closed; the hatch's panel (faces) shows
    none.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ReattachGather"
VIEW_PARAMS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HAD_STEPS = VIEW_PARAMS.GetBool("EditStepEachChange", True)
UT = QtWidgets.QGraphicsItem.UserType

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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panel(cls):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(1.5)
            return True
    return False


def watch_boxes():
    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            state["boxes"].append(w.text())
            w.done(QtWidgets.QMessageBox.Ok)
    timer = QtCore.QTimer(mw())
    timer.timeout.connect(look)
    timer.start(200)
    return timer


# -- the status bar -----------------------------------------------------------

def action_label():
    return next((w for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def status():
    label = action_label()
    return label.text() if label is not None else ""


def clear_status():
    label = action_label()
    if label is not None:
        label.setText("")


def hints():
    """the status bar's text but the action label's: the input hints"""
    label = action_label()
    return " ".join(w.text() for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                    if w is not label and w.isVisible())


# -- the page -----------------------------------------------------------------

def page_view(page):
    """the page's QGVPage: the one under the MDIViewPage titled for it"""
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage":
            continue
        w = v
        while w is not None and w.metaObject().className() != "TechDrawGui::MDIViewPage":
            w = w.parentWidget()
        if w is not None and w.windowTitle().split(" : ")[0].split("[")[0].strip() == page.Label:
            return v
    return None


def dots(page, view):
    """(the view's vertex dots, how many of them shown): read at once, no item
    held past this call; the view's item found by its place, its dots by
    isAncestorOf (never parentItem(), register 398)"""
    v = page_view(page)
    if v is None:
        return (-1, -1)
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    owner = None
    for it in v.scene().items():
        if it.type() == UT + 102 and abs((it.scenePos() - want).x()) + abs(
                (it.scenePos() - want).y()) < 1.0:
            owner = it
            break
    if owner is None:
        return (-1, -1)
    shown = [it.isVisible() for it in v.scene().items()
             if it.type() == UT + 105 and owner.isAncestorOf(it)]
    return (len(shown), shown.count(True))


def picture(page, name):
    """the page's window as it is drawn, for the report"""
    v = page_view(page)
    if v is not None:
        v.viewport().grab().save(os.path.join(OUT, name))


# -- the model ----------------------------------------------------------------

def edges(view, horizontal):
    found = []
    n = 0
    while True:
        try:
            e = view.getEdgeByIndex(n)
        except Exception:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if (abs(a.y - b.y) < 1e-6) == horizontal and e.Length > 1e-6:
            found.append("Edge%d" % n)
        n += 1
    return found


def vertices(view):
    found = []
    n = 0
    while True:
        try:
            p = view.getVertexByIndex(n).Point
        except Exception:
            break
        found.append(("Vertex%d" % n, p))
        n += 1
    return found


def setup(name, page_name="Page"):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.Compound([Part.makeBox(10, 10, 10),
                               Part.makeBox(20, 10, 10, FreeCAD.Vector(30, 0, 0))])
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    # a page of a label of its own: page_view() finds a page's window by its label
    page = doc.addObject("TechDraw::DrawPage", page_name)
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", page_name + "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    views = []
    for vname, x in (("View", 90), ("Other", 200)):
        view = doc.addObject("TechDraw::DrawViewPart", vname)
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.X, view.Y = x, 120
        views.append(view)
    doc.recompute()
    settle(3)
    page.ViewObject.show()
    settle(1.5)
    page.ViewObject.ShowFrames = False
    settle(1.0)
    return doc, page, views


def dimension(doc, page, name, kind, view, subs):
    dim = doc.addObject("TechDraw::DrawViewDimension", name)
    dim.Type = kind
    dim.References2D = [(view, subs)]
    page.addView(dim)
    doc.recompute()
    settle(1.5)
    return dim


def refs(dim):
    return list(dim.References2D[0][1])


def open_dim(dim):
    FreeCADGui.Selection.clearSelection()
    dim.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskDimension")
    if p is None:
        return None, None
    return p, p.findChild(QtWidgets.QPushButton, "pbReattach")


def arm(button):
    button.click()
    settle(0.6)


def pick(doc, obj, sub):
    FreeCADGui.Selection.addSelection(doc.Name, obj.Name, sub)
    settle(1.5)


def esc(page):
    v = page_view(page)
    v.setFocus()
    settle(0.2)
    QtTest.QTest.keyClick(v.viewport(), QtCore.Qt.Key_Escape)
    settle(1.0)


def undo_back(doc, steps):
    for _ in range(steps):
        doc.undo()
    doc.recompute()
    settle(1)


# -- the rows -----------------------------------------------------------------

def vertex_then_vertex(doc, page, view, dx, pair):
    start = refs(dx)
    undo_before = doc.UndoCount
    p, button = open_dim(dx)
    if not check("vertex, vertex: the panel open", p is not None):
        return
    arm(button)
    said = hints()
    check("vertex, vertex: armed, says what to pick for the horizontal distance",
          button.isChecked()
          and "pick the new references for the horizontal distance on" in said, said[:200])
    pick(doc, view, pair[0])
    said = hints()
    check("vertex, vertex: the first changes nothing, Reattach still down, says what it needs",
          refs(dx) == start and button.isChecked()
          and ("%s picked: pick an edge or a vertex" % pair[0]) in said,
          (refs(dx), button.isChecked(), said[:200]))
    pick(doc, view, pair[1])
    check("vertex, vertex: the second makes the set, put on, Reattach up",
          refs(dx) == list(pair) and not button.isChecked(), (refs(dx), button.isChecked()))
    check("vertex, vertex: measured, not in error",
          "Invalid" not in dx.State and dx.getRawValue() > 1e-6, (dx.State, dx.getRawValue()))
    press(QtWidgets.QDialogButtonBox.Ok)
    check("vertex, vertex: one undo step", doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    undo_back(doc, 1)
    check("vertex, vertex: undone, as it was", refs(dx) == start, refs(dx))


def edge_then_vertex(doc, page, view, dim, edge, vertex, steps):
    tag = "edge, vertex (each change a step %s)" % ("on" if steps else "off")
    VIEW_PARAMS.SetBool("EditStepEachChange", steps)
    start = refs(dim)
    undo_before = doc.UndoCount
    p, button = open_dim(dim)
    if not check("%s: the panel open" % tag, p is not None):
        return
    arm(button)
    pick(doc, view, edge)
    said = hints()
    check("%s: the edge put on at once, Reattach still down" % tag,
          refs(dim) == [edge] and button.isChecked(), (refs(dim), button.isChecked()))
    check("%s: said: enough for a distance, one more may be picked" % tag,
          ("%s is enough for a distance" % edge) in said, said[:200])
    pick(doc, view, vertex)
    check("%s: the vertex makes the set, put on, Reattach up" % tag,
          refs(dim) == [edge, vertex] and not button.isChecked(),
          (refs(dim), button.isChecked()))
    press(QtWidgets.QDialogButtonBox.Ok)
    check("%s: one undo step" % tag, doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    undo_back(doc, 1)
    check("%s: undone, as it was" % tag, refs(dim) == start, refs(dim))
    VIEW_PARAMS.SetBool("EditStepEachChange", True)


def two_edges(doc, page, view, dim, flat, upright):
    start = refs(dim)
    p, button = open_dim(dim)
    if not check("two edges: the panel open", p is not None):
        return
    arm(button)
    pick(doc, view, flat[1])
    pick(doc, view, flat[2])
    check("two edges: the second parallel edge makes the set, Reattach up",
          refs(dim) == [flat[1], flat[2]] and not button.isChecked(),
          (refs(dim), button.isChecked()))
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)
    check("two edges: Cancel takes it back", refs(dim) == start, refs(dim))

    # an edge not parallel to the first: no distance, dropped
    p, button = open_dim(dim)
    arm(button)
    pick(doc, view, flat[1])
    pick(doc, view, upright[0])
    said = hints()
    check("an edge across the first: dropped, the first kept, Reattach still down, said",
          refs(dim) == [flat[1]] and button.isChecked()
          and ("%s with %s makes no distance" % (upright[0], flat[1])) in said,
          (refs(dim), button.isChecked(), said[:200]))
    esc(page)
    check("Esc: ended, the set put on kept", refs(dim) == [flat[1]] and not button.isChecked(),
          (refs(dim), button.isChecked()))
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)
    check("Cancel after Esc: the edit taken back", refs(dim) == start, refs(dim))


def no_extent(doc, page, view, dx, column):
    start = refs(dx)
    p, button = open_dim(dx)
    if not check("no horizontal extent: the panel open", p is not None):
        return
    arm(button)
    pick(doc, view, column[0])
    pick(doc, view, column[1])
    said = hints()
    check("two vertices one above the other on a horizontal distance: the second dropped, "
          "said, nothing changed, Reattach still down",
          refs(dx) == start and button.isChecked()
          and ("%s with %s makes no horizontal distance" % (column[1], column[0])) in said,
          (refs(dx), button.isChecked(), said[:200]))
    esc(page)
    check("Esc with no set made: nothing changed", refs(dx) == start and not button.isChecked(),
          (refs(dx), button.isChecked()))
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)


def equal_set(doc, page, view, dim):
    start = refs(dim)
    undo_before = doc.UndoCount
    p, button = open_dim(dim)
    if not check("its own edge: the panel open", p is not None):
        return
    arm(button)
    clear_status()
    pick(doc, view, start[0])
    said = status()
    check("its own edge picked again: nothing changed, said",
          refs(dim) == start and "already on" in said and "nothing changed" in said,
          (refs(dim), said))
    press(QtWidgets.QDialogButtonBox.Ok)
    check("its own edge picked again: no undo step", doc.UndoCount == undo_before,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))


def ok_waiting(doc, page, view, dx, vertex):
    start = refs(dx)
    p, button = open_dim(dx)
    if not check("OK waiting: the panel open", p is not None):
        return
    arm(button)
    pick(doc, view, vertex)
    clear_status()
    press(QtWidgets.QDialogButtonBox.Ok)
    said = status()
    check("OK with one vertex picked: the panel stays, says what it needs, nothing changed",
          panel("TechDrawGui::TaskDimension") is not None
          and ("%s picked: pick an edge or a vertex" % vertex) in said and refs(dx) == start,
          (panel("TechDrawGui::TaskDimension") is not None, said, refs(dx)))
    esc(page)
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)


def owner_dots(doc, page, views, dim, hatch, pair):
    view, other = views
    count, shown = dots(page, view)
    o_count, o_shown = dots(page, other)
    note("INFO frames off: View's dots %d (%d shown), Other's %d (%d shown)"
         % (count, shown, o_count, o_shown))
    check("frames off, not armed: View's dots made, none shown", count > 0 and shown == 0,
          (count, shown))

    def armed(tag):
        c, s = dots(page, view)
        oc, os_ = dots(page, other)
        check("%s: armed, View's dots all shown, Other's none, the frames setting off" % tag,
              c > 0 and s == c and os_ == 0 and page.ViewObject.ShowFrames is False,
              (c, s, oc, os_, page.ViewObject.ShowFrames))

    def hidden(tag):
        c, s = dots(page, view)
        check("%s: View's dots hidden again, the frames setting off" % tag,
              s == 0 and page.ViewObject.ShowFrames is False,
              (c, s, page.ViewObject.ShowFrames))

    # a full set
    p, button = open_dim(dim)
    arm(button)
    armed("a full set")
    picture(page, "armed-frames-off.png")
    pick(doc, view, pair[0])
    pick(doc, view, pair[1])
    hidden("a full set")
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)
    # Esc, a second press, OK, Cancel, the panel closed
    p, button = open_dim(dim)
    arm(button)
    armed("Esc")
    esc(page)
    hidden("Esc")
    arm(button)
    armed("a second press")
    button.click()
    settle(0.6)
    hidden("a second press")
    arm(button)
    armed("OK")
    press(QtWidgets.QDialogButtonBox.Ok)
    hidden("OK")
    p, button = open_dim(dim)
    arm(button)
    press(QtWidgets.QDialogButtonBox.Cancel)
    hidden("Cancel")
    p, button = open_dim(dim)
    arm(button)
    FreeCADGui.Control.closeDialog()
    settle(1.5)
    hidden("the panel closed")
    # the hatch's panel picks faces: no dots for it
    FreeCADGui.Selection.clearSelection()
    hatch.ViewObject.doubleClicked()
    settle(2)
    hp = panel("TechDrawGui::TaskHatch")
    if check("the hatch's panel open", hp is not None):
        hb = hp.findChild(QtWidgets.QPushButton, "pbReattach")
        arm(hb)
        c, s = dots(page, view)
        check("the hatch's Reattach armed: View's dots stay hidden",
              hb.isChecked() and s == 0, (hb.isChecked(), c, s))
        press(QtWidgets.QDialogButtonBox.Cancel)


def closed_mid_mode():
    doc, page, views = setup(DOC + "Closed", "ClosedPage")
    flat = edges(views[0], True)
    dim = dimension(doc, page, "D", "Distance", views[0], [flat[0]])
    p, button = open_dim(dim)
    arm(button)
    count, shown = dots(page, views[0])
    check("closed mid-mode: armed, its dots shown", count > 0 and shown == count, (count, shown))
    FreeCAD.closeDocument(doc.Name)
    settle(2.0)
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    settle(0.5)
    # a document of the same name, made again: its view not held shown
    doc, page, views = setup(DOC + "Closed", "ClosedPage")
    count, shown = dots(page, views[0])
    check("its document closed mid-mode: the app goes on, one made again of the same name "
          "shows no dots", count > 0 and shown == 0, (count, shown))
    FreeCAD.closeDocument(doc.Name)
    settle(1.0)


def run():
    try:
        timer = watch_boxes()
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        settle(1.0)
        VIEW_PARAMS.SetBool("EditStepEachChange", True)
        doc, page, views = setup(DOC)
        view = views[0]
        flat = edges(view, True)
        upright = edges(view, False)
        verts = vertices(view)
        pair = column = None
        for i, (na, a) in enumerate(verts):
            for nb, b in verts[i + 1:]:
                if pair is None and abs(a.x - b.x) > 1.0:
                    pair = (na, nb)
                if column is None and abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) > 1.0:
                    column = (na, nb)
        note("INFO horizontal edges %s, upright %s, a pair %s, a column %s"
             % (flat, upright, pair, column))
        if not check("the view's edges and vertices found",
                     len(flat) >= 3 and upright and pair and column,
                     (flat, upright, pair, column)):
            return
        dx = dimension(doc, page, "DX", "DistanceX", view, [flat[0]])
        dist = dimension(doc, page, "D", "Distance", view, [flat[0]])
        hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
        hatch.Source = (view, ["Face0"])
        doc.recompute()
        settle(2)
        for f, args in ((owner_dots, (doc, page, views, dx, hatch, pair)),
                        (vertex_then_vertex, (doc, page, view, dx, pair)),
                        (edge_then_vertex, (doc, page, view, dist, flat[1], pair[0], True)),
                        (edge_then_vertex, (doc, page, view, dist, flat[1], pair[0], False)),
                        (two_edges, (doc, page, view, dist, flat, upright)),
                        (no_extent, (doc, page, view, dx, column)),
                        (equal_set, (doc, page, view, dist)),
                        (ok_waiting, (doc, page, view, dx, pair[0])),
                        (closed_mid_mode, ())):
            try:
                f(*args)
            except Exception:
                note("ABORT %s: %s" % (f.__name__, traceback.format_exc().replace("\n", " | ")))
                try:
                    FreeCADGui.Control.closeDialog()
                except Exception:
                    pass
                settle(1)
        check("no message box", not state["boxes"], state["boxes"])
        timer.stop()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    VIEW_PARAMS.SetBool("EditStepEachChange", HAD_STEPS)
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
