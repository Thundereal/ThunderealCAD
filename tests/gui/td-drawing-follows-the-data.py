"""The page draws what the data says, whoever made it: in this process,
threaded or with MakeInline, or by a worker (312; docs/WorkerProcess.md
sec 111).

The user's page after a worker's migration recompute showed dimensions with
labels that were not their values: the worker's result was put in as
property values, and nothing redraws a dimension whose References2D a
put-in writes, nor the view a put-in installs a projection for, except a
repaint called by hand where a making ends.

The made model of td-migration-routes-agree.py (313): a cut solid on a page
in three views, 24 dimensions on pairs of each view's vertices, a balloon;
saved so that the file asks for the migration and its recompute numbers the
views' vertices afresh; the page open when the migration is accepted.
Claims, reading the PAGE (the items' text and lines), per route:
  - every valid dimension's label shows its value (getText());
  - the balloon is drawn, with its text;
  - by a worker: made there and put in, not dropped (Applied 1, Cancelled
    0) -- the drawing's repaint is no change of the design to the judge;
And once, after the worker's route:
  - References2D set from Python, no recompute: the dimension redraws (its
    lines move to the new vertices, its label shows its getText());
  - an undo and a redo of a view's move install the stored projection and
    repaint it, and leave exactly the one step: the repaint opens none;
  - saved, the file holds nothing for the repaint (no GeometryRevision in
    Document.xml).
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
import shiboken6
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCPARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
TD = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEEP = []  # PySide item wrappers kept alive: a collected wrapper can delete its item
def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    for obj in doc.Objects:
        ask = getattr(obj, "waitingForResult", None)
        if ask is not None and ask():
            return True
    return False


def settle(doc, seconds=60):
    end = time.time() + seconds
    while making(doc) and time.time() < end:
        pump(0.1)


def dimensions(doc):
    return [o for o in doc.Objects if o.TypeId.startswith("TechDraw::DrawViewDimension")]


def page_view(doc):
    names = set(o.Name for o in doc.Objects)
    for gv in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if not gv.isVisible() or gv.scene() is None:
            continue
        items = gv.scene().items()
        KEEP.append(items)
        if any(it.data(0) == "QGIV" and str(it.data(1)) in names for it in items):
            return gv
    return None


#: QGraphicsItem types (TechDrawGui): a label's text, a dimension's lines
TEXT = QtWidgets.QGraphicsItem.UserType + 130
LINES = QtWidgets.QGraphicsItem.UserType + 175


def plain_text(item):
    """the text of a QGCustomText: a QGraphicsTextItem reached through its
    QObject, which PySide types by its meta-object"""
    obj = item.toGraphicsObject()
    if obj is not None and hasattr(obj, "toPlainText"):
        return obj.toPlainText()
    obj = shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0], QtWidgets.QGraphicsTextItem)
    return obj.toPlainText()


def walk(item, texts, lines):
    kids = item.childItems()
    KEEP.append(kids)
    for k in kids:
        if not k.isVisible():
            continue
        if k.type() == TEXT:
            t = plain_text(k).strip()
            if t:
                texts.append(t)
        elif k.type() == LINES:
            r = k.sceneBoundingRect()
            lines.append((round(r.x(), 1), round(r.y(), 1), round(r.width(), 1),
                          round(r.height(), 1)))
        walk(k, texts, lines)


def drawn(doc):
    """what the page shows for each dimension and balloon: its texts and its
    lines' scene rectangles"""
    gv = page_view(doc)
    if gv is None:
        return None
    items = gv.scene().items()
    KEEP.append(items)
    by = {}
    for it in items:
        if it.data(0) == "QGIV":
            by[str(it.data(1))] = it
    got = {}
    for obj in doc.Objects:
        if obj.TypeId.startswith(("TechDraw::DrawViewDimension", "TechDraw::DrawViewBalloon")):
            texts, lines = [], []
            it = by.get(obj.Name)
            if it is not None:
                walk(it, texts, lines)
            got[obj.Name] = (it is not None, " ".join(texts), sorted(lines))
    return got


def number(text):
    """the first number in a text: the page writes a value as its format
    and the preferences say (20), getText() as the dimension formats it
    (20.00 mm)"""
    m = re.search(r"-?\d+(?:[.,]\d+)?", text or "")
    return float(m.group(0).replace(",", ".")) if m else None


def shows(text, value):
    a, b = number(text), number(value)
    return a is not None and b is not None and abs(a - b) < 0.01


def wrong_labels(doc, shown):
    """valid dimensions whose label is not their value"""
    bad = []
    for d in dimensions(doc):
        if "Invalid" in d.State:
            continue
        item, text, _ = shown.get(d.Name, (False, "", []))
        value = d.getText()
        if not item or not shows(text, value):
            bad.append((d.Name, value, text))
    return bad


def make(path):
    DOCPARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Follows312")
    finally:
        DOCPARAM.RemBool("ContentStringIds")
    a = doc.addObject("Part::Box", "A")
    a.Length, a.Width, a.Height = 40, 30, 20
    b = doc.addObject("Part::Cylinder", "B")
    b.Radius = 6
    b.Height = 40
    b.Placement.Base = FreeCAD.Vector(12, 15, -5)
    c = doc.addObject("Part::Box", "C")
    c.Length, c.Width, c.Height = 10, 40, 8
    c.Placement.Base = FreeCAD.Vector(30, -5, 14)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = a
    cut.Tool = b
    cut2 = doc.addObject("Part::Cut", "Cut2")
    cut2.Base = cut
    cut2.Tool = c
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
    )
    page.Template = template
    views = []
    for name, d, x in (("Front", (0, -1, 0), 60), ("Top", (0, 0, 1), 150), ("Right", (1, 0, 0), 240)):
        v = doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(v)
        v.Source = [cut2]
        v.Direction = FreeCAD.Vector(*d)
        v.X, v.Y = x, 150
        views.append(v)
    doc.recompute()
    settle(doc)
    k = 0
    for v in views:
        for i, j in ((0, 1), (1, 2), (0, 3), (2, 5)):
            for kind in ("DistanceX", "DistanceY"):
                dim = doc.addObject("TechDraw::DrawViewDimension", "Dim%02d" % k)
                k += 1
                dim.Type = kind
                dim.References2D = [(v, "Vertex%d" % i), (v, "Vertex%d" % j)]
                page.addView(dim)
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = views[0]
    balloon.Text = "7"
    balloon.OriginX, balloon.OriginY = 5, 5
    balloon.X, balloon.Y = 20, 25
    page.addView(balloon)
    doc.recompute()
    settle(doc)
    # the hole moved after the projection was stored: the migration's
    # recompute numbers the views' vertices afresh
    b.Placement.Base = FreeCAD.Vector(8, 15, -5)
    # and the cutout gone (the box clear of the solid): what was made on its corners has no element
    # there any more, in error on every route
    c.Placement.Base = FreeCAD.Vector(60, -5, 14)
    # shapes with no element names: the file asks for the migration
    for obj in (a, c):
        # keeping its placement: the box's shape put without one moves it
        bare = Part.makeBox(obj.Length.Value, obj.Width.Value, obj.Height.Value)
        bare.Placement = obj.Placement
        obj.Shape = bare
    for obj in doc.Objects:
        if obj not in (b, c):
            obj.purgeTouched()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def migrated(path, worker, inline, then=None):
    """Opened with the page shown, the migration accepted, settled; what the
    page draws, the pool's account; `then(doc)` before it is closed"""
    WORKERS.SetBool("RecomputeCommand", worker)
    if inline:
        TD.SetBool("MakeInline", True)
    st = {"yes": False}

    def look():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                if "migration" in w.text() and not st["yes"]:
                    st["yes"] = True
                    doc = FreeCAD.ActiveDocument
                    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
                    pump(3)
                    w.button(QtWidgets.QMessageBox.Yes).click()
                elif st["yes"]:
                    w.close()

    t = QtCore.QTimer()
    t.timeout.connect(look)
    t.start(50)
    try:
        doc = FreeCAD.openDocument(path)
        pool = FreeCAD.workerPool(doc)
        end = time.time() + 180
        quiet = 0
        while time.time() < end and quiet < 30:
            pump(0.1)
            busy = pool.recomputing() or doc.Recomputing or making(doc)
            quiet = 0 if (not st["yes"] or busy) else quiet + 1
        pump(3)
        shown = drawn(doc)
        bad = wrong_labels(doc, shown or {})
        info = pool.recomputeInfo()
        balloon = doc.getObject("Balloon")
        text = balloon.Text if balloon else None
        if then is not None:
            then(doc)
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        return st["yes"], shown, bad, info, text
    finally:
        t.stop()
        WORKERS.RemBool("RecomputeCommand")
        TD.RemBool("MakeInline")


def afterwards(doc):
    """References2D from Python; an undo and a redo of a view's move; saved"""
    shown = drawn(doc)
    # a valid dimension of the Front view moved to another pair of its
    # vertices, whose distance differs
    front = doc.getObject("Front")
    moved = None
    for d in dimensions(doc):
        if "Invalid" in d.State or d.References2D[0][0] is not front:
            continue
        before = d.getText()
        lines = shown[d.Name][2]
        refs = d.References2D
        for i, j in ((0, 2), (1, 3), (0, 5), (2, 3)):
            doc.openTransaction("References2D")
            d.References2D = [(front, "Vertex%d" % i), (front, "Vertex%d" % j)]
            doc.commitTransaction()
            pump(1)
            if d.getText() != before:
                moved = (d, before, lines)
                break
            doc.undo()
            pump(0.5)
        if moved:
            break
    if moved is None:
        check("(a dimension found whose value changes with its references)", False)
    else:
        d, before, lines = moved
        now = drawn(doc)[d.Name]
        check("References2D set from Python, no recompute: its label shows its new value",
              shows(now[1], d.getText()), (d.Name, before, d.getText(), now[1]))
        check("and its lines moved", now[2] != lines, (lines[:2], now[2][:2]))

    # an undo and a redo of a view's move: the stored projection installed,
    # and the one step
    view = doc.getObject("Top")
    undo0 = doc.UndoCount
    doc.openTransaction("Move Top")
    view.X = view.X.Value + 5
    doc.commitTransaction()
    doc.recompute()
    pump(1)
    settle(doc)
    one = doc.UndoCount
    doc.undo()
    pump(1)
    doc.redo()
    pump(1)
    check("an undo and a redo of a view's move leave the one step: the repaint opens none",
          one == undo0 + 1 and doc.UndoCount == one and doc.RedoCount == 0,
          (undo0, one, doc.UndoCount, doc.RedoCount, doc.UndoNames[:3]))
    still = wrong_labels(doc, drawn(doc))
    check("after them every valid dimension's label still shows its value", not still, still[:4])

    path = os.path.join(OUT, "saved312.FCStd")
    doc.saveAs(path)
    with zipfile.ZipFile(path) as z:
        text = z.read("Document.xml").decode("utf-8", "replace")
    check("saved, the file holds nothing for the repaint (no GeometryRevision)",
          "GeometryRevision" not in text, text.count("GeometryRevision"))


def run():
    try:
        path = os.path.join(OUT, "follows312.FCStd")
        make(path)
        for name, worker, inline, then in (
            ("in process", False, False, None),
            ("in process, MakeInline", False, True, None),
            ("by a worker", True, False, afterwards),
        ):
            asked, shown, bad, info, text = migrated(path, worker, inline, then)
            check(name + ": the migration asked and accepted", asked)
            check(name + ": the page is open", shown is not None)
            if shown is None:
                continue
            note("INFO %s: %d dimensions drawn, %d labels not their value" % (
                name, sum(1 for k, v in shown.items() if k != "Balloon" and v[0]), len(bad)))
            check(name + ": every valid dimension's label shows its value", not bad, bad[:4])
            b = shown.get("Balloon", (False, "", []))
            check(name + ": the balloon is drawn, with its text", b[0] and text and text in b[1],
                  (b[0], text, b[1]))
            if worker:
                brief = {k: info.get(k) for k in ("Applied", "Cancelled", "Failed", "Reason")}
                check(name + ": made by the worker and put in, not dropped",
                      info.get("Applied") == 1 and info.get("Cancelled") == 0, brief)
                check(name + ": no drop names the repaint",
                      "GeometryRevision" not in str(info.get("Reason")), brief)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        TD.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
