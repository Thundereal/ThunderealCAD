"""An edit of a template's text by its click handle is an undo step of its
own (331, from the TechDraw undo audit of 2026-12-10).

TemplateTextField::mouseReleaseEvent wrote EditableTexts with no
transaction: the edit had no undo step, and landed in whatever step was
open next, or in none. Now it is a step named "Edit template text", as the
annotation editors write theirs; nothing is opened when the dialog is
cancelled or the text is left as it was, and a step already open -- a task
panel's -- takes the write and stays open.

A page with the stock SVG template, shown; a field's click handle (the
item whose tooltip is "Click to update text") clicked by the mouse, the
dialog answered by a timer. Claims, state only:
  - accepted with a new text: one undo step more, named "Edit template
    text"; the text in EditableTexts and on the page (the page exported as
    SVG);
  - undo: the old text back in EditableTexts and on the page; redo: the new
    one again;
  - cancelled: no step, the field as it was, the template (recomputed
    before) not touched;
  - accepted with the text as it was: no step, the template not touched;
  - with a step open (a transaction named "Open step"): accepted, the write
    is in that step, which is still the one open, and no other was made.
The handles show with the page's frames on (ShowFrames), as when a user
edits the fields.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TemplateTextUndo"
STEP = "Edit template text"
NEW = "EDITED-331"
TIP = "Click to update text"

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def handles(gv):
    """the template's click handles: their rectangle, the part a click hits"""
    found = []
    for item in gv.scene().items():
        if item.toolTip() == TIP:
            kids = [k for k in item.childItems() if isinstance(k, QtWidgets.QGraphicsRectItem)]
            rect = kids[0].sceneBoundingRect() if kids else item.sceneBoundingRect()
            if item.isVisible() and rect.width() > 0 and rect.height() > 0:
                found.append(rect)
    return found


def mouse(gv, kind, pos, button, buttons):
    vp = gv.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def answer(text, accept, seen):
    """the field's dialog, once it is up: its text set, accepted or not"""

    def go():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            QtCore.QTimer.singleShot(50, go)
            return
        seen["dialog"] = True
        edit = dlg.findChild(QtWidgets.QLineEdit, "leInput")
        if edit is not None:
            seen["was"] = edit.text()
            if text is not None:
                edit.setText(text)
        if accept:
            dlg.accept()
        else:
            dlg.reject()

    QtCore.QTimer.singleShot(100, go)


def click(gv, rect, text, accept):
    seen = {"dialog": False, "was": None}
    pos = gv.mapFromScene(rect.center())
    answer(text, accept, seen)
    mouse(gv, QtCore.QEvent.MouseButtonPress, pos, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    # the release opens the dialog, modal: the timer answers it
    mouse(gv, QtCore.QEvent.MouseButtonRelease, pos, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(0.5)
    return seen


def on_page(page, text, tag):
    import TechDrawGui

    svg = os.path.join(OUT, tag + ".svg")
    TechDrawGui.exportPageAsSvg(page, svg)
    with open(svg, encoding="utf-8", errors="replace") as f:
        return text in f.read()


def steps(doc):
    return doc.UndoCount, list(doc.UndoNames)


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        # the stock one, as Preferences::defaultTemplate() falls back to
        stock = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                             "A4_LandscapeTD.svg")
        if not check("the stock template is there", os.path.isfile(stock), stock):
            return
        tmpl.Template = stock
        page.Template = tmpl
        doc.recompute()
        texts = dict(tmpl.EditableTexts)
        if not check("the stock template has editable texts", bool(texts), len(texts)):
            return
        # the click handles show with the page's frames, as a user edits
        # the fields (Toggle Frames)
        page.ViewObject.ShowFrames = True
        page.ViewObject.doubleClicked()
        pump(2)
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        gv.resetTransform()
        gv.fitInView(gv.scene().itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)
        pump(1)
        found = handles(gv)
        if not check("the template's click handles are on the page", bool(found), len(found)):
            return
        rect = found[0]
        doc.commitTransaction()
        doc.clearUndos()
        pump(0.3)

        # accepted with a new text
        before = steps(doc)
        seen = click(gv, rect, NEW, True)
        if not check("a click opened the field's dialog", seen["dialog"], seen):
            return
        old = seen["was"]
        after = steps(doc)
        changed = [k for k, v in tmpl.EditableTexts.items() if v != texts.get(k)]
        check("accepted: the field holds the new text", changed and
              tmpl.EditableTexts[changed[0]] == NEW, changed)
        field = changed[0] if changed else None
        check("accepted: one undo step more", after[0] == before[0] + 1, (before, after))
        check("accepted: the step is named '%s'" % STEP,
              bool(after[1]) and after[1][0] == STEP, after[1])
        check("accepted: the new text is on the page", on_page(page, NEW, "accepted"))

        # undo, redo
        doc.undo()
        pump(0.5)
        check("undo: the old text back in EditableTexts",
              field is not None and tmpl.EditableTexts[field] == old,
              (tmpl.EditableTexts.get(field), old))
        check("undo: the new text gone from the page", not on_page(page, NEW, "undone"))
        doc.redo()
        pump(0.5)
        check("redo: the new text again", field is not None and tmpl.EditableTexts[field] == NEW,
              tmpl.EditableTexts.get(field))
        check("redo: the new text on the page", on_page(page, NEW, "redone"))

        # cancelled
        # made: the template up to date, which a cancel must leave it
        doc.recompute()
        pump(0.5)
        check("made: the template up to date", "Touched" not in tmpl.State, tmpl.State)
        before = steps(doc)
        seen = click(gv, rect, "CANCELLED-331", False)
        after = steps(doc)
        check("cancelled: the dialog came", seen["dialog"], seen)
        check("cancelled: no step", after == before, (before, after))
        check("cancelled: the field as it was", tmpl.EditableTexts[field] == NEW,
              tmpl.EditableTexts.get(field))
        check("cancelled: the template not touched", "Touched" not in tmpl.State, tmpl.State)

        # accepted unchanged
        before = steps(doc)
        seen = click(gv, rect, None, True)
        after = steps(doc)
        check("unchanged: the dialog came", seen["dialog"], seen)
        check("unchanged: no step", after == before, (before, after))
        check("unchanged: the template not touched", "Touched" not in tmpl.State, tmpl.State)

        # a step already open takes the write
        before = steps(doc)
        doc.openTransaction("Open step")
        seen = click(gv, rect, NEW + "-again", True)
        check("open step: the dialog came", seen["dialog"], seen)
        check("open step: the field holds the text", tmpl.EditableTexts[field] == NEW + "-again",
              tmpl.EditableTexts.get(field))
        check("open step: it is still open", doc.HasPendingTransaction, doc.HasPendingTransaction)
        doc.commitTransaction()
        after = steps(doc)
        check("open step: one step more, the open one",
              after[0] == before[0] + 1 and after[1][0] == "Open step", (before, after))
        doc.undo()
        check("open step: its undo takes the write back", tmpl.EditableTexts[field] == NEW,
              tmpl.EditableTexts.get(field))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
