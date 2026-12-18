"""Update template fields skips a page with no view, says so, and goes on to
the pages after it.

Register 527: the command walks every page of the document; at a page with
no view it showed "View or Projection Group missing" and stopped, so the
pages after that one were never offered. Since 656 it walks the pages
picked in the tree, and the four are picked.

A document with three pages, each on a template with editable texts
(A4_LandscapeTD: the designer's name, the scale, the date): Page with a
view at scale 1:2, Page2 with none, Page3 with a view at scale 1:2, Page4
with only an annotation (no part view, so no scale to give). The command
is run; a timer answers each window it opens -- a message box is
read and closed, a fill dialog is read and confirmed with OK.
Claims:
  - the command is active;
  - Page's fill dialog is offered;
  - Page2 gets the message, naming it;
  - Page3's fill dialog is offered after it, and OK writes the document's
    author and the scale 1 : 2 into Page3's template;
  - Page2's template is left as it was;
  - Page4's dialog is offered too, and its scale field is left as it was:
    no part view of its own, and none borrowed from Page3.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FillTemplateSkips"
CMD = "TechDraw_FillTemplateFields"
AUTHOR = "Tester 527"
STEPS = []
SEEN = []
STATE = {}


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


def open_window():
    """the visible message box or fill dialog the command has open, if any"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        return w
    for w in QtWidgets.QApplication.topLevelWidgets():
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QMessageBox):
            return w
        if isinstance(w, QtWidgets.QDialog) and w.windowTitle().startswith("Fill Template"):
            return w
    return None


def answer():
    """read and answer the window the command has open, if any"""
    try:
        w = open_window()
        if w is None or any(w is a for a in STATE.setdefault("answered", [])):
            return
        STATE["answered"].append(w)
        if isinstance(w, QtWidgets.QMessageBox):
            SEEN.append(("box", w.windowTitle(), w.text()))
            note("INFO a message box: %s | %s" % (w.windowTitle(), w.text()))
            w.done(0)
            return
        title = w.windowTitle()
        SEEN.append(("dialog", title, ""))
        note("INFO a dialog: %s" % title)
        for box in w.findChildren(QtWidgets.QDialogButtonBox):
            ok = box.button(QtWidgets.QDialogButtonBox.Ok)
            if ok is not None and ok.isEnabled():
                ok.click()
                return
        w.reject()
    except Exception:
        note("ABORT in answer: " + traceback.format_exc().replace("\n", " | "))


def dialog_for(page):
    return any(kind == "dialog" and title.rstrip().endswith(page) for kind, title, _ in SEEN)


@step(1000)
def make():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument(DOC)
    doc.CreatedBy = AUTHOR
    box = doc.addObject("Part::Box", "Box")
    for name, with_view in (("Page", True), ("Page2", False), ("Page3", True),
                            ("Page4", False)):
        page = doc.addObject("TechDraw::DrawPage", name)
        template = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg")
        page.Template = template
        if with_view:
            view = doc.addObject("TechDraw::DrawViewPart", name + "View")
            page.addView(view)
            view.Source = [box]
            view.ScaleType = "Custom"
            view.Scale = 0.5
    note4 = doc.addObject("TechDraw::DrawViewAnnotation", "Page4Note")
    note4.Text = ["a note"]
    doc.getObject("Page4").addView(note4)
    doc.recompute()
    STATE["page4_scale"] = doc.getObject("Page4Template").EditableTexts.get("FC-SC")
    STATE["page2"] = dict(doc.getObject("Page2Template").EditableTexts)


@step(1500)
def run_command():
    active = FreeCADGui.Command.get(CMD).isActive()
    check("the command is active", active, active)
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(150)
    STATE["timer"] = timer
    # the four pages picked in the tree: the command walks the pages picked
    # (register 656; with none picked it takes the one page it acts on)
    FreeCADGui.Selection.clearSelection()
    for name in ("Page", "Page2", "Page3", "Page4"):
        FreeCADGui.Selection.addSelection(DOC, name)
    FreeCADGui.runCommand(CMD)


@step(1500)
def results():
    STATE["timer"].stop()
    doc = FreeCAD.getDocument(DOC)
    check("Page's fill dialog is offered", dialog_for("Page"), SEEN)
    boxes = [t for kind, _, t in SEEN if kind == "box"]
    check("Page2, with no view, gets the message naming it",
          any("Page2" in t for t in boxes), boxes)
    check("Page3's fill dialog is offered after Page2's message", dialog_for("Page3"), SEEN)
    texts = doc.getObject("Page3Template").EditableTexts
    check("OK writes the document's author into Page3's template",
          texts.get("Designed_by_Name") == AUTHOR, texts.get("Designed_by_Name"))
    check("OK writes the scale 1 : 2 into Page3's template",
          texts.get("FC-SC") == "1 : 2", texts.get("FC-SC"))
    check("Page2's template is left as it was",
          dict(doc.getObject("Page2Template").EditableTexts) == STATE["page2"],
          doc.getObject("Page2Template").EditableTexts)
    check("Page4, with only an annotation, has its dialog offered", dialog_for("Page4"), SEEN)
    texts = doc.getObject("Page4Template").EditableTexts
    check("Page4's scale field is left as it was, not Page3's scale",
          texts.get("FC-SC") == STATE["page4_scale"],
          "%s, was %s" % (texts.get("FC-SC"), STATE["page4_scale"]))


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
