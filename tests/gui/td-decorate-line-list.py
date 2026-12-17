# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Appearance of Lines: a list of all the view's edges, selected to
take a look; hovering a row shows its edge; a click on the page selects.

Register 485, the user: "I want the command to say, select a view or
anything in the view, and then in the dialog have a list view for all edges
with checkbox, and a checkbox in the header to select all edges. the
appearence edit will be applied to the selected edges." Then: "preselection
highlight when mouse over the list box item ... when mouse over the header
show all checked edges with preselection highlight. select an edge in the
view will scroll the list view to that item and set the checkbox. uncheck
must be done through the list view", and "any pick to another view will
refresh the list view to load edges of that view. each view's selection is
remembered as long as the dialog is active. be careful of edge out of date
when recomputing". Register 393 folds in: the dialog across an undo.
Register 594, the user's later design, took the checkboxes out: the rows are
selected as in any list, an edit made on the rows selected then; the
header's box went with them, and Restore Invisible Lines became the rows'
eyes and one Show all inside the panel's step. The rows below say it so.

A box with a hole and a step cut from it, fused with a box beside it (the
model of td-edge-formats-follow-their-edges.py): View from the top, Front
from the front with its hidden lines (a view has hidden edges only when it
draws them), one of Front's edges set not shown; a cosmetic line on View; a
dimension on View. Claims:
  - the command: nothing selected -> it says to select a view or anything
    on one; a dimension of View, or a vertex of it -> the dialog opens on
    View; closed by the task view without its OK or Cancel, the
    next one still opens; edges of View and of Front -> it opens on View, each view's picked
    edges checked;
  - the list: a row for every edge of the view -- its drawn and hidden
    edges, its cosmetic lines -- a cosmetic line tagged so, a visible edge
    with no tag; the picked edges selected;
  - a click on a row's name selects it alone; Ctrl and a click adds a row,
    and takes one out;
  - hovering a row draws that edge, a hidden one and one not shown too,
    in the preselection look, and leaving clears it; hovering the header draws every selected
    edge; nothing goes through the selection;
  - a click on an edge on the page selects its row and scrolls to it, never
    takes one out, and leaves the selection empty; an edge of Front switches the
    list to Front, View's selection kept for coming back;
  - a colour picked through a selected row's Color cell is that row's
    preview; a row selected after keeps its own look, and a row taken out of
    the selection keeps its change; a field not changed (the style) stays
    each edge's own;
  - OK: one undo step "Change Appearance of Lines" for every view visited;
    undone, every format is as before. Cancel: no step, all as before;
  - Show all with a preview on: the hidden line shown, the preview kept;
    Cancel: no step, the line hidden again, no preview colour anywhere;
  - a recompute that renumbers View's edges keeps the same edges selected;
    a changed edge that went leaves the selection, the dialog says so, and
    OK touches only the changed edges still there;
  - the view's creation undone with the dialog open: the dialog closes.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TdDecorateList"
V = FreeCAD.Vector
UT = 65536
T_HOVER = UT + 179       # the dialog's own hover path
STEP = "Change Appearance of Lines"
RED = (1.0, 0.0, 0.0)
# View's edges by their ends (view coordinates, Y up), as in
# td-edge-formats-follow-their-edges.py
FRONT_EDGE = ((-3.0, -5.0), (0.0, -5.0))      # a mapped name that survives the refine
CORNER = ((-10.0, -5.0), (-7.0, -5.0))       # a name the refine drops
REAR = ((0.0, 5.0), (10.0, 5.0))             # the second box's
counts = {"pass": 0, "fail": 0}
state = {"boxes": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def close_boxes():
    """a modal box is noted with its words and closed, so the run goes on"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        # the panel's own colour picker is one the run uses (register 594)
        if (isinstance(w, QtWidgets.QDialog) and w.isVisible() and w.isModal()
                and w.objectName() != "cd_LineColor"):
            text = w.text() if isinstance(w, QtWidgets.QMessageBox) else cls(w)
            state["boxes"].append(text)
            w.reject()


def doc():
    return FreeCAD.getDocument(DOC)


def waiting():
    return [o.Name for o in doc().Objects
            if hasattr(o, "waitingForResult") and o.waitingForResult()]


def recompute():
    doc().recompute()
    end = time.time() + 90
    settle(0.3)
    while time.time() < end:
        if not waiting():
            settle(1.0)
            if not waiting():
                return True
        settle(0.05)
    return False


# ---- the model

def ends(view):
    """each projected edge's ends, by its number"""
    out = []
    while True:
        try:
            edge = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if edge is None:
            break
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in edge.Vertexes)))
    return out


def number(view, key):
    found = [i for i, e in enumerate(ends(view)) if e == tuple(sorted(key))]
    return found[0] if len(found) == 1 else -1


def build():
    d = FreeCAD.newDocument(DOC)
    a = d.addObject("Part::Box", "A")
    hole = d.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    step = d.addObject("Part::Box", "Step")
    step.Length = 4
    step.Width = 3
    step.Height = 20
    step.Placement.Base = V(3, -1, 8)
    tools = d.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = [hole, step]
    body = d.addObject("Part::Cut", "Body")
    body.Base = a
    body.Tool = tools
    b = d.addObject("Part::Box", "B")
    b.Placement.Base = V(10, 0, 0)
    fuse = d.addObject("Part::MultiFuse", "Fuse")
    fuse.Shapes = [body, b]
    fuse.Refine = True
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
    page.Template = template
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [fuse]
    view.Direction = V(0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 4.0
    view.X, view.Y = 90, 150
    front = d.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [fuse]
    front.Direction = V(0, -1, 0)
    front.ScaleType = "Custom"
    front.Scale = 4.0
    front.X, front.Y = 200, 150
    front.HardHidden = True
    recompute()
    view.makeCosmeticLine(V(-12.0, 8.0, 0.0), V(12.0, 8.0, 0.0))
    dim = d.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge%d" % number(view, REAR))]
    page.addView(dim)
    recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    return d


# ---- what the file says: each format's look

def formats():
    """{(object, key): (colour, line number, visible)} of every geometry
    format (key: its edge's ends) and cosmetic line (key: its tag), from a
    copy saved now"""
    path = os.path.join(OUT, "formats.FCStd")
    if os.path.exists(path):
        os.remove(path)
    doc().saveCopy(path)
    with zipfile.ZipFile(path) as z:
        xml = z.read("Document.xml").decode("utf-8")
    out = {}
    for m in re.finditer(r'<Object name="([^"]+)"[^>]*>(.*?)</Object>', xml, re.S):
        name, body = m.group(1), m.group(2)
        obj = doc().getObject(name)
        drawn = ends(obj) if obj is not None and hasattr(obj, "getEdgeByIndex") else []
        for prop, record in (("GeomFormats", "GeomFormat"), ("CosmeticEdges", "CosmeticEdge")):
            pm = re.search(r'<Property name="%s"[^>]*>(.*?)</Property>' % prop, body, re.S)
            if not pm:
                continue
            for block in re.findall(r"<%s\b(.*?)</%s>" % (record, record), pm.group(1), re.S):
                look = dict(re.findall(r'<(GeomIndex|Tag|Color|LineNumber|Visible) value="([^"]*)"',
                                       block))
                if "GeomIndex" in look:
                    i = int(look["GeomIndex"])
                    key = drawn[i] if 0 <= i < len(drawn) else ("lost", i)
                else:
                    key = look.get("Tag")
                out[(name, key)] = (look.get("Color"), look.get("LineNumber"), look.get("Visible"))
    return out


def is_red(look):
    return bool(look) and (look[0] or "").lower().startswith("#ff0000")


# ---- the dialog

def tree():
    for t in mw().findChildren(QtWidgets.QTreeWidget, "tw_Lines"):
        if t.isVisible():
            return t
    return None


def view_label():
    """the view the panel is on, as its title names it (register 594)"""
    w = tree()
    while w is not None and "TaskBox" not in w.metaObject().className():
        w = w.parentWidget()
    title = w.property("headerText") if w is not None else None
    m = re.match(r"Lines of (.*)$", title or "")
    return m.group(1) if m else None


def notice():
    for w in mw().findChildren(QtWidgets.QLabel, "l_LinesNotice"):
        if w.isVisible():
            return w.text()
    return ""


# register 594: the Line column is the second, the grey tag its own role
COL_LINE, COL_COLOR = 1, 4
TAG_ROLE = Qt.UserRole + 3
KIND_OF_TAG = {"": "visible edge", "hidden": "hidden edge", "cosmetic": "cosmetic line",
               "center line": "center line"}


def rows():
    """[(name, kind, selected)], read now; a kind from the row's tag"""
    t = tree()
    if t is None:
        return []
    out = []
    for i in range(t.topLevelItemCount()):
        it = t.topLevelItem(i)
        out.append((it.text(COL_LINE), KIND_OF_TAG.get(it.data(COL_LINE, TAG_ROLE) or "", "?"),
                    it.isSelected()))
    return out


def tags():
    t = tree()
    return sorted(set(t.topLevelItem(i).data(COL_LINE, TAG_ROLE) or ""
                      for i in range(t.topLevelItemCount()))) if t else []


def checked():
    """the rows selected (register 594: no checkboxes; the selection is what
    an edit is made on)"""
    return sorted(r[0] for r in rows() if r[2])


def row_of(name):
    t = tree()
    if t is None:
        return -1
    for i in range(t.topLevelItemCount()):
        if t.topLevelItem(i).text(COL_LINE) == name:
            return i
    return -1


def click_cell(name, column, mods=Qt.NoModifier):
    t = tree()
    i = row_of(name)
    if t is None or i < 0:
        return False
    it = t.topLevelItem(i)
    t.scrollToItem(it)
    settle(0.1)
    r = t.visualItemRect(it)
    pos = QtCore.QPoint(t.header().sectionViewportPosition(column) + t.columnWidth(column) // 2,
                        r.center().y())
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, Qt.NoButton)):
        ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos),
                               QtCore.QPointF(t.viewport().mapToGlobal(pos)), Qt.LeftButton,
                               buttons, mods)
        QtWidgets.QApplication.sendEvent(t.viewport(), ev)
    settle(0.3)
    return True


def set_checked(name, on):
    """a row put in or out of the selection with Ctrl, as a hand does"""
    i = row_of(name)
    if i >= 0 and tree().topLevelItem(i).isSelected() != on:
        click_cell(name, COL_LINE, Qt.ControlModifier)
    return i >= 0


def checked_ends(view):
    drawn = ends(view)
    out = []
    for name in checked():
        m = re.match(r"Edge(\d+)$", name)
        if m and int(m.group(1)) < len(drawn):
            out.append(drawn[int(m.group(1))])
    return sorted(out)


def mouse(widget, kind, pos, button=Qt.NoButton, buttons=Qt.NoButton):
    p = QtCore.QPointF(pos)
    ev = QtGui.QMouseEvent(kind, p, QtCore.QPointF(widget.mapToGlobal(p.toPoint())), button,
                           buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


def hover_row(name):
    t = tree()
    i = row_of(name)
    if t is None or i < 0:
        return False
    t.scrollToItem(t.topLevelItem(i))
    settle(0.1)
    rect = t.visualItemRect(t.topLevelItem(i))
    mouse(t.viewport(), QtCore.QEvent.MouseMove, rect.center())
    settle(0.3)
    return True


def hover_header():
    t = tree()
    if t is None:
        return False
    hv = t.header()
    QtWidgets.QApplication.sendEvent(hv.viewport(), QtCore.QEvent(QtCore.QEvent.Enter))
    mouse(hv.viewport(), QtCore.QEvent.MouseMove, QtCore.QPoint(hv.width() // 2,
                                                               hv.height() // 2))
    settle(0.3)
    return True


def leave(widget):
    if widget is not None:
        QtWidgets.QApplication.sendEvent(widget, QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.3)


def press(role):
    """the panel's OK (accept) or Cancel (reject) button"""
    want = (QtWidgets.QDialogButtonBox.AcceptRole if role == "ok"
            else QtWidgets.QDialogButtonBox.RejectRole)
    for bb in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not bb.isVisible():
            continue
        for b in bb.buttons():
            if bb.buttonRole(b) == want:
                b.click()
                settle(0.8)
                return True
    return False


def set_colour(qcolor):
    """the colour picked through a selected row's Color cell: every selected
    row's (register 594)"""
    picked = checked()
    if not picked or not click_cell(picked[0], COL_COLOR):
        return False
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QColorDialog) and w.isVisible():
            w.setCurrentColor(qcolor)
            w.accept()
            settle(0.5)
            return True
    note("INFO set_colour: no picker after a click on %s's Color cell" % picked[0])
    return False


# ---- the page

def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and cls(v) == "TechDrawGui::QGVPage":
            return v
    return None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        d = it.scenePos() - want
        if it.type() == UT + 102 and abs(d.x()) + abs(d.y()) < 1.0:
            return it
    return None


def at(view, x, y):
    """a point of the page, x and y view units (Y up) from a view's middle"""
    s = view.Scale * 10.0
    return view_item(view).mapToScene(QtCore.QPointF(x * s, -y * s))


def hover_paths():
    """the scene rects of the dialog's hover paths shown now"""
    gv = page_view()
    if gv is None:
        return []
    return [QtCore.QRectF(it.sceneBoundingRect()) for it in gv.scene().items()
            if it.type() == T_HOVER and it.isVisible()]


def covers(rects, view, key):
    """one of rects holds both ends of the edge"""
    pts = [at(view, x, y) for x, y in key]
    return any(all(r.adjusted(-3, -3, 3, 3).contains(p) for p in pts) for r in rects)


def page_mouse(kind, scene_pt, button=Qt.NoButton, buttons=Qt.NoButton):
    gv = page_view()
    mouse(gv.viewport(), kind, gv.mapFromScene(scene_pt), button, buttons)


def click_edge(view, key):
    a, b = key
    mid = at(view, (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    page_mouse(QtCore.QEvent.MouseMove, mid + QtCore.QPointF(40, 40))
    settle(0.15)
    page_mouse(QtCore.QEvent.MouseMove, mid)
    settle(0.3)
    page_mouse(QtCore.QEvent.MouseButtonPress, mid, Qt.LeftButton, Qt.LeftButton)
    settle(0.1)
    page_mouse(QtCore.QEvent.MouseButtonRelease, mid, Qt.LeftButton, Qt.NoButton)
    settle(0.6)


def selection():
    return [(s.ObjectName, tuple(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


def preselection():
    pre = FreeCADGui.Selection.getPreselection()
    try:
        return pre.ObjectName
    except Exception:
        return ""


def start(picks):
    """the command with picks selected: [(object name, sub)]"""
    FreeCADGui.Selection.clearSelection()
    for name, sub in picks:
        FreeCADGui.Selection.addSelection(DOC, name, sub)
    settle(0.2)
    mark = len(state["boxes"])
    FreeCADGui.runCommand("TechDraw_DecorateLine", 0)
    settle(1.0)
    return state["boxes"][mark:]


def panel_open():
    return bool(FreeCADGui.Control.activeDialog())


def finish(role="cancel"):
    if panel_open():
        press(role)
    if panel_open():
        FreeCADGui.Control.closeDialog()
    settle(0.5)


# ---- the rows

def rows_command(d):
    view = d.View
    said = start([])
    check("nothing selected: it says to select a view or anything on one",
          not panel_open() and any("anything on one" in s for s in said), said)
    finish()
    said = start([("Dim", "")])
    check("a dimension of View selected: the dialog opens on View",
          panel_open() and view_label() == view.Label, (panel_open(), view_label(), said))
    finish()
    said = start([("View", "Vertex0")])
    check("a vertex of View selected: the dialog opens on View",
          panel_open() and view_label() == view.Label, (panel_open(), view_label(), said))
    finish()
    # removed without its OK or Cancel, as a script does: it hears no more
    start([("View", "")])
    FreeCADGui.Control.closeDialog()
    settle(0.5)
    said = start([("View", "")])
    check("closed by the task view itself, the next one opens on the view picked",
          panel_open() and view_label() == view.Label, (panel_open(), view_label(), said))
    finish()


def rows_list(d):
    view, front = d.View, d.Front
    # one of Front's edges not shown: a horizontal one, not the first
    flat = [i for i, k in enumerate(ends(front)) if abs(k[0][1] - k[1][1]) < 1e-6]
    unshown = flat[-1] if len(flat) > 1 else -1
    if unshown > 0:
        front.formatGeometricEdge(unshown, 1, 0.5, (0.0, 0.0, 0.0, 0.0), 0)
        recompute()
    e1 = "Edge%d" % number(view, FRONT_EDGE)
    e2 = "Edge%d" % number(view, REAR)
    start([("View", e1), ("View", e2), ("Front", "Edge0")])
    check("edges of View and Front: it opens on View", panel_open()
          and view_label() == view.Label, view_label())
    every = len(ends(view))
    cosmetic = len(view.CosmeticEdges)
    r = rows()
    check("the list: a row for every edge of View, its cosmetic line too",
          len(r) == every and every > cosmetic > 0
          and len([1 for _, k, _ in r if k == "cosmetic line"]) == cosmetic,
          (len(r), every, cosmetic))
    check("... a cosmetic line tagged so, a visible edge with no tag (register 594)",
          tags() == ["", "cosmetic"], tags())
    check("... View's picked edges selected, no other", checked() == sorted([e1, e2]),
          checked())
    # the selection, as any list's (register 594: no checkboxes)
    click_cell(e1, COL_LINE)
    check("a click on a row's name selects it alone", checked() == [e1], checked())
    set_checked(e2, True)
    check("... Ctrl and a click adds a row", checked() == sorted([e1, e2]), checked())
    set_checked(e1, False)
    check("... and takes one out", checked() == [e2], checked())
    set_checked(e1, True)
    # hover
    pre_sel = selection()
    hover_row(e1)
    paths = hover_paths()
    check("hovering a row: its edge drawn in the preselection look, that one only",
          len(paths) == 1 and covers(paths, view, FRONT_EDGE), [p.getRect() for p in paths])
    check("... through no selection", preselection() == "" and selection() == pre_sel,
          (preselection(), selection()))
    leave(tree().viewport() if tree() else None)
    check("... leaving the list clears it", hover_paths() == [], len(hover_paths()))
    hover_header()
    paths = hover_paths()
    check("hovering the header: every selected edge drawn",
          len(paths) == 2 and covers(paths, view, FRONT_EDGE) and covers(paths, view, REAR),
          len(paths))
    leave(tree().header().viewport() if tree() else None)
    check("... leaving it clears them", hover_paths() == [], len(hover_paths()))
    # the page
    corner = "Edge%d" % number(view, CORNER)
    click_edge(view, CORNER)
    t = tree()
    i = row_of(corner)
    seen = (t is not None and i >= 0
            and t.viewport().rect().intersects(t.visualItemRect(t.topLevelItem(i))))
    check("a click on an edge on the page selects its row and shows it",
          corner in checked() and seen, (checked(), seen))
    check("... the selection is left empty", selection() == [], selection())
    click_edge(view, CORNER)
    check("... clicked again, it stays selected", corner in checked(), checked())
    kept = checked()
    # another view
    front_ends = ends(front)
    target = [k for k in front_ends if abs(k[0][1] - k[1][1]) < 1e-6 and k[0][0] != k[1][0]]
    if target:
        click_edge(front, target[0])
    # the click takes the edge there, or one lying over it (a drawn edge
    # over a hidden one)
    def through(key, pt):
        (ax, ay), (bx, by) = key
        return (abs(ay - by) < 1e-6 and abs(ay - pt[1]) < 1e-6
                and min(ax, bx) - 1e-6 <= pt[0] <= max(ax, bx) + 1e-6)
    mid = (((target[0][0][0] + target[0][1][0]) / 2.0, target[0][0][1]) if target else None)
    check("an edge of Front clicked: the list is on Front, the edge and the pick selected",
          view_label() == front.Label and bool(target)
          and any(through(k, mid) for k in checked_ends(front))
          and "Edge0" in checked(), (view_label(), checked(), target[:1]))
    hidden = [n for n, k, _ in rows() if k == "hidden edge"]
    check("... Front's hidden edges are listed", len(hidden) > 0, len(hidden))
    if hidden:
        hover_row(hidden[0])
        i = int(hidden[0][4:])
        paths = hover_paths()
        check("... hovering a hidden one draws it", len(paths) == 1
              and covers(paths, front, front_ends[i]) if i < len(front_ends) else False,
              (hidden[0], [p.getRect() for p in paths]))
        leave(tree().viewport() if tree() else None)
    if unshown > 0:
        hover_row("Edge%d" % unshown)
        paths = hover_paths()
        check("... hovering one not shown draws it", len(paths) == 1
              and covers(paths, front, front_ends[unshown]), [p.getRect() for p in paths])
        leave(tree().viewport() if tree() else None)
    else:
        check("... hovering one not shown draws it", False, "no edge to hide")
    click_edge(view, REAR)
    check("back on View: its selection kept", view_label() == view.Label and checked() == kept,
          (view_label(), checked(), kept))
    finish("cancel")


def rows_look(d):
    view, front = d.View, d.Front
    # two edges with their own styles, before the dialog
    a, b, c = number(view, FRONT_EDGE), number(view, REAR), number(view, CORNER)
    view.formatGeometricEdge(a, 1, 0.5, (0.0, 0.0, 1.0, 0.0), 1)
    view.formatGeometricEdge(b, 2, 0.5, (0.0, 1.0, 0.0, 0.0), 1)
    recompute()
    before = formats()
    note("INFO formats before: %s" % sorted(before.items(), key=str))
    steps = doc().UndoCount
    ea, eb, ec = "Edge%d" % a, "Edge%d" % b, "Edge%d" % c
    start([("View", ea)])
    set_colour(QtGui.QColor(255, 0, 0))
    now = formats()
    check("the colour picked: the selected edge previews it", is_red(now.get(("View", FRONT_EDGE))),
          now.get(("View", FRONT_EDGE)))
    set_checked(eb, True)
    now = formats()
    check("... a row selected after: its own look (an edit is made on the rows selected "
          "then)", now.get(("View", REAR)) == before.get(("View", REAR)), now.get(("View", REAR)))
    check("... the style, not changed, stays each edge's own",
          now.get(("View", FRONT_EDGE), (0, 0))[1] == before[("View", FRONT_EDGE)][1]
          and now.get(("View", REAR), (0, 0))[1] == before[("View", REAR)][1],
          (now.get(("View", FRONT_EDGE)), now.get(("View", REAR))))
    set_checked(ea, False)
    now = formats()
    check("... taken out of the selection: its change kept",
          is_red(now.get(("View", FRONT_EDGE))), now.get(("View", FRONT_EDGE)))
    # the corner and the cosmetic line red too; then Front
    set_checked(eb, False)
    set_checked(ec, True)
    cos = [n for n, k, _ in rows() if k == "cosmetic line"]
    if cos:
        set_checked(cos[0], True)
    set_colour(QtGui.QColor(255, 0, 0))
    front_ends = ends(front)
    click_edge(front, front_ends[0]) if front_ends else None
    set_colour(QtGui.QColor(255, 0, 0))
    press("ok")
    after = formats()
    check("OK: one undo step, named", doc().UndoCount == steps + 1
          and doc().UndoNames[:1] == [STEP], (steps, doc().UndoCount, doc().UndoNames[:2]))
    tag = view.CosmeticEdges[0].Tag if view.CosmeticEdges else ""
    check("... the edges of every view visited changed",
          is_red(after.get(("View", FRONT_EDGE))) and is_red(after.get(("View", CORNER)))
          and is_red(after.get(("View", tag))) and is_red(after.get(("Front", front_ends[0])))
          and not is_red(after.get(("View", REAR))),
          sorted(((k, v) for k, v in after.items() if is_red(v)), key=str))
    doc().undo()
    recompute()
    check("... undone: every format as before", formats() == before,
          sorted(set(formats().items()) ^ set(before.items()), key=str))
    # Cancel
    steps = doc().UndoCount
    start([("View", ea)])
    set_colour(QtGui.QColor(255, 0, 0))
    set_checked(ec, True)
    finish("cancel")
    check("Cancel: no step, every format as before",
          doc().UndoCount == steps and formats() == before,
          (steps, doc().UndoCount, sorted(set(formats().items()) ^ set(before.items()), key=str)))
    # Show all with a preview on (register 594: Restore Invisible Lines is
    # the eyes and Show all, part of the panel's one step)
    view.formatGeometricEdge(c, 1, 0.5, (0.0, 0.0, 0.0, 0.0), 0)
    recompute()
    hidden = formats()
    steps = doc().UndoCount
    start([("View", ea)])
    set_colour(QtGui.QColor(255, 0, 0))
    pressed = False
    for btn in mw().findChildren(QtWidgets.QPushButton, "pb_ShowAll"):
        if btn.isVisible():
            btn.click()
            pressed = True
            settle(0.5)
            break
    now = formats()
    check("Show all with the colour previewed: the line shown, the preview kept",
          pressed and (now.get(("View", CORNER)) or ("", "", ""))[2] == "1"
          and is_red(now.get(("View", FRONT_EDGE))), (pressed, now.get(("View", CORNER)),
                                                      now.get(("View", FRONT_EDGE))))
    finish("cancel")
    check("... Cancel: no step, the line hidden again, no preview colour anywhere",
          doc().UndoCount == steps and formats() == hidden,
          (steps, doc().UndoCount, sorted(set(formats().items()) ^ set(hidden.items()), key=str)))


def rows_recompute(d):
    view = d.View
    keys = sorted(tuple(sorted(k)) for k in (FRONT_EDGE, CORNER, REAR))
    picks = [("View", "Edge%d" % number(view, k)) for k in (FRONT_EDGE, CORNER, REAR)]
    note("INFO View's picks %s" % picks)
    start(picks)
    d.Fuse.Refine = False
    recompute()
    renum = [number(view, k) for k in (FRONT_EDGE, CORNER, REAR)]
    note("INFO after the refine toggle: %s" % renum)
    check("a recompute that renumbers: the same edges selected",
          checked_ends(view) == keys, (checked_ends(view), keys))
    # the step off the box: its edges go
    notch = [k for k in ends(view) if k[0][1] == -3.0 and k[1][1] == -3.0]
    if notch:
        set_checked("Edge%d" % ends(view).index(notch[0]), True)
    # the selected edges changed: red
    set_colour(QtGui.QColor(255, 0, 0))
    before = formats()
    d.Step.Placement.Base = V(3, -1, 30)
    recompute()
    check("a changed edge that went: out of the selection, and the dialog says so",
          bool(notch) and tuple(notch[0]) not in checked_ends(view) and "went" in notice(),
          (notch, checked_ends(view), notice()))
    # the step's going merges the front edges it cut: only Rear is left
    still = checked_ends(view)
    press("ok")
    after = formats()
    red = sorted(k[1] for k, v in after.items()
                 if k[0] == "View" and isinstance(k[1], tuple) and is_red(v))
    check("... OK touches only the changed edges still there",
          red == still and bool(still) and all(k in keys for k in still), (red, still))
    d.Step.Placement.Base = V(3, -1, 8)
    d.Fuse.Refine = True
    recompute()


def rows_undo(d):
    page = d.Page
    doc().openTransaction("Add view")
    late = d.addObject("TechDraw::DrawViewPart", "Late")
    page.addView(late)
    late.Source = [d.B]
    late.Direction = V(0, 0, 1)
    late.X, late.Y = 150, 60
    doc().commitTransaction()
    recompute()
    start([("Late", "")])
    opened = panel_open() and view_label() == late.Label
    n0 = len(rows())
    d.B.Length = 20
    recompute()
    check("the view recomputed with the dialog open: the list rebuilt",
          opened and len(rows()) == n0 and panel_open(), (opened, n0, len(rows())))
    doc().undo()  # the length
    recompute()
    doc().undo()  # the view
    settle(1.0)
    check("the view's creation undone with the dialog open: the dialog closes",
          opened and not panel_open() and doc().getObject("Late") is None,
          (opened, panel_open()))
    finish()


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_boxes)
    watchdog.start(300)
    state["watchdog"] = watchdog
    try:
        d = build()
        for part in (rows_command, rows_list, rows_look, rows_recompute, rows_undo):
            try:
                part(d)
            except Exception:
                note("ABORT %s: %s" % (part.__name__,
                                       traceback.format_exc().replace("\n", " | ")))
                finish()
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
