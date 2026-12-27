# SPDX-License-Identifier: LGPL-2.1-or-later
"""TechDraw's task panels take Escape, Shift+Escape and Cancel edit's key as PartDesign's do.

Register 465, the user: "make techdraw edit task panel react the same as
PartDesign to ESC/Shift+ESC with instruction in status bar and all."

A page with a view of a box and a dimension on it. Two panels: the
dimension's edit (its double click), and the panel of the 2-point Cosmetic
Line command, which makes a line and is no edit. Claims, for each, with
"Escape ends the edit" off (the default):
  - a plain Escape in the panel, and on the page: the panel stays, and the
    status bar says what ends it -- PartDesign's words;
  - Shift+Escape (End edit) in the panel, and on the page: the panel closes,
    its change kept (the dimension's format, the new line), one undo step;
  - Cancel edit's key: it closes, the format back, no line.
With "Escape ends the edit" ticked:
  - a plain Escape in the panel cancels (the format back, no line);
  - on the page it ends the panel keeping the change.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TdEscLikePd"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
V = FreeCAD.Vector
NOTICE = "does not end the edit"
counts = {"pass": 0, "fail": 0}
state = {"said": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def heard(msg):
    state["said"].append(msg)


def said_since(mark):
    return [m for m in state["said"][mark:] if NOTICE in m]


def gdoc():
    return FreeCADGui.getDocument(DOC)


def panel_open():
    return bool(FreeCADGui.Control.activeDialog())


def page_widget():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if cls(w) == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def page_view_object():
    for v in mw().getWindows():
        if hasattr(v, "getPage"):
            return v
    return None


def to_page():
    """the page the active window, the keyboard on it"""
    v = page_view_object()
    if v is not None:
        mw().setActiveWindow(v.cast_to_base())
    settle(0.4)
    gv = page_widget()
    if gv is not None:
        gv.setFocus()
    settle(0.3)
    return gv


def panel_box(name=None):
    """a box of the open panel to put the keyboard in: `name`, or the first
    shown line edit or spin box"""
    for tv in mw().findChildren(QtWidgets.QWidget):
        if cls(tv) != "Gui::TaskView::TaskView" or not tv.isVisible():
            continue
        for b in tv.findChildren(QtWidgets.QWidget):
            if not isinstance(b, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)):
                continue
            if not b.isVisible() or not b.isEnabled():
                continue
            if name is None or b.objectName() == name:
                return b
    return None


def to_panel(name=None):
    b = panel_box(name)
    if b is not None:
        b.setFocus()
        settle(0.3)
    return b


def escape(target):
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            target, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.8)


def shift_escape(target):
    QtTest.QTest.keyClick(target, QtCore.Qt.Key_Escape, QtCore.Qt.ShiftModifier)
    settle(1.0)


def cancel_key(target):
    """By the key Cancel edit has, whatever that is"""
    key = QtGui.QKeySequence(FreeCADGui.Command.get("Std_CancelEdit").getShortcut())[0]
    QtTest.QTest.keyClick(target, key.key(), key.keyboardModifiers())
    settle(1.0)


def make():
    doc = FreeCAD.newDocument(DOC)
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_LandscapeTD.svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 2.0
    view.X, view.Y = 140, 140
    doc.recompute()
    t = time.time()
    while time.time() - t < 60:
        settle(0.5)
        if not view.waitingForResult() and view.getVisibleEdges():
            break
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.0)
    return doc, page, view, dim


def start_dim(dim):
    """the dimension's edit, the format changed in its panel"""
    dim.ViewObject.doubleClicked()
    settle(1.5)
    box = to_panel("leFormatSpecifier")
    if box is None:
        return None
    box.setText("%.3f K")
    box.editingFinished.emit()
    settle(0.6)
    return box


def start_line(view):
    """the 2-point Cosmetic Line panel for two corners of the view"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, view.Name, "Vertex0")
    FreeCADGui.Selection.addSelection(DOC, view.Name, "Vertex1")
    settle(0.3)
    to_page()
    FreeCADGui.runCommand("TechDraw_2PointCosmeticLine", 0)
    settle(1.5)
    return panel_open()


def lines(view):
    return len(view.CosmeticEdges)


def end_any():
    """whatever is left open, cancelled"""
    if panel_open():
        FreeCADGui.Control.closeDialog()
        settle(0.6)
    if gdoc().getInEdit() is not None:
        gdoc().resetEdit()
        settle(0.6)


def dim_rows(doc, dim):
    first = dim.FormatSpec
    # a plain Escape, in the panel and on the page: stays, says so
    for where in ("panel", "page"):
        # counted from before the edit: its change is a step as it is made
        steps = doc.UndoCount
        if start_dim(dim) is None:
            check("dimension: its edit opened, the format box found", False)
            end_any()
            return
        mark = len(state["said"])
        escape(to_panel("leFormatSpecifier") if where == "panel" else to_page())
        check("dimension, Esc in the %s: the panel stays, still in edit" % where,
              panel_open() and gdoc().getInEdit() is not None,
              (panel_open(), gdoc().getInEdit() is not None))
        check("... the status bar says what ends it, as in PartDesign",
              len(said_since(mark)) >= 1, state["said"][mark:])
        # Shift+Escape, in the same place: ends it, the change kept
        shift_escape(to_panel("leFormatSpecifier") if where == "panel" else to_page())
        check("dimension, Shift+Esc in the %s: the panel closed, the edit ended" % where,
              not panel_open() and gdoc().getInEdit() is None,
              (panel_open(), gdoc().getInEdit() is not None))
        check("... the format kept, one undo step",
              dim.FormatSpec == "%.3f K" and doc.UndoCount == steps + 1,
              (dim.FormatSpec, steps, doc.UndoCount))
        end_any()
        dim.FormatSpec = first
        doc.recompute()
        settle(0.5)
        # Cancel edit's key: takes it back
        if start_dim(dim) is not None:
            cancel_key(to_panel("leFormatSpecifier") if where == "panel" else to_page())
            check("dimension, Cancel edit's key in the %s: cancelled, the format back" % where,
                  not panel_open() and gdoc().getInEdit() is None and dim.FormatSpec == first,
                  (panel_open(), dim.FormatSpec))
        end_any()

    # "Escape ends the edit" ticked
    VIEW.SetBool("EscapeEndsEdit", True)
    try:
        if start_dim(dim) is not None:
            escape(to_panel("leFormatSpecifier"))
            check("ticked, dimension, Esc in the panel: cancelled, the format back",
                  not panel_open() and gdoc().getInEdit() is None and dim.FormatSpec == first,
                  (panel_open(), dim.FormatSpec))
        end_any()
        if start_dim(dim) is not None:
            escape(to_page())
            check("ticked, dimension, Esc on the page: ended, the format kept",
                  not panel_open() and gdoc().getInEdit() is None
                  and dim.FormatSpec == "%.3f K", (panel_open(), dim.FormatSpec))
        end_any()
    finally:
        VIEW.SetBool("EscapeEndsEdit", False)
    dim.FormatSpec = first
    doc.recompute()
    settle(0.5)


def line_rows(doc, view):
    for where in ("panel", "page"):
        before = lines(view)
        if not start_line(view):
            check("cosmetic line: its panel opened", False)
            end_any()
            return
        mark = len(state["said"])
        escape(to_panel() if where == "panel" else to_page())
        check("cosmetic line, Esc in the %s: the panel stays" % where, panel_open())
        check("... the status bar says what ends it, as in PartDesign",
              len(said_since(mark)) >= 1, state["said"][mark:])
        steps = doc.UndoCount
        shift_escape(to_panel() if where == "panel" else to_page())
        check("cosmetic line, Shift+Esc in the %s: the panel closed, the line made" % where,
              not panel_open() and lines(view) == before + 1,
              (panel_open(), before, lines(view)))
        check("... one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
        end_any()
        before = lines(view)
        if start_line(view):
            cancel_key(to_panel() if where == "panel" else to_page())
            check("cosmetic line, Cancel edit's key in the %s: cancelled, no line" % where,
                  not panel_open() and lines(view) == before, (panel_open(), lines(view)))
        end_any()

    VIEW.SetBool("EscapeEndsEdit", True)
    try:
        before = lines(view)
        if start_line(view):
            escape(to_panel())
            check("ticked, cosmetic line, Esc in the panel: cancelled, no line",
                  not panel_open() and lines(view) == before, (panel_open(), lines(view)))
        end_any()
        before = lines(view)
        if start_line(view):
            escape(to_page())
            check("ticked, cosmetic line, Esc on the page: ended, the line made",
                  not panel_open() and lines(view) == before + 1, (panel_open(), lines(view)))
        end_any()
    finally:
        VIEW.SetBool("EscapeEndsEdit", False)


def run():
    try:
        VIEW.SetBool("EscapeEndsEdit", False)
        mw().statusBar().messageChanged.connect(heard)
        doc, page, view, dim = make()
        if page_widget() is None:
            note("ABORT the page's view was not found")
        else:
            dim_rows(doc, dim)
            line_rows(doc, view)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        end_any()
    except Exception:
        pass
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
