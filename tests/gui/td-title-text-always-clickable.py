# SPDX-License-Identifier: LGPL-2.1-or-later
"""The texts of a page's title block take a click with the frames on or off (1303).

The user, verbatim: "problem, I can't seem to set page title's and stuff in
techdraw page", and "yes, make the title texts always clickable". A new page
has its frames off, and the template's text fields were hidden with them: no
light, no tooltip, no click, and nothing said why.

A page made by TechDraw_PageDefault, its frames never touched. Claims:
  1. every field lights under the pointer, has its tooltip, and has no
     coloured underline; a click opens its dialog; accepted, the text is
     changed in one undo step, "Edit template text";
  2. a field is as wide as its text is now: after a longer text a click at
     that text's end opens the dialog, and after the undo it does not;
  3. the left button's click alone: a right click opens no dialog, nor does a
     drag that ends in the field;
  4. what lies over a field is taken first: an annotation put on it is
     selected by the click, no dialog; moved away, the field takes it again;
  5. the underline goes with the frames: on with them, off with them, and
     the click works in both;
  6. a page exported as PDF and as SVG and printed to a file with the pointer
     on a field, which is lit, is the same as before it was hovered; so with
     the frames on. After it the field takes the click again;
  7. another file chosen for the template: the fields are the new file's and
     no more -- one with the first three of these alone, one with none, one
     that cannot be read -- and all of them when the first one is back;
  8. another template put on the page: its fields and no more, and a click
     changes its text, not that of the one before.
"""
import os
import re
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TIP = "Click to update text"
STEP = "Edit template text"
LONG = "A title much longer than the one before it"
state = {"done": False}
Qt = QtCore.Qt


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


class Field:
    """a text field of the template, by its place in the template"""

    def __init__(self, item):
        self.item = item
        kids = item.childItems()
        self.box = [k for k in kids if isinstance(k, QtWidgets.QGraphicsRectItem)][0]
        self.line = [k for k in kids if isinstance(k, QtWidgets.QGraphicsPathItem)][0]

    def rect(self):
        return self.box.sceneBoundingRect()

    def lit(self):
        return self.item.isVisible() and self.box.brush().style() != Qt.NoBrush

    def underlined(self):
        return self.line.isVisible()


def fields(gv):
    found = [Field(i) for i in gv.scene().items() if i.toolTip() == TIP]
    return sorted(found, key=lambda f: (round(f.rect().y(), 1), round(f.rect().x(), 1)))


def mouse(gv, kind, pos, button=Qt.NoButton, buttons=Qt.NoButton):
    vp = gv.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def move(gv, where):
    pos = gv.mapFromScene(where)
    mouse(gv, QtCore.QEvent.MouseMove, pos)
    pump(0.1)
    return pos


def tooltip(gv, where):
    vp = gv.viewport()
    pos = gv.mapFromScene(where)
    QtWidgets.QToolTip.hideText()
    QtWidgets.QApplication.sendEvent(
        vp, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, vp.mapToGlobal(pos)))
    text = QtWidgets.QToolTip.text()
    QtWidgets.QToolTip.hideText()
    return text


def click(gv, where, text=None, button=Qt.LeftButton, start=None):
    """a click, or a drag from start to where; the dialog, if one comes, is
    given the text and accepted, or cancelled. What it held, None for no dialog"""
    seen = {"was": None}

    def answer():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            menu = QtWidgets.QApplication.activePopupWidget()
            if menu is not None:
                menu.close()
            return
        edit = dlg.findChild(QtWidgets.QLineEdit, "leInput")
        seen["was"] = edit.text() if edit is not None else "<no such field>"
        if edit is not None and text is not None:
            edit.setText(text)
            dlg.accept()
        else:
            dlg.reject()

    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(answer)
    timer.start(300)
    first = move(gv, start if start is not None else where)
    mouse(gv, QtCore.QEvent.MouseButtonPress, first, button, button)
    pos = gv.mapFromScene(where)
    if start is not None:
        for k in range(1, 6):
            at = first + (pos - first) * k / 5
            mouse(gv, QtCore.QEvent.MouseMove, at, Qt.NoButton, button)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, pos, button)
    pump(0.5)
    return seen["was"]


def end_of(rect):
    """a point just inside the right end of a field"""
    return QtCore.QPointF(rect.right() - rect.height() * 0.3, rect.center().y())


def plain(path):
    """a written file without what differs from one run to the next"""
    with open(path, "rb") as f:
        data = f.read()
    data = re.sub(rb"/(CreationDate|ModDate)\s*\([^)]*\)", b"", data)
    data = re.sub(rb"/ID\s*\[[^\]]*\]", b"", data)
    return re.sub(rb"(xmp:\w+Date|xmpMM:\w+)=\"[^\"]*\"", b"", data)


def written(page, tag):
    import TechDrawGui

    made = []
    for what, run in (("pdf", TechDrawGui.exportPageAsPdf), ("svg", TechDrawGui.exportPageAsSvg),
                      ("printed.pdf", lambda p, f: TechDrawGui.printPages([p], "", f))):
        # one name for the file each time: it can stand in what is written
        path = os.path.join(OUT, "page." + what)
        if os.path.exists(path):
            os.rename(path, os.path.join(OUT, "before-%s.%s" % (tag, what)))
        run(page, path)
        pump(0.3)
        made.append(plain(path))
    return made


def names(doc):
    return doc.UndoCount, list(doc.UndoNames)


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("TitleText")
        doc.UndoMode = 1
        pump(0.5)
        FreeCADGui.runCommand("TechDraw_PageDefault")
        pump(2)
        page = doc.findObjects(Type="TechDraw::DrawPage")[0]
        tmpl = page.Template
        gv = page_view()
        if gv is None:
            page.ViewObject.doubleClicked()
            pump(1.5)
            gv = page_view()
        if not check("set up: the new page is shown, its frames off, with texts to change",
                     gv is not None and not page.ViewObject.ShowFrames and tmpl.EditableTexts,
                     (page.ViewObject.ShowFrames, len(tmpl.EditableTexts))):
            return
        # the title block, close up: a field some pixels high
        gv.resetTransform()
        found = fields(gv)
        box = found[0].rect()
        for f in found[1:]:
            box = box.united(f.rect())
        gv.fitInView(box.adjusted(-100, -100, 100, 100), Qt.KeepAspectRatio)
        pump(0.7)

        # 1. each lights, has its tip, no underline
        lit, tips, under = [], [], []
        for f in found:
            move(gv, f.rect().center())
            lit.append(f.lit())
            tips.append(tooltip(gv, f.rect().center()) == TIP)
            under.append(f.underlined())
        move(gv, box.topLeft() - QtCore.QPointF(60, 60))
        check("1. frames never touched: every field lights under the pointer",
              found and all(lit), lit)
        check("1. ... and none once the pointer is elsewhere",
              not any(f.lit() for f in found), [f.lit() for f in found])
        check("1. ... has its tooltip", found and all(tips), tips)
        check("1. ... and no underline", not any(under), under)

        texts = dict(tmpl.EditableTexts)
        # one with room to its right in the title block, and a text
        first = max(found, key=lambda f: f.rect().width())
        centre = first.rect().center()
        doc.commitTransaction()
        doc.clearUndos()
        before = names(doc)
        far = QtCore.QPointF(first.rect().right() + first.rect().height() * 2, centre.y())
        was = click(gv, centre, LONG)
        changed = [k for k, v in tmpl.EditableTexts.items() if v != texts.get(k)]
        check("1. a click opens the text's dialog", was is not None, was)
        check("1. accepted: that text is the new one",
              len(changed) == 1 and tmpl.EditableTexts[changed[0]] == LONG, changed)
        check("1. in one undo step, '%s'" % STEP,
              names(doc)[0] == before[0] + 1 and names(doc)[1][0] == STEP, names(doc))

        # 2. as wide as its text
        wide = first.rect()
        check("2. the field is as wide as the longer text", wide.contains(end_of(wide))
              and wide.contains(far), (round(wide.width()), round(far.x() - wide.x())))
        check("2. a click at that text's end opens the dialog",
              click(gv, far if wide.contains(far) else end_of(wide)) == LONG)
        doc.undo()
        pump(0.5)
        check("2. undone, the field is as narrow as before", not first.rect().contains(far),
              round(first.rect().width()))

        # 3. the left button, a click
        check("3. a right click opens no dialog",
              click(gv, centre, button=Qt.RightButton) is None)
        away = QtCore.QPointF(centre.x(), first.rect().top() - first.rect().height() * 4)
        check("3. a drag that ends in the field opens none",
              click(gv, centre, start=away) is None)
        inside = QtCore.QPointF(first.rect().left() + first.rect().height() * 0.3, centre.y())
        check("3. nor one that begins in it",
              click(gv, end_of(first.rect()), start=inside) is None)
        check("3. and a click opens it still", click(gv, centre) is not None)

        # 4. what lies over it
        import TechDrawGui

        anno = doc.addObject("TechDraw::DrawViewAnnotation", "Over")
        anno.Text = ["MMMMMMMM"]
        page.addView(anno)
        doc.recompute()
        pump(0.7)
        # scene units are a tenth of a millimetre, y down, the page's origin at its foot
        anno.X, anno.Y = centre.x() / 10.0, -centre.y() / 10.0
        doc.recompute()
        pump(0.7)
        FreeCADGui.Selection.clearSelection()
        got = click(gv, centre)
        picked = [o.Name for o in FreeCADGui.Selection.getSelection()]
        check("4. an annotation over the field takes the click", got is None and picked == ["Over"],
              (got, picked))
        anno.Y = 150
        doc.recompute()
        pump(0.5)
        FreeCADGui.Selection.clearSelection()
        check("4. moved away, the field takes it", click(gv, centre) is not None)

        # 5. the underline with the frames
        for on in (True, False):
            FreeCADGui.runCommand("TechDraw_ToggleFrame")
            pump(0.7)
            now = [f.underlined() for f in fields(gv)]
            check("5. frames %s: each text underlined %s" % ("on" if on else "off", on),
                  page.ViewObject.ShowFrames is on and now and all(u is on for u in now), now)
            check("5. ... and a click opens the dialog", click(gv, centre) is not None)

        # 6. nothing of it in what is written
        for on in (False, True):
            page.ViewObject.ShowFrames = on
            pump(0.7)
            tag = "frames-on" if on else "frames-off"
            move(gv, box.topLeft() - QtCore.QPointF(60, 60))
            first = max(fields(gv), key=lambda f: f.rect().width())
            plain_ones = written(page, tag + "-0")
            move(gv, centre)
            hot = first.lit()
            hovered = written(page, tag + "-1")
            check("6. %s: the pointer on a field, which is lit" % tag, hot)
            for what, a, b in zip(("the PDF", "the SVG", "the print"), plain_ones, hovered):
                check("6. %s: %s is as without the pointer there" % (tag, what),
                      a and a == b, (len(a), len(b)))
            now = [f.underlined() for f in fields(gv)]
            check("6. %s: after it the underlines are as they were" % tag,
                  now and all(u is on for u in now), now)
            check("6. %s: and the field takes the click" % tag, click(gv, centre) is not None)

        # 7. another file: its fields, and no field over nothing
        page.ViewObject.ShowFrames = False
        whole = tmpl.Template
        many = len(fields(gv))
        with open(whole, encoding="utf-8") as f:
            svg = f.read()
        editable = re.compile(r'\s+freecad:editable="[^"]*"')
        check("7. set up: the template's fields are the file's",
              many == len(editable.findall(svg)) and many > 3, many)
        less = {}
        for keep in (3, 0):
            path = less[keep] = os.path.join(OUT, "fields-%d.svg" % keep)
            count = iter(range(many))
            with open(path, "w", encoding="utf-8") as f:
                f.write(editable.sub(lambda m: m.group(0) if next(count) < keep else "", svg))
            tmpl.Template = path
            doc.recompute()
            pump(0.7)
            now = len(fields(gv))
            check("7. a file with %d of these fields: that many" % keep, now == keep, now)
            tmpl.Template = whole
            doc.recompute()
            pump(0.7)
            now = len(fields(gv))
            check("7. ... the first one again: all its fields", now == many, now)
        kept, away = tmpl.PageResult, os.path.join(OUT, "taken-away.svg")
        os.rename(kept, away)
        page.ViewObject.ShowFrames = True
        pump(0.7)
        now = len(fields(gv))
        check("7. a file that cannot be read has none", now == 0, now)
        os.rename(away, kept)
        page.ViewObject.ShowFrames = False
        pump(0.7)
        now = len(fields(gv))
        check("7. ... put back, all its fields", now == many, now)

        # 8. another template object
        for keep in (3, 0):
            other = doc.addObject("TechDraw::DrawSVGTemplate", "Other")
            other.Template = less[keep]
            page.Template = other
            doc.recompute()
            pump(0.7)
            found = fields(gv)
            check("8. a template with %d of these fields put on the page: that many" % keep,
                  len(found) == keep, len(found))
            if keep:
                old = dict(tmpl.EditableTexts)
                was = click(gv, found[0].rect().center(), "Of the other one")
                check("8. ... a click changes its text", was is not None
                      and "Of the other one" in other.EditableTexts.values(), was)
                check("8. ... and none of the one before", dict(tmpl.EditableTexts) == old)
            page.Template = tmpl
            doc.recompute()
            pump(0.7)
            now = len(fields(gv))
            check("8. ... the first one again: all its fields", now == many, now)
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


QtCore.QTimer.singleShot(2000, run)
