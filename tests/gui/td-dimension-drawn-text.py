"""A dimension's text as the page draws it, from Python: getDrawnText()
(register 626).

A plate 37.262 mm long seen from above, its length dimensioned. getText()
is upstream's: the value with its unit as the unit system writes it, plus
prefix and suffix ("37.26 mm"), whatever the format's decimals -- so after
Increase Decimal it read 37.26 mm while the page drew 37.262. getDrawnText()
gives the text the page draws, from the formatter the page draws it with:
  - as made: getDrawnText() is the drawn text, 37.26;
  - Increase Decimal (%.2w to %.3w): the page draws 37.262, and
    getDrawnText() says so;
  - a spec passed in, "4x %.1w": the text it would give, 4x 37.3, the
    dimension's own format unchanged;
  - getText() as upstream's still: the value with its unit.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DimensionDrawnText"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
LABEL, TEXT = 65536 + 107, 65536 + 130
LENGTH = 37.262
STEPS = []
STATE = {}


def note(msg):
    # the diameter sign and the like written as escapes: the file is ASCII
    msg = str(msg).encode("ascii", "backslashreplace").decode("ascii")
    with open(RESULT, "a") as f:
        f.write(msg + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + repr(detail) if detail != "" else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def dim():
    return doc().getObject(STATE["dim"])


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def plain_text(item):
    """a QGCustomText's text: PySide wraps it as a plain QGraphicsItem; as
    its QGraphicsObject it is a QGraphicsTextItem at the same address"""
    obj = item.toGraphicsObject()
    if obj is None:
        return None
    if not isinstance(obj, QtWidgets.QGraphicsTextItem):
        import shiboken6
        obj = shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0],
                                     QtWidgets.QGraphicsTextItem)
    return obj.toPlainText()


def drawn():
    """the dimension's text on the page: the visible, non-empty texts of its
    label (found by type and isAncestorOf, never by walking parents)"""
    scene = page_view().scene()
    labels = [it for it in scene.items() if it.type() == LABEL and it.isVisible()]
    if len(labels) != 1:
        return "<%d labels>" % len(labels)
    texts = []
    for it in scene.items():
        if it.type() == TEXT and it.isVisible() and labels[0].isAncestorOf(it):
            plain = plain_text(it)
            if plain is None:
                return "<a text item PySide does not read: %s>" % type(it).__name__
            if plain:
                texts.append(plain)
    return " | ".join(texts)


def drawn_text_of(spec=None):
    d = dim()
    if not hasattr(d, "getDrawnText"):
        return "<no getDrawnText>"
    return d.getDrawnText(spec) if spec is not None else d.getDrawnText()


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(LENGTH, 20, 5)
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 2.0
    view.X, view.Y = 140.0, 110.0
    d.recompute()


@step(3000)
def dimensioned():
    # the view's lines are made off the main thread: there by now
    d = doc()
    page = d.getObject("Page")
    view = d.getObject("View")
    edge = None
    for i in range(32):
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        if abs(e.Length - LENGTH) < 1e-6:
            edge = "Edge%d" % i
            break
    if not check("the plate's long edge is in the view", edge is not None):
        raise RuntimeError("no edge")
    dm = d.addObject("TechDraw::DrawViewDimension", "Dimension")
    dm.Type = "DistanceX"
    dm.MeasureType = "Projected"
    dm.References2D = [(view, edge)]
    page.addView(dm)
    d.recompute()
    STATE["dim"] = dm.Name
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(4000)
def as_made():
    shown = drawn()
    note("INFO spec %r, drawn %r, getText %r" % (dim().FormatSpec, shown, dim().getText()))
    check("as made: the page draws 37.26", "37.26" in shown and "37.262" not in shown, shown)
    check("as made: getDrawnText() is the drawn text", drawn_text_of() == shown,
          (drawn_text_of(), shown))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, STATE["dim"])
    FreeCADGui.runCommand("TechDraw_ExtensionIncreaseDecimal")
    doc().recompute()


@step(1500)
def increased():
    shown = drawn()
    note("INFO after Increase Decimal: spec %r, drawn %r" % (dim().FormatSpec, shown))
    check("Increase Decimal: the page draws 37.262", "37.262" in shown, shown)
    check("Increase Decimal: getDrawnText() says what the page draws",
          drawn_text_of() == shown, (drawn_text_of(), shown))
    spec = dim().FormatSpec
    check("a spec passed in, \"4x %.1w\": the text it gives, 4x 37.3",
          drawn_text_of("4x %.1w") == "4x 37.3", drawn_text_of("4x %.1w"))
    check("... the dimension's own format unchanged", dim().FormatSpec == spec,
          (dim().FormatSpec, spec))
    text = dim().getText()
    check("getText() as upstream's: the value with its unit", "37.26" in text and "mm" in text,
          text)


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
