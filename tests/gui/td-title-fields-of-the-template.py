# SPDX-License-Identifier: LGPL-2.1-or-later
"""A page's title fields are those of its template, and no more (1303).

The fields take the pointer and the click at all times, so one left over from
another template lights over nothing, and changes a text nobody sees. A page of
TechDraw_PageDefault, its fields looked for where its template's file has them:

  1. another file chosen for the template: the fields are the new file's --
     one with the first three alone, one with none, one that cannot be read --
     and all of them when the first one is back;
  2. another template put on the page: its fields and no more, and a click
     changes its text, not that of the one before; the first one put on it
     again is drawn again, with all of its fields.

The drawn items are never asked for: the program deletes them here, and
PySide's wrappers of deleted items crash it later, by chance. A field is where
its tooltip is.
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
    ev = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, vp.mapToGlobal(pos))
    ev.setAccepted(False)
    QtWidgets.QApplication.sendEvent(vp, ev)
    # a hidden tip keeps its text a while: taken only if one was shown here
    text = QtWidgets.QToolTip.text() if ev.isAccepted() else ""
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


def places(svg, height):
    """where the file's editable texts are, on the scene: a tenth of a
    millimetre a unit, y down, the page's origin at its foot"""
    found = []
    for tag in re.findall(r"<text\b[^>]*>", svg):
        if "freecad:editable=" not in tag:
            continue
        x, y = (float(re.search(r'\s%s="([^"]*)"' % a, tag).group(1)) for a in "xy")
        found.append(QtCore.QPointF((x + 0.5) * 10, (y - height - 1) * 10))
    return found


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("TitleFields")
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
        with open(tmpl.Template, encoding="utf-8") as f:
            svg = f.read()
        # a field is as wide as its text: this one reached under the next column's
        svg = svg.replace(">Designed by Name<", ">D<")
        whole = os.path.join(OUT, "fields-all.svg")
        with open(whole, "w", encoding="utf-8") as f:
            f.write(svg)
        tmpl.Template = whole
        doc.recompute()
        pump(0.7)
        at = places(svg, tmpl.Height.Value)
        many = len(at)
        # the title block, close up
        gv.resetTransform()
        xs, ys = [p.x() for p in at], [p.y() for p in at]
        gv.fitInView(QtCore.QRectF(min(xs) - 150, min(ys) - 150, max(xs) - min(xs) + 600,
                                   max(ys) - min(ys) + 300), Qt.KeepAspectRatio)
        pump(0.7)

        def there():
            """which of the file's texts have a field"""
            return [i for i, p in enumerate(at) if tooltip(gv, p) == TIP]

        every = list(range(many))
        if not check("set up: each text of the file has a field", many > 3 and there() == every,
                     (many, there())):
            return

        # 1. another file
        editable = re.compile(r'\s+freecad:editable="[^"]*"')
        less = {}
        for keep in (3, 0):
            path = less[keep] = os.path.join(OUT, "fields-%d.svg" % keep)
            count = iter(range(many))
            with open(path, "w", encoding="utf-8") as f:
                f.write(editable.sub(lambda m: m.group(0) if next(count) < keep else "", svg))
            tmpl.Template = path
            doc.recompute()
            pump(0.7)
            now = there()
            check("1. a file with %d of these fields: those" % keep, now == every[:keep], now)
            check("1. ... a click where the last was opens no dialog", click(gv, at[-1]) is None)
            tmpl.Template = whole
            doc.recompute()
            pump(0.7)
            now = there()
            check("1. ... the first one again: all its fields", now == every, now)
        kept, away = tmpl.PageResult, os.path.join(OUT, "taken-away.svg")
        os.rename(kept, away)
        page.ViewObject.ShowFrames = not page.ViewObject.ShowFrames
        pump(0.7)
        now = there()
        check("1. a file that cannot be read has none", now == [], now)
        os.rename(away, kept)
        page.ViewObject.ShowFrames = not page.ViewObject.ShowFrames
        pump(0.7)
        now = there()
        check("1. ... put back, all its fields", now == every, now)

        # 2. another template object
        for keep in (3, 0):
            other = doc.addObject("TechDraw::DrawSVGTemplate", "Other")
            other.Template = less[keep]
            page.Template = other
            doc.recompute()
            pump(0.7)
            now = there()
            check("2. a template with %d of these fields put on the page: those" % keep,
                  now == every[:keep], now)
            if keep:
                old = dict(tmpl.EditableTexts)
                was = click(gv, at[0], "Of the other one")
                check("2. ... a click changes its text", was is not None
                      and "Of the other one" in other.EditableTexts.values(), was)
                check("2. ... and none of the one before", dict(tmpl.EditableTexts) == old)
            page.Template = tmpl
            doc.recompute()
            pump(0.7)
            now = there()
            check("2. ... the first one again: all its fields", now == every, now)
            was = click(gv, at[0], "Back %d" % keep)
            check("2. ... and a click changes its text again", was is not None
                  and "Back %d" % keep in tmpl.EditableTexts.values(), was)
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
