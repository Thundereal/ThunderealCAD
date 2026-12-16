"""A tree item's tooltip has no line wider than some 70 characters, nor the
DAG view's tip of an object's state.

The user, hands-on (2026-12-08): "another small problem with failed dimension
recompute, the error is shown as tree item tooltip. make sure the line is not
too long with wrapping." A dimension that failed said, in one line, which
reference had gone and what was not repointed -- some 250 characters, and the
tip was that wide: the error went into the tip in a paragraph that keeps its
white space, which is never wrapped, and a plain text is not wrapped either.

Every text of a tree tip now goes through one wrap (Widgets.h,
wrapToolTip()), and so does the DAG view's state tip, which is the error: a
line wider than 70 'x' of the tooltip's font is broken between words -- or
inside a word that alone is wider, a path -- and the lines the text came with
stay lines. Nothing is cut and nothing elided.

Run with QT_QPA_PLATFORM=offscreen: the pointer moved here is that
platform's own.

Claims:
  - an object in error with a one-line message of some 280 characters: its
    tip has the message whole, word for word, in several lines, none wider
    than the limit, and the tip's text is no wider than the limit;
  - the same object's description of two short lines and one long: the short
    lines are lines of the tip as they were, the long one is wrapped;
  - an object not in error with a long description (a plain text tip): the
    same;
  - a document's row, its file under a folder with a long name and no
    spaces: the name is whole, and no line is wider than the limit;
  - a short tip is as it was: label and internal name, one line each.
The same with the tips drawn by Qt's own tooltip (ToolTipIconSize 0), where
the text is read and its lines measured. And the DAG view's state icon of the
object in error (the run starts with the DAG view on, GT_SEED_CFG): its tip
is the error whole, no line wider than the limit in the tooltip's font.
"""
# gui-test: offscreen-only
# (scripts/gui-test.cmd and gui-test.sh: it holds only on QT_QPA_PLATFORM=offscreen
# and says SKIP elsewhere, so both launchers run it there)
import html
import os
import re
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
QTest = QtTest.QTest
DOC = "TipWrap"
CHARS = 70
ERROR = ("Distance dimension on Section004 - (Edge16): the reference on Edge16 has a name that "
         "is Edge21's now, and neither has the geometry it was made on. Not repointed: edit the "
         "dimension and pick the edge it is to measure, or undo the change of the section that "
         "renamed the edges; the value shown is the last one that could be measured.")
SHORT = ["First line of the description.", "Second, as short."]
WIDE = ("A third line of the description that goes on well past what a tip shows in one line, "
        "so that it is one of those the tree breaks between its words.")
FOLDER = "a_folder_whose_name_runs_on_without_one_place_to_break_a_line_" * 2 + "end"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=150):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def tree_view():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def rows(view):
    out = []
    index = view.indexAt(QtCore.QPoint(4, 4))
    while index.isValid():
        out.append(index)
        index = view.indexBelow(index)
    return out


def spot(tree, label):
    for index in rows(tree):
        text = index.data(QtCore.Qt.DisplayRole) or ""
        if text.startswith(label):
            rect = tree.visualRect(index)
            return QtCore.QPoint(min(rect.left() + 40, tree.viewport().width() - 30),
                                 rect.center().y())
    return None


def tips():
    """What the labels holding the text of the tips that are up show, read
    at once: a label is a tip's own, and may be gone by the next question.
    Not a command's tip (a table, which no tree item's is)."""
    out = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        try:
            if not w.isVisible() or w.windowType() != QtCore.Qt.ToolTip:
                continue
            labels = [l for l in w.findChildren(QtWidgets.QLabel) if l.text()]
            if isinstance(w, QtWidgets.QLabel) and w.text():
                labels.append(w)
            for label in labels:
                if "<table>" not in label.text():
                    out.append(read(label))
        except RuntimeError:
            pass
    return out


def lines_of(label):
    """The lines a tip's label shows, as plain text: a rich text's
    paragraphs keep their white space, so its line ends are its lines"""
    text = label.text()
    if text.lstrip().startswith("<"):
        text = re.sub(r"</p>\s*<p[^>]*>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return text.split("\n")


def words(text):
    return " ".join(text.split())


def point_to(area, pos):
    QtGui.QCursor.setPos(area.mapToGlobal(pos))
    settle(30)
    QTest.mouseMove(area, pos)
    settle(30)


def away():
    centre = mw().rect().center()
    QtGui.QCursor.setPos(mw().mapToGlobal(centre))
    settle(700)
    if tips():
        QTest.keyClick(mw(), QtCore.Qt.Key_Escape)
        settle(300)
    return not tips()


def tip_of(tree, label):
    at = spot(tree, label)
    if at is None:
        return None
    point_to(tree.viewport(), at)
    settle(900)
    up = tips()
    return up[0] if len(up) == 1 else None


def read(label):
    """A tip's label as it is now: its lines, the widest in px and the limit
    in px in the font it draws with, the width it asks for, its margin"""
    fm = label.fontMetrics()
    lines = lines_of(label)
    return {"lines": lines, "widest": max(fm.horizontalAdvance(l) for l in lines),
            "limit": CHARS * fm.horizontalAdvance("x"), "hint": label.sizeHint().width(),
            "margin": label.margin()}


def measured(tip):
    return tip["lines"], tip["widest"], tip["limit"]


def claims(tree, how):
    label = tip_of(tree, "Failing")
    if check(how + ": the object in error has a tip", label is not None, len(tips())):
        lines, widest, limit = measured(label)
        check(how + ": the error is whole, word for word",
              words(ERROR) in words(" ".join(lines)), lines)
        check(how + ": it is in several lines, none wider than %d characters" % CHARS,
              widest <= limit and len([l for l in lines if l and l in ERROR]) >= 3,
              (widest, limit, len(lines)))
        if how == "the tip label":
            # the text's own label; an icon and the margins are beside it
            check(how + ": the text is no wider than the limit",
                  label["hint"] <= limit + 2 * label["margin"] + 8, (label["hint"], limit))
        check(how + ": the description's short lines are lines as they were",
              all(s in lines for s in SHORT), lines)
        check(how + ": its long line is wrapped and whole",
              WIDE not in lines and words(WIDE) in words(" ".join(lines)), lines)
    away()

    label = tip_of(tree, "Described")
    if check(how + ": the object not in error has a tip", label is not None, len(tips())):
        lines, widest, limit = measured(label)
        check(how + ": a plain tip's long line is wrapped and whole, its short lines kept",
              widest <= limit and words(WIDE) in words(" ".join(lines))
              and all(s in lines for s in SHORT), (widest, limit, lines))
    away()

    label = tip_of(tree, DOC)
    if check(how + ": the document's row has a tip", label is not None, len(tips())):
        lines, widest, limit = measured(label)
        name = FreeCAD.getDocument(DOC).FileName
        check(how + ": the file's name is whole and no line is wider than the limit",
              "".join(lines) == name and widest <= limit and len(lines) >= 2,
              (widest, limit, lines))
    away()

    label = tip_of(tree, "Plain")
    if check(how + ": a short tip is there", label is not None, len(tips())):
        lines = [l for l in label["lines"] if l]
        check(how + ": a short tip is as it was, label and internal name",
              lines == ["Plain", "Internal name: Box"], lines)
    away()


KEEP = []  # the DAG scene's items read: a wrapper let go deletes its item


def dag_claims():
    views = [v for v in mw().findChildren(QtWidgets.QGraphicsView)
             if v.scene() is not None and v.scene().metaObject().className() == "Gui::DAG::Model"]
    if not check("the DAG view is there (GT_SEED_CFG)", bool(views), len(views)):
        return
    found = []
    for view in views:
        items = view.scene().items()
        KEEP.append(items)
        found += [i.toolTip() for i in items if ERROR.split(":")[0] in i.toolTip()]
    if not check("the DAG view's state icon of the object in error has the error as its tip",
                 len(found) >= 1, len(found)):
        return
    tip = found[0]
    lines = tip.split("\n")
    fm = QtGui.QFontMetrics(QtWidgets.QToolTip.font())
    widest, limit = max(fm.horizontalAdvance(l) for l in lines), CHARS * fm.horizontalAdvance("x")
    check("the DAG tip: the error whole, word for word", words(ERROR) in words(tip), lines)
    check("the DAG tip: several lines, none wider than %d characters" % CHARS,
          widest <= limit and len(lines) >= 3, (widest, limit, len(lines)))


def run():
    tree = tree_view()
    if not check("the tree view is shown", tree is not None):
        return
    failing = FreeCAD.getDocument(DOC).getObject("Feature")
    check("the object is in error with the long message, one line",
          not failing.isValid() and ERROR in failing.getStatusString()
          and "\n" not in failing.getStatusString().strip(), failing.getStatusString()[:80])
    claims(tree, "the tip label")
    dag_claims()
    view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    size = view.GetInt("ToolTipIconSize", 64)
    view.SetInt("ToolTipIconSize", 0)
    settle(300)
    try:
        claims(tree, "Qt's tooltip")
    finally:
        view.SetInt("ToolTipIconSize", size)


class Failing:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        raise RuntimeError(ERROR)


def start():
    platform = QtGui.QGuiApplication.platformName()
    if platform != "offscreen":
        note("SKIP the platform is %r; this script moves the pointer and runs only with "
             "QT_QPA_PLATFORM=offscreen" % platform)
        finish()
        return
    try:
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Label = "Plain"
        described = doc.addObject("Part::Box", "Box001")
        described.Label = "Described"
        described.Label2 = "\n".join(SHORT + [WIDE])
        failing = doc.addObject("App::FeaturePython", "Feature")
        Failing(failing)
        failing.Label = "Failing"
        failing.Label2 = "\n".join(SHORT + [WIDE])
        doc.recompute()
        folder = os.path.join(OUT, FOLDER)
        os.makedirs(folder, exist_ok=True)
        doc.saveAs(os.path.join(folder, "TipWrap.FCStd"))
        settle(800)
        FreeCADGui.Selection.clearSelection()
        settle(300)
        run()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finish()


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, start)
