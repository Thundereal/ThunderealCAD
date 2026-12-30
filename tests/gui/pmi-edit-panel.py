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
  - Esc and the two keys do what they do in every edit of the program: a plain
    Esc leaves the panel up, Shift+Esc (End edit) ends it keeping the change,
    Cancel edit's key taking it back
    as one undo step, and with "Escape ends the edit" ticked Esc cancels;
  - a new note opens its panel at once with its text selected, ready to
    type: OK is one undo step for the note and its text, Cancel takes the
    note away again;
  - a note's panel has its text, a datum's what is common to all; a
    tolerance keeps its frame builder and has the common part beside it;
  - with an annotation's panel up, a double click on another annotation
    ends the first one's step and shows the other in the panel, and Cancel
    then takes back both (pmi-panel-next.py has the rest); with a panel of
    something else up it is refused and that panel stays;
  - a value finer than a field shows by default -- a deviation of 0.00127 mm
    (0.00005 in), an angle's 0.008333 deg, a text height of 3.175 -- is shown
    whole and is the same to the last bit after another field was changed;
    OK with nothing changed leaves no undo step;
  - a dimension with a fit, a basic or a reference one shows no deviations:
    their fields are greyed and say why;
  - a double click in the 3D view on the dimension opens the same panel, and
    one on the part's face opens none;
  - with its panel up, an annotation pressed on its strokes and dragged
    moves in its own plane, the stroke staying under the pointer, also on a
    body that is itself moved and turned; its automatic position is off from
    then on and the panel shows that; what is stacked with it goes along; a
    click without a drag moves nothing; Cancel puts it back, OK is one undo
    step with the rest;
  - a text height given in a panel and accepted is the size of the part's
    annotations made after it, kept in its PMI set and not for other parts;
    given and cancelled it is not (1393);
  - "Apply to all in this part" gives every annotation of the part the
    panel's text height, inside the panel's undo step: Cancel puts them all
    back, OK is one step for all;
  - saved and opened again, the values and the place are as they were set.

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
PMIP = App.ParamGet("User parameter:BaseApp/Preferences/Mod/PMI")
PMIP.SetInt("TextHeightDivisor", 13)   # 3.5 on the part here (1393)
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


class OwnWindows(QtCore.QObject):
    """What is shown as a window of its own: one takes the keyboard from the main window"""

    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, o, ev):
        if ev.type() == QtCore.QEvent.Show and isinstance(o, QtWidgets.QWidget) and o.isWindow():
            self.seen.append(o.metaObject().className())
        return False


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


def escape(target, modifier=Qt.NoModifier, key=Qt.Key_Escape):
    """Esc, or Shift+Esc, or another key, typed with the keys going to target"""
    target.setFocus()
    if modifier == Qt.NoModifier:
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                target, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    else:
        QtTest.QTest.keyClick(target, key, modifier)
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
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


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


def drag(at, by, parts=6):
    """The left button pressed on the point, the pointer taken by so many pixels in
    parts, the button let go"""
    start = pixel(at)
    QtTest.QTest.mouseMove(*window(start + QtCore.QPoint(2, 0)))
    settle(0.2)
    w, p = window(start)
    QtTest.QTest.mouseMove(w, p)
    settle(0.2)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    for i in range(1, parts + 1):
        w, p = window(start + QtCore.QPoint(by.x() * i // parts, by.y() * i // parts))
        QtTest.QTest.mouseMove(w, p)
        settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.5)


def off_by(a, b):
    """How many pixels two points of the view are apart"""
    return max(abs(a.x() - b.x()), abs(a.y() - b.y()))


def lit_stroke(obj):
    """A point on the annotation's strokes where the pointer lights it"""
    for p in strokes(obj):
        if hover(p) == obj.Name:
            return p
    return None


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
        # each opens in edit (register 1254): out of it, and it stays
        Gui.ActiveDocument.resetEdit()
        pump(20)
        pick(doc, body, hole, V(23, 10, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        dia = newest(doc, "PMI::Dimension")
        Gui.ActiveDocument.resetEdit()
        pump(20)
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
        windows = OwnWindows()
        QtWidgets.QApplication.instance().installEventFilter(windows)
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        QtWidgets.QApplication.instance().removeEventFilter(windows)
        flat = newest(doc, "PMI::GeometricTolerance")
        check("a tolerance's panel opens, no part of it a window of its own on the way",
              frame_panel() is not None and not windows.seen,
              (frame_panel() is not None, windows.seen))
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
                double_click_object(dia)
                height = field(QtWidgets.QDoubleSpinBox, "textHeight")
                height.setValue(7.0)
                pump(10)
                cancel = QtGui.QKeySequence(Gui.Command.get("Std_CancelEdit").getShortcut())[0]
                escape(height, cancel.keyboardModifiers(), cancel.key())
                check("Cancel edit's key ends the edit and takes the change back, no undo step",
                      panel() is None and near(dia.TextHeight.Value, was[0])
                      and doc.UndoCount == steps,
                      (panel() is None, dia.TextHeight, steps, doc.UndoCount))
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
            check("with it up, a double click on another annotation ends the first one's step "
                  "and shows the other",
                  bool(other) and panel() is not None
                  and panel().property("annotation") == width.Name and frame_panel() is None
                  and near(flat.TextHeight.Value, 4.0) and doc.UndoCount == steps + 1,
                  (other, panel() is not None and panel().property("annotation"),
                   frame_panel() is None, flat.TextHeight, steps, doc.UndoCount))
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("Cancel then takes back what the first was given too",
                  panel() is None and not near(flat.TextHeight.Value, 4.0)
                  and doc.UndoCount == steps,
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
                height.setValue(6.5)
                pump(10)
                press(QtWidgets.QDialogButtonBox.Ok)
                check("the text height changed, the angle's deviation is the same to the "
                      "last bit",
                      near(angle.TextHeight.Value, 6.5) and angle.Upper.Value == 0.008333,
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

        # ---- dragged in its plane while its panel is up ----
        Gui.Selection.clearSelection()
        settle(0.5)
        by = QtCore.QPoint(60, -45)
        at = lit_stroke(width)
        steps = doc.UndoCount
        was = (width.Plane, width.AutoPlace)
        double_click_object(width)
        if check("the width's panel is up, a stroke of it found, its position automatic",
                 panel() is not None and at is not None and width.AutoPlace,
                 (panel() is not None, at, width.AutoPlace)):
            there = pixel(at)
            w, p = window(there)
            QtTest.QTest.mouseMove(w, p)
            settle(0.2)
            QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
            QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
            settle(0.4)
            check("a click on it without a drag moves nothing",
                  width.Plane.isSame(was[0], 1e-9) and width.AutoPlace,
                  (width.Plane, width.AutoPlace))
            drag(at, by)
            moved = width.Plane.Base - was[0].Base
            normal = was[0].Rotation.multVec(V(0, 0, 1))
            check("pressed on a stroke and dragged, it moves",
                  moved.Length > 1.0, (moved, width.Plane))
            check("in its own plane, not turned",
                  moved.Length > 1.0 and abs(moved.dot(normal)) < 1e-6
                  and width.Plane.Rotation.isSame(was[0].Rotation, 1e-9),
                  (moved, normal, width.Plane.Rotation, was[0].Rotation))
            check("the stroke stays under the pointer",
                  moved.Length > 1.0 and off_by(pixel(at + moved), there + by) <= 2,
                  (pixel(at + moved), there + by))
            box = field(QtWidgets.QCheckBox, "autoPlace")
            check("its automatic position is off from then on, and the panel shows it",
                  not width.AutoPlace and box is not None and not box.isChecked(),
                  (width.AutoPlace, box is not None and box.isChecked()))
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("Cancel puts it back where it was, automatic again, no undo step",
                  width.Plane.isSame(was[0], 1e-9) and width.AutoPlace
                  and doc.UndoCount == steps,
                  (width.Plane, width.AutoPlace, steps, doc.UndoCount))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)
        at = lit_stroke(width)
        double_click_object(width)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        if check("it opens again for a drag kept", height is not None and at is not None):
            drag(at, by)
            dragged = width.Plane
            height.setValue(5.0)
            pump(10)
            press(QtWidgets.QDialogButtonBox.Ok)
            check("OK keeps the place, with the rest one undo step",
                  not dragged.isSame(was[0], 1e-6) and width.Plane.isSame(dragged, 1e-9)
                  and not width.AutoPlace and doc.UndoCount == steps + 1,
                  (width.Plane, dragged, width.AutoPlace, steps, doc.UndoCount))
            doc.undo()
            pump(20)
            back = width.Plane.isSame(was[0], 1e-9) and width.AutoPlace
            doc.redo()
            pump(20)
            check("one undo puts it back, one redo moves it again",
                  back and width.Plane.isSame(dragged, 1e-9) and not width.AutoPlace,
                  (back, width.Plane, width.AutoPlace))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)

        # what is stacked with it goes along: the one under another is dragged
        under = [o for o in doc.Objects if getattr(o, "AttachedTo", None) is not None]
        if check("an annotation of the part is stacked under another", bool(under),
                 [(o.Name, getattr(o, "AttachedTo", None)) for o in doc.Objects
                  if hasattr(o, "AttachedTo")]):
            lower, top = under[0], under[0].AttachedTo
            while top.AttachedTo is not None:
                top = top.AttachedTo
            Gui.Selection.clearSelection()
            settle(0.3)
            at = lit_stroke(lower)
            both = (lower.Plane, top.Plane)
            steps = doc.UndoCount
            double_click_object(lower)
            if check("the lower one's panel is up, a stroke of it found",
                     panel() is not None and at is not None, (panel() is not None, at)):
                there = pixel(at)
                drag(at, by)
                moved = (lower.Plane.Base - both[0].Base, top.Plane.Base - both[1].Base)
                check("dragged, the one it is stacked under moves and it goes along",
                      moved[0].Length > 1.0 and (moved[0] - moved[1]).Length < 1e-6
                      and not top.AutoPlace,
                      (moved, top.AutoPlace))
                check("its stroke stays under the pointer",
                      moved[0].Length > 1.0 and off_by(pixel(at + moved[0]), there + by) <= 2,
                      (pixel(at + moved[0]), there + by))
                press(QtWidgets.QDialogButtonBox.Cancel)
                check("Cancel puts both back",
                      lower.Plane.isSame(both[0], 1e-9) and top.Plane.isSame(both[1], 1e-9)
                      and doc.UndoCount == steps,
                      (lower.Plane, top.Plane, steps, doc.UndoCount))
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Cancel)

        # on a body that is itself moved and turned
        body.Placement = App.Placement(V(60, -30, 15), App.Rotation(V(1, 2, 3), 40))
        doc.recompute()
        view.fitAll()
        settle(0.8)
        Gui.Selection.clearSelection()
        to_world = body.Placement
        local = None
        for q in strokes(dia):
            if hover(to_world.multVec(q)) == dia.Name:
                local = q
                break
        before = dia.Plane
        double_click_object(dia)
        if check("on a moved and turned body the diameter's panel is up, a stroke found",
                 panel() is not None and local is not None, (panel() is not None, local)):
            there = pixel(to_world.multVec(local))
            drag(to_world.multVec(local), by)
            moved = dia.Plane.Base - before.Base
            normal = before.Rotation.multVec(V(0, 0, 1))
            check("dragged there, it moves in its own plane",
                  moved.Length > 1.0 and abs(moved.dot(normal)) < 1e-6,
                  (moved, normal))
            check("and its stroke stays under the pointer",
                  moved.Length > 1.0
                  and off_by(pixel(to_world.multVec(local + moved)), there + by) <= 2,
                  (pixel(to_world.multVec(local + moved)), there + by))
            press(QtWidgets.QDialogButtonBox.Cancel)
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)
        body.Placement = App.Placement()
        doc.recompute()
        placed = width.Plane

        # ---- the size kept for the next ones, in the part's PMI set (1393) ----
        pmi = dia.getParentGroup()
        kept = pmi.TextHeight.Value
        check("the first annotation gave the set a size", kept > 0, kept)
        double_click_object(dia)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        if check("the diameter's panel opens for a size", height is not None):
            height.setValue(9.0)
            pump(10)
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("a text height given and cancelled is not kept for the next ones",
                  pmi.TextHeight.Value == kept, (pmi.TextHeight.Value, kept))
        double_click_object(dia)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        if check("it opens again for a size", height is not None):
            height.setValue(6.0)
            pump(10)
            press(QtWidgets.QDialogButtonBox.Ok)
            check("given and accepted, it is kept",
                  near(pmi.TextHeight.Value, 6.0), pmi.TextHeight.Value)
        pick(doc, body, hole, V(40, 10, 5))
        Gui.runCommand("PMI_Datum")
        pump(20)
        second = newest(doc, "PMI::Datum")
        pick(doc, body, hole, V(5, 0, 5), V(5, 20, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        depth = newest(doc, "PMI::Dimension")
        # out of their panel, and both stay
        Gui.ActiveDocument.resetEdit()
        pump(20)
        check("the next annotations are made with it",
              second is not None and second is not datum and depth is not None
              and depth is not angle and near(second.TextHeight.Value, 6.0)
              and near(depth.TextHeight.Value, 6.0),
              (second and second.TextHeight, depth and depth.TextHeight))
        App.saveParameter()
        with open(App.ConfigGet("UserParameter"), encoding="utf-8") as f:
            saved = f.read()
        check("and it is no setting, which another part would get",
              'Name="TextHeight"' not in saved,
              [line for line in saved.splitlines() if "TextHeight" in line][:3])

        # ---- Apply to all in this part ----
        callouts = [o for o in doc.Objects if o.isDerivedFrom("PMI::Callout")]
        heights = [o.TextHeight.Value for o in callouts]
        steps = doc.UndoCount
        double_click_object(flat)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        button = field(QtWidgets.QPushButton, "applyToAll")
        if check("the tolerance's panel has Apply to all in this part",
                 height is not None and button is not None and len(callouts) >= 7
                 and len(set(heights)) > 1, (button is not None, heights)):
            height.setValue(4.5)
            pump(10)
            button.click()
            pump(20)
            check("it gives every annotation of the part the panel's text height",
                  all(near(o.TextHeight.Value, 4.5) for o in callouts),
                  [o.TextHeight.Value for o in callouts])
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("Cancel puts them all back, no undo step",
                  [o.TextHeight.Value for o in callouts] == heights
                  and doc.UndoCount == steps,
                  ([o.TextHeight.Value for o in callouts], heights, steps, doc.UndoCount))
        if Gui.Control.activeDialog():
            press(QtWidgets.QDialogButtonBox.Cancel)
        double_click_object(flat)
        height = field(QtWidgets.QDoubleSpinBox, "textHeight")
        button = field(QtWidgets.QPushButton, "applyToAll")
        if check("it opens again for all", height is not None and button is not None):
            height.setValue(4.5)
            pump(10)
            button.click()
            pump(20)
            press(QtWidgets.QDialogButtonBox.Ok)
            check("OK keeps it for all, one undo step",
                  all(near(o.TextHeight.Value, 4.5) for o in callouts)
                  and doc.UndoCount == steps + 1,
                  ([o.TextHeight.Value for o in callouts], steps, doc.UndoCount))
            doc.undo()
            pump(20)
            back = [o.TextHeight.Value for o in callouts] == heights
            doc.redo()
            pump(20)
            check("one undo puts them all back, one redo sets them again",
                  back and all(near(o.TextHeight.Value, 4.5) for o in callouts),
                  (back, [o.TextHeight.Value for o in callouts]))
            check("and it is the size of the next ones",
                  near(pmi.TextHeight.Value, 4.5), pmi.TextHeight.Value)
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
              and width.DecimalPlaces == 2 and near(width.TextHeight.Value, 4.5)
              and text.Text == ["DEBURR", "ALL EDGES"] and near(flat.TextHeight.Value, 4.5),
              (width.Upper, width.Lower, width.DecimalPlaces, width.TextHeight, text.Text,
               flat.TextHeight))
        check("and the width is where it was dragged to, not placed again",
              width.Plane.isSame(placed, 1e-9) and not width.AutoPlace
              and not placed.isSame(was[0], 1e-6),
              (width.Plane, placed, width.AutoPlace))
        doc.recompute()
        check("also after a recompute", width.Plane.isSame(placed, 1e-9), width.Plane)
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
