"""A user template's editable text is editable whether its value sits in a
<tspan> or straight in the <text>.

Register 499: the template's fields were read and written only through
//text[@freecad:editable]/tspan, so a <text freecad:editable="..."> holding
its value directly -- as a hand-written template or another editor may
write it -- got a click box on the page but no entry in EditableTexts, and
a value typed for it never reached the drawing.

A template written here with three editable texts: "Spanned" (value in a
<tspan>, the usual form), "Bare" (value straight in the <text>) and
"BareEmpty" (an empty <text>). Claims:
  - EditableTexts has all three, with the values the file holds;
  - a value set for each is in the page as exported to SVG, in its own
    <text> element, and the old value is gone;
  - the page shows a click box for each (the edit route a user takes).
"""
import os
import re
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EditableWithoutTspan"
STEPS = []
STATE = {}

TEMPLATE = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<svg xmlns="http://www.w3.org/2000/svg"
     xmlns:freecad="https://www.freecad.org/wiki/index.php?title=Svg_Namespace"
     width="297mm" height="210mm" viewBox="0 0 297 210" version="1.1">
  <rect x="10" y="10" width="277" height="190" style="fill:none;stroke:#000000;stroke-width:0.35"/>
  <text x="160" y="170" freecad:editable="Spanned" style="font-size:5px;font-family:sans-serif"><tspan>span-old</tspan></text>
  <text x="160" y="180" freecad:editable="Bare" style="font-size:5px;font-family:sans-serif">bare-old</text>
  <text x="160" y="190" freecad:editable="BareEmpty" style="font-size:5px;font-family:sans-serif"></text>
</svg>
"""
NEW = {"Spanned": "span-new", "Bare": "bare-new", "BareEmpty": "empty-new"}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def text_of(svg, name):
    """the text content of the <text> element of that editable name"""
    m = re.search(r'<text[^>]*freecad:editable="%s"[^>]*>(.*?)</text>' % name, svg, re.S)
    if not m:
        return None
    return re.sub(r"<[^>]+>", "", m.group(1)).strip()


@step(1000)
def make():
    import TechDrawGui  # noqa: F401 -- the view providers
    path = os.path.join(OUT, "bare-template.svg")
    with open(path, "w") as f:
        f.write(TEMPLATE)
    doc = FreeCAD.newDocument(DOC)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = path
    page.Template = template
    doc.recompute()
    texts = dict(template.EditableTexts)
    note("INFO EditableTexts as loaded: %s" % texts)
    check("EditableTexts has the value in a tspan", texts.get("Spanned") == "span-old",
          texts.get("Spanned"))
    check("EditableTexts has the value straight in the text", texts.get("Bare") == "bare-old",
          texts.get("Bare"))
    check("EditableTexts has the empty text", texts.get("BareEmpty") == "",
          texts.get("BareEmpty"))
    texts.update(NEW)
    template.EditableTexts = texts
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(3000)
def exported():
    import TechDrawGui
    page = FreeCAD.getDocument(DOC).getObject("Page")
    svg_path = os.path.join(OUT, "page.svg")
    TechDrawGui.exportPageAsSvg(page, svg_path)
    with open(svg_path) as f:
        svg = f.read()
    for name, value in NEW.items():
        got = text_of(svg, name)
        check("the value set for %s is drawn in its own text" % name, got == value, got)
    for old in ("span-old", "bare-old"):
        check("the old value %s is gone from the drawing" % old, old not in svg)
    view = page_view()
    if check("the page is shown", view is not None):
        fields = [it for it in view.scene().items()
                  if it.type() == QtWidgets.QGraphicsItem.UserType + 160]
        note("INFO template text fields on the page: %d" % len(fields))
        check("the page shows a click box for each of the three", len(fields) == 3, len(fields))


def finish():
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
