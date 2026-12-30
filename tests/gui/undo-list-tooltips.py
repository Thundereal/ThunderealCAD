# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps in the lists of Undo and Redo say in their tooltips what they changed.

The user: "show more detailed tooltip of the undo/redo steps, similar to what transaction panel
does" (1385). The lists had the steps' names alone. And then, of the panel's whole text: "is too
detailed. just get the description part from transaction panel is enough" (1463). Claims:
  1. a step's tooltip says what it changed, from what to what, and none of the fields of its row
     (Time, Seq, Author ...); the panel was never shown; the tooltip is beside the list, over none
     of its rows, and the list stays;
  2. undone, the step on the Redo list has the tooltip it had, and the same after a redo;
  3. an edit's row, several steps in one, lists them, ten and then how many more; its steps have
     their own tooltips in the list it opens;
  4. two documents with steps of one name: each its own;
  5. steps let go of by the limit, and one put together from two changes in a row: the row is
     still the step's;
  6. an undo of a row chosen in the log is a step of its own, with its own tooltip;
  7. a file opened again: no steps, and a new one's tooltip is its own;
  8. with no log a step has no tooltip and the list works;
  9. it is the first part of the panel's text, word by word: all that is above the fields, which
     the panel has still; a step with nothing to say but its name says that;
 10. a step of 2000 objects is told of within a second, and a hover while the log writes them
     does not wait for it;
 14. all of this also once the pointer was over the model: the first preselection puts
     Gui::ToolTip's filter on every tooltip asked for, and it answered with the step's name (1414);
 11. at the right edge of the screen, at the left one, and where the list leaves no room at either
     side, the tooltip is whole on the screen and over neither the list nor an edit's own (1397);
 12. in a document opened at a version a step made there has its own tooltip;
 15. a tooltip's words are translated: they are looked up where lupdate files them (1472);
 13. with the rows of a step trimmed away no list tells of it by another row.
Pictures step.png and edit.png, the list and its tooltip, go to notes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAMS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")


FIELDS = ("Objects:", "Time:", "Kind:", "View:", "Author:", "Seq:", "Branch:", "Parent:")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def mw():
    return FreeCADGui.getMainWindow()


def the_list(redo=False, at=None):
    """The drop-down of Undo or of Redo, filled and shown, at a place of the screen if one is
    given"""
    want = "Gui::Dialog::RedoDialog" if redo else "Gui::Dialog::UndoDialog"
    menu = next(m for m in QtWidgets.QApplication.allWidgets()
                if m.metaObject().className() == want)
    menu.popup(at or mw().mapToGlobal(QtCore.QPoint(60, 90)))
    pump(300)
    return menu


def tip_widget():
    return next((w for w in QtWidgets.QApplication.topLevelWidgets()
                 if w.metaObject().className() == "QTipLabel" and w.isVisible()), None)


def plain(text):
    if not text.startswith("<"):   # short enough, it is no HTML
        return text
    doc = QtGui.QTextDocument()
    doc.setHtml(text)
    return doc.toPlainText().replace(chr(0x2028), "\n").replace(chr(0xa0), " ")


def has(phrase, text):
    """Whether the tooltip says it, wherever its lines break: that is the font's to say"""
    return phrase in " ".join(text.split())


def hover(widget, at):
    """The tooltip `widget` shows at `at`, as the pointer resting there asks for it"""
    QtWidgets.QToolTip.hideText()
    pump(400)
    help_ = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, at, widget.mapToGlobal(at))
    QtWidgets.QApplication.sendEvent(widget, help_)
    pump(100)
    return plain(QtWidgets.QToolTip.text()) if QtWidgets.QToolTip.isVisible() else ""


def tip(menu, row):
    action = menu.actions()[row]
    return hover(menu, menu.actionGeometry(action).center())


def tips(redo=False, count=1):
    """The first tooltips of a list, the list put away again"""
    menu = the_list(redo)
    found = [(menu.actions()[i].text(), tip(menu, i))
             for i in range(min(count, len(menu.actions())))]
    menu.close()
    pump(200)
    return found


def step(doc, name, change):
    doc.openTransaction(name)
    change()
    doc.recompute()
    doc.commitTransaction()
    pump(50)


def picture(menu, name, *others):
    """The list, what it opened and its tooltip, each its own drawing, put where they stand"""
    parts = [w for w in (menu, *others, tip_widget()) if w is not None]
    area = parts[0].geometry()
    for w in parts[1:]:
        area = area.united(w.geometry())
    image = QtGui.QImage(area.size(), QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("#7f7f7f"))
    painter = QtGui.QPainter(image)
    for w in parts:
        painter.drawPixmap(w.geometry().topLeft() - area.topLeft(), w.grab())
    painter.end()
    image.save(os.path.join(OUT, name))
    note("PICTURE %s %dx%d" % (name, image.width(), image.height()))


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def a_step(doc):
    dock, log = panel()
    check("1. the panel was never shown", log is None or not log.isVisible())
    menu = the_list()
    text = tip(menu, 0)
    check("1. the step says what it changed", has("Changed Plate (Box):", text)
          and has("10 mm -> 25 mm", text), text)
    fields = [f for f in FIELDS if has(f, text)]
    check("1. ... and none of its row's fields", text and not fields, (fields, text))
    check("1. ... with no empty line at its end", text == text.rstrip(), text)
    label = tip_widget()
    check("1. the tooltip is beside the list, over none of its rows",
          label is not None and not label.geometry().intersects(menu.geometry()),
          (label.geometry() if label else None, menu.geometry()))
    check("1. the list stays", menu.isVisible())
    picture(menu, "step.png")
    other = tip(menu, 1)
    check("1. the one below has its own", has("Made Plate", other), other)
    menu.close()
    pump(200)
    return text


def over_the_model(doc):
    """What the pointer over a face does: from here on Gui::ToolTip is asked first"""
    FreeCADGui.Selection.setPreselection(doc.Box, "Face1")
    pump(200)
    FreeCADGui.Selection.clearPreselection()
    pump(200)


def back_and_forth(doc, text):
    for _ in range(2):
        doc.undo()
        pump(100)
        found = tips(redo=True)
        check("2. undone, on the Redo list it is as it was", found and found[0][1] == text, found)
        doc.redo()
        pump(100)
        found = tips()
        check("2. made again, on the Undo list too", found and found[0][1] == text, found)


def an_edit(doc):
    for i in range(12):
        step(doc, "Width %d" % i, lambda: setattr(doc.Box, "Width", 11 + i))
    ids = [s[0] if isinstance(s, (tuple, list)) else s["id"] for s in doc.getUndoSteps()][:12]
    check("3. twelve steps are made one edit", doc.groupSteps(ids), ids)
    menu = the_list()
    row = menu.actions()[0]
    text = tip(menu, 0)
    lines = [line for line in text.split("\n") if line]
    check("3. an edit lists its steps, ten of them",
          lines[1:] == ["Width %d" % i for i in range(11, 1, -1)] + ["and 2 more"], lines)
    menu.setActiveAction(row)
    pump(600)
    sub = row.menu()
    if check("3. its own list opens", sub is not None and sub.isVisible()):
        text = tip(menu, 0)
        label = tip_widget()
        check("3. the edit's tooltip closes it not and lies over neither list",
              sub.isVisible() and label is not None
              and not label.geometry().intersects(sub.geometry())
              and not label.geometry().intersects(menu.geometry()),
              (label.geometry() if label else None, sub.geometry(), menu.geometry()))
        picture(menu, "edit.png", sub)
        inner = tip(sub, 0)
        check("3. a step of the edit has its own tooltip", has("21 mm -> 22 mm", inner), inner)
    menu.close()
    pump(200)


def front(doc):
    FreeCADGui.setActiveDocument(doc.Name)
    mw().setActiveWindow(FreeCADGui.getDocument(doc.Name).mdiViewsOfType(
        "Gui::View3DInventor")[0])
    pump(300)


def two_documents(doc):
    other = FreeCAD.newDocument("Other")
    other.UndoMode = 1
    step(other, "Box", lambda: other.addObject("Part::Box", "Cube"))
    step(other, "Size", lambda: setattr(other.Cube, "Length", 77))
    step(doc, "Size", lambda: setattr(doc.Box, "Length", 33))
    for d, words in ((other, "10 mm -> 77 mm"), (doc, "25 mm -> 33 mm"), (other, "10 mm -> 77 mm")):
        front(d)
        found = tips()
        check("4. of two documents each has its own: %s" % d.Name,
              found and found[0][0] == "Size" and has(words, found[0][1]), found)
    FreeCAD.closeDocument(other.Name)
    pump(300)


def cut_and_joined(doc):
    PARAMS.SetInt("MaxUndoSize", 3)
    small = FreeCAD.newDocument("Small")
    small.UndoMode = 1
    step(small, "Box", lambda: small.addObject("Part::Box", "Cube"))
    for i in range(6):
        step(small, "Height %d" % i, lambda: setattr(small.Cube, "Height", 20 + i))
    found = tips(count=9)
    told = [has("%s mm -> %s mm" % (19 + i if i else 10, 20 + i), t)
            for i in range(6) for n, t in found if n == "Height %d" % i]
    check("5. with older steps let go of each left has its own row", len(told) >= 2 and all(told),
          found)
    PARAMS.RemInt("MaxUndoSize")
    # two changes of one value, one right after the other, are one step by a setting
    PARAMS.SetInt("TransactionLogCoalesceSeconds", 5)
    for value in (40, 41):
        step(small, "Drag", lambda: setattr(small.Cube, "Height", value))
    found = tips()
    check("5. a step after changes in a row says what it changed",
          found and has("-> 41 mm", found[0][1])
          and not has("-> 40 mm", found[0][1]), found)
    PARAMS.SetInt("TransactionLogCoalesceSeconds", 0)
    FreeCAD.closeDocument(small.Name)
    pump(300)


def out_of_order(doc):
    rows = [t for t in doc.getTransactionLog() if t.get("name") == "Size"]
    if not check("6. the row to undo is in the log", bool(rows), len(rows)):
        return
    step(doc, "Colour", lambda: setattr(doc.Box, "Height", 14))
    doc.undoTransactionFromLog(rows[-1]["seq"])
    pump(200)
    found = tips()
    check("6. an undo of a chosen row has its own tooltip",
          found and found[0][0].startswith("Undo") and has("33 mm -> 25 mm", found[0][1]), found)


def opened_again(doc):
    path = os.path.join(OUT, "again.TStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(300)
    doc = FreeCAD.openDocument(path)
    doc.UndoMode = 1
    pump(800)
    found = tips(count=3)
    check("7. opened again there is no step", not [t for t in found if t[0]], found)
    step(doc, "Size", lambda: setattr(doc.Box, "Length", 55))
    found = tips()
    check("7. ... and a new one has its own tooltip", found and has("25 mm -> 55 mm", found[0][1]),
          found)
    return doc


def as_in_the_panel(doc):
    want = tips()[0][1]
    dock, log = panel()
    if not check("9. the panel is there", log is not None):
        return
    dock.show()
    dock.setFloating(True)
    dock.resize(1300, 600)
    pump(1500)
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        titles = [str(m.headerData(c, QtCore.Qt.Horizontal)) for c in range(m.columnCount())] \
            if m is not None else []
        if "Name" in titles and "Objects" in titles and not v.isColumnHidden(titles.index("Name")):
            column = titles.index("Name")
            row = next(r for r in range(m.rowCount()) if m.index(r, column).data() == "Size")
            v.scrollTo(m.index(row, column))
            pump(100)
            got = hover(v.viewport(), v.visualRect(m.index(row, column)).center())
            words, _, fields = got.partition("\n\n")
            check("9. it is the first part of the panel's text", want and words == want,
                  (got, want))
            check("9. ... and the panel has the fields still",
                  has("Time:", fields) and has("Seq:", fields), fields)
            break
    dock.hide()


def nothing_but_a_name(doc):
    """A step that changed no value: a property added and taken away again leaves none"""
    step(doc, "Quiet", lambda: doc.Box.touch())
    if doc.UndoNames[:1] != ["Quiet"]:
        note("INFO 9. a step that changes nothing is not kept: %s" % doc.UndoNames[:2])
        return
    found = tips()
    check("9. a step with nothing to say but its name says that",
          found and has("Quiet", found[0][1]), found)


def many(doc):
    def make():
        for i in range(2000):
            doc.addObject("App::FeaturePython", "Many%d" % i)

    def hovered():
        """The tooltip of the newest step, and how long the hover took"""
        menu = the_list()
        at = menu.actionGeometry(menu.actions()[0]).center()
        help_ = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, at, menu.mapToGlobal(at))
        start = time.time()
        QtWidgets.QApplication.sendEvent(menu, help_)
        took = time.time() - start
        text = plain(QtWidgets.QToolTip.text())
        menu.close()
        pump(200)
        return text, took

    doc.openTransaction("Many")
    make()
    doc.commitTransaction()
    text, took = hovered()
    check("10. a hover does not wait for the log to write", took < 1.0,
          "%.3f s, %s" % (took, "told" if text else "nothing told yet"))
    doc.getTransactionLog()   # which waits until it is written
    text, took = hovered()
    check("10. 2000 objects made are told of within a second", took < 1.0
          and has("and 1980 more", text), "%.3f s, %s" % (took, text[:200]))


def at_the_edges(doc):
    room = mw().screen().availableGeometry()

    def placed(what, at, row, sub=False):
        menu = the_list(at=at)
        action = menu.actions()[row]
        lists = [menu]
        if sub:
            menu.setActiveAction(action)
            pump(600)
            lists.append(action.menu())
        text = tip(menu, row)
        label = tip_widget()
        where = label.geometry() if label else None
        check("11. %s: whole, and over no list" % what, text and label is not None
              and room.contains(where)
              and not [w for w in lists if where.intersects(w.geometry())],
              (where, [w.geometry() for w in lists], room))
        menu.close()
        pump(200)

    middle = room.center().y()
    placed("at the right edge", QtCore.QPoint(room.right(), middle), 0)
    placed("at the left edge", QtCore.QPoint(room.left(), middle), 0)
    placed("in the lower right corner", room.bottomRight(), 0)
    ids = [s[0] for s in doc.getUndoSteps()][:2]
    doc.groupSteps(ids)
    placed("an edit's steps at the right edge", QtCore.QPoint(room.right(), middle), 0, sub=True)
    # as wide as the screen but for a little at each side
    each = QtGui.QFontMetrics(QtWidgets.QApplication.font("QMenu")).horizontalAdvance("W")
    step(doc, "W" * int((room.width() - 200) / each), lambda: setattr(doc.Box, "Height", 15))
    placed("no room at either side", QtCore.QPoint(room.left() + 40, middle), 0)
    placed("nor below", QtCore.QPoint(room.left() + 40, room.bottom()), 0)


def at_a_version(doc):
    num = doc.snapshotTransactionLog()
    step(doc, "Later", lambda: setattr(doc.Box, "Height", 16))
    then = doc.openTransactionVersion(num)
    if not check("12. the version is a document of its own", then.Name != doc.Name, then.Name):
        return
    pump(800)
    then.UndoMode = 1
    front(then)
    found = tips(count=3)
    check("12. opened at a version there is no step", not [t for t in found if t[0]], found)
    step(then, "There", lambda: setattr(then.getObject("Box"), "Length", 66))
    found = tips()
    check("12. ... and one made there has its own tooltip",
          found and found[0][0] == "There" and has("-> 66 mm", found[0][1]), found)
    FreeCAD.closeDocument(then.Name)
    pump(300)
    front(doc)


class OtherWords(QtCore.QTranslator):
    """One text of the tooltips in another language, in the context lupdate files it under"""

    def translate(self, context, text, _disambiguation=None, _n=-1):
        if context == "Gui::TransactionRowTips" and text == "Changed %1: %2":
            return "Zmieniono %1: %2"
        return None

    def isEmpty(self):
        return False


def translated(doc):
    words = OtherWords()
    QtCore.QCoreApplication.installTranslator(words)
    pump(300)
    step(doc, "Spoken", lambda: setattr(doc.Box, "Height", 17))
    found = tips()
    check("15. a tooltip's words are translated", found and has("Zmieniono Plate", found[0][1]),
          found)
    QtCore.QCoreApplication.removeTranslator(words)
    pump(300)


def trimmed():
    doc = FreeCAD.newDocument("Trimmed")
    doc.UndoMode = 1
    step(doc, "Box", lambda: doc.addObject("Part::Box", "Cube"))
    step(doc, "Size", lambda: setattr(doc.Cube, "Length", 12))
    doc.undo()
    pump(100)
    num = doc.snapshotTransactionLog()
    gone = doc.trimTransactionBranch("main", num)
    pump(300)
    front(doc)
    names = [t.get("name") for t in doc.getTransactionLog()]
    found = tips(redo=True, count=3) + tips(count=3)
    check("13. trimmed away, no list tells of a step by another row",
          gone > 0 and "Size" not in names and not [t for t in found if t[1]],
          (gone, names, found))
    FreeCAD.closeDocument(doc.Name)
    pump(300)


def no_log():
    was = PARAMS.GetInt("TransactionLog", 2)
    PARAMS.SetInt("TransactionLog", 0)
    doc = FreeCAD.newDocument("NoLog")
    doc.UndoMode = 1
    step(doc, "Box", lambda: doc.addObject("Part::Box", "Cube"))
    step(doc, "Size", lambda: setattr(doc.Cube, "Length", 12))
    found = tips(count=2)
    check("8. with no log the steps are listed, without a tooltip",
          [t[0] for t in found] == ["Size", "Box"] and not [t for t in found if t[1]], found)
    FreeCAD.closeDocument(doc.Name)
    PARAMS.SetInt("TransactionLog", was)


def run():
    try:
        PARAMS.SetInt("TransactionLogCoalesceSeconds", 0)
        doc = FreeCAD.newDocument("UndoTips")
        doc.UndoMode = 1

        def make():
            box = doc.addObject("Part::Box", "Box")
            box.Label = "Plate"
        step(doc, "Plate", make)
        step(doc, "Length", lambda: setattr(doc.Box, "Length", 25))
        text = a_step(doc)
        over_the_model(doc)
        found = tips(count=2)
        check("14. a step's tooltip is the same once the pointer was over the model",
              found and found[0][1] == text and has("Made Plate", found[1][1]), found)
        back_and_forth(doc, text)
        an_edit(doc)
        two_documents(doc)
        cut_and_joined(doc)
        FreeCADGui.setActiveDocument(doc.Name)
        out_of_order(doc)
        doc = opened_again(doc)
        as_in_the_panel(doc)
        nothing_but_a_name(doc)
        many(doc)
        at_the_edges(doc)
        at_a_version(doc)
        translated(doc)
        trimmed()
        no_log()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
