"""What applies to a face, and cross-highlighting (docs/GDandT.md sec 6.5).

A PartDesign Body -- a 40 x 20 x 10 box with a through hole -- with a
flatness on its top face, datums A (bottom) and B (left) and a position of
the hole to |A|B. Seen from the top, what is checked:

  - a callout selected outlines its faces in the selection colour: the box's
    rim, far from the callout, turns green;
  - a face picked lights what applies to it: the top face its flatness, the
    bottom face datum A and the position citing it; a face with nothing on
    it lights nothing; a face preselected lights as a pick does;
  - the query panel lists what applies to the face picked, keeps the list
    when a callout in it is clicked, and the click selects that callout;
  - each entry shows whole -- the position named at length, as a user may
    name it -- with no scroll bar across: the list wraps its lines as the
    panel's labels do (register 725: STC-09's "Dimension013 diam 8.001
    +-0.2032 (on it" lost its end behind a scroll bar);
  - it gives the part's coverage (4 faces toleranced, 3 by nothing), and its
    button selects those 3 faces -- the list staying -- which show selected
    on the feature that draws the solid.

  scripts/gui-test.sh tests/gui/pmi-query.py /tmp/pmi-query
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def capture(view, name):
    path = os.path.join(OUT, name)
    view.saveImage(path, 800, 600, "#FFFFFF")
    return QtGui.QImage(path)


def changed(a, b, left):
    """Pixels that differ between two captures, in their left fraction"""
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, int(a.width() * left), 2):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def colours(view, name, left=1.0, pale=False):
    """(green, blue) pixels of a capture, in its left fraction. pale: the green counted
    includes the pale one a selected face is filled with, (119, 189, 134), not only the
    edges' saturated one"""
    img = capture(view, name)
    green = blue = 0
    over = (40, 30) if pale else (60, 60)
    for y in range(0, img.height(), 2):
        for x in range(0, int(img.width() * left), 2):
            c = QtGui.QColor(img.pixel(x, y))
            if c.green() > 120 and c.green() - c.red() > over[0] and c.green() - c.blue() > over[1]:
                green += 1
            if c.blue() > 110 and c.blue() - c.red() > 60 and c.blue() - c.green() > 30:
                blue += 1
    return green, blue


def yellow(view, name):
    """Pixels of a capture in the colour of what the pointer is over, (225, 225, 20)"""
    img = capture(view, name)
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QtGui.QColor(img.pixel(x, y))
            if c.red() > 170 and c.green() > 170 and c.blue() < 110:
                n += 1
    return n


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("PMIQuery")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        doc.recompute()
        import PMI

        pmi = PMI.getSet(body)
        doc.recompute()
        solid = body.SolidBodies[0]

        def feature(point, kind=None):
            faces = [face_at(solid.Shape, point)]
            return PMI.feature(pmi, solid, faces, kind) if kind else PMI.feature(pmi, solid, faces)

        def add(kind, name, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for k, v in props.items():
                setattr(obj, k, v)
            return obj

        flat = add("GeometricTolerance", "Flatness", Characteristic="Flatness",
                   Feature=feature(V(5, 5, 10)), Value=0.05)
        add("Datum", "DatumA", Letter="A", Feature=feature(V(5, 5, 0)))
        add("Datum", "DatumB", Letter="B", Feature=feature(V(0, 5, 5)))
        drf = PMI.frame(pmi, ["A", "B"])
        pos = add("GeometricTolerance", "Position", Characteristic="Position",
                  Feature=feature(V(23, 10, 5), "Axis"), Value=0.1, ZoneShape="Diameter",
                  DatumSystem=drf)
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)
        view = Gui.ActiveDocument.ActiveView
        view.viewTop()
        Gui.SendMsgToActiveView("ViewFit")
        pump(30)

        def pick(point):
            return "%s.%s" % (hole.Name, face_at(hole.Shape, point))

        # A callout selected outlines its faces
        Gui.Selection.clearSelection()
        pump(10)
        none = capture(view, "none.png")
        Gui.Selection.addSelection(flat)
        pump(20)
        n = changed(none, capture(view, "flat-selected.png"), 0.3)
        check("a callout selected outlines its faces", n > 50,
              "%d pixels changed left of the callouts" % n)
        Gui.Selection.clearSelection()
        pump(20)
        n = changed(none, capture(view, "cleared.png"), 1.0)
        check("and the outline goes with the selection", n < 5, n)

        # A face picked lights what applies
        _, blue0 = colours(view, "plain.png")
        Gui.Selection.addSelection(doc.Name, body.Name, pick(V(5, 5, 10)))
        pump(20)
        g, blue = colours(view, "top-picked.png")
        check("the top face picked lights its flatness", g > 100 and blue < blue0,
              "green %d, blue %d of %d" % (g, blue, blue0))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, body.Name, pick(V(5, 0, 5)))
        pump(20)
        g, blue = colours(view, "front-picked.png")
        # Its own highlight is the model's (green, seen edge on): the
        # callouts stay as they were -- none dimmed or turned green. What
        # they lose is where the model's own edges cross them: a face picked
        # brings the whole body on top (the render cache's order 1), which
        # sorts after every order-0 draw, the callouts' annotation layer
        # (priority 1) among them, and is drawn without a depth test -- the
        # body's black edges over the callout lines along and across them.
        # How much is a platform's line width: 14 of 1538 samples on Windows
        # (12 to the edges, 2 to the highlight), 78 of 2350 on macOS (mini,
        # mostly datum B's line under the box's left edge). So a margin of
        # the picture's own blue, not a count of pixels. A face that does
        # light a callout takes half its blue or more (the bottom face's
        # below)
        check("a face with nothing on it lights nothing", blue >= blue0 * 0.95,
              "blue %d of %d" % (blue, blue0))
        Gui.Selection.clearSelection()
        pump(10)
        Gui.Selection.setPreselection(body, pick(V(5, 5, 10)))
        pump(20)
        # in the colour of what the pointer is over, not the selection's
        # (register 1112)
        g, blue = colours(view, "top-preselected.png")
        lit = yellow(view, "top-preselected-again.png")
        check("a face preselected lights what applies, in the colour of under the pointer",
              lit > 100 and g < 5 and blue < blue0, "yellow %d, green %d, blue %d of %d"
              % (lit, g, blue, blue0))
        Gui.Selection.clearPreselection()
        pump(20)
        g, _ = colours(view, "unpreselected.png")
        lit = yellow(view, "unpreselected-again.png")
        check("and stops when it is not", g < 5 and lit < 5, (g, lit))
        Gui.Selection.addSelection(doc.Name, body.Name, pick(V(5, 5, 0)))
        pump(20)
        g, blue = colours(view, "bottom-picked.png")
        # The flatness and datum B stay blue
        check("the bottom face lights datum A and the position citing it",
              g > 300 and blue0 / 5 < blue < blue0 / 2,
              "green %d, blue %d of %d" % (g, blue, blue0))
        Gui.Selection.clearSelection()
        pump(10)

        # The query panel; the position named at length
        pos.Label = "Position of the through hole to the datums A and B"
        Gui.runCommand("PMI_Query")
        pump(20)
        panel = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "PMITaskQuery")
                 if w.isVisible()]
        check("the query opens its panel", len(panel) == 1)
        listing = panel[0].findChild(QtWidgets.QListWidget, "applies")
        Gui.Selection.addSelection(doc.Name, body.Name, pick(V(5, 5, 0)))
        pump(20)
        items = [listing.item(i).text() for i in range(listing.count())]
        check("the bottom face: datum A on it, the position citing it",
              len(items) == 2 and items[0].startswith("DatumA")
              and items[1].startswith("Position") and "datum A" in items[1], items)
        pump(20)
        fm = listing.fontMetrics()
        cut = []
        for i in range(listing.count()):
            item = listing.item(i)
            rect = listing.visualItemRect(item)
            # what the text takes at the width the item has, wrapped at its
            # spaces as a label wraps: within the item, and the item within
            # the list's viewport
            need = fm.boundingRect(QtCore.QRect(0, 0, max(rect.width() - 4, 1), 100000),
                                   QtCore.Qt.TextWordWrap, item.text())
            if (need.height() > rect.height() + 1 or need.width() > rect.width()
                    or rect.right() > listing.viewport().width()):
                cut.append((item.text(), rect.width(), rect.height(), need.width(),
                            need.height(), listing.viewport().width()))
        check("each entry shows whole, with no scroll bar across",
              not cut and not listing.horizontalScrollBar().isVisible(),
              (cut, listing.horizontalScrollBar().isVisible()))
        listing.itemClicked.emit(listing.item(1))
        pump(20)
        sel = Gui.Selection.getSelection()
        check("a callout clicked in the list is selected, and the list stays",
              sel == [pos] and listing.count() == 2, ([o.Name for o in sel], listing.count()))

        # The part's coverage: the top, the bottom, the left and the hole
        # have a callout on them; the right, the front and the back nothing
        cover = panel[0].findChild(QtWidgets.QLabel, "coverage")
        check("the panel gives the part's coverage: 4 faces toleranced, 3 by nothing",
              "4 toleranced" in cover.text() and "3 by nothing" in cover.text(), cover.text())
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        pump(60)
        Gui.Selection.clearSelection()
        pump(10)
        g0, _ = colours(view, "uncovered-none.png", pale=True)
        button = panel[0].findChild(QtWidgets.QPushButton, "selectUncovered")
        check("its button is offered", button is not None and button.isEnabled())
        button.click()
        pump(20)
        # By their old names: a selection keeps the mapped one too,
        # 'Solid.;Front;...F.Face2'
        subs = sorted(s.split(".", 1)[0] + "." + s.rsplit(".", 1)[-1]
                      for e in Gui.Selection.getSelectionEx("", 0) for s in e.SubElementNames)
        want = sorted("%s.%s" % (solid.Name, face_at(solid.Shape, p))
                      for p in (V(40, 5, 5), V(5, 0, 5), V(5, 20, 5)))
        check("it selects the faces nothing tolerances, and the list stays",
              subs == want and listing.count() == 2, (subs, want, listing.count()))
        g1, _ = colours(view, "uncovered-selected.png", pale=True)
        # The faces filled, not only their edges: the edges alone give about 1000 samples,
        # the two faces' fill about 4000 more (Windows, 2026-11-28: 0 -> 5567)
        check("they show selected: the right and the front face turn green",
              g1 > g0 + 2500, (g0, g1))
        for box_ in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
            b = box_.button(QtWidgets.QDialogButtonBox.Close)
            if b is not None and b.isVisible():
                b.click()
        pump(20)
        check("Close closes it", not [w for w in Gui.getMainWindow().findChildren(
            QtWidgets.QWidget, "PMITaskQuery") if w.isVisible()])
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    Gui.Selection.clearSelection()
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
