"""The Transaction log panel's minimum width does not follow what it says.

The panel's widest row is its diff bar's: "In the 3D view:", the pair of
states shown (a combo), the mode, the slider, "Differences only" and a
status line. The combo was as wide as its longest item and the status line
as wide as what it last said, so the panel's minimum width -- and with it
every overlay's fit and a docked panel's push on its neighbours -- moved
with the pair's name and the status text (Windows read 601..690, once 800
and more).

The status has a row of its own under the controls, one line high whether
it says anything or not, so its height does not move either.

Claims:
  - a status -- none, Add pressed ("Pick an object in the tree or the
    view"), and 300 characters set on the status line itself -- changes
    neither the panel's minimum width nor its minimum height; what the
    status says in full is its tooltip;
  - at the panel's width as it starts, "Pick an object in the tree or the
    view" is shown in full, not cut short;
  - a long name of a pair does not change the panel's minimum width; each
    pair's full name is its item's tooltip, and the current one's is the
    combo's own;
  - the combo asks for some 14 characters and goes down to a few: given
    less than it asks, the name is cut short, not the panel pushed wider
    (619 px on the Mac mini, past GuiDocksFitTheScreen's 600, when the
    combo held its 14 as its least width);
  - a window narrower than the status leaves the panel no wider than the
    room it is given (the status is cut short, not pushing).
And where the log lives does not set the panel's width. The panel's own
status line (the document, its counts) is word-wrapped, and a wrapped
label is as wide as its longest stretch without a place to break: the log
file's path, which ended it, broke only at its separators, so a deep made
home on Windows (C:\\...\\Thundereal_Doc_<uuid>...) set the panel's minimum
at 340..851 px, by document. The path has a line of its own, cut short in
the middle (the drive and the file name show), in full in its tooltip and
copied whole by its Copy path action. Registered twice: as it is, and as
GuiTransactionLogLongPath, with GT_TEMP_LEAF naming the made temporary
folder 141 characters without a break, so the path has such a stretch on
any platform:
  - the panel's minimum width is its diff bar's and its margins', not the
    path's;
  - the path line says the log's path, in full in its tooltip, and its Copy
    path action carries that path; it is copied and read back only on a
    display that is the run's own (GT_PRIVATE_DISPLAY, set by gui-test.sh for
    its Xvfb or headless compositor) -- elsewhere the clipboard is the
    user's and is not touched.
Pictures of the row: row-before.png, row-picking.png, row-long.png. The combo asks for
some 14 characters ('X's of the font), as the default pair's name needed
before, and goes down to 4; a name it cannot show is cut short with an
ellipsis, its tooltip in full.
"""
import os
import time

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = "Transaction log"
LONG = ("a status line that goes on and on, far longer than any panel is wide, "
        "to see whether the panel follows it -- " * 3).strip()
STEPS = []
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == NAME:
            return d
    return None


def panel():
    return dock().widget()


def bar():
    return panel().findChild(QtWidgets.QWidget, "TransactionDiffBar")


def status():
    return bar().findChild(QtWidgets.QLabel, "diffStatus")


def pair():
    return bar().findChild(QtWidgets.QComboBox, "diffPair")


def minimum():
    """The panel's minimum width as a layout takes it"""
    return panel().minimumSizeHint().width()


def minimum_height():
    return panel().minimumSizeHint().height()


def picture(name):
    path = os.path.join(OUT, name + ".png")
    row = bar()
    row.grab().save(path)
    note("INFO picture %s: the diff bar %dx%d" % (path, row.width(), row.height()))


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    FreeCAD.newDocument("SteadyMinimum")
    d = dock()
    if not check("the Transaction log panel is there", d is not None):
        STEPS[:] = []
        return
    if not d.toggleViewAction().isChecked():
        d.toggleViewAction().trigger()
    d.raise_()  # behind the Report view's tab it stands off the screen at its least width
    mw().showNormal()
    mw().resize(1400, 900)
    settle(800)
    S["min"] = minimum()
    S["minh"] = minimum_height()
    note("INFO at the start: the panel's minimum %dx%d, %d wide, the status %r, the pairs %r" % (
        S["min"], S["minh"], panel().width(), status().text(), [pair().itemText(i) for i in range(pair().count())]))
    picture("row-before")


def picking():
    add = bar().findChild(QtWidgets.QPushButton, "diffAdd")
    add.click()
    settle(400)
    said = status().text()
    m = minimum()
    check("Add pressed: the status says what to do, and the panel's minimum width is as before",
          bool(said) and m == S["min"], (said, m, S["min"]))
    check("... and its minimum height is as before",
          minimum_height() == S["minh"], (minimum_height(), S["minh"]))
    check("... and what it says in full is the status's tooltip",
          status().toolTip() == said, (status().toolTip(), said))
    need = status().fontMetrics().horizontalAdvance(said)
    check("... and it is shown in full: the status line is as wide as what it says",
          status().isVisible() and status().contentsRect().width() >= need,
          (status().contentsRect().width(), need, panel().width()))
    picture("row-picking")
    add.click()
    settle(300)


def long_status():
    status().setText(LONG)
    settle(300)
    m = minimum()
    check("a status far wider than the panel: the panel's minimum width is as before",
          m == S["min"], (m, S["min"]))
    check("... and its minimum height is as before",
          minimum_height() == S["minh"], (minimum_height(), S["minh"]))
    picture("row-long")
    status().setText("")
    settle(300)


def long_pair():
    combo = pair()
    S["pair0"] = combo.itemText(0)
    combo.setItemText(0, LONG)
    settle(300)
    m = minimum()
    check("a pair's name far wider than the panel: the panel's minimum width is as before",
          m == S["min"], (m, S["min"]))
    if combo.currentIndex() == 0:
        check("... and the combo's own tooltip is that name in full", combo.toolTip() == LONG,
              combo.toolTip()[:40])
    x = combo.fontMetrics().horizontalAdvance
    least, asked = combo.minimumSizeHint().width(), combo.sizeHint().width()
    check("the combo asks for some 14 characters and goes down to a few",
          asked >= x("X" * 14) and asked - least >= x("X" * 8), (least, asked, x("X" * 14)))
    combo.setItemText(0, S["pair0"])
    settle(200)
    tips = [(combo.itemText(i), combo.itemData(i, QtCore.Qt.ToolTipRole))
            for i in range(combo.count())]
    check("each pair's full name is its item's tooltip",
          all(t == tip for t, tip in tips), tips)


def narrow():
    """The status still long: the panel fits a narrow dock area"""
    d = dock()
    area = mw().dockWidgetArea(d)
    horizontal = area in (QtCore.Qt.TopDockWidgetArea, QtCore.Qt.BottomDockWidgetArea)
    note("INFO the panel is in dock area %s, floating %s" % (area, d.isFloating()))
    mw().resize(700, 600)
    settle(800)
    status().setText(LONG)
    settle(400)
    room = d.width()
    check("in a 700 px window the panel's minimum width is within it",
          minimum() <= 700, (minimum(), room, horizontal))
    check("... and the status line ends inside the panel",
          status().mapTo(d, QtCore.QPoint(status().width(), 0)).x() <= d.width(),
          (status().geometry().getRect(), d.width()))


def log_path_line():
    for w in panel().findChildren(QtWidgets.QLabel):
        if w.objectName() == "logPath":
            return w
    return None


def status_line():
    """The panel's own status: the wrapped label above the path line"""
    for w in panel().findChildren(QtWidgets.QLabel):
        if w.wordWrap() and w.parent() is panel():
            return w
    return None


def longest_unbroken(text):
    """The longest stretch of the path with no line break opportunity as Qt
    finds them in a path: after '/' or '\\', after a space, after a '-' that
    a letter follows"""
    runs, cur = [], ""
    for k, ch in enumerate(text):
        cur += ch
        nxt = text[k + 1] if k + 1 < len(text) else ""
        if ch in "/\\ " or (ch == "-" and nxt.isalpha()):
            runs.append(cur)
            cur = ""
    runs.append(cur)
    return max(runs, key=len)


def where_the_log_lives():
    import FreeCAD
    doc = FreeCAD.ActiveDocument
    leaf = os.environ.get("GT_TEMP_LEAF", "")
    # the leaf only where the launcher laid it: gui-test.sh honours
    # GT_TEMP_LEAF, gui-test.cmd does not (the suite sets it either way)
    made_temp = os.environ.get("FREECAD_USER_TEMP", "").rstrip("/\\")
    laid = bool(leaf) and os.path.basename(made_temp) == leaf
    if leaf and not laid:
        note("INFO GT_TEMP_LEAF is set but the made temporary folder %r does not end in it: "
             "the launcher did not lay it (gui-test.cmd); the path is as the platform makes it"
             % made_temp)
    line = log_path_line()
    path = line.toolTip() if line is not None else ""
    run = longest_unbroken(path) if path else ""
    fm = panel().fontMetrics()
    note("INFO the log's path %r (%d characters), its longest stretch without a break %d "
         "characters, %d px; the made temporary folder's leaf %r" % (
             path, len(path), len(run), fm.horizontalAdvance(run), leaf if laid else ""))
    m = minimum()
    # what its rows need, the log's path line left out
    own = max([w.minimumSizeHint().width() for w in panel().children()
               if isinstance(w, QtWidgets.QWidget) and w.isVisible() and w is not line] or [0])
    check("the panel's minimum width is its rows' and margins', not where its log lives",
          m <= own + 24, (m, own, fm.horizontalAdvance(run)))
    check("the log's path has a line of its own, in full in its tooltip",
          line is not None and bool(path) and line.text() == path
          and (not laid or leaf in path), (path, line.text() if line is not None else None))
    copy = [a for a in (line.actions() if line is not None else [])
            if a.text().replace("&", "") == "Copy path"]
    if check("... with a Copy path action", bool(copy), [a.text() for a in line.actions()]
             if line is not None else None):
        # what a copy would put on the clipboard, read without copying
        check("... enabled, carrying the whole path", copy[0].isEnabled()
              and copy[0].data() == path, (copy[0].isEnabled(), copy[0].data(), path))
        # The clipboard itself only on a display that is this run's own:
        # elsewhere it is the user's -- on Windows a hidden desktop shares its
        # window station's clipboard, and a test's marker and path once
        # overwrote what the user had copied (g1pro, 2026-12-06)
        if os.environ.get("GT_PRIVATE_DISPLAY") != "1":
            note("SKIP ... which puts the whole path on the clipboard: this run's clipboard is "
                 "the user's own, not touched")
        else:
            board = QtWidgets.QApplication.clipboard()
            copy[0].trigger()
            settle(200)
            got = board.text()
            check("... which puts the whole path on the clipboard", got == path, (got, path))
    # the status and the path line, as the panel shows them
    if line is not None:
        top = min(line.geometry().top(), status_line().geometry().top()) if status_line() else \
            line.geometry().top()
        area = QtCore.QRect(0, top, panel().width(), line.geometry().bottom() - top + 1)
        path_png = os.path.join(OUT, "path-line.png")
        panel().grab(area).save(path_png)
        note("INFO picture %s: the status and the path line, %dx%d" % (
            path_png, area.width(), area.height()))


def finish():
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def run():
    try:
        while STEPS:
            STEPS.pop(0)()
    except Exception:
        import traceback
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


STEPS[:] = [start, where_the_log_lives, picking, long_status, long_pair, narrow]
QtCore.QTimer.singleShot(2500, run)
