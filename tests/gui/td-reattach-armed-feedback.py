# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reattach shows that it waits, walks several references, and Esc ends it.

The user (register 369): "Techdraw reattach mode has no visual feedback for
user to know when it is in the selection mode. the mode should support
multiple selection, but it is not obivous how it is supported. check
PartDesign feature's selection mode and visual feedback with blinking
buttons. also maybe considering mouse pointer change".

Two boxes seen from above; a page with two views of them ("View", "Other"),
a second page with a view of its own. On View: "One", a distance on an edge
(one reference); "Two", a distance between two vertices (two); a hatch on a
face. Claims:
  - armed: Reattach blinks "Selecting" / "Reattach", its width steady; the
    page's pointer is the cross, still after a pan and after a wheel zoom,
    the other page's is not; the element being replaced is marked on the
    page in the preselect colour (with Qt drawing the page, and with the
    page renderer), and is not in the selection; its row is bold; the
    status bar's hints say what to pick for the dimension, on which view,
    and that Esc ends;
  - a dimension's picks are gathered into a new set (the user, 2026-12-13):
  - One: a pick of an edge puts it on the edge at once, still armed (a
    second element would make a distance between two); a second press ends
    it: up, "Reattach" steady, the arrow, no mark, no hints; one undo step;
  - Two (horizontal, two vertices), no row selected: no box; a pick changes
    nothing yet and says what it needs, marked -- also where the page keeps
    a hidden item for the vertex (frames off, the point mode of 442) -- a
    second makes the set, put on it, and ends; one undo step; Cancel in
    another edit takes it back;
  - Two, row 2 selected: still the whole set picked anew;
  - Two, a second press after one pick: ends, nothing changed, no step;
  - Esc on the page, and Esc in the panel, while armed: ends, the panel
    open, the references as they were, no Esc notice;
  - a drag of a view in progress keeps Esc first: the drag aborted,
    Reattach still down;
  - selected before the press: two vertices of View make Two's set at once,
    not armed, one step; an edge of Other is left selected and named;
  - the mark is gone when the mode ends, when the panel is closed (Cancel)
    mid-mode, when the dimension is deleted mid-mode, and when its document
    is closed mid-mode;
  - the hatch's panel: the same Reattach, its one row walked;
  - a pick of an element of the other view is waited past and said.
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
DOC = "ReattachArmed"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = {k: GEN.GetBool(k, d) for k, d in (("PageRendererVg", False),
                                         ("PageRendererVgComposite", True),
                                         ("PageRendererVgVerify", False),
                                         ("PageRendererVgRoundLineWidth", True))}
UT = QtWidgets.QGraphicsItem.UserType
L = QtCore.Qt.LeftButton
M = QtCore.Qt.MiddleButton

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


def notice():
    frames = [w for w in mw().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice")
              if w.isVisible()]
    said = status()
    found = []
    if frames:
        found.append("in-view notice")
    if "Esc" in said and "edit" in said:
        found.append("status %r" % said[:50])
    return found


def reset_notice():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt(
        "EscapeEndsEditNoticeShown", 0)
    for w in mw().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice"):
        w.close()
    clear_status()


# -- the pages ----------------------------------------------------------------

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
    note("INFO no page view for %s among %s" % (page.Label, [
        (v.metaObject().className(), v.window().windowTitle())
        for v in mw().findChildren(QtWidgets.QGraphicsView)]))
    return None


def show_page(page):
    page.ViewObject.doubleClicked()
    settle(1.5)


def cursor(page):
    v = page_view(page)
    return str(v.viewport().cursor().shape()).split(".")[-1] if v is not None else None


def pre_colour():
    td = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors").GetUnsigned(
        "PreSelectColor", 0)
    v = td or FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").GetUnsigned(
        "HighlightColor", 0xE1E114FF)
    return ((v >> 24) & 255, (v >> 16) & 255, (v >> 8) & 255)


def whole_rect(it):
    """the item and its children in scene coordinates: its own bounding
    rect leaves its children out"""
    return it.mapRectToScene(it.boundingRect() | it.childrenBoundingRect())


def view_item(gv, view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in gv.scene().items():
        if it.type() == UT + 102 and abs((it.scenePos() - want).x()) + abs(
                (it.scenePos() - want).y()) < 1.0:
            return it
    return None


def fit(gv, view):
    """the view filling the page's window, so a vertex is more than a pixel"""
    it = view_item(gv, view)
    if it is not None:
        r = it.sceneBoundingRect()
        gv.fitInView(r.adjusted(-r.width() * 0.2, -r.height() * 0.2, r.width() * 0.2,
                                r.height() * 0.2), QtCore.Qt.KeepAspectRatio)
        settle(0.5)


def marked_pixels(page, grab=False):
    """pixels of the page in the preselect colour: what the mark draws. The
    view drawn by the scene at 8 px a mm (a vertex is more than a pixel),
    or with `grab` the page's window as it is shown (the page renderer)"""
    v = page_view(page)
    if v is None:
        return -1
    it = view_item(v, state["view"]) if state.get("view") is not None else None
    if grab or it is None:
        img = v.viewport().grab().toImage()
    else:
        r = whole_rect(it)
        img = QtGui.QImage(int(r.width() * 0.8) + 1, int(r.height() * 0.8) + 1,
                           QtGui.QImage.Format_RGB32)
        img.fill(QtCore.Qt.white)
        painter = QtGui.QPainter(img)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        v.scene().render(painter, QtCore.QRectF(0, 0, img.width(), img.height()), r)
        painter.end()
    state["grabs"] = state.get("grabs", 0) + 1
    img.save(os.path.join(OUT, "page-%02d.png" % state["grabs"]))
    r0, g0, b0 = pre_colour()
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            # the colour, or it blended into the paper by antialiasing:
            # along the line from white to it, with its hue -- red less
            # green as the colour's, at that blend. Windows draws text with
            # subpixel antialiasing: a black label's strokes have orange
            # edges, (255, 219, 143), near that line in red and green each,
            # but not in their difference
            r, g, b = c.red(), c.green(), c.blue()
            t = (255 - b) / max(1, 255 - b0)
            if t > 0.35 and abs(r - (255 - t * (255 - r0))) < 30 \
                    and abs(g - (255 - t * (255 - g0))) < 30 \
                    and abs((r - g) - t * (r0 - g0)) < 12:
                n += 1
    return n


def renderer(on):
    """the page drawn by Qt, or by the page renderer read back into a raster
    viewport (a widget grab cannot read a GL one)"""
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVgRoundLineWidth", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def press_point(gv, item):
    """a point where a press goes to the item, as the page's own hit test
    finds the topmost selectable item there: on its frame's line.

    Sampled on the item's own shape, the frame's band, not on whole_rect():
    the vertex pick bands among its children are a fixed number of PIXELS,
    so in a narrow page view (zoomed out to 0.17, a wide task panel) they
    reach some 20 scene units past the frame and a ring 4 units inside
    whole_rect() lay wholly on them, never on the frame (Linux, 2026-12-19:
    92 spots, none the view's, while 437 pixels of the frame line were).
    The pixels of the shape's box are scanned when the ring finds none."""
    import shiboken6
    want = shiboken6.getCppPointer(item)[0]

    def reaches(q):
        for it in gv.items(q):
            try:
                if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                    return shiboken6.getCppPointer(it)[0] == want
            except RuntimeError:
                continue
        return False

    vr = gv.viewport().rect()
    shape = item.mapToScene(item.shape())
    r = shape.boundingRect()
    n = 24
    for d in (10.0, 5.0, 2.0):
        for i in range(1, n):
            x = r.left() + r.width() * i / n
            y = r.top() + r.height() * i / n
            for p in (QtCore.QPointF(x, r.top() + d), QtCore.QPointF(x, r.bottom() - d),
                      QtCore.QPointF(r.left() + d, y), QtCore.QPointF(r.right() - d, y)):
                q = gv.mapFromScene(p)
                if shape.contains(p) and vr.contains(q) and reaches(q):
                    return p
    box = gv.mapFromScene(r).boundingRect() & vr
    for y in range(box.top(), box.bottom() + 1):
        for x in range(box.left(), box.right() + 1):
            q = QtCore.QPoint(x, y)
            if reaches(q):
                return gv.mapToScene(q)
    return None


def vertex_items(page):
    """(the page's vertex items, how many of them hidden): read at once, no
    item held past this call"""
    v = page_view(page)
    if v is None:
        return (0, 0)
    shown = [it.isVisible() for it in v.scene().items() if it.type() == UT + 105]
    return (len(shown), shown.count(False))


def selected_subs():
    return [(s.ObjectName, list(s.SubElementNames)) for s in FreeCADGui.Selection.getSelectionEx()]


# -- the panels ---------------------------------------------------------------

def open_dim(dim):
    FreeCADGui.Selection.clearSelection()
    dim.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskDimension")
    if p is None:
        return None, None, None
    return (p, p.findChild(QtWidgets.QListWidget, "lwReferences"),
            p.findChild(QtWidgets.QPushButton, "pbReattach"))


def bold_rows(lw):
    return [r for r in range(lw.count()) if lw.item(r).font().bold()]


def watch(button, seconds=1.6):
    texts, widths = [], set()
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = button.text()
        if not texts or texts[-1] != t:
            texts.append(t)
        widths.add(button.width())
        time.sleep(0.05)
    return texts, sorted(widths)


def pick(doc, obj, sub):
    FreeCADGui.Selection.addSelection(doc.Name, obj.Name, sub)
    settle(1.5)


def refs(dim):
    return list(dim.References2D[0][1])


def ended(tag, page, button, lw):
    texts, _ = watch(button, 1.2)
    check("%s: ended -- up, 'Reattach' steady" % tag,
          not button.isChecked() and texts == ["Reattach"], (button.isChecked(), texts))
    check("%s: ended -- the arrow on the page, no mark, no bold row, no hints" % tag,
          cursor(page) == "ArrowCursor" and marked_pixels(page) == 0 and not bold_rows(lw)
          and "Reattach" not in hints(),
          (cursor(page), marked_pixels(page), bold_rows(lw), hints()[:80]))


# -- the rows -----------------------------------------------------------------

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


def setup(name):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.Compound([Part.makeBox(10, 10, 10),
                               Part.makeBox(20, 10, 10, FreeCAD.Vector(30, 0, 0))])
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    pages = []
    for pname in ("Page", "Second"):
        page = doc.addObject("TechDraw::DrawPage", pname)
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", pname + "Template")
        if templates:
            tmpl.Template = templates[0]
        page.Template = tmpl
        pages.append(page)
    views = []
    for vname, page, x in (("View", pages[0], 90), ("Other", pages[0], 200),
                           ("Far", pages[1], 120)):
        view = doc.addObject("TechDraw::DrawViewPart", vname)
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.X, view.Y = x, 120
        views.append(view)
    doc.recompute()
    settle(4)
    view = views[0]
    flat = edges(view, True)
    one = doc.addObject("TechDraw::DrawViewDimension", "One")
    one.Type = "Distance"
    one.References2D = [(view, flat[0])]
    pages[0].addView(one)
    two = doc.addObject("TechDraw::DrawViewDimension", "Two")
    two.Type = "DistanceX"
    two.References2D = [(view, ["Vertex0", "Vertex1"])]
    pages[0].addView(two)
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face0"])
    doc.recompute()
    settle(3)
    pages[1].ViewObject.show()
    settle(1.5)
    show_page(pages[1])
    show_page(pages[0])
    note("INFO page views: %s" % [(p.Label, page_view(p) is not None) for p in pages])
    return doc, pages, views, flat, one, two, hatch


def look_rows(doc, pages, views, flat, one):
    page, second = pages
    view, other = views[0], views[1]
    renderer(False)
    p, lw, button = open_dim(one)
    if not check("One: its panel open", p is not None):
        return
    settle(1.0)
    armed_before = doc.UndoCount
    before_marked = marked_pixels(page)
    own_width = button.width()
    button.click()
    settle(0.3)
    texts, widths = watch(button)
    check("armed: pressing made no undo step", doc.UndoCount == armed_before,
          (armed_before, doc.UndoCount))
    check("armed: Reattach down, blinking 'Selecting' and 'Reattach'",
          button.isChecked() and "Selecting" in texts and "Reattach" in texts,
          (button.isChecked(), texts))
    check("armed: its width steady while it blinks", len(widths) == 1, (own_width, widths))
    check("armed: the page's pointer is the cross", cursor(page) == "CrossCursor",
          cursor(page))
    check("armed: the other page's pointer is not", cursor(second) != "CrossCursor",
          cursor(second))
    marked = marked_pixels(page)
    check("armed: its element marked on the page in the preselect colour (Qt draws the page)",
          before_marked == 0 and marked > 0, (before_marked, marked, pre_colour()))
    renderer(True)
    vg_marked = marked_pixels(page, grab=True)
    renderer(False)
    check("armed: marked with the page renderer too", vg_marked > 0, vg_marked)
    check("armed: the mark is not in the selection", selected_subs() == [], selected_subs())
    check("armed: its row bold", bold_rows(lw) == [0], bold_rows(lw))
    said = hints()
    check("armed: the hints say what to pick for the distance, on which view, and that Esc ends",
          "pick the new references for the distance on" in said and "<img" in said
          and " ends" in said and view.Label in said, said[:160])
    check("armed: no box", not state["boxes"], state["boxes"])

    # a pan and a wheel zoom keep the cross
    v = page_view(page).viewport()
    c = QtCore.QPoint(v.width() // 2, v.height() // 2)
    for kind, pos, b, bs in ((QtCore.QEvent.MouseButtonPress, c, M, M),
                             (QtCore.QEvent.MouseMove, c + QtCore.QPoint(20, 10), QtCore.Qt.NoButton, M),
                             (QtCore.QEvent.MouseMove, c + QtCore.QPoint(40, 20), QtCore.Qt.NoButton, M),
                             (QtCore.QEvent.MouseButtonRelease, c + QtCore.QPoint(40, 20), M,
                              QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(
            v, QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(v.mapToGlobal(pos)),
                                 b, bs, QtCore.Qt.NoModifier))
        settle(0.1)
    settle(0.3)
    check("armed: still the cross after a pan", cursor(page) == "CrossCursor", cursor(page))
    QtWidgets.QApplication.sendEvent(
        v, QtGui.QWheelEvent(QtCore.QPointF(c), QtCore.QPointF(v.mapToGlobal(c)),
                             QtCore.QPoint(0, 0), QtCore.QPoint(0, 120), QtCore.Qt.NoButton,
                             QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False))
    settle(0.5)
    check("armed: still the cross after a wheel zoom", cursor(page) == "CrossCursor",
          cursor(page))

    # a pick of the other view: waited past, said
    clear_status()
    pick(doc, other, flat[1])
    said = status()
    check("a pick on the other view is waited past and said",
          refs(one) == [flat[0]] and button.isChecked() and "Reattach" in said
          and view.Label in said, (refs(one), button.isChecked(), said))
    FreeCADGui.Selection.clearSelection()
    settle(0.3)

    undo_before = doc.UndoCount
    pick(doc, view, flat[1])
    said = hints()
    check("One: the pick puts it on the edge at once", refs(one) == [flat[1]], refs(one))
    check("One: still armed, a second element may be picked, said",
          button.isChecked() and ("%s is enough for a distance" % flat[1]) in said,
          (button.isChecked(), said[:200]))
    button.click()
    settle(0.5)
    check("One: a second press ends it, the edge kept", refs(one) == [flat[1]], refs(one))
    ended("One", page, button, lw)
    check("One: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    check("One: the pick one undo step", doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    doc.undo()
    doc.recompute()
    settle(1)


def walk_rows(doc, pages, views, two):
    """Two's picks gathered into a new set (the user, 2026-12-13): nothing put on
    it until the set makes a horizontal distance, then one step"""
    page = pages[0]
    view = views[0]
    start = refs(two)
    va, vb = state["pair"]

    undo_before = doc.UndoCount
    del state["boxes"][:]
    p, lw, button = open_dim(two)
    if not check("Two: its panel open, no row selected",
                 p is not None and not lw.selectedItems(), p is not None):
        return
    button.click()
    settle(0.5)
    said = hints()
    check("Two: down, no box, 'pick the new references for the horizontal distance' said",
          button.isChecked() and not state["boxes"]
          and "pick the new references for the horizontal distance" in said,
          (button.isChecked(), state["boxes"], said[:200]))
    check("Two: before a pick, what is to be replaced marked", marked_pixels(page) > 0,
          marked_pixels(page))
    pick(doc, view, va)
    said = hints()
    check("Two: the first pick changes nothing yet, still down, says what it needs",
          refs(two) == start and button.isChecked()
          and ("%s picked: pick an edge or a vertex" % va) in said,
          (refs(two), button.isChecked(), said[:200]))
    check("Two: the pick marked, not selected",
          marked_pixels(page) > 0 and selected_subs() == [], selected_subs())
    # a page that keeps a hidden item for each vertex (frames off, the point mode of register
    # 442): the pick's mark is the view's own dot, shown while armed, or the picker's own
    items, hidden = vertex_items(page)
    marked = marked_pixels(page)
    note("INFO Two: the page's vertex items %d, hidden %d; the pick marked %d px" % (items, hidden,
                                                                                   marked))
    check("Two: the picked vertex marked where the page keeps hidden items",
          hidden == 0 or marked > 0, (items, hidden, marked))
    pick(doc, view, vb)
    note("INFO Two: after the second pick the hints say %r" % hints()[:400])
    check("Two: the second pick makes the set, put on it", refs(two) == [va, vb],
          refs(two))
    ended("Two", page, button, lw)
    check("Two: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    check("Two: one undo step", doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    doc.undo()
    doc.recompute()
    settle(1)
    check("Two: undone, as it was", refs(two) == start, refs(two))

    # Cancel takes the set back
    p, lw, button = open_dim(two)
    button.click()
    settle(0.5)
    pick(doc, view, va)
    pick(doc, view, vb)
    check("Two, Cancel: put on the set", refs(two) == [va, vb], refs(two))
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)
    check("Two, Cancel: back", refs(two) == start, refs(two))

    # a row selected does not narrow it: the whole set is picked anew
    p, lw, button = open_dim(two)
    lw.item(1).setSelected(True)
    settle(0.3)
    button.click()
    settle(0.5)
    pick(doc, view, vb)
    check("Two, row 2 selected: one pick changes nothing yet",
          refs(two) == start and button.isChecked(), (refs(two), button.isChecked()))
    pick(doc, view, va)
    check("Two, row 2 selected: the set in the order picked, ended",
          refs(two) == [vb, va] and not button.isChecked(),
          (refs(two), button.isChecked()))
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)

    # a second press with the set not made ends it, nothing changed
    undo_before = doc.UndoCount
    p, lw, button = open_dim(two)
    button.click()
    settle(0.5)
    pick(doc, view, va)
    button.click()
    settle(0.5)
    check("Two, a second press after one pick: ended, nothing changed",
          not button.isChecked() and refs(two) == start, (button.isChecked(), refs(two)))
    ended("Two, second press", page, button, lw)
    press(QtWidgets.QDialogButtonBox.Ok)
    check("Two, ended with no set: no undo step", doc.UndoCount == undo_before,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))


def esc_rows(doc, pages, views, two):
    page = pages[0]
    start = refs(two)
    p, lw, button = open_dim(two)
    for where in ("page", "panel"):
        reset_notice()
        if not button.isChecked():
            button.click()
            settle(0.5)
        if where == "page":
            v = page_view(page)
            v.setFocus()
            settle(0.2)
            QtTest.QTest.keyClick(v.viewport(), QtCore.Qt.Key_Escape)
        else:
            lw.setFocus()
            settle(0.2)
            QtTest.QTest.keyClick(lw, QtCore.Qt.Key_Escape)
        settle(1.0)
        check("Esc on the %s while armed: ended, the panel open, the references as they were"
              % where, not button.isChecked() and p.isVisible() and refs(two) == start,
              (button.isChecked(), p.isVisible(), refs(two)))
        check("Esc on the %s while armed: no Esc notice" % where, not notice(), notice())
        ended("Esc on the %s" % where, page, button, lw)

    # a drag keeps Esc first: frames on, a view's frame to drag it by
    page.ViewObject.ShowFrames = True
    settle(1.5)
    other = page_view(page)
    item = view_item(other, views[1])
    if item is not None:
        c = whole_rect(item).center()
        note("INFO at the centre of Other: %s" % [
            (it.type() - UT, bool(it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable))
            for it in other.items(other.mapFromScene(c))][:6])
    button.click()
    settle(0.5)
    x_before = views[1].X.Value
    sp = press_point(other, item) if item is not None else None
    vp = other.viewport()
    q = other.mapFromScene(sp) if sp is not None else None
    # Where the drag presses and goes (10 steps of (6, -4) and a release at
    # (70, -50)) inside the page's view: a press that missed the view once
    # landed at (0, 0) on the empty page, which ends Reattach, and the claim
    # below failed for the test's miss rather than for Esc.
    ok = q is not None and all(
        4 <= x < vp.width() - 4 and 4 <= y < vp.height() - 4
        for x, y in ((q.x(), q.y()), (q.x() + 70, q.y() - 50)))
    if check("a view to drag found, a press on its frame reaches it,"
             " the drag inside the page's view",
             item is not None and ok,
             "pressed at %s in the %dx%d view" % (None if q is None else (q.x(), q.y()),
                                                  vp.width(), vp.height())):

        def mouse(kind, pos, b, bs):
            QtWidgets.QApplication.sendEvent(
                vp, QtGui.QMouseEvent(kind, QtCore.QPointF(pos),
                                      QtCore.QPointF(vp.mapToGlobal(pos)), b, bs,
                                      QtCore.Qt.NoModifier))
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        mouse(QtCore.QEvent.MouseButtonPress, q, L, L)
        for i in range(1, 11):
            mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(q.x() + 6 * i, q.y() - 4 * i),
                  QtCore.Qt.NoButton, L)
        w = QtWidgets.QApplication.focusWidget() or vp
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
        mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(q.x() + 70, q.y() - 50), L,
              QtCore.Qt.NoButton)
        settle(1.0)
        check("a drag keeps Esc first: the drag aborted, Reattach still down",
              abs(views[1].X.Value - x_before) < 1e-6 and button.isChecked(),
              (x_before, views[1].X.Value, button.isChecked()))
    if button.isChecked():
        button.click()
        settle(0.3)
    page.ViewObject.ShowFrames = state["frames"]
    press(QtWidgets.QDialogButtonBox.Cancel)
    doc.recompute()
    settle(1)


def premade_rows(doc, pages, views, flat, two):
    view, other = views[0], views[1]
    start = refs(two)
    undo_before = doc.UndoCount
    p, lw, button = open_dim(two)
    va, vb = state["pair"]
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, va)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, vb)
    FreeCADGui.Selection.addSelection(doc.Name, other.Name, flat[0])
    settle(0.5)
    clear_status()
    button.click()
    settle(1.0)
    said = status()
    check("selected before: the set made at once, not armed",
          refs(two) == [va, vb] and not button.isChecked(),
          (refs(two), button.isChecked()))
    check("selected before: the edge of Other left selected and named",
          (other.Name, [flat[0]]) in selected_subs() and other.Name in said and flat[0] in said,
          (selected_subs(), said))
    press(QtWidgets.QDialogButtonBox.Ok)
    check("selected before: one undo step", doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    doc.undo()
    doc.recompute()
    FreeCADGui.Selection.clearSelection()
    settle(1)
    check("selected before: undone", refs(two) == start, refs(two))


def gone_rows(doc, pages, views, one, two):
    page = pages[0]
    # Cancel mid-mode
    p, lw, button = open_dim(one)
    button.click()
    settle(0.5)
    press(QtWidgets.QDialogButtonBox.Cancel)
    settle(0.5)
    check("Cancel mid-mode: no mark, the arrow, no hints",
          marked_pixels(page) == 0 and cursor(page) == "ArrowCursor" and "Reattach" not in hints(),
          (marked_pixels(page), cursor(page), hints()[:80]))
    # the dimension deleted mid-mode
    p, lw, button = open_dim(two)
    button.click()
    settle(0.5)
    doc.removeObject(two.Name)
    doc.recompute()
    settle(1.5)
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    settle(1.0)
    check("the dimension deleted mid-mode: no mark, the arrow, no hints",
          marked_pixels(page) == 0 and cursor(page) == "ArrowCursor" and "Reattach" not in hints(),
          (marked_pixels(page), cursor(page), hints()[:80]))


def hatch_row(doc, pages, views, hatch):
    page = pages[0]
    view = views[0]
    FreeCADGui.Selection.clearSelection()
    hatch.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("hatch: its panel open", p is not None):
        return
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    button.click()
    settle(0.3)
    texts, _ = watch(button)
    check("hatch: armed, blinking, the cross, its row bold",
          button.isChecked() and "Selecting" in texts and cursor(page) == "CrossCursor"
          and bold_rows(lw) == [0], (button.isChecked(), texts, cursor(page), bold_rows(lw)))
    pick(doc, view, "Face1")
    check("hatch: the pick replaces it", list(hatch.Source[1]) == ["Face1"], hatch.Source[1])
    ended("hatch", page, button, lw)
    press(QtWidgets.QDialogButtonBox.Ok)


def close_mid_mode():
    doc, pages, views, flat, one, two, hatch = setup(DOC + "Closed")
    p, lw, button = open_dim(one)
    button.click()
    settle(0.5)
    other_doc_page = state["pages"][1]
    FreeCAD.closeDocument(doc.Name)
    settle(2.0)
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    settle(0.5)
    check("its document closed mid-mode: the app goes on, no hints, the other document's "
          "page not the cross",
          "Reattach" not in hints() and cursor(other_doc_page) != "CrossCursor",
          (hints()[:80], cursor(other_doc_page)))


def run():
    try:
        timer = watch_boxes()
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        settle(1.0)
        doc, pages, views, flat, one, two, hatch = setup(DOC)
        state["pages"] = pages
        state["view"] = views[0]
        state["frames"] = pages[0].ViewObject.ShowFrames
        # a pair of vertices of View apart across: a horizontal distance between them (Two is
        # DistanceX: one above the other makes none)
        verts = []
        n = 0
        while True:
            try:
                verts.append(("Vertex%d" % n, views[0].getVertexByIndex(n).Point))
            except Exception:
                break
            n += 1
        state["pair"] = next(((na, nb) for i, (na, a) in enumerate(verts)
                              for nb, b in verts[i + 1:]
                              if {na, nb}.isdisjoint(("Vertex0", "Vertex1"))
                              and abs(a.x - b.x) > 1.0), None)
        note("INFO Two's new pair %s" % (state["pair"],))
        note("INFO horizontal edges %s, preselect colour %s, renderer was %s, frames %s"
             % (flat, pre_colour(), HAD, state["frames"]))
        if not check("two horizontal edges on the view", len(flat) >= 2, flat):
            return
        for f, args in ((look_rows, (doc, pages, views, flat, one)),
                        (walk_rows, (doc, pages, views, two)),
                        (esc_rows, (doc, pages, views, two)),
                        (premade_rows, (doc, pages, views, flat, two)),
                        (hatch_row, (doc, pages, views, hatch)),
                        (gone_rows, (doc, pages, views, one, two)),
                        (close_mid_mode, ())):
            try:
                f(*args)
            except Exception:
                note("ABORT %s: %s" % (f.__name__, traceback.format_exc().replace("\n", " | ")))
                try:
                    FreeCADGui.Control.closeDialog()
                except Exception:
                    pass
                settle(1)
        timer.stop()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for k, v in HAD.items():
        GEN.SetBool(k, v)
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
