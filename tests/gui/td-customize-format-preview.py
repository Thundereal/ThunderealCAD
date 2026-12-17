"""Customize Format's preview is the dimension's text as the page draws it
(register 620).

A plate with a hole of 9 mm, seen from above, and its diameter dimension.
The preview was printf of the typed text with the dimension's value: %w is
no printf, so the default spec (a diameter sign and %.2w) previewed the sign
alone; snprintf into 80 bytes returned the length it wanted, so a longer
text was read past the buffer; and the typed text was the format, so a %s or
%n read or wrote through the value as a pointer. Now the preview is made by
the formatter that draws the dimension's text:
  - opened on the dimension: the preview is the drawn text, the number in it;
  - "4x " typed before the spec: the preview "4x " and the drawn text; after
    OK the page draws exactly the preview;
  - a 200-character text before the spec: previewed whole, nothing read past;
  - "%s " and "%n " before the spec: previewed as typed, before the drawn
    text, and the application goes on.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CustomizeFormatPreview"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
LABEL, TEXT = 65536 + 107, 65536 + 130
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
    label, which the label holds (found by type and isAncestorOf, never by
    walking parents)"""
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


def field():
    return mw().findChild(QtWidgets.QLineEdit, "leFormat")


def preview():
    label = mw().findChild(QtWidgets.QLabel, "lbShowPreview")
    return label.text() if label is not None else "<no preview>"


def type_spec(text):
    le = field()
    le.setFocus()
    le.selectAll()
    le.setText(text)


def press(which):
    """the task panel's OK or Cancel"""
    boxes = [b for b in mw().findChildren(QtWidgets.QDialogButtonBox) if b.isVisible()]
    for box in boxes:
        button = box.button(which)
        if button is not None and button.isVisible():
            button.click()
            return True
    return False


def open_task():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, STATE["dim"])
    FreeCADGui.runCommand("TechDraw_ExtensionCustomizeFormat")


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 30, 5).cut(
        Part.makeCylinder(4.5, 5, FreeCAD.Vector(20, 15, 0)))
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
    circle = None
    for i in range(32):
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        if type(e.Curve).__name__ == "Circle":
            circle = "Edge%d" % i
            break
    if not check("the hole's circle is in the view", circle is not None):
        raise RuntimeError("no circle")
    dim = d.addObject("TechDraw::DrawViewDimension", "Dimension")
    dim.Type = "Diameter"
    dim.MeasureType = "Projected"
    dim.References2D = [(view, circle)]
    page.addView(dim)
    d.recompute()
    STATE["dim"] = dim.Name
    STATE["spec"] = dim.FormatSpec
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(4000)
def opened():
    STATE["d0"] = drawn()
    note("INFO the spec %r, drawn %r" % (STATE["spec"], STATE["d0"]))
    check("the page draws the diameter, 9", "9" in STATE["d0"], STATE["d0"])
    open_task()


@step(1500)
def judge_default():
    check("Customize Format is open", field() is not None)
    p0 = preview()
    check("the default spec: the preview is the drawn text", p0 == STATE["d0"],
          (p0, STATE["d0"]))
    check("the default spec: the preview has the number", "9" in p0, p0)
    type_spec("4x " + STATE["spec"])
    STATE["p1"] = preview()
    press(QtWidgets.QDialogButtonBox.Ok)
    doc().recompute()


@step(1500)
def judge_4x():
    d1 = drawn()
    check("\"4x \" typed: the preview is \"4x \" and the drawn text",
          STATE["p1"] == "4x " + STATE["d0"], (STATE["p1"], STATE["d0"]))
    check("after OK the page draws exactly the preview", d1 == STATE["p1"], (d1, STATE["p1"]))
    open_task()


@step(1500)
def judge_long():
    long_prefix = "A" * 200
    type_spec(long_prefix + STATE["spec"])
    p2 = preview()
    check("a 200-character text: previewed whole, nothing read past",
          p2 == long_prefix + STATE["d0"], (len(p2), p2[-40:]))
    type_spec("%s " + STATE["spec"])
    p3 = preview()
    check("\"%s \" typed: previewed as typed, before the drawn text",
          p3 == "%s " + STATE["d0"], p3)
    type_spec("%n " + STATE["spec"])
    p4 = preview()
    check("\"%n \" typed: previewed as typed, before the drawn text",
          p4 == "%n " + STATE["d0"], p4)
    press(QtWidgets.QDialogButtonBox.Cancel)


@step(1000)
def judge_alive():
    check("the application goes on: the drawn text is the 4x one still",
          drawn() == "4x " + STATE["d0"], drawn())


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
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
