"""A double click on a 3D annotation opens its panel (register 974, the panel).

A PartDesign Body -- a 40 x 20 x 10 box with a through hole -- with a width
and a diameter dimension, a note, a datum and a flatness on it. What is
checked:

  - a double click on a dimension, as the tree sends it, opens a panel with
    its upper and lower deviation, its decimals, the text height and
    "Automatic position", showing what the dimension has;
  - what is typed there is on the dimension at once, so the view follows;
  - OK is one undo step: one undo puts all of it back, one redo sets it again,
    and neither switches the dimension's automatic position off;
  - Cancel puts back what the panel changed and leaves no undo step;
  - Esc and Shift+Esc do what they do in every edit of the program: a plain
    Esc leaves the panel up, Shift+Esc (End edit) ends it keeping the change
    as one undo step, and with "Escape ends the edit" ticked Esc cancels;
  - a new note opens its panel at once with its text selected, ready to
    type: OK is one undo step for the note and its text, Cancel takes the
    note away again;
  - a note's panel has its text, a datum's what is common to all; a
    tolerance keeps its frame builder and has the common part beside it;
  - with an annotation's panel up, a double click on another annotation
    takes the first as with OK and opens the other; with a panel of
    something else up it is refused and that panel stays;
  - a value finer than a field shows by default -- a deviation of 0.00127 mm
    (0.00005 in), an angle's 0.008333 deg, a text height of 3.175 -- is shown
    whole and is the same to the last bit after another field was changed;
    OK with nothing changed leaves no undo step;
  - a dimension with a fit, a basic or a reference one shows no deviations:
    their fields are greyed and say why;
  - a double click in the 3D view on the dimension opens the same panel, and
    one on the part's face opens none;
  - saved and opened again, the values are as they were set.

  scripts/gui-test.sh tests/gui/pmi-edit-panel.py /tmp/pmi-edit-panel
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def frame_panel():
    """A tolerance's frame builder, while it is up"""
    return shown("PMITaskGeometricTolerance")


def field(kind, name):
    p = panel()
    return p.findChild(kind, name) if p is not None else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def escape(target, modifier=Qt.NoModifier):
    """Esc, or Shift+Esc, typed with the keys going to target"""
    target.setFocus()
    if modifier == Qt.NoModifier:
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                target, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    else:
        QtTest.QTest.keyClick(target, Qt.Key_Escape, modifier)
    pump(40)


def double_click_object(obj):
    """What the tree does on a double click"""
    done = obj.ViewObject.doubleClicked()
    pump(20)
    return done


def port():
    return [
        w
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at, ratio))


def window(p):
    main = Gui.getMainWindow()
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


def hover(at):
    """The pointer comes to the point; the object lit there"""
    p = pixel(at)
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.3)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def double_click(at):
    hover(at)
    w, p = window(pixel(at))
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseDClick(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.8)


def strokes(obj):
    """Points on what is drawn of an annotation: the middles of its strokes"""
    pts = []
    for edge in obj.Presentation.Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def near(a, b):
    return abs(a - b) < 1e-9


def run():
    try:
        App.Console.AttachObserver(observe)
        doc = App.newDocument("PMIEditPanel")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)

        pick(doc, body, hole, V(0, 5, 5), V(40, 5, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        width = newest(doc, "PMI::Dimension")
        pick(doc, body, hole, V(23, 10, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        dia = newest(doc, "PMI::Dimension")
        # a new note: its panel at once, inside the step that makes it
        steps = doc.UndoCount
        pick(doc, body, hole, V(5, 5, 10))
        Gui.runCommand("PMI_Note")
        pump(30)
        text = newest(doc, "PMI::Note")
        lines = field(QtWidgets.QPlainTextEdit, "text")
        if check("a new note opens its panel at once, its text selected",
                 text is not None and lines is not None
                 and panel().property("annotation") == text.Name
                 and lines.textCursor().selectedText() == "NOTE",
                 (text and text.Name, lines is not None,
                  lines is not None and lines.textCursor().selectedText())):
            QtTest.QTest.keyClicks(lines, "FIRST")
            pump(10)
            check("typing replaces it", text.Text == ["FIRST"], text.Text)
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("Cancel takes the new note away again, no undo step",
                  newest(doc, "PMI::Note") is None and panel() is None
                  and doc.UndoCount == steps,
                  (newest(doc, "PMI::Note") is None, panel() is None, steps, doc.UndoCount))
            pick(doc, body, hole, V(5, 5, 10))
            Gui.runCommand("PMI_Note")
            pump(30)
            lines = field(QtWidgets.QPlainTextEdit, "text")
            if check("another one opens its panel", lines is not None):
                QtTest.QTest.keyClicks(lines, "KEEP")
                pump(10)
                press(QtWidgets.QDialogButtonBox.Ok)
                made = newest(doc, "PMI::Note")
                check("OK keeps the note with its text, one undo step for both",
                      made is not None and made.Text == ["KEEP"] and doc.UndoCount == steps + 1,
                      (made and made.Text, steps, doc.UndoCount, doc.UndoNames[:2]))
                doc.undo()
                pump(20)
                gone = newest(doc, "PMI::Note") is None
                doc.redo()
                pump(20)
                made = newest(doc, "PMI::Note")
                check("one undo takes the note away, one redo brings it back with the text",
                      gone and made is not None and made.Text == ["KEEP"],
                      (gone, made and made.Text))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Ok)
        text = newest(doc, "PMI::Note")
        pick(doc, body, hole, V(5, 5, 0))
        Gui.runCommand("PMI_Datum")
        pump(20)
        datum = newest(doc, "PMI::Datum")
        pick(doc, body, hole, V(5, 5, 10))
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        flat = newest(doc, "PMI::GeometricTolerance")
        press(QtWidgets.QDialogButtonBox.Ok)
        Gui.Selection.clearSelection()
        ok = check("the part has a width, a diameter, a note, a datum and a flatness",
                   all(o is not None for o in (width, dia, text, datum, flat))
                   and width is not dia and width.Type == "Width",
                   [o and o.Name for o in (width, dia, text, datum, flat)])
        if not ok:
            return
        check("no panel is up before any double click", not Gui.Control.activeDialog())

        # ---- a dimension, by the tree's double click ----
        steps = doc.UndoCount
        before = (width.Upper.Value, width.Lower.Value, width.DecimalPlaces,
                  width.TextHeight.Value, width.AutoPlace, width.EquivalentText)
        done = double_click_object(width)
        check("a double click on a dimension opens its panel", bool(done) and panel() is not None,
              (done, panel() is not None))
        upper = field(QtWidgets.QDoubleSpinBox, "upper")
        lower = field(QtWidgets.QDoubleSpinBox, "lower")
        decimals = field(QtWidgets.QSpinBox, "decimals")
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        auto = field(QtWidgets.QCheckBox, "autoPlace")
        have = all(w is not None for w in (upper, lower, decimals, height, auto))
        check("with the deviations, the decimals, the text height and Automatic position",
              have, [w is not None for w in (upper, lower, decimals, height, auto)])
        if have:
            check("showing what the dimension has",
                  near(upper.value(), before[0]) and near(lower.value(), before[1])
                  and decimals.value() == before[2] and near(height.value(), before[3])
                  and auto.isChecked() == before[4],
                  (upper.value(), lower.value(), decimals.value(), height.value(),
                   auto.isChecked(), before))
            check("the panel says which annotation it is",
                  panel().property("annotation") == width.Name, panel().property("annotation"))
            upper.setValue(0.2)
            lower.setValue(-0.1)
            decimals.setValue(2)
            height.setValue(5.0)
            pump(20)
            check("what is set there is on the dimension at once",
                  near(width.Upper.Value, 0.2) and near(width.Lower.Value, -0.1)
                  and width.DecimalPlaces == 2 and near(width.TextHeight.Value, 5.0),
                  (width.Upper, width.Lower, width.DecimalPlaces, width.TextHeight))
            check("and its text follows", width.EquivalentText != before[5]
                  and "0.2" in width.EquivalentText,
                  (before[5].encode("unicode_escape"),
                   width.EquivalentText.encode("unicode_escape")))
            press(QtWidgets.QDialogButtonBox.Ok)
            check("OK closes the panel and keeps the values",
                  panel() is None and near(width.Upper.Value, 0.2) and width.DecimalPlaces == 2,
                  (panel() is None, width.Upper, width.DecimalPlaces))
            check("as one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount,
                                                                 doc.UndoNames[:3]))
            doc.undo()
            pump(20)
            check("one undo puts all of it back",
                  near(width.Upper.Value, before[0]) and near(width.Lower.Value, before[1])
                  and width.DecimalPlaces == before[2] and near(width.TextHeight.Value, before[3])
                  and width.EquivalentText == before[5],
                  (width.Upper, width.Lower, width.DecimalPlaces, width.TextHeight))
            check("the undo does not switch its automatic position off",
                  width.AutoPlace == before[4], (width.AutoPlace, before[4]))
            doc.redo()
            pump(20)
            check("and one redo sets it again",
                  near(width.Upper.Value, 0.2) and near(width.Lower.Value, -0.1)
                  and width.DecimalPlaces == 2 and near(width.TextHeight.Value, 5.0),
                  (width.Upper, width.Lower, width.DecimalPlaces, width.TextHeight))
            check("nor does the redo", width.AutoPlace == before[4],
                  (width.AutoPlace, before[4]))

        # ---- Cancel and Esc ----
        steps = doc.UndoCount
        double_click_object(dia)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        upper = field(QtWidgets.QDoubleSpinBox, "upper")
        if check("the diameter's panel opens", height is not None and upper is not None):
            was = (dia.TextHeight.Value, dia.Upper.Value)
            height.setValue(7.0)
            upper.setValue(0.05)
            pump(10)
            changed = near(dia.TextHeight.Value, 7.0) and near(dia.Upper.Value, 0.05)
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("Cancel puts back what the panel changed",
                  changed and panel() is None and near(dia.TextHeight.Value, was[0])
                  and near(dia.Upper.Value, was[1]),
                  (changed, panel() is None, dia.TextHeight, dia.Upper))
            check("and leaves no undo step", doc.UndoCount == steps, (steps, doc.UndoCount))
            double_click_object(dia)
            height = field(QtWidgets.QDoubleSpinBox, "textHeight")
            if check("it opens again", height is not None):
                height.setValue(7.0)
                pump(10)
                escape(height)
                check("a plain Esc leaves the panel up, as in every edit of the program",
                      panel() is not None and near(dia.TextHeight.Value, 7.0),
                      (panel() is not None, dia.TextHeight))
                escape(height, Qt.ShiftModifier)
                check("Shift+Esc ends the edit and keeps the change, one undo step",
                      panel() is None and near(dia.TextHeight.Value, 7.0)
                      and doc.UndoCount == steps + 1,
                      (panel() is None, dia.TextHeight, steps, doc.UndoCount))
                if panel() is not None:
                    press(QtWidgets.QDialogButtonBox.Ok)
                doc.undo()
                pump(20)
                check("which one undo puts back", near(dia.TextHeight.Value, was[0]),
                      dia.TextHeight)
            steps = doc.UndoCount
            VIEW.SetBool("EscapeEndsEdit", True)
            double_click_object(dia)
            height = field(QtWidgets.QDoubleSpinBox, "textHeight")
            if check("it opens with 'Escape ends the edit' ticked", height is not None):
                height.setValue(7.0)
                pump(10)
                changed = near(dia.TextHeight.Value, 7.0)
                escape(height)
                check("then Esc cancels: the change put back, no undo step",
                      changed and panel() is None and near(dia.TextHeight.Value, was[0])
                      and doc.UndoCount == steps,
                      (changed, panel() is None, dia.TextHeight, steps, doc.UndoCount))
                if panel() is not None:
                    press(QtWidgets.QDialogButtonBox.Cancel)
            VIEW.RemBool("EscapeEndsEdit")

        # ---- the other kinds ----
        steps = doc.UndoCount
        double_click_object(text)
        lines = field(QtWidgets.QPlainTextEdit, "text")
        if check("a note's panel has its text", lines is not None
                 and field(QtWidgets.QDoubleSpinBox, "textHeight") is not None
                 and field(QtWidgets.QDoubleSpinBox, "upper") is None,
                 panel() is not None):
            check("showing the note's lines", lines.toPlainText() == "\n".join(text.Text),
                  (lines.toPlainText(), text.Text))
            lines.setPlainText("DEBURR\nALL EDGES")
            pump(10)
            check("typed there, the note has the lines", text.Text == ["DEBURR", "ALL EDGES"],
                  text.Text)
            press(QtWidgets.QDialogButtonBox.Ok)
            check("OK keeps them, one undo step",
                  text.Text == ["DEBURR", "ALL EDGES"] and doc.UndoCount == steps + 1,
                  (text.Text, steps, doc.UndoCount))
        double_click_object(datum)
        if check("a datum's panel has what is common: the text height and Automatic position",
                 field(QtWidgets.QDoubleSpinBox, "textHeight") is not None
                 and field(QtWidgets.QCheckBox, "autoPlace") is not None,
                 panel() is not None):
            press(QtWidgets.QDialogButtonBox.Cancel)
        steps = doc.UndoCount
        double_click_object(flat)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        if check("a tolerance keeps its frame builder and has the common part beside it",
                 frame_panel() is not None and height is not None,
                 (frame_panel() is not None, panel() is not None)):
            height.setValue(4.0)
            pump(10)
            # with it up, the next annotation's double click: one goes through
            # a part's annotations so
            other = double_click_object(width)
            pump(30)
            check("with it up, a double click on another annotation takes the first as with "
                  "OK and opens the other",
                  bool(other) and panel() is not None
                  and panel().property("annotation") == width.Name and frame_panel() is None
                  and near(flat.TextHeight.Value, 4.0) and doc.UndoCount == steps + 1,
                  (other, panel() is not None and panel().property("annotation"),
                   frame_panel() is None, flat.TextHeight, steps, doc.UndoCount))
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("the other's Cancel leaves what the first was given",
                  panel() is None and near(flat.TextHeight.Value, 4.0)
                  and doc.UndoCount == steps + 1,
                  (panel() is None, flat.TextHeight, steps, doc.UndoCount))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)

        class Other:
            def __init__(self):
                self.form = QtWidgets.QLabel("another panel")

        Gui.Control.showDialog(Other())
        pump(20)
        refused = double_click_object(width)
        pump(20)
        check("with a panel of something else up, the double click is refused and that "
              "panel stays",
              not refused and panel() is None and bool(Gui.Control.activeDialog()),
              (refused, panel() is None, bool(Gui.Control.activeDialog())))
        Gui.Control.closeDialog()
        pump(20)

        # ---- a value finer than its field shows by default ----
        pick(doc, body, hole, V(5, 0, 5), V(5, 5, 10))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        angle = newest(doc, "PMI::Dimension")
        check("the front and the top make an angle dimension",
              angle is not None and angle is not dia and angle.Upper.Unit.Type == "Angle",
              angle and (angle.Name, angle.Upper.Unit.Type))
        dia.Upper, dia.Lower, dia.TextHeight = 0.00127, -0.00127, 3.175
        angle.Upper = 0.008333
        doc.recompute()
        pump(10)
        double_click_object(dia)
        upper = field(QtWidgets.QDoubleSpinBox, "upper")
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        places = field(QtWidgets.QSpinBox, "decimals")
        if check("the diameter's panel opens with the fine values", upper is not None):
            check("a deviation of 0.00127 and a text height of 3.175 are shown whole",
                  "0.00127" in upper.text().replace(",", ".")
                  and "3.175" in height.text().replace(",", "."),
                  (upper.text(), height.text()))
            places.setValue(4)
            pump(10)
            press(QtWidgets.QDialogButtonBox.Ok)
            check("the decimals changed, the deviations and the height are the same to the "
                  "last bit",
                  dia.DecimalPlaces == 4 and dia.Upper.Value == 0.00127
                  and dia.Lower.Value == -0.00127 and dia.TextHeight.Value == 3.175,
                  (dia.DecimalPlaces, repr(dia.Upper.Value), repr(dia.Lower.Value),
                   repr(dia.TextHeight.Value)))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)
        if angle is not None:
            double_click_object(angle)
            upper = field(QtWidgets.QDoubleSpinBox, "upper")
            height = field(QtWidgets.QDoubleSpinBox, "textHeight")
            if check("the angle's panel opens", upper is not None):
                check("its deviation of 0.008333 is shown whole, in degrees",
                      "0.008333" in upper.text().replace(",", ".") and "mm" not in upper.text(),
                      upper.text())
                height.setValue(5.0)
                pump(10)
                press(QtWidgets.QDialogButtonBox.Ok)
                check("the text height changed, the angle's deviation is the same to the "
                      "last bit",
                      near(angle.TextHeight.Value, 5.0) and angle.Upper.Value == 0.008333,
                      (angle.TextHeight, repr(angle.Upper.Value)))
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Cancel)
        steps, names = doc.UndoCount, list(doc.UndoNames)
        before = (repr(dia.Upper.Value), repr(dia.Lower.Value), repr(dia.TextHeight.Value),
                  dia.DecimalPlaces, dia.AutoPlace)
        double_click_object(dia)
        if check("it opens again", panel() is not None):
            press(QtWidgets.QDialogButtonBox.Ok)
            after = (repr(dia.Upper.Value), repr(dia.Lower.Value), repr(dia.TextHeight.Value),
                     dia.DecimalPlaces, dia.AutoPlace)
            check("OK with nothing changed: nothing is written and no undo step is left",
                  after == before and doc.UndoCount == steps and list(doc.UndoNames) == names,
                  (before, after, steps, doc.UndoCount, doc.UndoNames[:2]))

        # ---- a fit, a basic or a reference dimension shows no deviations ----
        for prop, value, word in (("Fit", "H7", "fit"), ("Basic", True, "basic"),
                                  ("Reference", True, "reference")):
            old = getattr(dia, prop)
            setattr(dia, prop, value)
            doc.recompute()
            double_click_object(dia)
            upper = field(QtWidgets.QDoubleSpinBox, "upper")
            lower = field(QtWidgets.QDoubleSpinBox, "lower")
            if check("the panel opens for a dimension with %s" % prop, upper is not None):
                check("%s: the deviations are greyed and say why" % prop,
                      not upper.isEnabled() and not lower.isEnabled()
                      and word in upper.toolTip().lower() and word in lower.toolTip().lower(),
                      (upper.isEnabled(), lower.isEnabled(), upper.toolTip()))
                press(QtWidgets.QDialogButtonBox.Cancel)
            setattr(dia, prop, old)
            doc.recompute()
        double_click_object(dia)
        upper = field(QtWidgets.QDoubleSpinBox, "upper")
        if check("without them the panel opens", upper is not None):
            check("and the deviations can be typed", upper.isEnabled(), upper.toolTip())
            press(QtWidgets.QDialogButtonBox.Cancel)

        # ---- in the 3D view ----
        Gui.Selection.clearSelection()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(0.5)
        at = None
        for p in strokes(width):
            if hover(p) == width.Name:
                at = p
                break
        if check("the pointer on the width's strokes lights the width", at is not None,
                 len(strokes(width))):
            double_click(at)
            check("a double click on it in the 3D view opens its panel",
                  panel() is not None and panel().property("annotation") == width.Name,
                  panel() is not None and panel().property("annotation"))
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Cancel)
        Gui.Selection.clearSelection()
        settle(0.8)
        double_click(V(35, 10, 10))
        check("a double click on the part's face opens none", panel() is None
              and not Gui.Control.activeDialog())
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)

        # ---- no loss ----
        path = os.path.join(OUT, "pmi-edit-panel.FCStd")
        names = (width.Name, text.Name, flat.Name)
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        pump(20)
        doc = App.openDocument(path)
        pump(30)
        width, text, flat = (doc.getObject(n) for n in names)
        check("saved and opened again, the values are as they were set",
              near(width.Upper.Value, 0.2) and near(width.Lower.Value, -0.1)
              and width.DecimalPlaces == 2 and near(width.TextHeight.Value, 5.0)
              and text.Text == ["DEBURR", "ALL EDGES"] and near(flat.TextHeight.Value, 4.0),
              (width.Upper, width.Lower, width.DecimalPlaces, width.TextHeight, text.Text,
               flat.TextHeight))
        bad = [o.Name for o in doc.Objects if getattr(o, "Condition", "Ok") == "Invalid"]
        check("nothing invalid", not bad, bad)
        check("nothing reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(observe)
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
