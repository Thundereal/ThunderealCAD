# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two quick clicks of one command are two undo steps (register 430).

The transaction log folds a step into the one before it when both wrote
the one same property by hand, under one name, within its coalescing
window (3 s; Document::_coalesceStep, docs/TransactionLogJournal.md sec
37.4 P4): a spin box held or a script's loop is one step. A command whose
one click makes one thing the user will want to take back alone is marked
discrete (Application::markStepDiscrete, sec 37.5) and never folds. The
user ruled (2026-12-17) that these all take the mark:

  TechDraw: Remove Cosmetic Object (the eraser), Delete on cosmetics,
  Midpoints, Quadrants, the extension pack's cosmetic adders (bolt circle,
  circle centre lines, the four threads, intersection vertex, cosmetic
  arc, circle and 3-point circle, parallel and perpendicular lines),
  Change Line Attributes, Lock/Unlock View, Align (vertexes horizontally),
  Extend and Shorten Line, Update template fields (its dialog's OK); and their dialogs' OK: the face, two-line and
  two-point centre lines, the two-point cosmetic line, the cosmetic circle;
  Spreadsheet: bold, italic, underline, the alignments, merge and split
  cells, on different cells;
  Sketcher: Extend edge, twice in one run of the tool (also with no
  auto-constraints and AutoRecompute off, where Extend writes only the
  geometry);
  Draft: Move and Rotate, one object twice. A macro recorded of a Move holds
  its Draft.move line and no markStepDiscrete: a recorded macro stays one an
  older FreeCAD, or upstream's, can run.

Each row runs the command twice, quickly, on two targets (Lock/Unlock on
one view: lock, then unlock) and claims two undo steps. The control rows
claim the fold still works where it is meant to: one property typed
twice -- a view's X, a cell, a sketch's placement, an object's placement --
is one step.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
TEMPLATE = FreeCAD.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.1):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


paused = {"dismiss": False}


def dismiss():
    """A message box a refused command opens is noted and closed. The one
    box answered otherwise is Merge cells' question before it removes the
    content of the cells it covers: it is pressed Merge, so the row counts
    the steps of a confirmed merge (register 831)."""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None and not paused["dismiss"]:
        note("INFO a box: %r %r" % (w.windowTitle(), getattr(w, "text", lambda: "")()))
        merge = None
        # by its text: a message box has no title on macOS
        if (isinstance(w, QtWidgets.QMessageBox)
                and w.text().startswith("Merging keeps only")):
            merge = next((b for b in w.buttons() if b.text().replace("&", "") == "Merge"),
                         None)
        if merge is not None:
            note("INFO ... pressed Merge")
            merge.click()
        else:
            w.close()
    QtCore.QTimer.singleShot(200, dismiss)


def pause():
    """Past the coalescing window, so the step before a row is not folded with it."""
    settle(3.5)


def steps_since(doc, before):
    """the steps made since \a before, the ids of the undo list then, newest
    first: counted by id, not by the list's length, which stops growing at
    the document's MaxUndoSize (20), dropping its oldest step for each new
    one -- a row late in a long run counted one step for two"""
    return [n for (i, n, _g) in doc.getUndoSteps() if i not in before]


def twice(doc, name, first, second, expect=2):
    pause()
    before = {i for (i, _n, _g) in doc.getUndoSteps()}
    first()
    settle()
    second()
    settle()
    made = len(steps_since(doc, before))
    check("%s: %d undo step%s" % (name, expect, "s" if expect > 1 else ""), made == expect,
          "%d made: %s" % (made, doc.UndoNames[:3]))


def typedTwice(doc, name, write):
    """Control: one property typed twice, each in a step of one name, is one step."""
    def step(value):
        def run():
            doc.openTransaction("Typed " + name)
            write(value)
            doc.commitTransaction()
        return run
    twice(doc, "typed twice: " + name + " (still folds)", step(1), step(2), expect=1)


# ----------------------------------------------------------------- TechDraw

def techdraw():
    import TechDrawGui  # noqa: F401
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument("Steps")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    tools = []
    for i, (x, y) in enumerate(((15, 12), (30, 28), (45, 12))):
        c = doc.addObject("Part::Cylinder", "Hole%d" % i)
        c.Radius, c.Height = 4, 30
        c.Placement.Base = V(x, y, -10)
        tools.append(c)
    fused = doc.addObject("Part::MultiFuse", "Holes")
    fused.Shapes = tools
    cut = doc.addObject("Part::Cut", "Plate")
    cut.Base, cut.Tool = box, fused
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = TEMPLATE
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cut]
    view.Direction = V(0, 0, 1)
    view.X, view.Y = 100, 150
    # a turned copy for Align: its edges are slanted on the page
    turned = doc.addObject("Part::Feature", "Turned")
    turned.Placement.Rotation = FreeCAD.Rotation(V(0, 0, 1), 25)
    turned.Shape = Part.makeBox(40, 20, 5)
    slant = doc.addObject("TechDraw::DrawViewPart", "Slant")
    page.addView(slant)
    slant.Source = [turned]
    slant.Direction = V(0, 0, 1)
    slant.X, slant.Y = 220, 150
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2)

    def edges(v):
        out = []
        while True:
            try:
                out.append(v.getEdgeByIndex(len(out)))
            except Exception:
                return out

    def vertexes(v):
        out = []
        while True:
            try:
                out.append(v.getVertexByIndex(len(out)))
            except Exception:
                return out

    def run(cmd, v, *subs):
        def go():
            FreeCADGui.Selection.clearSelection()
            for s in subs:
                FreeCADGui.Selection.addSelection(doc.Name, v.Name, s)
            FreeCADGui.runCommand(cmd)
            settle()
        return go

    es = edges(view)
    circles = ["Edge%d" % i for i, e in enumerate(es) if isinstance(e.Curve, Part.Circle)]
    lines = ["Edge%d" % i for i, e in enumerate(es) if isinstance(e.Curve, Part.Line)]
    horiz = [n for n in lines
             if abs(es[int(n[4:])].Vertexes[0].Point.y - es[int(n[4:])].Vertexes[-1].Point.y) < 1e-6]
    vert = [n for n in lines if n not in horiz]
    note("INFO view: %d edges, circles %s, horizontal %s, vertical %s"
         % (len(es), circles, horiz, vert))
    if not check("the view has 3 circles and 2 horizontal and 2 vertical lines",
                 len(circles) == 3 and len(horiz) >= 2 and len(vert) >= 2,
                 (circles, horiz, vert)):
        return

    def corner(i):
        """the vertex name of a corner of the plate, by index of its ends"""
        e = es[int(horiz[i][4:])]
        p = e.Vertexes[0].Point
        for k, vx in enumerate(vertexes(view)):
            if (vx.Point - p).Length < 1e-6:
                return "Vertex%d" % k
        return None

    twice(doc, "Midpoints on two lines", run("TechDraw_Midpoints", view, horiz[0]),
          run("TechDraw_Midpoints", view, horiz[1]))
    twice(doc, "Quadrants on two circles", run("TechDraw_Quadrants", view, circles[0]),
          run("TechDraw_Quadrants", view, circles[1]))
    twice(doc, "Circle centre lines on two circles",
          run("TechDraw_ExtensionCircleCenterLines", view, circles[0]),
          run("TechDraw_ExtensionCircleCenterLines", view, circles[1]))
    twice(doc, "Bolt circle on the three circles, twice",
          run("TechDraw_ExtensionHoleCircle", view, *circles),
          run("TechDraw_ExtensionHoleCircle", view, *circles))
    for thread, a, b in (("TechDraw_ExtensionThreadHoleSide", horiz[:2], vert[:2]),
                         ("TechDraw_ExtensionThreadBoltSide", horiz[:2], vert[:2]),
                         ("TechDraw_ExtensionThreadHoleBottom", circles[:1], circles[1:2]),
                         ("TechDraw_ExtensionThreadBoltBottom", circles[:1], circles[1:2])):
        twice(doc, "%s on two targets" % thread[18:], run(thread, view, *a),
              run(thread, view, *b))
    twice(doc, "Intersection vertex of two pairs of lines",
          run("TechDraw_ExtensionVertexAtIntersection", view, horiz[0], vert[0]),
          run("TechDraw_ExtensionVertexAtIntersection", view, horiz[1], vert[1]))
    c0, c1 = corner(0), corner(1)
    note("INFO corners %s %s" % (c0, c1))
    twice(doc, "Cosmetic circle twice", run("TechDraw_ExtensionDrawCosmCircle", view, c0, c1),
          run("TechDraw_ExtensionDrawCosmCircle", view, c1, c0))
    vs = ["Vertex%d" % k for k in range(3)]
    twice(doc, "Cosmetic arc twice", run("TechDraw_ExtensionDrawCosmArc", view, *vs),
          run("TechDraw_ExtensionDrawCosmArc", view, vs[1], vs[2], vs[0]))
    twice(doc, "Cosmetic 3-point circle twice",
          run("TechDraw_ExtensionDrawCosmCircle3Points", view, *vs),
          run("TechDraw_ExtensionDrawCosmCircle3Points", view, *reversed(vs)))
    twice(doc, "Parallel line twice", run("TechDraw_ExtensionLineParallel", view, horiz[0], c1),
          run("TechDraw_ExtensionLineParallel", view, vert[0], c0))
    twice(doc, "Perpendicular line twice",
          run("TechDraw_ExtensionLinePerpendicular", view, horiz[0], c1),
          run("TechDraw_ExtensionLinePerpendicular", view, vert[0], c0))
    twice(doc, "Lock View, then Unlock View", run("TechDraw_ExtensionLockUnlockView", view, ""),
          run("TechDraw_ExtensionLockUnlockView", view, ""))

    # Extend and Shorten on two cosmetic lines, the eraser and Delete on cosmetics
    pause()
    view.makeCosmeticLine(V(5, 5, 0), V(25, 5, 0))
    view.makeCosmeticLine(V(5, -5, 0), V(25, -5, 0))
    view.makeCosmeticVertex(V(-10, 0, 0))
    view.makeCosmeticVertex(V(-12, 0, 0))
    view.makeCosmeticVertex(V(-14, 0, 0))
    view.makeCosmeticVertex(V(-16, 0, 0))
    doc.recompute()
    settle(1)
    es = edges(view)
    cos = ["Edge%d" % i for i in range(len(es) - 2, len(es))]
    vx = vertexes(view)
    cvs = ["Vertex%d" % i for i in range(len(vx) - 4, len(vx))]
    note("INFO cosmetic lines %s, vertexes %s" % (cos, cvs))
    twice(doc, "Extend Line on two cosmetic lines",
          run("TechDraw_ExtensionExtendLine", view, cos[0]),
          run("TechDraw_ExtensionExtendLine", view, cos[1]))
    twice(doc, "Shorten Line on two cosmetic lines",
          run("TechDraw_ExtensionShortenLine", view, cos[0]),
          run("TechDraw_ExtensionShortenLine", view, cos[1]))
    twice(doc, "Change Line Attributes on two cosmetic lines",
          run("TechDraw_ExtensionChangeLineAttributes", view, cos[0]),
          run("TechDraw_ExtensionChangeLineAttributes", view, cos[1]))
    # each removal renumbers the vertexes after it: the last first
    twice(doc, "the eraser on two cosmetic vertexes",
          run("TechDraw_CosmeticEraser", view, cvs[3]),
          run("TechDraw_CosmeticEraser", view, cvs[2]))
    twice(doc, "Delete on two cosmetic vertexes", run("Std_Delete", view, cvs[1]),
          run("Std_Delete", view, cvs[0]))

    sv = vertexes(slant)
    se = edges(slant)
    # two edges of the turned box, not parallel: each turns the view anew
    pairs = []
    for e in se[:4]:
        ends = []
        for p in (e.Vertexes[0].Point, e.Vertexes[-1].Point):
            for k, vtx in enumerate(sv):
                if (vtx.Point - p).Length < 1e-6:
                    ends.append("Vertex%d" % k)
        if len(ends) == 2:
            pairs.append(ends)
    note("INFO slant pairs %s" % pairs[:2])
    twice(doc, "Align two pairs of vertexes horizontally",
          run("TechDraw_AlignVertexesHorizontally", slant, *pairs[0]),
          run("TechDraw_AlignVertexesHorizontally", slant, *pairs[1]))

    # the dialogs: each OK makes one thing
    def dialog(cmd, *subs, radius=None):
        def go():
            FreeCADGui.Selection.clearSelection()
            for sub in subs:
                FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
            FreeCADGui.runCommand(cmd)
            settle(0.2)
            if radius is not None:
                for w in mw().findChildren(QtWidgets.QAbstractSpinBox, "qsbRadius"):
                    w.lineEdit().setText("%g mm" % radius)
                    w.editingFinished.emit()
            for b in mw().findChildren(QtWidgets.QPushButton):
                if b.isVisible() and b.text().replace("&", "") == "OK":
                    b.click()
                    break
            else:
                note("INFO %s: no OK button" % cmd)
            settle()
        return go

    face = "Face0"
    twice(doc, "Face centre line dialog, OK twice", dialog("TechDraw_FaceCenterLine", face),
          dialog("TechDraw_FaceCenterLine", face))
    twice(doc, "Two-line centre line dialog, OK twice",
          dialog("TechDraw_2LineCenterLine", horiz[0], horiz[1]),
          dialog("TechDraw_2LineCenterLine", vert[0], vert[1]))
    twice(doc, "Two-point centre line dialog, OK twice",
          dialog("TechDraw_2PointCenterLine", c0, c1),
          dialog("TechDraw_2PointCenterLine", vs[1], vs[2]))
    twice(doc, "Two-point cosmetic line dialog, OK twice",
          dialog("TechDraw_2PointCosmeticLine", c0, vs[2]),
          dialog("TechDraw_2PointCosmeticLine", vs[1], vs[2]))
    twice(doc, "Cosmetic circle dialog, OK twice",
          dialog("TechDraw_CosmeticCircle", c0, radius=3),
          dialog("TechDraw_CosmeticCircle", c1, radius=3))

    # Update template fields (a Python dialog), the way the manual's shot runs it
    # (register 606): the author set once before, the first OK with the
    # "Designed by" row unticked, the second with every row; nothing else written
    # between them, so the two writes of the template's texts are what the log
    # would fold
    doc.CreatedBy = "Test Author"

    def fill(untick_first_row):
        def go():
            tries = {"left": 80}

            def press():
                # its dialog runs modal without saying so (activeModalWidget
                # is None): found among the windows shown
                shown = [w for w in QtWidgets.QApplication.topLevelWidgets()
                         if w.isVisible() and isinstance(w, QtWidgets.QDialog)]
                for w in shown:
                    if isinstance(w, QtWidgets.QMessageBox):
                        note("INFO a box: %r" % w.text())
                        w.accept()
                        break
                    box = w.findChild(QtWidgets.QDialogButtonBox)
                    ok = box.button(QtWidgets.QDialogButtonBox.Ok) if box else None
                    if ok is not None:
                        if untick_first_row:
                            rows = [c for c in w.findChildren(QtWidgets.QCheckBox) if c.isChecked()]
                            if rows:
                                rows[0].click()
                        ok.click()
                        return
                tries["left"] -= 1
                if tries["left"] > 0:
                    QtCore.QTimer.singleShot(100, press)
                else:
                    note("INFO Update template fields: no dialog came")
            paused["dismiss"] = True
            QtCore.QTimer.singleShot(100, press)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.runCommand("TechDraw_FillTemplateFields")
            paused["dismiss"] = False
            settle(0.5)
        return go
    twice(doc, "Update template fields, OK twice (a row unticked the first time)",
          fill(True), fill(False))

    def setX(value):
        view.X = 100 + value
    typedTwice(doc, "a view's X", setX)


# -------------------------------------------------------------- Spreadsheet

def spreadsheet():
    FreeCADGui.activateWorkbench("SpreadsheetWorkbench")
    doc = FreeCAD.newDocument("Cells")
    doc.UndoMode = 1
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    for row in range(1, 9):
        for col in "AB":
            sheet.set("%s%d" % (col, row), "%s%d" % (col, row))
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle(1)
    table = [w for w in mw().findChildren(QtWidgets.QTableView) if w.isVisible()][0]

    def run(cmd, r0, c0, r1=None, c1=None):
        def go():
            model = table.model()
            table.setCurrentIndex(model.index(r0, c0))
            table.clearSelection()
            table.selectionModel().select(
                QtCore.QItemSelection(model.index(r0, c0),
                                      model.index(r0 if r1 is None else r1,
                                                  c0 if c1 is None else c1)),
                QtCore.QItemSelectionModel.Select)
            FreeCADGui.runCommand(cmd)
            settle()
        return go

    for row, cmd in enumerate(("Spreadsheet_StyleBold", "Spreadsheet_StyleItalic",
                               "Spreadsheet_StyleUnderline", "Spreadsheet_AlignLeft",
                               "Spreadsheet_AlignCenter", "Spreadsheet_AlignRight",
                               "Spreadsheet_AlignTop")):
        twice(doc, "%s on A%d, then B%d" % (cmd[12:], row + 1, row + 1), run(cmd, row, 0),
              run(cmd, row, 1))
    twice(doc, "MergeCells on A8:B8, then on C1:D1", run("Spreadsheet_MergeCells", 7, 0, 7, 1),
          run("Spreadsheet_MergeCells", 0, 2, 0, 3))
    twice(doc, "SplitCell on A8, then on C1", run("Spreadsheet_SplitCell", 7, 0),
          run("Spreadsheet_SplitCell", 0, 2))

    def setCell(value):
        sheet.set("E1", str(value))
    typedTwice(doc, "a cell", setCell)


# ----------------------------------------------------------------- Sketcher

def mouse(view, kind, pt, button, buttons):
    gv = view.graphicsView()
    vp = gv.viewport()
    x, y = view.getPointOnViewport(pt)
    dpr = vp.devicePixelRatioF()
    pos = QtCore.QPointF(x / dpr, vp.height() - 1 - y / dpr)
    QtWidgets.QApplication.sendEvent(
        vp, QtGui.QMouseEvent(kind, pos, gv.mapToGlobal(pos.toPoint()), button, buttons,
                              QtCore.Qt.NoModifier))


def click(view, pt):
    none, left = QtCore.Qt.NoButton, QtCore.Qt.LeftButton
    mouse(view, QtCore.QEvent.MouseMove, pt, none, none)
    settle(0.15)
    mouse(view, QtCore.QEvent.MouseMove, pt, none, none)
    mouse(view, QtCore.QEvent.MouseButtonPress, pt, left, left)
    mouse(view, QtCore.QEvent.MouseButtonRelease, pt, left, none)
    settle(0.15)


def sketcher():
    FreeCADGui.activateWorkbench("SketcherWorkbench")
    prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher")
    prefs.SetBool("ContinuousCreationMode", True)
    general = prefs.GetGroup("General")
    for auto, constraints in ((False, True), (True, True), (False, False)):
        prefs.SetBool("AutoRecompute", auto)
        general.SetBool("AutoConstraints", constraints)
        extendTwice("AutoRecompute %s, auto-constraints %s"
                    % ("on" if auto else "off", "on" if constraints else "off"))
    prefs.RemBool("AutoRecompute")
    general.RemBool("AutoConstraints")


def extendTwice(setting):
    doc = FreeCAD.newDocument("Sketch")
    doc.UndoMode = 1
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(V(-20, 10, 0), V(0, 10, 0)))
    sk.addGeometry(Part.LineSegment(V(-20, -10, 0), V(0, -10, 0)))
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk.Name)
    settle(1)
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewTop()
    view.fitAll()
    settle(0.5)
    FreeCADGui.runCommand("Sketcher_Extend")
    settle(0.5)
    pause()
    before = {i for (i, _n, _g) in doc.getUndoSteps()}
    for y in (10, -10):
        click(view, V(-3, y, 0))  # the line, near the end to extend
        click(view, V(12, y, 0))  # where it is extended to
    settle()
    made = len(steps_since(doc, before))
    ends = [sk.Geometry[0].EndPoint.x, sk.Geometry[1].EndPoint.x]
    check("Extend edge twice in one run of the tool, %s: both lines extended" % setting,
          all(abs(x - 12) < 0.5 for x in ends), ends)
    check("Extend edge twice in one run of the tool, %s: 2 undo steps" % setting, made == 2,
          "%d made: %s" % (made, doc.UndoNames[:3]))
    for key in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            view.graphicsView(), QtGui.QKeyEvent(key, QtCore.Qt.Key_Escape,
                                                 QtCore.Qt.NoModifier))
    settle(0.5)
    FreeCADGui.ActiveDocument.resetEdit()
    settle(0.5)

    def setPlace(value):
        sk.Placement = FreeCAD.Placement(V(value, 0, 0), FreeCAD.Rotation())
    typedTwice(doc, "a sketch's placement, %s" % setting, setPlace)


# -------------------------------------------------------------------- Draft

def draft():
    FreeCADGui.activateWorkbench("DraftWorkbench")
    settle(1)
    doc = FreeCAD.newDocument("Draft")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()

    def move():
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(box)
        FreeCADGui.runCommand("Draft_Move")
        settle(0.2)
        tool = FreeCAD.activeDraftCommand
        tool.numericInput(0, 0, 0)  # as typed in the toolbar: base point
        tool.numericInput(5, 0, 0)  # end point
        settle(0.3)

    def rotate():
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(box)
        FreeCADGui.runCommand("Draft_Rotate")
        settle(0.2)
        tool = FreeCAD.activeDraftCommand
        tool.numericInput(0, 0, 0)  # centre
        tool.numericRadius(0)  # base angle
        tool.numericRadius(15)  # rotation
        settle(0.3)

    twice(doc, "Draft Move, one object twice", move, move)
    check("... the box moved 10 mm", abs(box.Placement.Base.x - 10) < 1e-6, box.Placement.Base)
    twice(doc, "Draft Rotate, one object twice", rotate, rotate)
    check("... the box turned 30 deg", abs(box.Placement.Rotation.Angle - 3.14159265 / 6) < 1e-6,
          box.Placement.Rotation.Angle)

    def setPlace(value):
        box.Placement = FreeCAD.Placement(V(value, 0, 0), FreeCAD.Rotation())
    typedTwice(doc, "an object's placement", setPlace)

    # a macro recorded of a Move: the mark is not among its lines
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Macro").SetString("MacroPath", OUT + "/")
    path = os.path.join(OUT, "draft-move.FCMacro")
    if os.path.exists(path):
        os.remove(path)

    def start():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if dlg is None:
            QtCore.QTimer.singleShot(100, start)
            return
        dlg.findChild(QtWidgets.QLineEdit, "lineEditPath").setText("draft-move")
        dlg.findChild(QtWidgets.QPushButton, "buttonStart").click()

    paused["dismiss"] = True
    QtCore.QTimer.singleShot(100, start)
    FreeCADGui.runCommand("Std_DlgMacroRecord")
    paused["dismiss"] = False
    settle(0.3)
    move()
    settle(0.5)
    FreeCADGui.runCommand("Std_DlgMacroRecord")  # again: stops and saves
    settle(0.3)
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    check("a macro recorded of a Move holds its Draft.move line, and no markStepDiscrete",
          "Draft.move(" in text and "markStepDiscrete" not in text,
          (os.path.exists(path), [l for l in text.splitlines() if "Draft." in l or "mark" in l]))


def run():
    QtCore.QTimer.singleShot(200, dismiss)
    for part in (techdraw, spreadsheet, sketcher, draft):
        try:
            part()
        except Exception:
            note("ABORT %s: %s" % (part.__name__, traceback.format_exc().replace("\n", " | ")))
            counts["fail"] += 1
    note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
